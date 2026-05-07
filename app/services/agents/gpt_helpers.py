"""JSON-mode GPT call shared by every agent.

Sends a strict system prompt + the user question + the structured context, and
returns a parsed dict. Raises on any failure — the Agent base class catches.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)

_JSON_INSTRUCTION = (
    "\n\nReturn STRICT JSON ONLY. No prose, no markdown fences. Schema:\n"
    "{\n"
    '  "summary": "<one paragraph, role-specific>",\n'
    '  "risks": ["<short risk>", ...],\n'
    '  "opportunities": ["<short opportunity>", ...],\n'
    '  "confidence": <number between 0 and 1>\n'
    "}\n"
    "If the structured context lacks information you need, say so in summary "
    "and lower confidence. Never invent prices, probabilities, or facts."
)

_JSON_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def _strip_fence(text: str) -> str:
    m = _JSON_FENCE.match(text)
    return m.group(1) if m else text


def _parse_json(text: str) -> dict[str, Any]:
    """Parse model output as JSON; tolerate stray prose by extracting first {...}."""
    s = _strip_fence(text.strip())
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        # Fallback: find the first balanced {…} block and try that.
        start = s.find("{")
        end = s.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(s[start : end + 1])
            except json.JSONDecodeError:
                pass
        raise


async def call_gpt_json(
    system_prompt: str,
    question: str,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Call GPT and return a parsed JSON dict.

    Raises on transport failure, timeout, or parse failure. Caller must catch.
    """
    # Deferred import: keeps the agents package usable when openai isn't installed.
    from app.services.openai_service import _extract_text, _get_client  # noqa: PLC0415

    client = _get_client()
    full_system = system_prompt.rstrip() + _JSON_INSTRUCTION

    response = await client.responses.create(
        model=settings.OPENAI_MODEL,
        input=[
            {"role": "system", "content": full_system},
            {"role": "user", "content": question},
            {"role": "user", "content": json.dumps(context, default=str)},
        ],
        max_output_tokens=settings.OPENAI_MAX_TOKENS,
    )
    text = _extract_text(response)
    if not text:
        raise ValueError("empty response from GPT")
    return _parse_json(text)
