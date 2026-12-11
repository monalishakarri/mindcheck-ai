from datetime import date, datetime, timedelta
from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from app.models.document import DocumentModel
from app.models.learning import TopicProgressModel
from app.models.quiz import ResultModel
from app.utils.dependencies import get_current_user

router = APIRouter()


def _compute_streak(dates: List[date]) -> int:
    """Compute consecutive active study days ending today or yesterday."""
    if not dates:
        return 0
    unique_days = sorted(set(dates), reverse=True)
    today = datetime.utcnow().date()
    if unique_days[0] < today - timedelta(days=1):
        return 0
    streak = 1
    for i in range(1, len(unique_days)):
        if unique_days[i - 1] - unique_days[i] == timedelta(days=1):
            streak += 1
        else:
            break
    return streak


async def _ensure_topic_progress_backfill(user_id: str, results: List[Dict[str, Any]], docs_map: Dict[str, str]) -> List[Dict[str, Any]]:
    """Backfill topic_progress safely from existing results if not yet tracked."""
    existing = await TopicProgressModel.list_by_user(user_id)
    if existing or not results:
        return existing

    for r in results:
        doc_id = str(r.get("document_id", ""))
        await TopicProgressModel.record_attempt_topics(
            user_id=user_id,
            document_id=doc_id,
            document_filename=docs_map.get(doc_id, "Study Material"),
            result_id=str(r["_id"]),
            detailed_results=r.get("analysis", {}).get("detailed_results", []),
        )
    return await TopicProgressModel.list_by_user(user_id)


@router.get("/dashboard")
async def dashboard(user=Depends(get_current_user)):
    """Aggregate real performance analytics, Practice vs Assessment stats, topic mastery, and AI recommendations."""
    results_raw = await ResultModel.list_by_user(user["user_id"])
    # Deduplicate any legacy duplicate quiz_id entries while preserving chronological order
    deduped_reversed = []
    seen_qids = set()
    for r in reversed(results_raw):
        qid = str(r.get("quiz_id", "") or "")
        if qid:
            if qid in seen_qids:
                continue
            seen_qids.add(qid)
        deduped_reversed.append(r)
    results = list(reversed(deduped_reversed))
    docs = await DocumentModel.list_by_user(user["user_id"])
    docs_map = {str(d["_id"]): d.get("filename", "Study Material") for d in docs}
    document_count = len(docs)

    topic_details = await _ensure_topic_progress_backfill(user["user_id"], results, docs_map)

    history = []
    category_totals: Dict[str, List[float]] = {"memory": [], "understanding": [], "application": []}
    overall_scores: List[float] = []
    practice_scores: List[float] = []
    assessment_scores: List[float] = []
    activity_dates: List[date] = []

    for r in results:
        analysis = r.get("analysis", {})
        overall = float(analysis.get("overall_score", 0))
        cat_scores = analysis.get("category_scores", {})
        cat_stats = analysis.get("category_stats", {})
        mode = r.get("mode", "practice")

        overall_scores.append(overall)
        if mode == "assessment":
            assessment_scores.append(overall)
        else:
            practice_scores.append(overall)

        sub_dt = r.get("submitted_at")
        if sub_dt:
            activity_dates.append(sub_dt.date())

        # Only aggregate cognitive categories that were genuinely tested (avoid misleading 0%!)
        entry: Dict[str, Any] = {
            "id": str(r["_id"]),
            "date": sub_dt.isoformat() if sub_dt else "",
            "overall": overall,
            "mode": mode,
            "document_filename": docs_map.get(str(r.get("document_id", "")), "Study Material"),
        }
        for cat in ("memory", "understanding", "application"):
            total_in_cat = cat_stats.get(cat, {}).get("total")
            if cat in cat_scores and (total_in_cat is None or total_in_cat > 0):
                # Also skip legacy 0% when category_stats wasn't stored and category isn't in detailed_results
                if total_in_cat is None and analysis.get("detailed_results"):
                    has_cat = any(
                        (d.get("question_type") or d.get("cognitive_level")) == cat
                        for d in analysis["detailed_results"]
                    )
                    if not has_cat:
                        entry[cat] = None
                        continue
                val = float(cat_scores[cat])
                category_totals[cat].append(val)
                entry[cat] = val
            else:
                entry[cat] = None

        history.append(entry)

    category_avg = {
        cat: round(sum(vals) / len(vals), 1) if vals else None
        for cat, vals in category_totals.items()
    }

    topic_averages = {t["topic"]: t["accuracy"] for t in topic_details}
    weak_topics = [t["topic"] for t in topic_details if t["mastery_status"] == "Weak"]
    needs_practice_topics = [t["topic"] for t in topic_details if t["mastery_status"] == "Needs Practice"]
    mastered_topics = [t["topic"] for t in topic_details if t["mastery_status"] == "Mastered"]

    recent_score = overall_scores[-1] if overall_scores else 0.0
    previous_score = overall_scores[-2] if len(overall_scores) >= 2 else recent_score
    score_delta = round(recent_score - previous_score, 1) if len(overall_scores) >= 2 else 0.0

    # Generate real AI recommendations grounded in observed weak topics & cognitive skills
    recommendations: List[Dict[str, Any]] = []
    for t in topic_details:
        if t["mastery_status"] == "Weak":
            recommendations.append({
                "type": "weak_topic",
                "topic": t["topic"],
                "document_id": t.get("document_id", ""),
                "message": f"Revise {t['topic']} (current accuracy: {t['accuracy']}% across {t['total_questions']} questions)",
                "action_label": "Study Concept",
            })
        elif t["mastery_status"] == "Needs Practice" and len(recommendations) < 5:
            recommendations.append({
                "type": "practice_topic",
                "topic": t["topic"],
                "document_id": t.get("document_id", ""),
                "message": f"Practice {t['topic']} ({t['accuracy']}% accuracy — reach 80%+ to master)",
                "action_label": "Practice Topic",
            })

    for cat, avg in category_avg.items():
        if avg is not None and avg < 65:
            recommendations.append({
                "type": "cognitive_skill",
                "topic": weak_topics[0] if weak_topics else (needs_practice_topics[0] if needs_practice_topics else ""),
                "document_id": "",
                "message": f"Improve {cat}-level problem solving (average: {avg}%)",
                "action_label": "Review Concepts",
            })

    return {
        "quiz_count": len(history),
        "document_count": document_count,
        "average_score": round(sum(overall_scores) / len(overall_scores), 1) if overall_scores else 0.0,
        "best_score": max(overall_scores) if overall_scores else 0.0,
        "recent_score": recent_score,
        "previous_score": previous_score,
        "score_delta": score_delta,
        "learning_streak": _compute_streak(activity_dates),
        "practice_stats": {
            "count": len(practice_scores),
            "average_score": round(sum(practice_scores) / len(practice_scores), 1) if practice_scores else None,
            "best_score": max(practice_scores) if practice_scores else None,
        },
        "assessment_stats": {
            "count": len(assessment_scores),
            "average_score": round(sum(assessment_scores) / len(assessment_scores), 1) if assessment_scores else None,
            "best_score": max(assessment_scores) if assessment_scores else None,
        },
        "history": history,
        "topic_averages": topic_averages,
        "topic_details": topic_details,
        "category_averages": category_avg,
        "weak_topics": weak_topics,
        "needs_practice_topics": needs_practice_topics,
        "strong_topics": mastered_topics,
        "mastered_topics": mastered_topics,
        "ai_recommendations": recommendations[:6],
    }
