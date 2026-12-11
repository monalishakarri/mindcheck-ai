from datetime import datetime
from bson import ObjectId
from typing import Optional, List, Dict, Any
from app.database import quizzes_collection, results_collection


class QuizModel:
    """
    Quiz model - A generated quiz for a document.

    Stores:
    - questions (with correct answers, explanations)
    - difficulty / config
    """

    COLLECTION = "quizzes"

    @staticmethod
    def schema() -> Dict[str, Any]:
        return {
            "_id": "ObjectId",
            "user_id": "string",
            "document_id": "string",
            "difficulty": "string (easy/medium/hard)",
            "questions": [
                {
                    "id": "string",
                    "question": "string",
                    "options": ["A", "B", "C", "D"],
                    "correct_answer": "string",
                    "question_type": "memory/understanding/application",
                    "topic": "string",
                    "explanation": "string",
                }
            ],
            "created_at": "datetime",
        }

    # ---------- CRUD ----------
    @staticmethod
    async def create(
        user_id: str,
        document_id: str,
        difficulty: str,
        questions: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        doc = {
            "user_id": user_id,
            "document_id": document_id,
            "difficulty": difficulty,
            "questions": questions,
            "created_at": datetime.utcnow(),
        }
        result = await quizzes_collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @staticmethod
    async def find_by_id(quiz_id: str) -> Optional[Dict[str, Any]]:
        try:
            return await quizzes_collection.find_one({"_id": ObjectId(quiz_id)})
        except Exception:
            return None

    @staticmethod
    async def find_by_id_and_user(
        quiz_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        try:
            return await quizzes_collection.find_one({
                "_id": ObjectId(quiz_id),
                "user_id": user_id,
            })
        except Exception:
            return None

    @staticmethod
    async def list_by_user(user_id: str) -> List[Dict[str, Any]]:
        cursor = quizzes_collection.find(
            {"user_id": user_id},
            {"questions": 0}  # exclude heavy field
        ).sort("created_at", -1)
        quizzes = []
        async for q in cursor:
            quizzes.append(q)
        return quizzes

    @staticmethod
    async def delete(quiz_id: str, user_id: str) -> bool:
        result = await quizzes_collection.delete_one({
            "_id": ObjectId(quiz_id),
            "user_id": user_id,
        })
        return result.deleted_count > 0

    # ---------- Serializer ----------
    @staticmethod
    def to_client(quiz: Dict[str, Any]) -> Dict[str, Any]:
        """
        Return quiz for client - STRIPS correct_answer + explanation
        (only for assessment mode; practice mode can include them).
        """
        if not quiz:
            return {}
        safe_qs = []
        for q in quiz.get("questions", []):
            safe_qs.append({
                "id": q["id"],
                "question": q["question"],
                "options": q["options"],
                "question_type": q.get("question_type", "memory"),
                "topic": q.get("topic", "General"),
            })
        return {
            "quiz_id": str(quiz["_id"]),
            "document_id": str(quiz.get("document_id", "")),
            "difficulty": quiz.get("difficulty"),
            "questions": safe_qs,
        }


class ResultModel:
    """
    Result model - A user's quiz submission + AI analysis.
    """

    COLLECTION = "results"

    @staticmethod
    def schema() -> Dict[str, Any]:
        return {
            "_id": "ObjectId",
            "user_id": "string",
            "quiz_id": "string",
            "document_id": "string",
            "mode": "practice/assessment",
            "analysis": {
                "overall_score": "float",
                "category_scores": {
                    "memory": "float",
                    "understanding": "float",
                    "application": "float",
                },
                "topic_scores": "dict[topic -> float]",
                "detailed_results": "list[dict]",
            },
            "feedback": "string (AI-generated)",
            "submitted_at": "datetime",
        }

    # ---------- CRUD ----------
    @staticmethod
    async def create(
        user_id: str,
        quiz_id: str,
        document_id: str,
        mode: str,
        analysis: Dict[str, Any],
        feedback: str = "",
    ) -> Dict[str, Any]:
        doc = {
            "user_id": user_id,
            "quiz_id": quiz_id,
            "document_id": document_id,
            "mode": mode,
            "analysis": analysis,
            "feedback": feedback,
            "submitted_at": datetime.utcnow(),
        }
        result = await results_collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    @staticmethod
    async def find_by_id(result_id: str) -> Optional[Dict[str, Any]]:
        try:
            return await results_collection.find_one({"_id": ObjectId(result_id)})
        except Exception:
            return None

    @staticmethod
    async def find_by_id_and_user(
        result_id: str, user_id: str
    ) -> Optional[Dict[str, Any]]:
        try:
            return await results_collection.find_one({
                "_id": ObjectId(result_id),
                "user_id": user_id,
            })
        except Exception:
            return None

    @staticmethod
    async def list_by_user(user_id: str, limit: int = 500) -> List[Dict[str, Any]]:
        cursor = results_collection.find(
            {"user_id": user_id}
        ).sort("submitted_at", 1).limit(limit)
        results = []
        async for r in cursor:
            results.append(r)
        return results

    @staticmethod
    async def find_by_quiz(quiz_id: str, user_id: str) -> List[Dict[str, Any]]:
        cursor = results_collection.find({
            "quiz_id": quiz_id,
            "user_id": user_id,
        }).sort("submitted_at", -1)
        results = []
        async for r in cursor:
            results.append(r)
        return results

    @staticmethod
    async def count_by_user(user_id: str) -> int:
        return await results_collection.count_documents({"user_id": user_id})

    # ---------- Serializer ----------
    @staticmethod
    def to_public(result: Dict[str, Any]) -> Dict[str, Any]:
        if not result:
            return {}
        return {
            "id": str(result["_id"]),
            "quiz_id": result["quiz_id"],
            "document_id": result["document_id"],
            "mode": result.get("mode"),
            "analysis": result.get("analysis", {}),
            "feedback": result.get("feedback", ""),
            "submitted_at": result.get("submitted_at"),
        }