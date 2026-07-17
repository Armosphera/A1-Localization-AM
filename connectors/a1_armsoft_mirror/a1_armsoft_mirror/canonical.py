"""Canonical serialization and bounded scalar coercion."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from .errors import SourceError


def json_value(value: Any) -> Any:
    """Convert DB-API values to a deterministic JSON-compatible representation."""

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SourceError("Armsoft source contains a non-finite number")
        return format(Decimal(str(value)), "f")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise SourceError("Armsoft source contains a non-finite decimal")
        return format(value, "f")
    if isinstance(value, dt.datetime):
        return value.isoformat(timespec="milliseconds")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value).upper()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex().upper()
    if isinstance(value, Mapping):
        return {str(key): json_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [json_value(item) for item in value]
    raise SourceError("Armsoft source contains an unsupported value type")


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            json_value(value),
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise SourceError("Armsoft source value cannot be serialized canonically") from exc


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def digest(value: Any) -> str:
    return sha256_text(canonical_json(value))


def text(value: Any, *, field: str, required: bool = False, maximum: int = 4096) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise SourceError(f"{field} must be text")
    result = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if required and not result:
        raise SourceError(f"{field} is required")
    if len(result) > maximum or any(character == "\x00" for character in result):
        raise SourceError(f"{field} is outside the bounded text contract")
    return result


def integer(value: Any, *, field: str, signed: bool = True) -> int:
    if isinstance(value, bool):
        raise SourceError(f"{field} must be an integer")
    if isinstance(value, int):
        result = value
    elif isinstance(value, str):
        try:
            parsed = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise SourceError(f"{field} must be an integer") from exc
        if not parsed.is_finite() or parsed != parsed.to_integral_value():
            raise SourceError(f"{field} must be an integer")
        result = int(parsed)
    else:
        raise SourceError(f"{field} must be an integer")
    if not signed and result < 0:
        raise SourceError(f"{field} must not be negative")
    if not -(2**31) <= result < 2**31:
        raise SourceError(f"{field} is outside the 32-bit integer contract")
    return result


def boolean(value: Any, *, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if value in (0, 1, "0", "1"):
        return bool(int(value))
    raise SourceError(f"{field} must be a boolean")


def decimal(value: Any, *, field: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise SourceError(f"{field} must be a decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise SourceError(f"{field} must be a decimal") from exc
    if not result.is_finite():
        raise SourceError(f"{field} must be finite")
    return result


def uuid_text(value: Any, *, field: str, nullable: bool = False) -> str | None:
    if value in (None, "") and nullable:
        return None
    if not isinstance(value, str):
        raise SourceError(f"{field} must be a UUID")
    try:
        return str(uuid.UUID(value)).upper()
    except ValueError as exc:
        raise SourceError(f"{field} must be a UUID") from exc


def date_text(value: Any, *, field: str, nullable: bool = False) -> str | None:
    if value in (None, "") and nullable:
        return None
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if not isinstance(value, str):
        raise SourceError(f"{field} must be a date")
    candidate = value[:10]
    try:
        return dt.date.fromisoformat(candidate).isoformat()
    except ValueError as exc:
        raise SourceError(f"{field} must be a date") from exc


def timestamp_text(value: Any, *, field: str, nullable: bool = False) -> str | None:
    if value in (None, "") and nullable:
        return None
    if isinstance(value, dt.datetime):
        parsed = value
    elif isinstance(value, str):
        candidate = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = dt.datetime.fromisoformat(candidate)
        except ValueError as exc:
            raise SourceError(f"{field} must be an ISO timestamp") from exc
    else:
        raise SourceError(f"{field} must be an ISO timestamp")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise SourceError(f"{field} must include a timezone")
    return parsed.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
