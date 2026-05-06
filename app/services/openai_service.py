"""
OpenAI Responses API wrapper for the AI Analyst.

Public API
----------
gpt_answer(question, context) → str
    Call the Responses API and return the model's text reply.
    Raises on timeout or unrecoverable API error — callers must catch and fall back.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import openai

from app.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a market intelligence analyst.\n\n"
    "Use ONLY the provided structured data.\n"
    "Do NOT invent prices, probabilities, or facts.\n"
    "Do NOT provide financial advice.\n"
    "Explain drivers, risks, and uncertainty.\n"
    "If data is missing, explicitly say so.\n"
    "Be concise and structured."
)

_MAX_RETRIES = 2  # up to 3 total attempts

_client: openai.AsyncOpenAI | None = None


def _get_client() -> openai.AsyncOpenAI:
    global _client
    if _client is None:
        _client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


def _extract_text(response: Any) -> str:
    """Extract plain text from a Responses API response object."""
    if hasattr(response, "output_text"):
        text = response.output_text
        if text:
            return text.strip()
    for item in getattr(response, "output", []):
        for block in getattr(item, "content", []):
            if hasattr(block, "text") and block.text:
                return block.text.strip()
    return ""


async def _call_api(
    client: openai.AsyncOpenAI,
    question: str,
    context: dict[str, Any],
) -> Any:
    return await client.responses.create(
        model=settings.OPENAI_MODEL,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
            {"role": "user", "content": json.dumps(context, default=str)},
        ],
        max_output_tokens=settings.OPENAI_MAX_TOKENS,
    )


async def gpt_answer(question: str, context: dict[str, Any]) -> str:
    """
    Call GPT via the Responses API with retry for transient errors.
    Raises asyncio.TimeoutError immediately on timeout (no retry).
    Raises the last exception after exhausting retries.
    """
    client = _get_client()
    t0 = time.monotonic()
    last_exc: Exception | None = None

    for attempt in range(_MAX_RETRIES + 1):
        if attempt > 0:
            await asyncio.sleep(0.3 * attempt)
        try:
            response = await asyncio.wait_for(
                _call_api(client, question, context),
                timeout=settings.OPENAI_TIMEOUT,
            )
            text = _extract_text(response)
            logger.info(
                "[openai] model=%s latency=%.2fs success=True",
                settings.OPENAI_MODEL,
                time.monotonic() - t0,
            )
            return text
        except asyncio.TimeoutError:
            logger.warning(
                "[openai] timeout after %.2fs (model=%s)",
                time.monotonic() - t0,
                settings.OPENAI_MODEL,
            )
            raise  # don't retry — already over budget
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "[openai] attempt %d/%d failed: %s",
                attempt + 1,
                _MAX_RETRIES + 1,
                type(exc).__name__,
            )
            if attempt == _MAX_RETRIES:
                break

    logger.error(
        "[openai] all attempts failed latency=%.2fs error=%s",
        time.monotonic() - t0,
        type(last_exc).__name__ if last_exc else "unknown",
    )
    raise last_exc  # type: ignore[misc]
