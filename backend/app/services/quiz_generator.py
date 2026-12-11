import json
import random
import re
from typing import Any, Dict, List, Optional
from app.services.groq_client import GROQ_MODEL, get_groq_client, groq_chat_completion
from app.services.rag_service import retrieve_context

client = get_groq_client()


def call_groq(prompt: str, json_mode: bool = False) -> Optional[str]:
    """Call Groq Chat Completions API with 429 rate-limit handling and non-JSON-mode fallback only on schema errors."""
    attempts = [True, False] if json_mode else [False]
    messages = [
        {
            "role": "system",
            "content": "You are an expert educational quiz generator. Return ONLY valid JSON with no markdown or extra text.",
        },
        {"role": "user", "content": prompt},
    ]

    for use_json_fmt in attempts:
        print(f"[QuizGenerator] Calling Groq model '{GROQ_MODEL}' (json_mode={use_json_fmt})...")
        content, was_rate_limited = groq_chat_completion(
            messages=messages,
            temperature=0.4,
            max_tokens=4096,
            response_format={"type": "json_object"} if use_json_fmt else None,
            max_retries=2,
            base_delay=1.5,
            max_retry_wait=8.0,
            context_label="QuizGenerator",
            client_override=client,
        )
        if content:
            print(f"[QuizGenerator] [SUCCESS] Groq responded ({len(content)} chars).")
            return content
        # Avoid repeating another API call if we hit rate limit 429
        if was_rate_limited:
            return None

    return None


def extract_json_safely(raw_text: str) -> Optional[Any]:
    """Safely parse JSON from LLM response, handling markdown fences and trailing commas."""
    if not raw_text:
        return None
    text = raw_text.strip()

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except Exception:
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        first_bracket = text.find("[")
        last_bracket = text.rfind("]")

        candidates = []
        if first_brace != -1 and last_brace != -1:
            candidates.append(text[first_brace:last_brace + 1])
        if first_bracket != -1 and last_bracket != -1:
            candidates.append(text[first_bracket:last_bracket + 1])

        for snippet in candidates:
            try:
                return json.loads(snippet)
            except Exception:
                fixed = re.sub(r",\s*([\]}])", r"\1", snippet)
                try:
                    return json.loads(fixed)
                except Exception:
                    continue
    return None


def _sample_text_for_topics(full_text: str, max_chars: int = 6000) -> str:
    """Sample beginning, middle, and end of long documents for representative topic extraction."""
    if not full_text:
        return ""
    if len(full_text) <= max_chars:
        return full_text
    part = max_chars // 3
    mid_start = max(0, (len(full_text) // 2) - (part // 2))
    return (
        full_text[:part]
        + "\n...\n"
        + full_text[mid_start:mid_start + part]
        + "\n...\n"
        + full_text[-part:]
    )


def _normalize_questions(
    raw_questions: Any,
    num_requested: int,
    default_topic: str = "General",
    difficulty: str = "medium",
    allowed_types: Optional[List[str]] = None,
    exclude_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Normalize LLM question output to guarantee consistent schema and answer alignment."""
    if isinstance(raw_questions, dict):
        for key in ["questions", "quiz", "items", "data"]:
            if key in raw_questions and isinstance(raw_questions[key], list):
                raw_questions = raw_questions[key]
                break

    if not isinstance(raw_questions, list):
        return []

    excluded_set = {q.strip().lower() for q in (exclude_questions or []) if q}
    valid_types = [t.lower() for t in (allowed_types or ["memory", "understanding", "application"])]
    questions_list: List[Dict[str, Any]] = []

    for i, q in enumerate(raw_questions):
        if not isinstance(q, dict):
            continue

        question_text = str(q.get("question") or q.get("text") or f"Question {i + 1}").strip()
        if question_text.lower() in excluded_set:
            continue

        raw_opts = q.get("options")
        options: List[str] = []
        if isinstance(raw_opts, dict):
            options = [str(v).strip() for v in raw_opts.values() if str(v).strip()]
        elif isinstance(raw_opts, list):
            options = [str(opt).strip() for opt in raw_opts if str(opt).strip()]

        seen = set()
        deduped = []
        for opt in options:
            key = opt.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(opt)
        options = deduped[:4]

        if len(options) < 2:
            options = ["Option A", "Option B", "Option C", "Option D"]
        elif len(options) == 2:
            options.extend(["None of the above", "All of the above"])
        elif len(options) == 3:
            options.append("None of the above")

        correct_ans = str(q.get("correct_answer") or q.get("answer") or options[0]).strip()
        if len(correct_ans) == 1 and correct_ans.upper() in ["A", "B", "C", "D"]:
            idx = ord(correct_ans.upper()) - ord("A")
            if idx < len(options):
                correct_ans = options[idx]

        if correct_ans not in options:
            matched = next((o for o in options if o.lower() == correct_ans.lower()), None)
            if matched:
                correct_ans = matched
            elif correct_ans and len(correct_ans) > 1:
                options[-1] = correct_ans
            else:
                correct_ans = options[0]

        qtype = str(q.get("question_type") or q.get("cognitive_level") or valid_types[i % len(valid_types)]).lower().strip()
        if qtype not in ["memory", "understanding", "application"]:
            qtype = valid_types[i % len(valid_types)]

        topic = str(q.get("topic") or default_topic).strip() or default_topic
        subtopic = str(q.get("subtopic") or topic).strip() or topic
        explanation = str(q.get("explanation") or f"'{correct_ans}' is correct based on the study material.").strip()

        raw_wrong_exp = q.get("wrong_option_explanations")
        wrong_option_explanations: Dict[str, str] = {}
        if isinstance(raw_wrong_exp, dict):
            for k, v in raw_wrong_exp.items():
                ks = str(k).strip()
                vs = str(v).strip()
                if ks and vs:
                    wrong_option_explanations[ks] = vs

        # Guarantee every incorrect option has a helpful explanation
        for opt in options:
            if opt != correct_ans and opt not in wrong_option_explanations:
                wrong_option_explanations[opt] = (
                    f"'{opt}' does not accurately reflect {subtopic}; the correct answer is '{correct_ans}'."
                )

        questions_list.append({
            "id": f"q{len(questions_list) + 1}",
            "question": question_text,
            "options": options,
            "correct_answer": correct_ans,
            "question_type": qtype,
            "cognitive_level": qtype,
            "difficulty": str(q.get("difficulty") or difficulty).lower(),
            "topic": topic,
            "subtopic": subtopic,
            "explanation": explanation,
            "wrong_option_explanations": wrong_option_explanations,
        })

    return questions_list[:num_requested]


def _generate_fallback_quiz(
    text: str,
    num_questions: int,
    difficulty: str,
    topics: List[str],
    question_types: List[str],
) -> List[Dict[str, Any]]:
    """Rule-based fallback generator when Groq API is unavailable."""
    print(f"[QuizGenerator] Generating {num_questions} fallback questions...")
    lines = [line.strip() for line in text.split("\n") if len(line.strip()) > 35]
    if len(lines) < num_questions:
        sentence_lines = [sentence.strip() for sentence in text.split(".") if len(sentence.strip()) > 30]
        existing = {ln.lower() for ln in lines}
        for s in sentence_lines:
            if s.lower() not in existing:
                lines.append(s)
                existing.add(s.lower())
    if not lines:
        lines = ["Core concept explanation covered in your uploaded study material."]

    types = question_types if question_types else ["memory", "understanding", "application"]
    clean_topics = [t for t in (topics or []) if t and t.lower() != "string"] or ["Core Concepts"]

    questions: List[Dict[str, Any]] = []
    for i in range(num_questions):
        source_line = lines[i % len(lines)]
        words = source_line.split()
        key_term = " ".join(words[:5]) if len(words) >= 5 else "the primary concept"
        qtype = types[i % len(types)]
        topic = clean_topics[i % len(clean_topics)]

        if qtype == "memory":
            question_text = f"According to the study material on {topic}, which statement accurately describes {key_term}?"
        elif qtype == "understanding":
            question_text = f"Why is the concept involving '{key_term}' important within {topic}?"
        else:
            question_text = f"How would you apply '{key_term}' when solving a problem in {topic}?"

        correct_opt = source_line[:130].strip()
        d1 = f"It is unrelated to {topic} and excluded from the core material."
        d2 = f"It directly contradicts the foundational principle of {key_term}."
        d3 = "It only applies under unsupported edge cases outside this subject."
        options = [correct_opt, d1, d2, d3]
        random.shuffle(options)

        wrong_exps = {
            d1: f"This is incorrect because the material explicitly discusses {key_term} under {topic}.",
            d2: f"This contradicts the study notes, which support '{correct_opt}'.",
            d3: "This is an over-restriction not stated in the material.",
        }

        questions.append({
            "id": f"q{i + 1}",
            "question": question_text,
            "options": options,
            "correct_answer": correct_opt,
            "question_type": qtype,
            "cognitive_level": qtype,
            "difficulty": difficulty,
            "topic": topic,
            "subtopic": topic,
            "explanation": f"From the study material: '{source_line[:160]}'",
            "wrong_option_explanations": wrong_exps,
        })
    return questions


def extract_topics(document_id: str, full_text: str) -> List[str]:
    """Extract 5-8 clean academic topics from the document via Groq with heuristic fallback."""
    sample_text = _sample_text_for_topics(full_text, max_chars=6000)
    prompt = f"""
Analyze the following study material and identify 5 to 8 distinct, concise main topics or subtopics (2 to 5 words each).
Ensure every major section/concept in the material is represented without omitting important topics.
Return ONLY a JSON object with a single key "topics" containing an array of strings.
Example format: {{"topics": ["Photosynthesis Light Reactions", "Calvin Cycle", "ATP Synthesis"]}}

Content:
{sample_text}
"""
    raw_response = call_groq(prompt, json_mode=True)
    if raw_response:
        data = extract_json_safely(raw_response)
        raw_topics = []
        if isinstance(data, dict) and isinstance(data.get("topics"), list):
            raw_topics = data["topics"]
        elif isinstance(data, list):
            raw_topics = data

        cleaned = []
        for t in raw_topics:
            item = str(t).strip()
            if 2 <= len(item) <= 65 and item not in cleaned:
                cleaned.append(item)
        if cleaned:
            return cleaned[:8]

    print("[QuizGenerator] [INFO] Using heuristic topic extraction fallback...")
    found_topics: List[str] = []
    lines = [l.strip() for l in (full_text or "").split("\n") if 4 <= len(l.strip()) <= 65]
    for line in lines:
        if line.lower().startswith("slide ") and line.endswith(":"):
            continue
        if line.isupper() or line.istitle() or line.startswith("#") or re.match(r"^\d+(\.\d+)*\s+[A-Z]", line):
            clean_title = re.sub(r"^[#\*\-\d\.\s:]+", "", line).strip()
            if 3 <= len(clean_title) <= 55 and clean_title not in found_topics:
                found_topics.append(clean_title)
        if len(found_topics) >= 6:
            break

    if not found_topics:
        found_topics = ["Core Concepts", "Key Definitions", "Principles & Theory", "Practical Applications"]
    return found_topics


def generate_quiz(
    document_id: str,
    full_text: str,
    num_questions: int,
    difficulty: str,
    topics: list,
    question_types: list,
    chunks: Optional[List[str]] = None,
    exclude_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Generate structured MCQs with subtopics and per-option explanations via RAG + Groq."""
    print(f"\n[QuizGenerator] === Quiz Generation Request (doc={document_id}, n={num_questions}, diff={difficulty}) ===")

    clean_topics = [
        str(t).strip()
        for t in (topics or [])
        if t and str(t).strip() and str(t).strip().lower() != "string"
    ]
    if not clean_topics:
        topics_str = "all key topics covered in the material"
        clean_topics = ["General"]
        rag_query = "key concepts definitions principles core theories examples"
    else:
        topics_str = ", ".join(clean_topics)
        rag_query = f"{topics_str} key concepts definitions mechanisms examples"

    try:
        context = retrieve_context(
            document_id,
            rag_query,
            top_k=5,
            fallback_chunks=chunks,
        )
    except Exception as e:
        print(f"[QuizGenerator] [WARNING] RAG retrieval failed: {e}")
        context = ""

    if not context or not context.strip():
        context = (full_text or "")[:7000] if full_text else "No content available."

    valid_types = [
        str(t).lower().strip()
        for t in (question_types or [])
        if str(t).lower().strip() in ["memory", "understanding", "application"]
    ] or ["memory", "understanding", "application"]
    types_str = ", ".join(valid_types)
    default_topic = clean_topics[0]

    avoid_block = ""
    if exclude_questions:
        sample_excluded = "\n".join(f"- {q}" for q in exclude_questions[:10])
        avoid_block = f"\nDo NOT repeat or closely paraphrase these previously asked questions:\n{sample_excluded}\n"

    prompt = f"""
You are an expert educational assessment designer. Based ONLY on the study material below, generate exactly {num_questions} distinct, high-quality multiple-choice questions.

Requirements:
- Difficulty Level: {difficulty}
- Target Topics (distribute questions across these): {topics_str}
- Allowed Question Types (balance evenly across): {types_str}
  * "memory": recall key definitions, terms, components, or facts
  * "understanding": explain relationships, compare concepts, cause/effect, why/how
  * "application": apply concepts to solve realistic scenarios, predict outcomes, or troubleshoot
- Every question must have 4 plausible, distinct options (no "Option A" placeholders).
- "correct_answer" MUST match the exact text of one of the 4 items in "options".
- Vary which position holds the correct answer across questions.
- Include "subtopic" (concise specific concept), "explanation" (why the correct answer is right), and "wrong_option_explanations" mapping EACH wrong option string to a brief explanation of why that option is incorrect.
{avoid_block}
Return ONLY valid JSON matching this schema:
{{
  "questions": [
    {{
      "id": "q1",
      "question": "Clear and concise question text?",
      "options": ["Option 1", "Option 2", "Option 3", "Option 4"],
      "correct_answer": "Option 2",
      "question_type": "understanding",
      "topic": "{default_topic}",
      "subtopic": "Specific Subtopic",
      "explanation": "Why Option 2 is correct based on the study material.",
      "wrong_option_explanations": {{
        "Option 1": "Why Option 1 is incorrect.",
        "Option 3": "Why Option 3 is incorrect.",
        "Option 4": "Why Option 4 is incorrect."
      }}
    }}
  ]
}}

Study Material:
{context}
"""

    raw_response = call_groq(prompt, json_mode=True)
    if raw_response:
        data = extract_json_safely(raw_response)
        if data:
            questions = _normalize_questions(
                data,
                num_questions,
                default_topic=default_topic,
                difficulty=difficulty,
                allowed_types=valid_types,
                exclude_questions=exclude_questions,
            )
            if questions:
                if len(questions) < num_questions:
                    shortfall = num_questions - len(questions)
                    print(f"[QuizGenerator] [INFO] Groq returned {len(questions)}/{num_questions}; topping up {shortfall} question(s).")
                    extra = _generate_fallback_quiz(
                        context or full_text or "",
                        shortfall,
                        difficulty,
                        clean_topics,
                        valid_types,
                    )
                    existing_qs = {q["question"].lower() for q in questions}
                    for item in extra:
                        if item["question"].lower() not in existing_qs:
                            questions.append(item)
                    for idx, q in enumerate(questions, start=1):
                        q["id"] = f"q{idx}"
                print(f"[QuizGenerator] [SUCCESS] Generated {len(questions)} questions ({num_questions} requested).")
                return questions[:num_questions]

    print("[QuizGenerator] [WARNING] Groq unavailable or invalid output. Activating fallback generator...")
    return _generate_fallback_quiz(
        context or full_text or "",
        num_questions,
        difficulty,
        clean_topics,
        valid_types,
    )
