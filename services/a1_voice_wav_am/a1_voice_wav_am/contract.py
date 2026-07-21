"""Fail-closed configuration and API-schema contract for WAV.am."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

MAX_CONTRACT_BYTES = 64 * 1024
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
SAFE_PATH = re.compile(r"/[A-Za-z0-9_./-]{1,255}\Z")


class WavAmError(ValueError):
    """Stable, non-secret WAV.am adapter failure."""


@dataclass(frozen=True)
class OperationContract:
    method: str
    path: str
    request_encoding: str
    response_encoding: str
    input_field: str
    language_or_voice_field: str
    result_field: str


@dataclass(frozen=True)
class ApiContract:
    sha256: str
    documentation_sha256: str
    base_url: str
    authentication_header: str
    authentication_prefix: str
    stt: OperationContract
    tts: OperationContract


@dataclass(frozen=True)
class WavAmSettings:
    enabled: bool = False
    deployment: str = "cloud"
    api_contract_path: Path | None = None
    api_contract_sha256: str = ""
    token_file: Path | None = None
    synthetic_evaluation_approved: bool = False
    real_data_approved: bool = False
    data_processing_approved: bool = False
    commercial_rights_approved: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> WavAmSettings:
        source = os.environ if env is None else env
        token_value = source.get("A1_WAV_AM_API_TOKEN")
        if token_value:
            raise WavAmError("token_environment_forbidden")
        deployment = source.get("A1_WAV_AM_DEPLOYMENT", "cloud").strip()
        if deployment not in {"cloud", "on_prem"}:
            raise WavAmError("deployment_invalid")
        return cls(
            enabled=_flag(source, "A1_WAV_AM_ENABLED"),
            deployment=deployment,
            api_contract_path=_absolute_optional_path(source.get("A1_WAV_AM_API_CONTRACT"), "contract_path_invalid"),
            api_contract_sha256=_optional_digest(
                source.get("A1_WAV_AM_API_CONTRACT_SHA256"),
                "contract_digest_invalid",
            ),
            token_file=_absolute_optional_path(source.get("A1_WAV_AM_API_TOKEN_FILE"), "token_path_invalid"),
            synthetic_evaluation_approved=_flag(source, "A1_WAV_AM_SYNTHETIC_EVALUATION_APPROVED"),
            real_data_approved=_flag(source, "A1_WAV_AM_REAL_DATA_APPROVED"),
            data_processing_approved=_flag(source, "A1_WAV_AM_DATA_PROCESSING_APPROVED"),
            commercial_rights_approved=_flag(source, "A1_WAV_AM_COMMERCIAL_RIGHTS_APPROVED"),
        )

    def assert_data_allowed(self, classification: str) -> None:
        if classification == "synthetic":
            if not self.synthetic_evaluation_approved:
                raise WavAmError("synthetic_evaluation_not_approved")
            return
        if classification != "approved_customer":
            raise WavAmError("data_classification_invalid")
        if not self.real_data_approved:
            raise WavAmError("real_data_not_approved")
        if not self.data_processing_approved:
            raise WavAmError("data_processing_not_approved")
        if not self.commercial_rights_approved:
            raise WavAmError("commercial_rights_not_approved")
        # v0.1 is an evaluation adapter. Customer audio remains impossible even
        # when booleans are set until a separately signed provider/customer
        # release tuple is implemented and validated.
        raise WavAmError("signed_provider_release_tuple_required")


def _flag(env: Mapping[str, str], key: str) -> bool:
    value = env.get(key, "false").strip().lower()
    if value not in {"true", "false"}:
        raise WavAmError(f"{key.lower()}_invalid")
    return value == "true"


def _absolute_optional_path(value: str | None, code: str) -> Path | None:
    if value is None or not value.strip():
        return None
    path = Path(value.strip())
    if not path.is_absolute():
        raise WavAmError(code)
    return path


def _optional_digest(value: str | None, code: str) -> str:
    normalized = (value or "").strip().lower()
    if normalized and HEX64.fullmatch(normalized) is None:
        raise WavAmError(code)
    return normalized


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WavAmError("api_contract_duplicate_key")
        result[key] = value
    return result


def _read_stable_regular(
    path: Path,
    *,
    maximum_bytes: int,
    code: str,
    owner_only: bool,
    permission_code: str = "",
) -> bytes:
    if not path.is_absolute():
        raise WavAmError(code)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor: int | None = None
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size <= 0
            or before.st_size > maximum_bytes
        ):
            raise WavAmError(code)
        if owner_only and (
            stat.S_IMODE(before.st_mode) != 0o600
            or (hasattr(os, "geteuid") and before.st_uid != os.geteuid())
        ):
            raise WavAmError(permission_code or code)
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(remaining, 64 * 1024))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise WavAmError(code) from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
    raw = b"".join(chunks)
    if (
        remaining != 0
        or len(raw) != before.st_size
        or (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
    ):
        raise WavAmError(code)
    return raw


def _load_json(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = _read_stable_regular(
        path,
        maximum_bytes=MAX_CONTRACT_BYTES,
        code="api_contract_unreadable",
        owner_only=True,
        permission_code="api_contract_permissions_invalid",
    )
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError, WavAmError) as exc:
        raise WavAmError("api_contract_json_invalid") from exc
    if not isinstance(value, dict):
        raise WavAmError("api_contract_json_invalid")
    return value, raw


def _operation(value: Any, *, kind: str) -> OperationContract:
    if not isinstance(value, dict):
        raise WavAmError(f"{kind}_contract_invalid")
    expected_encoding = "multipart/form-data" if kind == "stt" else "application/json"
    expected_response = "application/json" if kind == "stt" else "audio/*"
    expected_keys = {
        "method",
        "path",
        "request_encoding",
        "response_encoding",
        "input_field",
        "language_or_voice_field",
        "result_field",
    }
    if set(value) != expected_keys:
        raise WavAmError(f"{kind}_contract_invalid")
    fields = (value.get("input_field"), value.get("language_or_voice_field"), value.get("result_field"))
    if any(not isinstance(field, str) or SAFE_FIELD.fullmatch(field) is None for field in fields):
        raise WavAmError(f"{kind}_contract_invalid")
    path = value.get("path")
    if not isinstance(path, str) or SAFE_PATH.fullmatch(path) is None or ".." in path or "//" in path:
        raise WavAmError(f"{kind}_contract_invalid")
    if (
        value.get("method") != "POST"
        or value.get("request_encoding") != expected_encoding
        or value.get("response_encoding") != expected_response
    ):
        raise WavAmError(f"{kind}_contract_invalid")
    return OperationContract(
        method="POST",
        path=path,
        request_encoding=expected_encoding,
        response_encoding=expected_response,
        input_field=fields[0],
        language_or_voice_field=fields[1],
        result_field=fields[2],
    )


def load_api_contract(path: Path) -> ApiContract:
    if not path.is_absolute():
        raise WavAmError("contract_path_invalid")
    value, raw = _load_json(path)
    if value.get("schema_version") != 1 or value.get("provider") != "wav.am":
        raise WavAmError("api_contract_identity_invalid")
    if set(value) != {
        "schema_version",
        "provider",
        "documentation_sha256",
        "base_url",
        "authentication",
        "stt",
        "tts",
    }:
        raise WavAmError("api_contract_fields_invalid")
    documentation_sha256 = value.get("documentation_sha256")
    if not isinstance(documentation_sha256, str) or HEX64.fullmatch(documentation_sha256) is None:
        raise WavAmError("documentation_digest_invalid")
    base_url = value.get("base_url")
    if not isinstance(base_url, str):
        raise WavAmError("base_url_invalid")
    parsed = urlsplit(base_url)
    try:
        port = parsed.port
    except ValueError as exc:
        raise WavAmError("base_url_invalid") from exc
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
        or any(character.isspace() for character in parsed.netloc)
        or (port is not None and not 1 <= port <= 65535)
    ):
        raise WavAmError("base_url_invalid")
    auth = value.get("authentication")
    if auth != {"header": "Authorization", "prefix": "Bearer "}:
        raise WavAmError("authentication_contract_invalid")
    return ApiContract(
        sha256=hashlib.sha256(raw).hexdigest(),
        documentation_sha256=documentation_sha256,
        base_url=base_url.rstrip("/"),
        authentication_header="Authorization",
        authentication_prefix="Bearer ",
        stt=_operation(value.get("stt"), kind="stt"),
        tts=_operation(value.get("tts"), kind="tts"),
    )


def read_token(path: Path) -> str:
    try:
        raw = _read_stable_regular(
            path,
            maximum_bytes=4096,
            code="token_file_unreadable",
            owner_only=True,
            permission_code="token_file_permissions_invalid",
        )
        token = raw.decode("utf-8").strip()
    except UnicodeError as exc:
        raise WavAmError("token_file_unreadable") from exc
    if not 16 <= len(token) <= 4096 or any(character.isspace() for character in token):
        raise WavAmError("token_value_invalid")
    return token


def preflight(settings: WavAmSettings) -> dict[str, Any]:
    blockers: list[str] = []
    if not settings.enabled:
        return {
            "status": "disabled",
            "summary": "WAV.am is installed as an evaluation adapter but is not enabled.",
            "next_actions": ["Export the authenticated official API contract and record synthetic approval."],
            "artifacts": {"deployment": settings.deployment, "provider": "wav.am"},
        }
    contract: ApiContract | None = None
    if settings.api_contract_path is None:
        blockers.append("api_contract_missing")
    else:
        try:
            contract = load_api_contract(settings.api_contract_path)
        except WavAmError as exc:
            blockers.append(str(exc))
    if not settings.api_contract_sha256:
        blockers.append("api_contract_digest_missing")
    elif contract is not None and contract.sha256 != settings.api_contract_sha256:
        blockers.append("api_contract_digest_mismatch")
    if settings.token_file is None:
        blockers.append("token_file_missing")
    else:
        try:
            read_token(settings.token_file)
        except WavAmError as exc:
            blockers.append(str(exc))
    if not settings.synthetic_evaluation_approved:
        blockers.append("synthetic_evaluation_not_approved")
    if blockers:
        return {
            "status": "blocked",
            "summary": "WAV.am cannot process audio until its private contract, token file, and approval gates pass.",
            "next_actions": blockers,
            "artifacts": {"deployment": settings.deployment, "provider": "wav.am"},
        }
    return {
        "status": "ready_for_synthetic_evaluation",
        "summary": "WAV.am is ready for synthetic Armenian STT/TTS evaluation; customer audio remains separately gated.",
        "next_actions": ["Run the synthetic Eastern Armenian quality and latency benchmark."],
        "artifacts": {
            "api_contract_sha256": contract.sha256 if contract else "",
            "deployment": settings.deployment,
            "provider": "wav.am",
        },
    }
