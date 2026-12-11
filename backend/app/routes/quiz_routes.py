import asyncio
from datetime import datetime
from typing import Dict, Tuple
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from app.database import quizzes_collection, results_collection
from app.models.document import DocumentModel
from app.models.learning import StudyPlanModel, TopicProgressModel
from app.models.quiz import QuizModel, ResultModel
from app.schemas.quiz_schema import QuizGenerateRequest, QuizRetakeRequest, QuizSubmitRequest
from app.services.evaluation_service import evaluate_answers, generate_ai_feedback_with_status
from app.services.quiz_generator import generate_quiz
from app.utils.dependencies import get_current_user

router = APIRouter()

# Per-(user_id, quiz_id) locks prevent race-condition duplicate inserts if concurrent submits arrive during retries
_submit_locks: Dict[Tuple[str, str], asyncio.Lock] = {}


@router.post("/generate")
async def generate(req: QuizGenerateRequest, user=Depends(get_current_user)):
    """Generate a new quiz based on a document owned by the user."""
    doc = await DocumentModel.find_by_id_and_user(req.document_id, user["user_id"])
    if not doc:
        raise HTTPException(404, "Document not found")

    mode = req.mode if req.mode in ("practice", "assessment") else "practice"

    questions = generate_quiz(
        document_id=req.document_id,
        full_text=doc["text"],
        num_questions=req.num_questions,
        difficulty=req.difficulty,
        topics=req.topics or doc.get("topics", []),
        question_types=req.question_types or ["memory", "understanding", "application"],
        chunks=doc.get("chunks"),
    )

    if not questions:
        raise HTTPException(500, "Failed to generate questions")

    quiz_doc = {
        "user_id": user["user_id"],
        "document_id": req.document_id,
        "difficulty": req.difficulty,
        "mode": mode,
        "questions": questions,
        "created_at": datetime.utcnow(),
    }
    result = await quizzes_collection.insert_one(quiz_doc)
    quiz_id = str(result.inserted_id)

    safe_questions = []
    for q in questions:
        q_data = {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
            "question_type": q["question_type"],
            "cognitive_level": q.get("cognitive_level", q["question_type"]),
            "difficulty": q.get("difficulty", req.difficulty),
            "topic": q["topic"],
            "subtopic": q.get("subtopic", q["topic"]),
        }
        if mode == "practice":
            q_data["correct_answer"] = q["correct_answer"]
            q_data["explanation"] = q.get("explanation", "")
            q_data["wrong_option_explanations"] = q.get("wrong_option_explanations", {})
        safe_questions.append(q_data)

    return {
        "quiz_id": quiz_id,
        "document_id": req.document_id,
        "document_filename": doc.get("filename", ""),
        "mode": mode,
        "difficulty": req.difficulty,
        "questions": safe_questions,
    }


@router.post("/submit")
async def submit(req: QuizSubmitRequest, user=Depends(get_current_user)):
    """Submit quiz answers safely with per-quiz concurrency lock, idempotency guard, and rate-limit-safe feedback."""
    quiz = await QuizModel.find_by_id_and_user(req.quiz_id, user["user_id"])
    if not quiz:
        raise HTTPException(404, "Quiz not found")

    doc_id = str(quiz.get("document_id", ""))
    doc_filename = "Study Material"
    if doc_id:
        doc = await DocumentModel.find_by_id_and_user(doc_id, user["user_id"])
        if doc:
            doc_filename = doc.get("filename", doc_filename)

    lock_key = (user["user_id"], req.quiz_id)
    lock = _submit_locks.setdefault(lock_key, asyncio.Lock())

    async with lock:
        # Idempotency guard: never insert duplicate results during client retries or concurrent requests
        existing = await results_collection.find_one(
            {"user_id": user["user_id"], "quiz_id": req.quiz_id}
        )
        if existing:
            return {
                "result_id": str(existing["_id"]),
                "document_id": str(existing.get("document_id", doc_id)),
                "document_filename": doc_filename,
                "analysis": existing.get("analysis", {}),
                "feedback": existing.get("feedback", ""),
                "ai_feedback_available": existing.get("ai_feedback_available", True),
                "ai_feedback_notice": existing.get("ai_feedback_notice", ""),
                "mode": existing.get("mode", quiz.get("mode", "assessment")),
                "show_answers": True,
                "already_submitted": True,
            }

        mode = req.mode if req.mode in ("practice", "assessment") else quiz.get("mode", "assessment")
        user_answers = {a.question_id: a.answer for a in req.answers}
        analysis = await run_in_threadpool(
            evaluate_answers,
            quiz["questions"],
            user_answers,
            quiz_id=req.quiz_id,
            default_difficulty=quiz.get("difficulty", "medium"),
        )
        fb_result = await run_in_threadpool(generate_ai_feedback_with_status, analysis)
        feedback = fb_result["feedback"]
        ai_available = fb_result["ai_feedback_available"]
        ai_notice = fb_result["ai_feedback_notice"]

        result_doc = {
            "user_id": user["user_id"],
            "quiz_id": req.quiz_id,
            "document_id": doc_id,
            "mode": mode,
            "is_retake": quiz.get("is_retake", False),
            "analysis": analysis,
            "feedback": feedback,
            "ai_feedback_available": ai_available,
            "ai_feedback_notice": ai_notice,
            "submitted_at": datetime.utcnow(),
        }
        insert_res = await results_collection.insert_one(result_doc)
        result_id = str(insert_res.inserted_id)

        # Update cumulative topic progress & spaced repetition state in MongoDB
        await TopicProgressModel.record_attempt_topics(
            user_id=user["user_id"],
            document_id=doc_id,
            document_filename=doc_filename,
            result_id=result_id,
            detailed_results=analysis.get("detailed_results", []),
        )

        # Log quiz completion in study planner
        topics_covered = list(analysis.get("topic_scores", {}).keys())
        await StudyPlanModel.log_activity(
            user_id=user["user_id"],
            activity_type="completed_quiz",
            topic=", ".join(topics_covered[:2]) if topics_covered else doc_filename,
        )

        return {
            "result_id": result_id,
            "document_id": doc_id,
            "document_filename": doc_filename,
            "analysis": analysis,
            "feedback": feedback,
            "ai_feedback_available": ai_available,
            "ai_feedback_notice": ai_notice,
            "mode": mode,
            "show_answers": True,
        }


@router.get("/history")
async def get_quiz_history(user=Depends(get_current_user)):
    """Fetch all past quiz results for the logged-in user (newest first, deduplicated by quiz_id)."""
    results = await ResultModel.list_by_user(user["user_id"])
    docs = await DocumentModel.list_by_user(user["user_id"])
    doc_name_map = {str(d["_id"]): d.get("filename", "Deleted Document") for d in docs}

    history = []
    seen_quiz_ids = set()
    # Iterate newest-first so if legacy duplicates exist for a quiz_id, keep the latest
    for r in reversed(results):
        qid = str(r.get("quiz_id", "") or "")
        if qid:
            if qid in seen_quiz_ids:
                continue
            seen_quiz_ids.add(qid)

        analysis = r.get("analysis", {})
        topic_scores = analysis.get("topic_scores", {})
        weak_topics = analysis.get("weak_topics")
        if weak_topics is None:
            weak_topics = [t for t, s in topic_scores.items() if s < 60]
        needs_practice = analysis.get("needs_practice_topics")
        if needs_practice is None:
            needs_practice = [t for t, s in topic_scores.items() if 60 <= s < 80]

        doc_id = str(r.get("document_id", ""))

        history.append({
            "id": str(r["_id"]),
            "quiz_id": qid,
            "document_id": doc_id,
            "document_filename": doc_name_map.get(doc_id, "Study Material"),
            "mode": r.get("mode", "practice"),
            "is_retake": r.get("is_retake", False),
            "overall_score": analysis.get("overall_score", 0),
            "correct_count": analysis.get("correct_count"),
            "total_questions": analysis.get("total_questions", len(analysis.get("detailed_results", []))),
            "category_scores": analysis.get("category_scores", {}),
            "topic_scores": topic_scores,
            "weak_topics": weak_topics,
            "needs_practice_topics": needs_practice,
            "submitted_at": r["submitted_at"].isoformat() if r.get("submitted_at") else None,
        })

    return history


@router.get("/results/{result_id}")
async def get_result_detail(result_id: str, user=Depends(get_current_user)):
    """Fetch a single quiz result with detailed breakdown, AI feedback, and cumulative topic progress."""
    result = await ResultModel.find_by_id_and_user(result_id, user["user_id"])
    if not result:
        raise HTTPException(404, "Result not found")

    doc_filename = "Study Material"
    doc_id = str(result.get("document_id", ""))
    if doc_id:
        doc = await DocumentModel.find_by_id_and_user(doc_id, user["user_id"])
        if doc:
            doc_filename = doc.get("filename", doc_filename)

    # Attach cumulative mastery snapshot for topics in this result
    topic_progress_map = {}
    for topic in result.get("analysis", {}).get("topic_scores", {}).keys():
        prog = await TopicProgressModel.get_topic(user["user_id"], topic)
        if prog:
            topic_progress_map[topic] = prog

    return {
        "id": str(result["_id"]),
        "quiz_id": result.get("quiz_id", ""),
        "document_id": doc_id,
        "document_filename": doc_filename,
        "mode": result.get("mode", "practice"),
        "is_retake": result.get("is_retake", False),
        "analysis": result.get("analysis", {}),
        "feedback": result.get("feedback", ""),
        "ai_feedback_available": result.get("ai_feedback_available", True),
        "ai_feedback_notice": result.get("ai_feedback_notice", ""),
        "topic_progress": topic_progress_map,
        "submitted_at": result["submitted_at"].isoformat() if result.get("submitted_at") else None,
    }


@router.post("/retake")
async def retake_quiz(req: QuizRetakeRequest, user=Depends(get_current_user)):
    """
    Generate an adaptive retake quiz (Practice or Assessment mode) focusing on
    user-selected or identified weak topics while avoiding exact question repeats.
    """
    result = await ResultModel.find_by_id_and_user(req.result_id, user["user_id"])
    if not result:
        raise HTTPException(404, "Result not found or unauthorized")

    analysis = result.get("analysis", {})
    topic_scores = analysis.get("topic_scores", {})

    if req.topics and len(req.topics) > 0:
        target_topics = [t.strip() for t in req.topics if t.strip()]
    else:
        target_topics = [topic for topic, score in topic_scores.items() if score < 60]
        if not target_topics and topic_scores:
            sorted_topics = sorted(topic_scores.items(), key=lambda x: x[1])
            target_topics = [t[0] for t in sorted_topics[:2]]

    doc = await DocumentModel.find_by_id_and_user(result["document_id"], user["user_id"])
    if not doc:
        raise HTTPException(404, "Original document not found or has been deleted")

    # Collect previously asked questions on this document to avoid repeats
    prev_questions = [
        d.get("question", "")
        for d in analysis.get("detailed_results", [])
        if d.get("question")
    ]

    mode = req.mode if req.mode in ("practice", "assessment") else "practice"
    questions = generate_quiz(
        document_id=str(doc["_id"]),
        full_text=doc["text"],
        num_questions=req.num_questions,
        difficulty="medium",
        topics=target_topics or doc.get("topics", []),
        question_types=["memory", "understanding", "application"],
        chunks=doc.get("chunks"),
        exclude_questions=prev_questions,
    )

    if not questions:
        raise HTTPException(500, "Failed to generate retake quiz")

    quiz_doc = {
        "user_id": user["user_id"],
        "document_id": str(doc["_id"]),
        "difficulty": "medium",
        "mode": mode,
        "is_retake": True,
        "weak_topics": target_topics,
        "questions": questions,
        "created_at": datetime.utcnow(),
    }
    new_quiz_result = await quizzes_collection.insert_one(quiz_doc)
    new_quiz_id = str(new_quiz_result.inserted_id)

    safe_questions = []
    for q in questions:
        q_data = {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
            "question_type": q["question_type"],
            "cognitive_level": q.get("cognitive_level", q["question_type"]),
            "difficulty": q.get("difficulty", "medium"),
            "topic": q["topic"],
            "subtopic": q.get("subtopic", q["topic"]),
        }
        if mode == "practice":
            q_data["correct_answer"] = q["correct_answer"]
            q_data["explanation"] = q.get("explanation", "")
            q_data["wrong_option_explanations"] = q.get("wrong_option_explanations", {})
        safe_questions.append(q_data)

    return {
        "quiz_id": new_quiz_id,
        "document_id": str(doc["_id"]),
        "document_filename": doc.get("filename", ""),
        "mode": mode,
        "weak_topics": target_topics,
        "questions": safe_questions,
    }


@router.get("/{quiz_id}")
async def get_quiz(quiz_id: str, user=Depends(get_current_user)):
    """Fetch a specific quiz by ID (loads adaptive retakes and topic practice quizzes)."""
    quiz = await QuizModel.find_by_id_and_user(quiz_id, user["user_id"])
    if not quiz:
        raise HTTPException(404, "Quiz not found")

    mode = quiz.get("mode", "practice")
    safe_questions = []
    for q in quiz.get("questions", []):
        q_data = {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
            "question_type": q.get("question_type", "memory"),
            "cognitive_level": q.get("cognitive_level", q.get("question_type", "memory")),
            "difficulty": q.get("difficulty", quiz.get("difficulty", "medium")),
            "topic": q.get("topic", "General"),
            "subtopic": q.get("subtopic", q.get("topic", "General")),
        }
        if mode == "practice":
            q_data["correct_answer"] = q.get("correct_answer", "")
            q_data["explanation"] = q.get("explanation", "")
            q_data["wrong_option_explanations"] = q.get("wrong_option_explanations", {})
        safe_questions.append(q_data)

    return {
        "quiz_id": str(quiz["_id"]),
        "document_id": str(quiz.get("document_id", "")),
        "difficulty": quiz.get("difficulty", "medium"),
        "mode": mode,
        "is_retake": quiz.get("is_retake", False),
        "weak_topics": quiz.get("weak_topics", []),
        "questions": safe_questions,
    }
