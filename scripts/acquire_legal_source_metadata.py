#!/usr/bin/env python3
"""Acquire only policy-approved public-page metadata without retaining its body."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import acquire_legal_source as raw_acquisition  # noqa: E402
from scripts import legal_source_intake_policy as intake_policy  # noqa: E402

CONTRACT_VERSION = "1.0.0-dev"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_source_metadata"
MAX_METADATA_VALUE_CHARS = 2_048
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CHECKSUM_LINE = re.compile(r"^([0-9a-f]{64})  ([a-zA-Z0-9._-]+)$")
REQUIRED_FILES = frozenset({"checksums.sha256", "metadata.json", "receipt.json", "request.json"})
METADATA_KEYS = frozenset(
    {
        "schema_version",
        "source_id",
        "runtime_source_key",
        "source_url",
        "canonical_url",
        "title",
        "description",
        "language",
        "response_sha256",
    }
)
RECEIPT_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "acquisition_id",
        "status",
        "retrieved_at",
        "development_only",
        "production_release_enabled",
        "runtime_integration_enabled",
        "source_body_persisted",
        "source_body_may_enter_git",
        "authorization_id",
        "authorization_sha256",
        "policy_version",
        "policy_sha256",
        "retrieval_policy_sha256",
        "source_id",
        "runtime_source_key",
        "content_class",
        "authority_class",
        "requested_url",
        "final_url",
        "redirects",
        "acquisition_mode",
        "intended_uses",
        "http_status",
        "content_type",
        "response_sha256",
        "response_bytes",
        "metadata_file",
        "metadata_sha256",
        "request_file",
        "request_sha256",
        "selected_headers",
        "peer_certificate_sha256",
        "attempt_count",
    }
)


class LegalSourceMetadataError(RuntimeError):
    """The metadata acquisition or its immutable receipt is unsafe."""


@dataclass(frozen=True)
class MetadataResult:
    path: Path
    acquisition_id: str
    response_sha256: str
    title: str
    canonical_url: str


class _MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._in_title = False
        self._title_parts: list[str] = []
        self.description = ""
        self.canonical_url = ""
        self.language = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        lowered = tag.lower()
        if lowered == "html" and not self.language:
            self.language = values.get("lang", "")
        elif lowered == "title":
            self._in_title = True
        elif lowered == "meta" and not self.description:
            name = (values.get("name") or values.get("property") or "").lower()
            if name in {"description", "og:description"}:
                self.description = values.get("content", "")
        elif lowered == "link" and not self.canonical_url:
            rel = {item.lower() for item in values.get("rel", "").split()}
            if "canonical" in rel:
                self.canonical_url = values.get("href", "")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)

    @property
    def title(self) -> str:
        return " ".join(self._title_parts)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise LegalSourceMetadataError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LegalSourceMetadataError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise LegalSourceMetadataError(f"{path.name} must contain one JSON object")
    return value


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("ascii")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise LegalSourceMetadataError(f"could not hash {path.name}") from exc
    return digest.hexdigest()


def _safe_text(value: Any, label: str, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise LegalSourceMetadataError(f"{label} must be text")
    normalized = " ".join(unicodedata.normalize("NFC", value).split())
    if len(normalized) > MAX_METADATA_VALUE_CHARS or any(
        unicodedata.category(character) == "Cc" for character in normalized
    ):
        raise LegalSourceMetadataError(f"{label} is outside the metadata boundary")
    if required and not normalized:
        raise LegalSourceMetadataError(f"{label} is required")
    return normalized


def _runtime_source_key(policy: dict[str, Any], source_id: str) -> str:
    sources = policy.get("sources")
    if not isinstance(sources, list):
        raise LegalSourceMetadataError("development policy source inventory is invalid")
    for source in sources:
        if isinstance(source, dict) and source.get("source_id") == source_id:
            value = source.get("runtime_source_key")
            if isinstance(value, str):
                return value
    raise LegalSourceMetadataError("metadata source is not registered")


def _extract_metadata(
    body: bytes,
    *,
    final_url: str,
    request: dict[str, Any],
    decision: intake_policy.IntakeDecision,
    runtime_source_key: str,
) -> dict[str, Any]:
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise LegalSourceMetadataError("metadata page must be UTF-8") from exc
    parser = _MetadataParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception as exc:
        raise LegalSourceMetadataError("metadata page HTML is malformed") from exc
    title = _safe_text(parser.title, "page title", required=True)
    description = _safe_text(parser.description, "page description")
    language = _safe_text(parser.language, "page language")
    canonical_url = urljoin(final_url, _safe_text(parser.canonical_url, "canonical URL")) if parser.canonical_url else final_url
    try:
        raw_acquisition._validate_retrieval_url(request, decision, canonical_url)
    except raw_acquisition.LegalSourceAcquisitionError as exc:
        raise LegalSourceMetadataError("canonical URL is outside the exact source policy") from exc
    return {
        "schema_version": 1,
        "source_id": decision.source_id,
        "runtime_source_key": runtime_source_key,
        "source_url": final_url,
        "canonical_url": canonical_url,
        "title": title,
        "description": description,
        "language": language,
        "response_sha256": _sha256(body),
    }


def _identity(receipt: dict[str, Any]) -> dict[str, Any]:
    return {key: receipt[key] for key in sorted(RECEIPT_KEYS - {"acquisition_id", "retrieved_at"})}


def _result(path: Path, receipt: dict[str, Any], metadata: dict[str, Any]) -> MetadataResult:
    return MetadataResult(
        path=path,
        acquisition_id=receipt["acquisition_id"],
        response_sha256=receipt["response_sha256"],
        title=metadata["title"],
        canonical_url=metadata["canonical_url"],
    )


def acquire_metadata(
    request_path: Path,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
    *,
    transport: raw_acquisition.AcquisitionTransport | None = None,
    clock: Callable[[], dt.datetime] | None = None,
    sleeper: Callable[[float], None] = time.sleep,
) -> MetadataResult:
    resolved_request = raw_acquisition._request_path(request_path)
    request = _load_json(resolved_request)
    try:
        decision = intake_policy.evaluate(request)
    except intake_policy.IntakePolicyError as exc:
        raise LegalSourceMetadataError("metadata intake request is denied") from exc
    if decision.acquisition_mode != "single_document_metadata_https":
        raise LegalSourceMetadataError("metadata acquisition requires single_document_metadata_https mode")

    def validate_url(url: str) -> None:
        raw_acquisition._validate_retrieval_url(request, decision, url)

    fetcher = transport or raw_acquisition.BoundedHttpsTransport()
    try:
        fetched, attempt_count = raw_acquisition._fetch_with_retry(
            fetcher,
            decision.source_url,
            validate_url=validate_url,
            sleeper=sleeper,
        )
    except raw_acquisition.LegalSourceAcquisitionError as exc:
        raise LegalSourceMetadataError("metadata HTTPS acquisition failed") from exc
    if fetched.status_code != 200 or not fetched.body or len(fetched.body) > raw_acquisition.MAX_SOURCE_BYTES:
        raise LegalSourceMetadataError("metadata response is outside the HTTP boundary")
    validate_url(fetched.final_url)
    for redirect in fetched.redirects:
        validate_url(redirect)
    if not raw_acquisition.SHA256_RE.fullmatch(fetched.peer_certificate_sha256):
        raise LegalSourceMetadataError("peer certificate identity is invalid")
    content_type = raw_acquisition._content_type(fetched.headers)
    if content_type != "text/html":
        raise LegalSourceMetadataError("metadata acquisition accepts only text/html")
    authorization, policy = intake_policy.load_controls()
    runtime_source_key = _runtime_source_key(policy, decision.source_id)
    metadata = _extract_metadata(
        fetched.body,
        final_url=fetched.final_url,
        request=request,
        decision=decision,
        runtime_source_key=runtime_source_key,
    )
    metadata_bytes = _canonical_json(metadata)
    request_bytes = _canonical_json(request)
    moment = (clock or (lambda: dt.datetime.now(dt.timezone.utc)))()
    receipt = {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "acquisition_id": "",
        "status": "owner_authorized_metadata_only_development",
        "retrieved_at": raw_acquisition._timestamp(moment),
        "development_only": True,
        "production_release_enabled": False,
        "runtime_integration_enabled": False,
        "source_body_persisted": False,
        "source_body_may_enter_git": False,
        "authorization_id": decision.authorization_id,
        "authorization_sha256": _sha256_file(intake_policy.AUTHORIZATION_PATH),
        "policy_version": decision.policy_version,
        "policy_sha256": _sha256_file(intake_policy.POLICY_PATH),
        "retrieval_policy_sha256": _sha256_file(intake_policy.RETRIEVAL_POLICY_PATH),
        "source_id": decision.source_id,
        "runtime_source_key": runtime_source_key,
        "content_class": decision.content_class,
        "authority_class": decision.authority_class,
        "requested_url": decision.source_url,
        "final_url": fetched.final_url,
        "redirects": list(fetched.redirects),
        "acquisition_mode": decision.acquisition_mode,
        "intended_uses": list(decision.intended_uses),
        "http_status": fetched.status_code,
        "content_type": content_type,
        "response_sha256": metadata["response_sha256"],
        "response_bytes": len(fetched.body),
        "metadata_file": "metadata.json",
        "metadata_sha256": _sha256(metadata_bytes),
        "request_file": "request.json",
        "request_sha256": _sha256(request_bytes),
        "selected_headers": raw_acquisition._selected_headers(fetched.headers),
        "peer_certificate_sha256": fetched.peer_certificate_sha256,
        "attempt_count": attempt_count,
    }
    if authorization.get("authorization_id") != decision.authorization_id:
        raise LegalSourceMetadataError("loaded authorization identity drifted")
    receipt["acquisition_id"] = _sha256(_canonical_json(_identity(receipt)))
    destination_root = raw_acquisition._protected_output_root(output_root)
    source_root = destination_root / decision.source_id
    raw_acquisition._reject_symlink(source_root, "metadata source root")
    source_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(source_root, 0o700)
    target = source_root / receipt["acquisition_id"]
    raw_acquisition._reject_symlink(target, "metadata acquisition target")
    if target.exists():
        existing = verify_metadata(target)
        existing_receipt = _load_json(target / "receipt.json")
        if _identity(existing_receipt) != _identity(receipt):
            raise LegalSourceMetadataError("existing metadata identity differs")
        return existing
    stage = Path(tempfile.mkdtemp(prefix=".metadata-", dir=source_root))
    os.chmod(stage, 0o700)
    try:
        receipt_bytes = _canonical_json(receipt)
        files = {
            "metadata.json": metadata_bytes,
            "receipt.json": receipt_bytes,
            "request.json": request_bytes,
        }
        for name, data in files.items():
            raw_acquisition._write_protected(stage / name, data)
        checksums = "".join(f"{_sha256(data)}  {name}\n" for name, data in sorted(files.items())).encode("ascii")
        raw_acquisition._write_protected(stage / "checksums.sha256", checksums)
        _verify_metadata(stage, require_identity_path=False)
        stage.rename(target)
        return verify_metadata(target)
    except raw_acquisition.LegalSourceAcquisitionError as exc:
        raise LegalSourceMetadataError("metadata acquisition could not be stored") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _parse_checksums(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise LegalSourceMetadataError("metadata checksums cannot be read") from exc
    values: dict[str, str] = {}
    for line in lines:
        match = CHECKSUM_LINE.fullmatch(line)
        if match is None:
            raise LegalSourceMetadataError("metadata checksum line is invalid")
        digest, relative = match.groups()
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or relative in values:
            raise LegalSourceMetadataError("metadata checksum path is invalid")
        values[relative] = digest
    if set(values) != REQUIRED_FILES - {"checksums.sha256"}:
        raise LegalSourceMetadataError("metadata checksum inventory is incomplete")
    return values


def _verify_modes(path: Path) -> None:
    for item in [path, *path.rglob("*")]:
        if item.is_symlink():
            raise LegalSourceMetadataError("metadata acquisition cannot contain symbolic links")
        mode = item.stat().st_mode
        if item.is_dir():
            if mode & 0o077:
                raise LegalSourceMetadataError("metadata directories must be owner-only")
        elif not stat.S_ISREG(mode) or mode & 0o077:
            raise LegalSourceMetadataError("metadata files must be regular and owner-only")


def _verify_metadata(path: Path, *, require_identity_path: bool) -> MetadataResult:
    raw_acquisition._reject_symlink(path, "metadata acquisition")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise LegalSourceMetadataError("metadata acquisition does not exist") from exc
    if not resolved.is_dir():
        raise LegalSourceMetadataError("metadata acquisition must be a directory")
    _verify_modes(resolved)
    files = {item.relative_to(resolved).as_posix() for item in resolved.rglob("*") if item.is_file()}
    if files != REQUIRED_FILES:
        raise LegalSourceMetadataError("metadata file inventory is invalid")
    checksums = _parse_checksums(resolved / "checksums.sha256")
    for relative, digest in checksums.items():
        if _sha256_file(resolved / relative) != digest:
            raise LegalSourceMetadataError(f"metadata checksum mismatch: {relative}")
    receipt = _load_json(resolved / "receipt.json")
    metadata = _load_json(resolved / "metadata.json")
    request = _load_json(resolved / "request.json")
    if set(receipt) != RECEIPT_KEYS or receipt.get("schema_version") != 1:
        raise LegalSourceMetadataError("metadata receipt has an invalid exact schema")
    if set(metadata) != METADATA_KEYS or metadata.get("schema_version") != 1:
        raise LegalSourceMetadataError("metadata output has an invalid exact schema")
    if (
        receipt.get("contract_version") != CONTRACT_VERSION
        or receipt.get("status") != "owner_authorized_metadata_only_development"
        or receipt.get("development_only") is not True
        or receipt.get("production_release_enabled") is not False
        or receipt.get("runtime_integration_enabled") is not False
        or receipt.get("source_body_persisted") is not False
        or receipt.get("source_body_may_enter_git") is not False
        or receipt.get("acquisition_mode") != "single_document_metadata_https"
        or receipt.get("http_status") != 200
        or receipt.get("content_type") != "text/html"
        or receipt.get("metadata_file") != "metadata.json"
        or receipt.get("request_file") != "request.json"
        or not isinstance(receipt.get("attempt_count"), int)
        or not 1 <= receipt["attempt_count"] <= raw_acquisition.MAX_ATTEMPTS
        or not isinstance(receipt.get("response_bytes"), int)
        or not 0 < receipt["response_bytes"] <= raw_acquisition.MAX_SOURCE_BYTES
    ):
        raise LegalSourceMetadataError("metadata receipt scope drifted")
    raw_acquisition._verify_timestamp(receipt.get("retrieved_at"))
    hash_fields = (
        "acquisition_id",
        "authorization_sha256",
        "metadata_sha256",
        "peer_certificate_sha256",
        "policy_sha256",
        "request_sha256",
        "response_sha256",
        "retrieval_policy_sha256",
    )
    if any(not SHA256_RE.fullmatch(str(receipt.get(field, ""))) for field in hash_fields):
        raise LegalSourceMetadataError("metadata receipt contains an invalid hash")
    if require_identity_path and (
        resolved.name != receipt["acquisition_id"] or resolved.parent.name != receipt.get("source_id")
    ):
        raise LegalSourceMetadataError("metadata path does not match its identity")
    if _sha256(_canonical_json(_identity(receipt))) != receipt["acquisition_id"]:
        raise LegalSourceMetadataError("metadata acquisition identity is invalid")
    if (resolved / "request.json").read_bytes() != _canonical_json(request):
        raise LegalSourceMetadataError("stored metadata request is not canonical")
    try:
        decision = intake_policy.evaluate(request)
        authorization, policy = intake_policy.load_controls()
    except intake_policy.IntakePolicyError as exc:
        raise LegalSourceMetadataError("stored metadata request is no longer allowed") from exc
    runtime_source_key = _runtime_source_key(policy, decision.source_id)
    redirects = receipt.get("redirects")
    if (
        not isinstance(redirects, list)
        or len(redirects) > raw_acquisition.MAX_REDIRECTS
        or any(not isinstance(item, str) for item in redirects)
        or (redirects and redirects[-1] != receipt.get("final_url"))
        or (not redirects and receipt.get("final_url") != receipt.get("requested_url"))
    ):
        raise LegalSourceMetadataError("metadata redirect lineage is invalid")
    for url in [receipt.get("requested_url"), *redirects, receipt.get("final_url")]:
        if not isinstance(url, str):
            raise LegalSourceMetadataError("metadata URL lineage is invalid")
        raw_acquisition._validate_retrieval_url(request, decision, url)
    if (
        receipt.get("authorization_id") != authorization.get("authorization_id")
        or receipt.get("policy_version") != policy.get("policy_version")
        or receipt.get("source_id") != decision.source_id
        or receipt.get("runtime_source_key") != runtime_source_key
        or receipt.get("content_class") != decision.content_class
        or receipt.get("authority_class") != decision.authority_class
        or receipt.get("requested_url") != decision.source_url
        or receipt.get("intended_uses") != list(decision.intended_uses)
        or receipt.get("authorization_sha256") != _sha256_file(intake_policy.AUTHORIZATION_PATH)
        or receipt.get("policy_sha256") != _sha256_file(intake_policy.POLICY_PATH)
        or receipt.get("retrieval_policy_sha256") != _sha256_file(intake_policy.RETRIEVAL_POLICY_PATH)
        or receipt.get("request_sha256") != _sha256_file(resolved / "request.json")
        or receipt.get("metadata_sha256") != _sha256_file(resolved / "metadata.json")
    ):
        raise LegalSourceMetadataError("metadata receipt differs from its controls")
    for field in ("title", "description", "language"):
        _safe_text(metadata.get(field), field, required=field == "title")
    for field in ("source_url", "canonical_url"):
        value = metadata.get(field)
        if not isinstance(value, str):
            raise LegalSourceMetadataError("metadata URL is invalid")
        raw_acquisition._validate_retrieval_url(request, decision, value)
    if (
        metadata.get("source_id") != decision.source_id
        or metadata.get("runtime_source_key") != runtime_source_key
        or metadata.get("source_url") != receipt.get("final_url")
        or metadata.get("response_sha256") != receipt.get("response_sha256")
    ):
        raise LegalSourceMetadataError("metadata output differs from its receipt")
    return _result(resolved, receipt, metadata)


def verify_metadata(path: Path) -> MetadataResult:
    return _verify_metadata(path, require_identity_path=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--request", type=Path, help="exact metadata intake request JSON")
    mode.add_argument("--verify", type=Path, help="protected metadata acquisition directory")
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    arguments = parser.parse_args()
    try:
        result = (
            verify_metadata(arguments.verify)
            if arguments.verify is not None
            else acquire_metadata(arguments.request, arguments.output_root)
        )
        print(json.dumps(asdict(result), default=str, ensure_ascii=True, sort_keys=True))
        return 0
    except (LegalSourceMetadataError, raw_acquisition.LegalSourceAcquisitionError, OSError, ValueError) as exc:
        print(f"[legal-source-metadata] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
