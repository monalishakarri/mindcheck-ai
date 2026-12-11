from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from bson import ObjectId
from app.database import (
    doubt_conversations_collection,
    flashcards_collection,
    learning_resources_collection,
    study_plans_collection,
    topic_progress_collection,
)


def classify_topic_mastery(accuracy: float, total_questions: int, attempt_count: int) -> str:
    """
    Classify topic mastery conservatively so a single question cannot falsely
    label a topic as Weak or Mastered.
    - Weak: < 60% with >= 2 questions answered
    - Mastered: >= 80% with >= 3 questions answered (or >= 2 attempts)
    - Needs Practice: 60%-79%, or insufficient sample size
    """
    if total_questions < 2:
        return "Needs Practice"
    if accuracy < 60:
        return "Weak"
    if accuracy >= 80 and (total_questions >= 3 or attempt_count >= 2):
        return "Mastered"
    return "Needs Practice"


def compute_next_review_date(accuracy: float, attempt_count: int) -> datetime:
    """Spaced repetition interval calculation based on topic accuracy."""
    now = datetime.utcnow()
    if accuracy < 60:
        days = 1
    elif accuracy < 80:
        days = 3
    else:
        days = min(14, 5 + attempt_count * 2)
    return now + timedelta(days=days)


class TopicProgressModel:
    """Tracks cumulative user accuracy, cognitive stats, and mastery per topic."""

    @staticmethod
    async def record_attempt_topics(
        user_id: str,
        document_id: str,
        document_filename: str,
        result_id: str,
        detailed_results: List[Dict[str, Any]],
    ) -> None:
        if not detailed_results:
            return

        # Group questions in this attempt by topic
        per_topic: Dict[str, List[Dict[str, Any]]] = {}
        for item in detailed_results:
            topic = (item.get("topic") or "General").strip() or "General"
            per_topic.setdefault(topic, []).append(item)

        now = datetime.utcnow()
        for topic, items in per_topic.items():
            q_count = len(items)
            c_count = sum(1 for it in items if it.get("is_correct"))
            attempt_acc = round((c_count / q_count) * 100, 1) if q_count else 0.0

            existing = await topic_progress_collection.find_one({
                "user_id": user_id,
                "topic_key": topic.lower(),
            })

            if existing:
                prev_acc = existing.get("latest_accuracy", existing.get("accuracy", 0.0))
                new_total = existing.get("total_questions", 0) + q_count
                new_correct = existing.get("correct_answers", 0) + c_count
                new_attempts = existing.get("attempt_count", 0) + 1
                overall_acc = round((new_correct / new_total) * 100, 1) if new_total else 0.0
                improvement = round(attempt_acc - prev_acc, 1)

                cog_stats = existing.get("cognitive_stats", {
                    "memory": {"correct": 0, "total": 0},
                    "understanding": {"correct": 0, "total": 0},
                    "application": {"correct": 0, "total": 0},
                })
                for it in items:
                    ctype = (it.get("question_type") or it.get("cognitive_level") or "memory").lower()
                    cog_stats.setdefault(ctype, {"correct": 0, "total": 0})
                    cog_stats[ctype]["total"] += 1
                    if it.get("is_correct"):
                        cog_stats[ctype]["correct"] += 1

                missed = existing.get("misunderstood_concepts", [])
                for it in items:
                    if not it.get("is_correct"):
                        missed.append({
                            "question": it.get("question", ""),
                            "user_answer": it.get("user_answer", ""),
                            "correct_answer": it.get("correct_answer", ""),
                            "cognitive_level": it.get("question_type", "memory"),
                            "subtopic": it.get("subtopic", ""),
                            "date": now.isoformat(),
                        })
                missed = missed[-10:]  # keep most recent 10 missed concepts

                history_entries = existing.get("accuracy_history", [])
                history_entries.append({
                    "accuracy": attempt_acc,
                    "correct": c_count,
                    "total": q_count,
                    "result_id": result_id,
                    "date": now.isoformat(),
                })
                history_entries = history_entries[-20:]

                mastery = classify_topic_mastery(overall_acc, new_total, new_attempts)
                next_review = compute_next_review_date(attempt_acc, new_attempts)

                await topic_progress_collection.update_one(
                    {"_id": existing["_id"]},
                    {
                        "$set": {
                            "topic": topic,
                            "document_id": document_id or existing.get("document_id", ""),
                            "document_filename": document_filename or existing.get("document_filename", ""),
                            "total_questions": new_total,
                            "correct_answers": new_correct,
                            "attempt_count": new_attempts,
                            "accuracy": overall_acc,
                            "previous_accuracy": prev_acc,
                            "latest_accuracy": attempt_acc,
                            "improvement_pct": improvement,
                            "mastery_status": mastery,
                            "cognitive_stats": cog_stats,
                            "misunderstood_concepts": missed,
                            "accuracy_history": history_entries,
                            "next_review_at": next_review,
                            "last_practiced_at": now,
                        }
                    },
                )
            else:
                cog_stats = {
                    "memory": {"correct": 0, "total": 0},
                    "understanding": {"correct": 0, "total": 0},
                    "application": {"correct": 0, "total": 0},
                }
                missed = []
                for it in items:
                    ctype = (it.get("question_type") or it.get("cognitive_level") or "memory").lower()
                    cog_stats.setdefault(ctype, {"correct": 0, "total": 0})
                    cog_stats[ctype]["total"] += 1
                    if it.get("is_correct"):
                        cog_stats[ctype]["correct"] += 1
                    else:
                        missed.append({
                            "question": it.get("question", ""),
                            "user_answer": it.get("user_answer", ""),
                            "correct_answer": it.get("correct_answer", ""),
                            "cognitive_level": ctype,
                            "subtopic": it.get("subtopic", ""),
                            "date": now.isoformat(),
                        })

                mastery = classify_topic_mastery(attempt_acc, q_count, 1)
                doc = {
                    "user_id": user_id,
                    "topic": topic,
                    "topic_key": topic.lower(),
                    "document_id": document_id,
                    "document_filename": document_filename,
                    "total_questions": q_count,
                    "correct_answers": c_count,
                    "attempt_count": 1,
                    "accuracy": attempt_acc,
                    "previous_accuracy": attempt_acc,
                    "latest_accuracy": attempt_acc,
                    "improvement_pct": 0.0,
                    "mastery_status": mastery,
                    "cognitive_stats": cog_stats,
                    "misunderstood_concepts": missed,
                    "accuracy_history": [
                        {
                            "accuracy": attempt_acc,
                            "correct": c_count,
                            "total": q_count,
                            "result_id": result_id,
                            "date": now.isoformat(),
                        }
                    ],
                    "next_review_at": compute_next_review_date(attempt_acc, 1),
                    "last_practiced_at": now,
                    "created_at": now,
                }
                await topic_progress_collection.insert_one(doc)

    @staticmethod
    async def list_by_user(user_id: str) -> List[Dict[str, Any]]:
        cursor = topic_progress_collection.find({"user_id": user_id}).sort("last_practiced_at", -1)
        items = []
        async for doc in cursor:
            items.append(TopicProgressModel.to_public(doc))
        return items

    @staticmethod
    async def get_topic(user_id: str, topic: str) -> Optional[Dict[str, Any]]:
        doc = await topic_progress_collection.find_one({
            "user_id": user_id,
            "topic_key": topic.strip().lower(),
        })
        return TopicProgressModel.to_public(doc) if doc else None

    @staticmethod
    def to_public(doc: Dict[str, Any]) -> Dict[str, Any]:
        if not doc:
            return {}
        next_rev = doc.get("next_review_at")
        is_due = bool(next_rev and next_rev <= datetime.utcnow())
        return {
            "id": str(doc["_id"]),
            "topic": doc.get("topic", ""),
            "document_id": doc.get("document_id", ""),
            "document_filename": doc.get("document_filename", ""),
            "total_questions": doc.get("total_questions", 0),
            "correct_answers": doc.get("correct_answers", 0),
            "attempt_count": doc.get("attempt_count", 0),
            "accuracy": doc.get("accuracy", 0.0),
            "previous_accuracy": doc.get("previous_accuracy", 0.0),
            "latest_accuracy": doc.get("latest_accuracy", 0.0),
            "improvement_pct": doc.get("improvement_pct", 0.0),
            "mastery_status": doc.get("mastery_status", "Needs Practice"),
            "cognitive_stats": doc.get("cognitive_stats", {}),
            "misunderstood_concepts": doc.get("misunderstood_concepts", []),
            "accuracy_history": doc.get("accuracy_history", []),
            "next_review_at": next_rev.isoformat() if next_rev else None,
            "is_due_for_revision": is_due,
            "last_practiced_at": doc["last_practiced_at"].isoformat() if doc.get("last_practiced_at") else None,
        }


class LearningResourceModel:
    """Caches AI-generated learning packs per (user, topic, document)."""

    @staticmethod
    async def find_cached(user_id: str, topic: str, document_id: str = "") -> Optional[Dict[str, Any]]:
        query: Dict[str, Any] = {"user_id": user_id, "topic_key": topic.strip().lower()}
        if document_id:
            query["document_id"] = document_id
        return await learning_resources_collection.find_one(query)

    @staticmethod
    async def upsert(
        user_id: str,
        topic: str,
        document_id: str,
        document_filename: str,
        pack: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = datetime.utcnow()
        query = {
            "user_id": user_id,
            "topic_key": topic.strip().lower(),
            "document_id": document_id,
        }
        update = {
            "$set": {
                "topic": topic,
                "document_filename": document_filename,
                "pack": pack,
                "updated_at": now,
            },
            "$setOnInsert": {"created_at": now},
        }
        await learning_resources_collection.update_one(query, update, upsert=True)
        return await learning_resources_collection.find_one(query)


class DoubtConversationModel:
    """Persists topic-scoped AI Doubt Solver conversation threads per user."""

    @staticmethod
    async def get_history(user_id: str, topic: str, document_id: str = "") -> List[Dict[str, Any]]:
        doc = await doubt_conversations_collection.find_one({
            "user_id": user_id,
            "topic_key": topic.strip().lower(),
            "document_id": document_id,
        })
        return doc.get("messages", []) if doc else []

    @staticmethod
    async def append_exchange(
        user_id: str,
        topic: str,
        document_id: str,
        user_msg: str,
        assistant_msg: str,
        grounded_in_material: bool,
    ) -> List[Dict[str, Any]]:
        now = datetime.utcnow().isoformat()
        query = {
            "user_id": user_id,
            "topic_key": topic.strip().lower(),
            "document_id": document_id,
        }
        new_msgs = [
            {"role": "user", "content": user_msg, "created_at": now},
            {
                "role": "assistant",
                "content": assistant_msg,
                "grounded_in_material": grounded_in_material,
                "created_at": now,
            },
        ]
        await doubt_conversations_collection.update_one(
            query,
            {
                "$set": {"topic": topic, "updated_at": datetime.utcnow()},
                "$setOnInsert": {"created_at": datetime.utcnow()},
                "$push": {"messages": {"$each": new_msgs}},
            },
            upsert=True,
        )
        return await DoubtConversationModel.get_history(user_id, topic, document_id)

    @staticmethod
    async def clear(user_id: str, topic: str, document_id: str = "") -> None:
        await doubt_conversations_collection.delete_one({
            "user_id": user_id,
            "topic_key": topic.strip().lower(),
            "document_id": document_id,
        })


class FlashcardModel:
    """Stores flashcards with Known / Need Revision mastery state."""

    @staticmethod
    async def list_by_topic(user_id: str, topic: str, document_id: str = "") -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"user_id": user_id, "topic_key": topic.strip().lower()}
        if document_id:
            query["document_id"] = document_id
        cursor = flashcards_collection.find(query).sort("created_at", 1)
        items = []
        async for doc in cursor:
            items.append({
                "id": str(doc["_id"]),
                "topic": doc.get("topic", ""),
                "document_id": doc.get("document_id", ""),
                "front": doc.get("front", ""),
                "back": doc.get("back", ""),
                "status": doc.get("status", "revision"),
            })
        return items

    @staticmethod
    async def create_many(
        user_id: str, topic: str, document_id: str, cards: List[Dict[str, str]]
    ) -> List[Dict[str, Any]]:
        now = datetime.utcnow()
        # Avoid duplicate cards on the same topic/front
        existing = await FlashcardModel.list_by_topic(user_id, topic, document_id)
        existing_fronts = {c["front"].strip().lower() for c in existing}

        docs_to_insert = []
        for c in cards:
            front = (c.get("front") or "").strip()
            back = (c.get("back") or "").strip()
            if front and back and front.lower() not in existing_fronts:
                existing_fronts.add(front.lower())
                docs_to_insert.append({
                    "user_id": user_id,
                    "topic": topic,
                    "topic_key": topic.strip().lower(),
                    "document_id": document_id,
                    "front": front,
                    "back": back,
                    "status": "revision",
                    "created_at": now,
                    "updated_at": now,
                })

        if docs_to_insert:
            await flashcards_collection.insert_many(docs_to_insert)

        return await FlashcardModel.list_by_topic(user_id, topic, document_id)

    @staticmethod
    async def update_status(flashcard_id: str, user_id: str, status: str) -> bool:
        try:
            res = await flashcards_collection.update_one(
                {"_id": ObjectId(flashcard_id), "user_id": user_id},
                {"$set": {"status": status, "updated_at": datetime.utcnow()}},
            )
            return res.matched_count > 0
        except Exception:
            return False


class StudyPlanModel:
    """Stores daily learning goals and completed study activities per user."""

    @staticmethod
    async def get_or_create(user_id: str) -> Dict[str, Any]:
        doc = await study_plans_collection.find_one({"user_id": user_id})
        if not doc:
            doc = {
                "user_id": user_id,
                "daily_goal_topics": 2,
                "daily_goal_quizzes": 1,
                "completed_activities": [],
                "updated_at": datetime.utcnow(),
            }
            res = await study_plans_collection.insert_one(doc)
            doc["_id"] = res.inserted_id
        return {
            "daily_goal_topics": doc.get("daily_goal_topics", 2),
            "daily_goal_quizzes": doc.get("daily_goal_quizzes", 1),
            "completed_activities": doc.get("completed_activities", [])[-30:],
        }

    @staticmethod
    async def update_goals(user_id: str, daily_goal_topics: int, daily_goal_quizzes: int) -> Dict[str, Any]:
        await study_plans_collection.update_one(
            {"user_id": user_id},
            {
                "$set": {
                    "daily_goal_topics": daily_goal_topics,
                    "daily_goal_quizzes": daily_goal_quizzes,
                    "updated_at": datetime.utcnow(),
                },
                "$setOnInsert": {"completed_activities": []},
            },
            upsert=True,
        )
        return await StudyPlanModel.get_or_create(user_id)

    @staticmethod
    async def log_activity(user_id: str, activity_type: str, topic: str) -> Dict[str, Any]:
        now = datetime.utcnow()
        entry = {
            "activity_type": activity_type,
            "topic": topic,
            "date": now.date().isoformat(),
            "completed_at": now.isoformat(),
        }
        await study_plans_collection.update_one(
            {"user_id": user_id},
            {
                "$set": {"updated_at": now},
                "$setOnInsert": {"daily_goal_topics": 2, "daily_goal_quizzes": 1},
                "$push": {"completed_activities": {"$each": [entry], "$slice": -50}},
            },
            upsert=True,
        )
        return await StudyPlanModel.get_or_create(user_id)
