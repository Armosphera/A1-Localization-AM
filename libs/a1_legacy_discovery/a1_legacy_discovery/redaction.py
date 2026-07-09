from __future__ import annotations

import hashlib
import json
import re
from typing import Any

SECRET_KEY_RE = re.compile(r"(password|passwd|pwd|token|cookie|authorization|session|viewstate|eventvalidation|secret|api[_-]?key)", re.I)
PII_KEY_RE = re.compile(r"(email|phone|mobile|address|name|surname|passport|ssn|tin|tax|bank|iban|account)", re.I)
LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9+/=_-]{24,}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?374|0)?[\s\-()]?\d{2}[\s\-()]?\d{2,3}[\s\-()]?\d{2,3}[\s\-()]?\d{2,3}(?!\d)")


def stable_hash(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def value_kind(value: Any) -> str:
    if value is None:
        return "null"
    text = str(value).strip()
    if text == "":
        return "empty"
    if re.fullmatch(r"-?\d+(?:\.\d+)?", text):
        return "number"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4}", text):
        return "date"
    if EMAIL_RE.search(text):
        return "email"
    if PHONE_RE.search(text):
        return "phone"
    if len(text) >= 80:
        return "long_text"
    return "text"


def is_sensitive_key(key: str | None) -> bool:
    return bool(key and (SECRET_KEY_RE.search(key) or PII_KEY_RE.search(key)))


def redact_value(key: str | None, value: Any, *, strict: bool = True) -> Any:
    """Return a safe representation that never leaks full secret/PII values.

    In strict mode all non-empty values become a category/hash pair. This is the
    default for local ERP discovery artifacts because they may later be shared
    outside the LAN for mapping assistance.
    """
    if value is None:
        return None
    text = str(value)
    if text == "":
        return ""
    kind = value_kind(text)
    digest = stable_hash(text)[:16]
    if strict or is_sensitive_key(key) or LONG_TOKEN_RE.search(text) or EMAIL_RE.search(text) or PHONE_RE.search(text):
        return {"redacted": True, "kind": kind, "hash": digest, "length": len(text)}
    if len(text) > 32:
        return {"redacted": True, "kind": kind, "hash": digest, "length": len(text)}
    return text


def redact_object(obj: Any, *, strict: bool = True) -> Any:
    if isinstance(obj, dict):
        return {str(k): (redact_value(str(k), v, strict=strict) if not isinstance(v, (dict, list)) else redact_object(v, strict=strict)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact_object(v, strict=strict) for v in obj]
    return redact_value(None, obj, strict=strict)


def contains_unredacted_secret(text: str) -> bool:
    lowered = text.lower()
    if any(token in lowered for token in ["finance2024", "__viewstate\": \"/", "password=", "set-cookie", "asp.net_sessionid"]):
        return True
    return False
