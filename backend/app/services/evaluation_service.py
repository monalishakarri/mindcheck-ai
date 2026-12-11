import re
from typing import Any, Dict, List, Optional, Tuple
from sentence_transformers import SentenceTransformer, util
from app.services.groq_client import GROQ_MODEL, get_groq_client, groq_chat_completion
from app.services.rag_service import get_model

client = get_groq_client()

_sim_model: Optional[SentenceTransformer] = None


def get_sim_model() -> Optional[SentenceTransformer]:
    """Reuse cached SentenceTransformer model from rag_service or load lazily."""
    global _sim_model
    if _sim_model is None:
        try:
            _sim_model = get_model()
            if _sim_model is None:
                _sim_model = SentenceTransformer("all-MiniLM-L6-v2")
        except Exception as e:
            print(f"[EvaluationService] [WARNING] Could not load similarity model: {e}")
            _sim_model = None
    return _sim_model


def _clean_option_text(text: str) -> str:
    """Strip common option prefixes such as 'A.', '(B)', '[1]', 'C)'."""
    if not text:
        return ""
    cleaned = re.sub(r"^\s*(?:\([A-Za-z0-9]+\)|\[[A-Za-z0-9]+\]|[A-Za-z0-9]+[\.\)\:\-])\s*", "", text)
    return cleaned.strip().lower()


def _check_match(user_ans: str, correct_ans: str, options: List[str]) -> Tuple[bool, Optional[float]]:
    """
    Evaluate whether user_ans matches correct_ans using exact match,
    prefix-stripped match, option letter mapping, and SentenceTransformer cosine similarity (>= 0.82).
    """
    u = user_ans.strip()
    c = correct_ans.strip()
    if not u or not c:
        return False, None

    u_lower = u.lower()
    c_lower = c.lower()

    if u_lower == c_lower:
        return True, 1.0

    u_clean = _clean_option_text(u)
    c_clean = _clean_option_text(c)
    if u_clean and c_clean and u_clean == c_clean:
        return True, 1.0

    if len(u) == 1 and u.upper() in ["A", "B", "C", "D"] and options:
        idx = ord(u.upper()) - ord("A")
        if 0 <= idx < len(options):
            matched_opt = options[idx]
            if (
                matched_opt.lower() == c_lower
                or _clean_option_text(matched_opt) == c_clean
                or c_lower.startswith(u_lower)
            ):
                return True, 1.0

    if len(c) == 1 and c.upper() in ["A", "B", "C", "D"] and options:
        idx = ord(c.upper()) - ord("A")
        if 0 <= idx < len(options):
            matched_opt = options[idx]
            if matched_opt.lower() == u_lower or _clean_option_text(matched_opt) == u_clean:
                return True, 1.0

    if len(u_clean) > 3 and len(c_clean) > 3:
        try:
            model = get_sim_model()
            if model is not None:
                emb = model.encode([u_clean, c_clean], convert_to_tensor=True)
                sim = round(float(util.cos_sim(emb[0], emb[1]).item()), 3)
                if sim >= 0.82:
                    return True, sim
                return False, sim
        except Exception as e:
            print(f"[EvaluationService] [WARNING] Semantic similarity check failed: {e}")

    return False, None


def _resolve_wrong_explanation(q: dict, user_ans: str, correct_ans: str) -> str:
    """Retrieve or synthesize a clear explanation of why the user's selected option is wrong."""
    if not user_ans:
        return "No answer was selected for this question."
    wrong_map = q.get("wrong_option_explanations") or {}
    if isinstance(wrong_map, dict):
        if user_ans in wrong_map:
            return wrong_map[user_ans]
        for k, v in wrong_map.items():
            if k.strip().lower() == user_ans.strip().lower():
                return v
    topic = q.get("subtopic") or q.get("topic") or "this concept"
    return f"'{user_ans}' does not accurately describe {topic}; the supported answer is '{correct_ans}'."


def evaluate_answers(questions: list, user_answers: dict, quiz_id: str = "", default_difficulty: str = "medium") -> dict:
    """
    Evaluate quiz responses with full question-level metadata, omitting untested
    cognitive categories from category_scores so charts never show misleading 0% values.
    """
    category_stats: Dict[str, Dict[str, int]] = {
        "memory": {"correct": 0, "total": 0},
        "understanding": {"correct": 0, "total": 0},
        "application": {"correct": 0, "total": 0},
    }
    topic_stats: Dict[str, Dict[str, int]] = {}
    detailed = []
    misunderstood_concepts = []

    for q in questions:
        qid = str(q.get("id", ""))
        user_ans = str(user_answers.get(qid, "")).strip()
        correct_ans = str(q.get("correct_answer", "")).strip()
        options = q.get("options", [])
        qtype = str(q.get("question_type") or q.get("cognitive_level") or "memory").lower()
        topic = str(q.get("topic", "General")).strip() or "General"
        subtopic = str(q.get("subtopic") or topic).strip() or topic
        difficulty = str(q.get("difficulty") or default_difficulty).lower()

        is_correct, sim_score = _check_match(user_ans, correct_ans, options)

        category_stats.setdefault(qtype, {"correct": 0, "total": 0})
        category_stats[qtype]["total"] += 1
        if is_correct:
            category_stats[qtype]["correct"] += 1

        topic_stats.setdefault(topic, {"correct": 0, "total": 0})
        topic_stats[topic]["total"] += 1
        if is_correct:
            topic_stats[topic]["correct"] += 1

        wrong_exp = "" if is_correct else _resolve_wrong_explanation(q, user_ans, correct_ans)
        if not is_correct:
            misunderstood_concepts.append({
                "topic": topic,
                "subtopic": subtopic,
                "cognitive_level": qtype,
                "question": q.get("question", ""),
                "selected_answer": user_ans,
                "correct_answer": correct_ans,
            })

        detailed.append({
            "question_id": qid,
            "quiz_attempt_id": quiz_id,
            "question": q.get("question", ""),
            "user_answer": user_ans,
            "selected_answer": user_ans,
            "correct_answer": correct_ans,
            "is_correct": is_correct,
            "similarity_score": sim_score,
            "explanation": q.get("explanation", ""),
            "wrong_option_explanation": wrong_exp,
            "topic": topic,
            "subtopic": subtopic,
            "difficulty": difficulty,
            "question_type": qtype,
            "cognitive_level": qtype,
        })

    def percent(c: int, t: int) -> float:
        return round((c / t) * 100, 1) if t > 0 else 0.0

    # Only include categories that were actually tested so 0 questions != 0% score
    category_scores = {
        k: percent(v["correct"], v["total"])
        for k, v in category_stats.items()
        if v["total"] > 0
    }
    topic_scores = {k: percent(v["correct"], v["total"]) for k, v in topic_stats.items()}

    # Classify per-attempt topics cautiously
    strong_topics = []
    needs_practice_topics = []
    weak_topics = []
    for t, st in topic_stats.items():
        acc = topic_scores[t]
        if st["total"] < 2:
            if acc >= 80:
                needs_practice_topics.append(t)
            elif acc < 60:
                needs_practice_topics.append(t)
            else:
                needs_practice_topics.append(t)
        elif acc >= 80:
            strong_topics.append(t)
        elif acc >= 60:
            needs_practice_topics.append(t)
        else:
            weak_topics.append(t)

    cognitive_weaknesses = {
        k: category_scores[k]
        for k in ("memory", "understanding", "application")
        if k in category_scores and category_scores[k] < 65
    }

    total_correct = sum(v["correct"] for v in category_stats.values())
    total_q = sum(v["total"] for v in category_stats.values())
    overall = percent(total_correct, total_q)

    return {
        "overall_score": overall,
        "correct_count": total_correct,
        "total_questions": total_q,
        "category_scores": category_scores,
        "category_stats": category_stats,
        "topic_scores": topic_scores,
        "topic_stats": topic_stats,
        "strong_topics": strong_topics,
        "needs_practice_topics": needs_practice_topics,
        "weak_topics": weak_topics,
        "cognitive_weaknesses": cognitive_weaknesses,
        "misunderstood_concepts": misunderstood_concepts,
        "detailed_results": detailed,
    }


def generate_ai_feedback_with_status(analysis: dict) -> Dict[str, Any]:
    """
    Generate personalized study recommendations via Groq (with 429 Retry-After / backoff)
    and fall back cleanly to deterministic recommendations when AI feedback is unavailable.
    """
    overall = analysis.get("overall_score", 0)
    category_scores = analysis.get("category_scores", {})
    topic_scores = analysis.get("topic_scores", {})
    weak_topics = analysis.get("weak_topics", [])
    needs_practice = analysis.get("needs_practice_topics", [])
    strong_topics = analysis.get("strong_topics", [])
    cognitive_weaknesses = analysis.get("cognitive_weaknesses", {})
    missed = analysis.get("misunderstood_concepts", [])[:3]

    prompt = f"""
A student completed a learning assessment on MindCheck AI. Analyze their real quiz performance and write 3-4 clear, encouraging sentences explaining:
1. Overall accuracy ({overall}%) and strongest areas ({strong_topics}).
2. Why they need improvement (weak topics: {weak_topics}, needs practice: {needs_practice}, cognitive skill gaps: {cognitive_weaknesses}).
3. Specific missed concepts: {[m.get('subtopic') or m.get('topic') for m in missed]}.
4. Concrete next action: study those weak topics in the Personalized Learning Hub and retake a focused quiz.

Category scores: {category_scores}
Topic scores: {topic_scores}
"""

    content, was_rate_limited = groq_chat_completion(
        messages=[{"role": "user", "content": prompt}],
        temperature=0.6,
        max_retries=2,
        base_delay=1.5,
        max_retry_wait=8.0,
        context_label="EvaluationService",
        client_override=client,
    )
    if content:
        return {
            "feedback": content,
            "ai_feedback_available": True,
            "ai_feedback_notice": "",
            "rate_limited": False,
        }

    feedback_parts = [
        f"You achieved an overall score of {overall}% ({analysis.get('correct_count', 0)}/{analysis.get('total_questions', 0)} correct)."
    ]
    if overall >= 80:
        feedback_parts.append("Strong mastery across the tested concepts!")
    elif overall >= 60:
        feedback_parts.append("Solid foundation with clear opportunities to strengthen specific topics.")
    else:
        feedback_parts.append("This attempt highlights high-impact concepts to review before moving forward.")

    if strong_topics:
        feedback_parts.append(f"Strong topics: {', '.join(strong_topics)}.")
    if weak_topics:
        feedback_parts.append(f"Topics needing immediate study: {', '.join(weak_topics)}.")
    elif needs_practice:
        feedback_parts.append(f"Topics needing more practice: {', '.join(needs_practice)}.")

    if cognitive_weaknesses:
        weak_cats = ", ".join(f"{k} ({v}%)" for k, v in cognitive_weaknesses.items())
        feedback_parts.append(f"Focus on improving your {weak_cats} skills in the Personalized Learning Hub.")

    notice = (
        "AI feedback is temporarily unavailable due to high request volume. Showing your automated performance summary instead."
        if was_rate_limited
        else "AI feedback is temporarily unavailable right now. Showing your automated performance summary instead."
    )
    return {
        "feedback": " ".join(feedback_parts),
        "ai_feedback_available": False,
        "ai_feedback_notice": notice,
        "rate_limited": was_rate_limited,
    }


def generate_ai_feedback(analysis: dict) -> str:
    """Backward-compatible wrapper returning feedback string."""
    return generate_ai_feedback_with_status(analysis)["feedback"]
