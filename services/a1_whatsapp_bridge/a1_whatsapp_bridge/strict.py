"""Small strict parsing helpers shared by the WhatsApp bridge."""

from __future__ import annotations

import json
from typing import Any


class StrictJSONError(ValueError):
    """JSON is malformed, ambiguous, or uses unsupported constants."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StrictJSONError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise StrictJSONError(f"unsupported JSON constant: {value}")


def strict_json_loads(payload: bytes | str) -> Any:
    try:
        text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    except UnicodeDecodeError as exc:
        raise StrictJSONError("JSON is not valid UTF-8") from exc
    try:
        return json.loads(text, object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise StrictJSONError("JSON is malformed or too deeply nested") from exc


def exact_keys(value: dict[str, Any], allowed: set[str], *, label: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        raise StrictJSONError(f"{label} contains unsupported keys: {sorted(unknown)}")
