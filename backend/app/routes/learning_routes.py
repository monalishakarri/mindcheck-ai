from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from app.database import quizzes_collection
from app.models.document import DocumentModel
from app.models.learning import (
    DoubtConversationModel,
    FlashcardModel,
    LearningResourceModel,
    StudyPlanModel,
    TopicProgressModel,
)
from app.schemas.learning_schema import (
    DoubtAskRequest,
    FlashcardGenerateRequest,
    FlashcardStatusRequest,
    StudyActivityLogRequest,
    StudyPlanUpdateRequest,
    TopicLearnRequest,
    TopicPracticeRequest,
)
from app.services.learning_service import (
    answer_doubt,
    fetch_youtube_tutorials,
    generate_flashcards_for_topic,
    generate_learning_pack,
    generate_notes_pdf,
)
from app.services.quiz_generator import generate_quiz
from app.utils.dependencies import get_current_user

router = APIRouter()


async def _resolve_document_for_topic(user_id: str, topic: str, document_id: str = ""):
    """Locate the user's relevant uploaded document matching document_id or topic name."""
    if document_id:
        doc = await DocumentModel.find_by_id_and_user(document_id, user_id)
        if doc:
            return doc

    progress = await TopicProgressModel.get_topic(user_id, topic)
    if progress and progress.get("document_id"):
        doc = await DocumentModel.find_by_id_and_user(progress["document_id"], user_id)
        if doc:
            return doc

    docs = await DocumentModel.list_by_user(user_id)
    topic_lower = topic.strip().lower()
    for d in docs:
        if any(topic_lower in t.lower() or t.lower() in topic_lower for t in d.get("topics", [])):
            full_doc = await DocumentModel.find_by_id_and_user(str(d["_id"]), user_id)
            if full_doc:
                return full_doc

    # Fallback: scan user's documents' text in case the topic is a subtopic mentioned inside content
    significant_tokens = [w for w in topic_lower.split() if len(w) > 3]
    for d in docs:
        full_doc = await DocumentModel.find_by_id_and_user(str(d["_id"]), user_id)
        if not full_doc:
            continue
        text_lower = (full_doc.get("text") or "").lower()
        if topic_lower and topic_lower in text_lower:
            return full_doc
        if significant_tokens and all(tok in text_lower for tok in significant_tokens):
            return full_doc

    return None


@router.get("/overview")
async def get_learning_overview(user=Depends(get_current_user)):
    """Return all tracked topic progress, spaced-repetition due items, study planner goals, and library topics."""
    progress_list = await TopicProgressModel.list_by_user(user["user_id"])
    docs = await DocumentModel.list_by_user(user["user_id"])
    study_plan = await StudyPlanModel.get_or_create(user["user_id"])

    weak_topics = [p for p in progress_list if p["mastery_status"] == "Weak"]
    needs_practice = [p for p in progress_list if p["mastery_status"] == "Needs Practice"]
    mastered = [p for p in progress_list if p["mastery_status"] == "Mastered"]
    due_for_revision = [p for p in progress_list if p.get("is_due_for_revision")]

    tracked_keys = {p["topic"].strip().lower() for p in progress_list}
    unattempted_topics = []
    for d in docs:
        did = str(d["_id"])
        fname = d.get("filename", "")
        for t in d.get("topics", []):
            if t.strip().lower() not in tracked_keys:
                tracked_keys.add(t.strip().lower())
                unattempted_topics.append({
                    "topic": t,
                    "document_id": did,
                    "document_filename": fname,
                    "mastery_status": "Not Started",
                })

    today_str = datetime.utcnow().date().isoformat()
    today_activities = [
        a for a in study_plan.get("completed_activities", []) if a.get("date") == today_str
    ]

    return {
        "topic_progress": progress_list,
        "weak_topics": weak_topics,
        "needs_practice_topics": needs_practice,
        "mastered_topics": mastered,
        "due_for_revision": due_for_revision,
        "unattempted_topics": unattempted_topics,
        "study_plan": {
            **study_plan,
            "today_activities": today_activities,
        },
        "documents": [
            {"id": str(d["_id"]), "filename": d.get("filename", ""), "topics": d.get("topics", [])}
            for d in docs
        ],
    }


@router.post("/topic")
async def get_or_generate_topic_learning(req: TopicLearnRequest, user=Depends(get_current_user)):
    """Load or generate a complete Personalized Learning Hub page for a topic."""
    topic = req.topic.strip()
    doc = await _resolve_document_for_topic(user["user_id"], topic, req.document_id or "")
    doc_id = str(doc["_id"]) if doc else ""
    doc_filename = doc.get("filename", "") if doc else ""
    doc_text = doc.get("text", "") if doc else ""
    doc_chunks = doc.get("chunks", []) if doc else []

    progress = await TopicProgressModel.get_topic(user["user_id"], topic)

    cached = None if req.force_refresh else await LearningResourceModel.find_cached(user["user_id"], topic, doc_id)
    if cached and cached.get("pack"):
        pack = cached["pack"]
    else:
        pack = generate_learning_pack(
            topic=topic,
            document_text=doc_text,
            document_id=doc_id,
            chunks=doc_chunks,
            weakness_context=progress,
        )
        await LearningResourceModel.upsert(
            user_id=user["user_id"],
            topic=topic,
            document_id=doc_id,
            document_filename=doc_filename,
            pack=pack,
        )

    subtopics = [
        s.get("title", "")
        for s in pack.get("study_notes", {}).get("subtopics", [])
        if isinstance(s, dict) and s.get("title")
    ]
    youtube = fetch_youtube_tutorials(topic, subtopics=subtopics)
    flashcards = await FlashcardModel.list_by_topic(user["user_id"], topic, doc_id)
    doubt_history = await DoubtConversationModel.get_history(user["user_id"], topic, doc_id)

    return {
        "topic": topic,
        "document_id": doc_id,
        "document_filename": doc_filename,
        "progress": progress,
        "learning_pack": pack,
        "youtube": youtube,
        "flashcards": flashcards,
        "doubt_history": doubt_history,
    }


@router.post("/topic/practice")
async def generate_topic_practice_quiz(req: TopicPracticeRequest, user=Depends(get_current_user)):
    """Generate fresh topic-specific Practice questions targeting previously missed concepts."""
    topic = req.topic.strip()
    doc = await _resolve_document_for_topic(user["user_id"], topic, req.document_id or "")
    if not doc:
        raise HTTPException(404, "No uploaded study material found to generate topic practice questions.")

    # Collect previously seen questions on this document/topic to avoid repeating them
    seen_questions = []
    cursor = quizzes_collection.find(
        {"user_id": user["user_id"], "document_id": str(doc["_id"])}
    ).sort("created_at", -1).limit(5)
    async for qdoc in cursor:
        for q in qdoc.get("questions", []):
            if q.get("question"):
                seen_questions.append(q["question"])

    questions = generate_quiz(
        document_id=str(doc["_id"]),
        full_text=doc["text"],
        num_questions=req.num_questions,
        difficulty=req.difficulty,
        topics=[topic],
        question_types=["memory", "understanding", "application"],
        chunks=doc.get("chunks"),
        exclude_questions=seen_questions,
    )

    if not questions:
        raise HTTPException(500, "Failed to generate topic practice questions.")

    quiz_doc = {
        "user_id": user["user_id"],
        "document_id": str(doc["_id"]),
        "difficulty": req.difficulty,
        "mode": "practice",
        "is_retake": True,
        "weak_topics": [topic],
        "questions": questions,
        "created_at": datetime.utcnow(),
    }
    ins = await quizzes_collection.insert_one(quiz_doc)

    safe_questions = [
        {
            "id": q["id"],
            "question": q["question"],
            "options": q["options"],
            "question_type": q["question_type"],
            "cognitive_level": q.get("cognitive_level", q["question_type"]),
            "difficulty": q.get("difficulty", req.difficulty),
            "topic": q["topic"],
            "subtopic": q.get("subtopic", q["topic"]),
            "correct_answer": q["correct_answer"],
            "explanation": q.get("explanation", ""),
            "wrong_option_explanations": q.get("wrong_option_explanations", {}),
        }
        for q in questions
    ]

    return {
        "quiz_id": str(ins.inserted_id),
        "document_id": str(doc["_id"]),
        "mode": "practice",
        "topic": topic,
        "questions": safe_questions,
    }


@router.post("/doubt/ask")
async def ask_topic_doubt(req: DoubtAskRequest, user=Depends(get_current_user)):
    """AI Doubt Solver grounded in the user's uploaded study material with persisted topic conversation."""
    topic = req.topic.strip()
    doc = await _resolve_document_for_topic(user["user_id"], topic, req.document_id or "")
    doc_id = str(doc["_id"]) if doc else ""
    doc_text = doc.get("text", "") if doc else ""
    doc_chunks = doc.get("chunks", []) if doc else []

    history = await DoubtConversationModel.get_history(user["user_id"], topic, doc_id)
    reply = answer_doubt(
        question=req.question.strip(),
        topic=topic,
        document_id=doc_id,
        document_text=doc_text,
        chunks=doc_chunks,
        history=history,
    )

    updated_history = await DoubtConversationModel.append_exchange(
        user_id=user["user_id"],
        topic=topic,
        document_id=doc_id,
        user_msg=req.question.strip(),
        assistant_msg=reply["answer"],
        grounded_in_material=reply["grounded_in_material"],
    )

    return {
        "answer": reply["answer"],
        "grounded_in_material": reply["grounded_in_material"],
        "history": updated_history,
    }


@router.delete("/doubt/clear")
async def clear_topic_doubt_history(
    topic: str = Query(...),
    document_id: str = Query(default=""),
    user=Depends(get_current_user),
):
    doc = await _resolve_document_for_topic(user["user_id"], topic, document_id)
    doc_id = str(doc["_id"]) if doc else document_id
    await DoubtConversationModel.clear(user["user_id"], topic, doc_id)
    return {"message": "Conversation cleared"}


@router.post("/flashcards/generate")
async def generate_topic_flashcards(req: FlashcardGenerateRequest, user=Depends(get_current_user)):
    """Generate and persist flashcards for a topic."""
    topic = req.topic.strip()
    doc = await _resolve_document_for_topic(user["user_id"], topic, req.document_id or "")
    doc_id = str(doc["_id"]) if doc else ""
    doc_text = doc.get("text", "") if doc else ""
    doc_chunks = doc.get("chunks", []) if doc else []

    cards = generate_flashcards_for_topic(
        topic=topic,
        document_id=doc_id,
        document_text=doc_text,
        chunks=doc_chunks,
        count=req.count,
    )
    saved = await FlashcardModel.create_many(user["user_id"], topic, doc_id, cards)
    return {"flashcards": saved}


@router.patch("/flashcards/{flashcard_id}")
async def update_flashcard_status(
    flashcard_id: str,
    req: FlashcardStatusRequest,
    user=Depends(get_current_user),
):
    ok = await FlashcardModel.update_status(flashcard_id, user["user_id"], req.status)
    if not ok:
        raise HTTPException(404, "Flashcard not found")
    return {"id": flashcard_id, "status": req.status}


@router.put("/study-plan")
async def update_study_plan(req: StudyPlanUpdateRequest, user=Depends(get_current_user)):
    plan = await StudyPlanModel.update_goals(user["user_id"], req.daily_goal_topics, req.daily_goal_quizzes)
    return plan


@router.post("/study-plan/activity")
async def log_study_activity(req: StudyActivityLogRequest, user=Depends(get_current_user)):
    plan = await StudyPlanModel.log_activity(user["user_id"], req.activity_type, req.topic)
    return plan


@router.get("/notes/pdf")
async def download_topic_notes_pdf(
    topic: str = Query(...),
    document_id: str = Query(default=""),
    user=Depends(get_current_user),
):
    """Export the topic's AI-generated study notes as a downloadable PDF."""
    doc = await _resolve_document_for_topic(user["user_id"], topic, document_id)
    doc_id = str(doc["_id"]) if doc else document_id
    doc_filename = doc.get("filename", "") if doc else ""

    cached = await LearningResourceModel.find_cached(user["user_id"], topic, doc_id)
    if cached and cached.get("pack"):
        pack = cached["pack"]
    else:
        pack = generate_learning_pack(
            topic=topic,
            document_text=doc.get("text", "") if doc else "",
            document_id=doc_id,
            chunks=doc.get("chunks", []) if doc else [],
        )

    pdf_bytes = generate_notes_pdf(topic, pack, doc_filename)
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in topic.strip())[:40]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="MindCheck_{safe_name}_Notes.pdf"'},
    )
