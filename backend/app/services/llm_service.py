"""Shared LLM helpers — Groq-backed, OpenAI-compatible."""

import json
import logging
from groq import Groq
from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_RETRIES = 2  # the evals raise this to wait out free-tier rate limits


def _client() -> Groq:
    return Groq(api_key=settings.groq_api_key, max_retries=MAX_RETRIES)


def groq_json(prompt: str, temperature: float = 0.2, model: str | None = None) -> dict:
    """Call Groq and parse the response as JSON. Returns {} on failure."""
    try:
        resp = _client().chat.completions.create(
            model=model or settings.groq_model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=temperature,
        )
        data = json.loads(resp.choices[0].message.content or "{}")
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        logger.warning("groq_json failed: %s", exc)
        return {}


def groq_text(prompt: str, temperature: float = 0.3, history: list[dict] | None = None) -> str:
    """Call Groq and return plain text. Returns '' on failure."""
    messages = list(history or [])
    messages.append({"role": "user", "content": prompt})
    try:
        resp = _client().chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            temperature=temperature,
        )
        return resp.choices[0].message.content or ""
    except Exception as exc:
        logger.warning("groq_text failed: %s", exc)
        return ""
