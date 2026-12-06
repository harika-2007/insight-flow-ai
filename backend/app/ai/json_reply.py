"""Parsing helpers for JSON model replies.

Both agents ask for JSON and both must tolerate the ways models still answer:
fenced blocks, a sentence before the object, or (in the SQL agent) a bare
statement. The parser is shared so the two workflows behave identically.
"""

from __future__ import annotations

import json
from typing import Any

from app.core.errors import LLMProviderError


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object out of a model reply, tolerating code fences.

    A reply that contains no JSON object at all is a provider failure, not a
    business answer, so it raises ``LLMProviderError``.
    """
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("```")[1] if "```" in candidate[3:] else candidate[3:]
        if candidate.lower().startswith("json"):
            candidate = candidate[4:]
        candidate = candidate.strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end <= start:
            raise LLMProviderError("The language model did not return a JSON object.") from None
        try:
            parsed = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMProviderError("The language model returned malformed JSON.") from exc

    if not isinstance(parsed, dict):
        raise LLMProviderError("The language model returned JSON that is not an object.")
    return parsed
