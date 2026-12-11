import random
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from groq import Groq, RateLimitError
from app.config import settings

GROQ_MODEL = "openai/gpt-oss-20b"

# Disable SDK-level hidden retries (max_retries=0) so retry attempts are controlled in one place
_client: Optional[Groq] = (
    Groq(api_key=settings.GROQ_API_KEY, max_retries=0)
    if settings.GROQ_API_KEY
    else None
)

# Shared cooldown timestamp (monotonic seconds) to avoid hammering Groq during active 429 windows
_rate_limit_cooldown_until: float = 0.0


def get_groq_client() -> Optional[Groq]:
    """Return shared Groq client configured with existing API key and zero hidden SDK retries."""
    return _client


def reset_rate_limit_cooldown() -> None:
    """Reset the shared cooldown window (primarily for test isolation)."""
    global _rate_limit_cooldown_until
    _rate_limit_cooldown_until = 0.0


def is_rate_limit_error(exc: Exception) -> bool:
    """Return True if exc represents an HTTP 429 / Groq rate-limit response."""
    if isinstance(exc, RateLimitError):
        return True
    if getattr(exc, "status_code", None) == 429:
        return True
    resp = getattr(exc, "response", None)
    if resp is not None and getattr(resp, "status_code", None) == 429:
        return True
    msg = str(exc).lower()
    return "error code: 429" in msg or "rate_limit_exceeded" in msg or "rate limit reached" in msg


def parse_retry_after(exc: Exception) -> Optional[float]:
    """
    Extract Retry-After delay (in seconds) from response headers first,
    or from Groq's 'try again in Xs/ms' error message as a fallback.
    """
    resp = getattr(exc, "response", None)
    headers = getattr(resp, "headers", None) if resp is not None else None
    if headers:
        raw_ms = headers.get("retry-after-ms") or headers.get("Retry-After-Ms")
        if raw_ms is not None:
            try:
                return max(0.0, float(raw_ms) / 1000.0)
            except (TypeError, ValueError):
                pass

        raw_sec = headers.get("retry-after") or headers.get("Retry-After")
        if raw_sec is not None:
            try:
                return max(0.0, float(raw_sec))
            except (TypeError, ValueError):
                pass

    msg = str(exc)
    m_ms = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*ms", msg, re.IGNORECASE)
    if m_ms:
        return max(0.0, float(m_ms.group(1)) / 1000.0)

    m_sec = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*s", msg, re.IGNORECASE)
    if m_sec:
        return max(0.0, float(m_sec.group(1)))

    return None


def groq_chat_completion(
    messages: List[Dict[str, str]],
    *,
    temperature: float = 0.5,
    max_tokens: Optional[int] = None,
    response_format: Optional[Dict[str, str]] = None,
    max_retries: int = 2,
    base_delay: float = 1.0,
    max_retry_wait: float = 8.0,
    context_label: str = "Groq",
    client_override: Optional[Any] = None,
) -> Tuple[Optional[str], bool]:
    """
    Execute a Groq chat completion with HTTP 429 handling, Retry-After support,
    and bounded exponential backoff.

    Returns:
        (content_or_None, was_rate_limited)
    """
    global _rate_limit_cooldown_until

    active_client = client_override if client_override is not None else _client
    if not active_client:
        print(f"[{context_label}] [WARNING] GROQ_API_KEY is not set!")
        return None, False

    now = time.monotonic()
    if now < _rate_limit_cooldown_until:
        remaining = round(_rate_limit_cooldown_until - now, 2)
        print(f"[{context_label}] [INFO] Skipping Groq request during rate-limit cooldown ({remaining}s remaining).")
        return None, True

    kwargs: Dict[str, Any] = {
        "messages": messages,
        "model": GROQ_MODEL,
        "temperature": temperature,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if response_format is not None:
        kwargs["response_format"] = response_format

    rate_limited = False
    for attempt in range(max_retries + 1):
        try:
            completion = active_client.chat.completions.create(**kwargs)
            content = (completion.choices[0].message.content or "").strip()
            if content:
                _rate_limit_cooldown_until = 0.0
                return content, False
            return None, False
        except Exception as exc:
            if not is_rate_limit_error(exc):
                print(f"[{context_label}] Groq API error (non-429): {exc}")
                return None, False

            rate_limited = True
            retry_after = parse_retry_after(exc)

            if attempt >= max_retries:
                cooldown = min(retry_after if retry_after is not None else 5.0, 20.0)
                _rate_limit_cooldown_until = time.monotonic() + cooldown
                print(f"[{context_label}] [WARNING] Groq HTTP 429 after {attempt + 1} attempts. Activating fallback (cooldown {cooldown:.1f}s).")
                return None, True

            exp_delay = base_delay * (2 ** attempt) + random.uniform(0.05, 0.25)
            if retry_after is not None:
                if retry_after > max_retry_wait:
                    cooldown = min(retry_after, 20.0)
                    _rate_limit_cooldown_until = time.monotonic() + cooldown
                    print(
                        f"[{context_label}] [WARNING] Groq Retry-After ({retry_after:.1f}s) exceeds wait cap ({max_retry_wait:.1f}s). Using fallback immediately."
                    )
                    return None, True
                wait_seconds = min(max(retry_after, exp_delay), max_retry_wait)
            else:
                wait_seconds = min(exp_delay, max_retry_wait)

            print(
                f"[{context_label}] [WARNING] Groq HTTP 429 (attempt {attempt + 1}/{max_retries + 1}). Retrying in {wait_seconds:.2f}s..."
            )
            time.sleep(wait_seconds)

    return None, rate_limited
