import json
import textwrap
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus
import fitz  # PyMuPDF
import requests
from app.config import settings
from app.services.groq_client import GROQ_MODEL, get_groq_client, groq_chat_completion
from app.services.quiz_generator import extract_json_safely
from app.services.rag_service import retrieve_context

client = get_groq_client()


def _call_groq_json(system_msg: str, user_msg: str, temperature: float = 0.4) -> Optional[Any]:
    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg},
    ]
    for use_json_fmt in (True, False):
        raw, was_rate_limited = groq_chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=4096,
            response_format={"type": "json_object"} if use_json_fmt else None,
            max_retries=2,
            base_delay=1.5,
            max_retry_wait=8.0,
            context_label="LearningService",
            client_override=client,
        )
        if raw:
            parsed = extract_json_safely(raw)
            if parsed is not None:
                return parsed
        if was_rate_limited:
            return None
    return None


def _fallback_learning_pack(topic: str, context: str) -> Dict[str, Any]:
    """Deterministic structured fallback when Groq API is unavailable."""
    snippet = (context or "").strip()[:600]
    sentences = [s.strip() for s in (context or "").split(".") if len(s.strip()) > 25][:5]
    if not sentences:
        sentences = [f"{topic} is a key concept from your uploaded study material."]

    return {
        "concept_explanation": {
            "definition": sentences[0],
            "basic_concepts": sentences[:3],
            "how_it_works": snippet or f"Review your uploaded notes on {topic} step-by-step.",
            "step_by_step": [
                f"1. Understand the core definition of {topic}.",
                "2. Identify key components, terms, and relationships.",
                "3. Connect the concept to practical examples in your notes.",
                "4. Test your understanding using targeted practice questions.",
            ],
            "important_points": sentences[:4],
            "key_terminology": [{"term": topic, "definition": sentences[0]}],
            "difficulty_level": "Adaptive",
        },
        "study_notes": {
            "introduction": f"Structured study notes for {topic} derived from your uploaded material.",
            "subtopics": [
                {"title": f"Core Principles of {topic}", "summary": sentences[0], "points": sentences[1:4] or sentences}
            ],
            "definitions": [sentences[0]],
            "key_points": sentences[:4],
            "formulas": [],
            "advantages_disadvantages": {"advantages": [], "disadvantages": []},
            "summary": " ".join(sentences[:2]),
        },
        "practical_examples": {
            "simple_examples": [f"Core example from study material: {sentences[0]}"],
            "solved_examples": [
                {
                    "problem": f"Identify and explain the main principle of {topic}.",
                    "steps": [
                        f"Recall the definition: {sentences[0]}",
                        "Relate the principle to how components interact in your notes.",
                    ],
                    "answer": sentences[0],
                }
            ],
            "real_world_applications": [f"Applying {topic} in problem-solving and assessment scenarios."],
            "material_connections": sentences[:2],
        },
        "visual_learning": {
            "flowchart": [
                {"step": 1, "title": "Core Definition", "detail": sentences[0][:120]},
                {"step": 2, "title": "Mechanism / Key Points", "detail": (sentences[1] if len(sentences) > 1 else sentences[0])[:120]},
                {"step": 3, "title": "Application", "detail": f"Apply {topic} to solve conceptual and practical questions."},
            ],
            "concept_map": [
                {"from_node": topic, "relation": "involves", "to_node": "Core Principles"},
                {"from_node": "Core Principles", "relation": "leads to", "to_node": "Practical Application"},
            ],
            "comparison_table": {
                "headers": ["Aspect", "Key Insight"],
                "rows": [
                    ["Core Concept", sentences[0][:120]],
                    ["Focus Area", topic],
                ],
            },
        },
    }


def generate_learning_pack(
    topic: str,
    document_text: str,
    document_id: str = "",
    chunks: Optional[List[str]] = None,
    weakness_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate comprehensive structured study content for a topic grounded via RAG."""
    context = ""
    if document_id:
        context = retrieve_context(
            document_id,
            f"{topic} definition concepts examples formulas steps applications",
            top_k=5,
            fallback_chunks=chunks,
        )
    if not context and document_text:
        context = document_text[:7000]

    weak_notes = ""
    if weakness_context:
        missed = weakness_context.get("misunderstood_concepts", [])[:3]
        cog = weakness_context.get("cognitive_stats", {})
        weak_notes = f"\nStudent accuracy on this topic: {weakness_context.get('accuracy', 0)}%. Cognitive stats: {cog}. Recently missed concepts: {missed}.\nTailor explanations clearly for a student struggling with these areas."

    prompt = f"""
Create a personalized learning pack for the topic: "{topic}".
Use the provided study material as the primary reference (if the uploaded excerpt is brief, clearly explain foundational concepts accurately).
{weak_notes}

Return ONLY a valid JSON object matching this exact structure:
{{
  "concept_explanation": {{
    "definition": "Clear, student-friendly definition",
    "basic_concepts": ["Bullet 1", "Bullet 2"],
    "how_it_works": "Clear paragraph explaining mechanism/intuition",
    "step_by_step": ["Step 1...", "Step 2...", "Step 3..."],
    "important_points": ["Key point 1", "Key point 2"],
    "key_terminology": [{{"term": "Term", "definition": "Definition"}}],
    "difficulty_level": "Beginner / Intermediate"
  }},
  "study_notes": {{
    "introduction": "Short topic intro",
    "subtopics": [
      {{"title": "Subtopic Name", "summary": "Short overview", "points": ["Point 1", "Point 2"]}}
    ],
    "definitions": ["Term: concise definition"],
    "key_points": ["Exam-ready takeaway 1", "Takeaway 2"],
    "formulas": ["Optional formula or empty list if none apply"],
    "advantages_disadvantages": {{
      "advantages": ["Advantage if applicable"],
      "disadvantages": ["Limitation if applicable"]
    }},
    "summary": "2-3 sentence recap"
  }},
  "practical_examples": {{
    "simple_examples": ["Relatable simple example"],
    "solved_examples": [
      {{"problem": "Sample problem", "steps": ["Step 1", "Step 2"], "answer": "Final answer"}}
    ],
    "real_world_applications": ["Real-world use case 1", "Use case 2"],
    "material_connections": ["How this connects to the uploaded material"]
  }},
  "visual_learning": {{
    "flowchart": [
      {{"step": 1, "title": "Stage 1", "detail": "What happens here"}},
      {{"step": 2, "title": "Stage 2", "detail": "What happens next"}},
      {{"step": 3, "title": "Stage 3", "detail": "Outcome"}}
    ],
    "concept_map": [
      {{"from_node": "{topic}", "relation": "depends on", "to_node": "Concept B"}}
    ],
    "comparison_table": {{
      "headers": ["Concept / Aspect", "Key Property", "When / Why Used"],
      "rows": [["Row 1", "Property", "Use case"], ["Row 2", "Property", "Use case"]]
    }}
  }}
}}

Study Material Context:
{context or 'No specific uploaded context provided; explain core educational principles clearly.'}
"""

    parsed = _call_groq_json(
        "You are an expert AI tutor designing clear, structured study guides. Always return valid JSON.",
        prompt,
        temperature=0.4,
    )

    if isinstance(parsed, dict) and "concept_explanation" in parsed and "study_notes" in parsed:
        return parsed

    return _fallback_learning_pack(topic, context or document_text)


def _format_iso_duration(iso_dur: str) -> str:
    """Convert ISO-8601 duration like PT12M34S into 12:34."""
    import re
    if not iso_dur:
        return ""
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_dur)
    if not m:
        return ""
    h, mins, s = [int(x or 0) for x in m.groups()]
    if h:
        return f"{h}:{mins:02d}:{s:02d}"
    return f"{mins}:{s:02d}"


def fetch_youtube_tutorials(topic: str, subtopics: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Fetch real, verified YouTube tutorials via YouTube Data API v3 when YOUTUBE_API_KEY is configured.
    When no API key is configured (or lookup fails), return clearly labelled YouTube search links
    and NEVER invent fake video IDs, channels, or thumbnails.
    """
    api_key = (settings.YOUTUBE_API_KEY or "").strip()
    search_queries = [f"{topic} tutorial explained"]
    for st in (subtopics or [])[:2]:
        if st and st.lower() != topic.lower():
            search_queries.append(f"{topic} {st} explanation")

    search_links = [
        {
            "title": f"Search YouTube: {q}",
            "query": q,
            "url": f"https://www.youtube.com/results?search_query={quote_plus(q)}",
            "is_search_link": True,
        }
        for q in search_queries
    ]

    if not api_key:
        return {
            "source": "search_fallback",
            "api_configured": False,
            "videos": [],
            "search_links": search_links,
            "note": "YouTube Data API key is not configured. Verified YouTube search links are provided so you never receive fabricated video IDs.",
        }

    try:
        search_resp = requests.get(
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "q": f"{topic} educational concept explanation",
                "type": "video",
                "videoEmbeddable": "true",
                "safeSearch": "strict",
                "relevanceLanguage": "en",
                "maxResults": 5,
                "key": api_key,
            },
            timeout=8,
        )
        search_resp.raise_for_status()
        items = search_resp.json().get("items", [])
        video_ids = [it["id"]["videoId"] for it in items if it.get("id", {}).get("videoId")]

        if not video_ids:
            return {
                "source": "search_fallback",
                "api_configured": True,
                "videos": [],
                "search_links": search_links,
                "note": "No embeddable educational videos returned; use the direct search links.",
            }

        # Verify availability, privacy status, and fetch duration via videos endpoint
        details_resp = requests.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={
                "part": "snippet,contentDetails,status",
                "id": ",".join(video_ids),
                "key": api_key,
            },
            timeout=8,
        )
        details_resp.raise_for_status()
        verified_videos = []
        for vid in details_resp.json().get("items", []):
            status = vid.get("status", {})
            if status.get("uploadStatus") != "processed" or status.get("privacyStatus") != "public":
                continue
            snippet = vid.get("snippet", {})
            thumbs = snippet.get("thumbnails", {})
            thumb_url = (thumbs.get("medium") or thumbs.get("high") or thumbs.get("default") or {}).get("url", "")
            vid_id = vid["id"]
            verified_videos.append({
                "video_id": vid_id,
                "title": snippet.get("title", ""),
                "channel_name": snippet.get("channelTitle", ""),
                "thumbnail": thumb_url,
                "duration": _format_iso_duration(vid.get("contentDetails", {}).get("duration", "")),
                "url": f"https://www.youtube.com/watch?v={vid_id}",
                "is_verified_video": True,
            })

        return {
            "source": "youtube_api",
            "api_configured": True,
            "videos": verified_videos[:4],
            "search_links": search_links,
        }
    except Exception as e:
        print(f"[LearningService] [WARNING] YouTube Data API lookup failed: {e}")
        return {
            "source": "search_fallback",
            "api_configured": True,
            "videos": [],
            "search_links": search_links,
            "note": "Could not reach YouTube Data API; direct topic search links are provided.",
        }


def answer_doubt(
    question: str,
    topic: str,
    document_id: str,
    document_text: str,
    chunks: Optional[List[str]] = None,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Answer a student's question grounded strictly in the uploaded study material via RAG.
    Explicitly indicates when information is not found in the uploaded material.
    """
    context = ""
    if document_id:
        context = retrieve_context(
            document_id,
            f"{topic} {question}",
            top_k=4,
            fallback_chunks=chunks,
        )
    if not context and document_text:
        context = document_text[:5000]

    if not context or not context.strip():
        return {
            "answer": (
                "No uploaded study material context is available for this topic right now. "
                "Please select or upload a document first so I can ground my answer in your notes."
            ),
            "grounded_in_material": False,
        }

    history_messages = []
    for msg in (history or [])[-6:]:
        role = msg.get("role")
        if role in ("user", "assistant"):
            history_messages.append({"role": role, "content": msg.get("content", "")})

    system_prompt = (
        f"You are MindCheck AI's Doubt Solver helping a student understand the topic '{topic}'. "
        "Use ONLY the uploaded study material excerpt provided below as your factual source for document claims. "
        "Explain clearly in simple language with step-by-step clarity and short examples when helpful. "
        "CRITICAL RULE: If the uploaded study material does NOT contain enough information to answer the question, "
        "start your response with '[Not in uploaded material]' and clearly state what is missing rather than inventing facts from the document."
    )

    user_prompt = f"""
Uploaded Study Material Excerpt:
{context}

Student Question about "{topic}":
{question}
"""

    messages = [{"role": "system", "content": system_prompt}] + history_messages + [
        {"role": "user", "content": user_prompt}
    ]
    answer_text, was_rate_limited = groq_chat_completion(
        messages=messages,
        temperature=0.35,
        max_retries=2,
        base_delay=1.5,
        max_retry_wait=8.0,
        context_label="DoubtSolver",
        client_override=client,
    )
    if answer_text:
        not_in_mat = "[Not in uploaded material]" in answer_text
        clean_answer = answer_text.replace("[Not in uploaded material]", "").strip()
        return {
            "answer": clean_answer,
            "grounded_in_material": not not_in_mat,
        }

    # Deterministic grounded fallback
    import re
    unavailable_prefix = (
        "AI Doubt Solver is temporarily busy due to high demand. "
        if was_rate_limited
        else ""
    )
    stopwords = {
        "what", "when", "where", "which", "whom", "whose", "why", "how",
        "does", "did", "done", "doing", "is", "are", "was", "were",
        "the", "and", "for", "with", "from", "about", "into", "onto",
        "that", "this", "these", "those", "there", "their", "they",
        "explain", "describe", "define", "mean", "means", "meaning",
        "tell", "give", "example", "examples", "could", "would", "should",
        "can", "you", "your", "have", "has", "had", "not", "uploaded", "material",
    }
    raw_tokens = re.findall(r"[a-z0-9]+", question.lower())
    q_words = [w for w in raw_tokens if len(w) > 2 and w not in stopwords]
    matching_sentences = []
    if q_words:
        matching_sentences = [
            s.strip()
            for s in re.split(r"[.\n]+", context)
            if len(s.strip()) > 15 and any(re.search(rf"\b{re.escape(w)}\b", s.lower()) for w in q_words)
        ][:3]

    if matching_sentences:
        return {
            "answer": f"{unavailable_prefix}Relevant excerpts from your uploaded material:\n\n• " + "\n• ".join(matching_sentences),
            "grounded_in_material": True,
        }
    return {
        "answer": (
            f"{unavailable_prefix}Your uploaded study material does not directly mention details answering '{question}' under {topic}. "
            "Try asking about concepts present in your notes or upload additional material covering this subtopic."
        ),
        "grounded_in_material": False,
    }


def generate_flashcards_for_topic(
    topic: str,
    document_id: str,
    document_text: str,
    chunks: Optional[List[str]] = None,
    count: int = 6,
) -> List[Dict[str, str]]:
    """Generate concise front/back study flashcards grounded in the uploaded material."""
    context = ""
    if document_id:
        context = retrieve_context(
            document_id,
            f"{topic} key definitions terms concepts",
            top_k=4,
            fallback_chunks=chunks,
        )
    if not context and document_text:
        context = document_text[:5000]

    prompt = f"""
Create {count} concise study flashcards for the topic "{topic}" based on the study material below.
Each flashcard has a short "front" (question or term) and a clear "back" (concise answer or explanation).

Return ONLY valid JSON:
{{
  "flashcards": [
    {{"front": "What is ...?", "back": "Concise explanation..."}}
  ]
}}

Study Material:
{context}
"""
    parsed = _call_groq_json(
        "You are an expert flashcard creator. Always output valid JSON.",
        prompt,
        temperature=0.4,
    )
    if isinstance(parsed, dict) and isinstance(parsed.get("flashcards"), list):
        cards = []
        seen_fronts = set()
        for c in parsed["flashcards"]:
            if not isinstance(c, dict):
                continue
            front = str(c.get("front") or "").strip()
            back = str(c.get("back") or "").strip()
            if front and back and front.lower() not in seen_fronts:
                seen_fronts.add(front.lower())
                cards.append({"front": front, "back": back})
            if len(cards) >= count:
                break
        if cards:
            return cards

    # Deterministic fallback flashcards
    sentences = [s.strip() for s in (context or document_text or "").split(".") if len(s.strip()) > 30][:count]
    if not sentences:
        sentences = [f"{topic} is a key concept covered in your study notes."]
    cards = []
    for idx, sent in enumerate(sentences, start=1):
        words = sent.split()
        term = " ".join(words[:4])
        cards.append({
            "front": f"Key Concept {idx} ({topic}): Explain '{term}...'",
            "back": sent,
        })
    return cards


def generate_notes_pdf(topic: str, pack: Dict[str, Any], document_filename: str = "") -> bytes:
    """Render a clean downloadable PDF from the structured AI study notes using PyMuPDF."""
    doc = fitz.open()
    page = doc.new_page()
    margin = 48
    y = 54
    max_width = page.rect.width - (margin * 2)

    def add_line(text: str, fontsize: int = 11, bold: bool = False, color=(0.15, 0.15, 0.2), space_after: int = 6):
        nonlocal page, y
        wrapped = textwrap.wrap(text or "", width=86 if fontsize <= 11 else 65) or [""]
        fontname = "helv" if not bold else "hebo"
        for line in wrapped:
            if y > page.rect.height - 56:
                page = doc.new_page()
                y = 54
            page.insert_text((margin, y), line, fontsize=fontsize, fontname=fontname, color=color)
            y += fontsize * 1.4
        y += space_after

    add_line(f"MindCheck AI - Study Notes: {topic}", fontsize=17, bold=True, color=(0.25, 0.22, 0.72), space_after=4)
    if document_filename:
        add_line(f"Source Material: {document_filename}", fontsize=10, color=(0.45, 0.45, 0.5), space_after=12)

    ce = pack.get("concept_explanation", {})
    notes = pack.get("study_notes", {})
    ex = pack.get("practical_examples", {})

    add_line("1. Concept Explanation", fontsize=13, bold=True, color=(0.1, 0.1, 0.15), space_after=4)
    if ce.get("definition"):
        add_line(f"Definition: {ce['definition']}")
    if ce.get("how_it_works"):
        add_line(f"How It Works: {ce['how_it_works']}")
    for step in ce.get("step_by_step", []):
        add_line(f"  - {step}", space_after=2)
    for term in ce.get("key_terminology", []):
        if isinstance(term, dict):
            add_line(f"  * {term.get('term', '')}: {term.get('definition', '')}", space_after=2)

    y += 8
    add_line("2. Simplified Study Notes", fontsize=13, bold=True, color=(0.1, 0.1, 0.15), space_after=4)
    if notes.get("introduction"):
        add_line(notes["introduction"])
    for sub in notes.get("subtopics", []):
        if isinstance(sub, dict):
            add_line(sub.get("title", "Subtopic"), fontsize=11, bold=True, space_after=2)
            if sub.get("summary"):
                add_line(sub["summary"], space_after=2)
            for pt in sub.get("points", []):
                add_line(f"  - {pt}", space_after=2)
    for f in notes.get("formulas", []):
        if f:
            add_line(f"Formula: {f}", bold=True, space_after=3)
    if notes.get("summary"):
        add_line(f"Summary: {notes['summary']}", space_after=6)

    y += 8
    add_line("3. Practical & Solved Examples", fontsize=13, bold=True, color=(0.1, 0.1, 0.15), space_after=4)
    for simp in ex.get("simple_examples", []):
        add_line(f"  * {simp}", space_after=2)
    for solved in ex.get("solved_examples", []):
        if isinstance(solved, dict):
            add_line(f"Problem: {solved.get('problem', '')}", bold=True, space_after=2)
            for st in solved.get("steps", []):
                add_line(f"   - {st}", space_after=1)
            add_line(f"Answer: {solved.get('answer', '')}", space_after=6)
    for app in ex.get("real_world_applications", []):
        add_line(f"  * Application: {app}", space_after=2)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes
