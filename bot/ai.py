"""Groq client: sends chat messages and turns API errors (429 etc.) into simple exceptions."""

import groq
from groq import AsyncGroq

from bot.config import GROQ_API_KEY, GROQ_MODEL

MAX_REPLY_TOKENS = 1024
REQUEST_TIMEOUT = 30  # seconds


class AIError(Exception):
    """Base class for all AI errors."""


class AINotConfigured(AIError):
    """GROQ_API_KEY is missing from .env."""


class AIRateLimited(AIError):
    """Groq returned 429. retry_after is in seconds, or None if unknown."""

    def __init__(self, retry_after: float | None):
        super().__init__(f"Rate limited (retry after: {retry_after})")
        self.retry_after = retry_after


class AIUnavailable(AIError):
    """Connection problem, timeout, invalid key or any other API error."""


# One retry for short network hiccups; 429s are not retried here.
_client = AsyncGroq(api_key=GROQ_API_KEY, max_retries=1, timeout=REQUEST_TIMEOUT) if GROQ_API_KEY else None


def _retry_after(error: groq.RateLimitError) -> float | None:
    value = error.response.headers.get("retry-after")
    try:
        return float(value) if value else None
    except ValueError:
        return None


async def complete(messages: list[dict]) -> str:
    """Sends the messages to Groq and returns the reply text."""
    if _client is None:
        raise AINotConfigured("GROQ_API_KEY is missing in .env")

    extra = {}
    if GROQ_MODEL.startswith("openai/gpt-oss"):
        # Reasoning models: think briefly and keep the reasoning out of the reply.
        extra = {"reasoning_effort": "low", "include_reasoning": False}

    try:
        response = await _client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            max_completion_tokens=MAX_REPLY_TOKENS,
            temperature=0.7,
            extra_body=extra or None,
        )
    except groq.RateLimitError as e:
        raise AIRateLimited(_retry_after(e)) from e
    except groq.APIConnectionError as e:  # also covers timeouts
        raise AIUnavailable(f"Connection error: {e}") from e
    except groq.APIStatusError as e:
        raise AIUnavailable(f"HTTP {e.status_code}: {e.message}") from e

    text = (response.choices[0].message.content or "").strip()
    if not text:
        raise AIUnavailable("Empty reply from model")
    return text
