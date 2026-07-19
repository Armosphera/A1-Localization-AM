#!/usr/bin/env python3
"""Build and verify protected, deterministic Armenian legal-corpus snapshots."""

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
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import legal_source_intake_policy as intake_policy  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_corpus"
MAX_SOURCE_BYTES = 50 * 1024 * 1024
MAX_TEXT_BYTES = 25 * 1024 * 1024
MAX_PASSAGE_CHARS = 1_200
SYNTHETIC_MARKER = "ՍԻՆԹԵՏԻԿ ԹԵՍՏԱՅԻՆ ՆՅՈՒԹ"
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CHECKSUM_LINE = re.compile(r"^([0-9a-f]{64})  ([a-zA-Z0-9._/-]+)$")
SPEC_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "corpus_id",
        "corpus_version",
        "created_at",
        "synthetic_only",
        "development_only",
        "production_release_enabled",
        "documents",
    }
)
DOCUMENT_SPEC_KEYS = frozenset(
    {
        "document_id",
        "request_file",
        "source_file",
        "extracted_text_file",
        "source_media_type",
        "title",
        "official_identifier",
        "language",
        "jurisdiction",
        "publication_date",
        "effective_from",
        "effective_to",
        "supersedes_document_id",
        "extraction",
    }
)
EXTRACTION_KEYS = frozenset(
    {
        "method",
        "tool",
        "version",
        "performed_at",
        "reviewed_by",
        "review_status",
    }
)
MANIFEST_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "snapshot_id",
        "corpus_id",
        "corpus_version",
        "created_at",
        "synthetic_only",
        "development_only",
        "production_release_enabled",
        "runtime_integration_enabled",
        "source_body_may_enter_git",
        "contains_external_source_text",
        "authorization_id",
        "authorization_sha256",
        "policy_version",
        "policy_sha256",
        "document_count",
        "source_count",
        "passage_count",
        "documents",
        "objects",
        "lineage",
    }
)
DOCUMENT_RECORD_KEYS = frozenset(
    {
        "document_id",
        "file",
        "sha256",
        "bytes",
        "source_id",
        "content_class",
        "authority_class",
        "source_url",
        "source_media_type",
        "title",
        "official_identifier",
        "language",
        "jurisdiction",
        "publication_date",
        "effective_from",
        "effective_to",
        "supersedes_document_id",
        "intake_request_sha256",
        "source_object",
        "source_sha256",
        "source_bytes",
        "text_object",
        "text_sha256",
        "text_bytes",
        "passage_count",
        "extraction",
    }
)
DOCUMENT_PAYLOAD_KEYS = frozenset(
    {
        "schema_version",
        "contract_version",
        "synthetic_only",
        "development_only",
        "production_release_enabled",
        "document_id",
        "source_id",
        "content_class",
        "authority_class",
        "source_url",
        "source_media_type",
        "title",
        "official_identifier",
        "language",
        "jurisdiction",
        "publication_date",
        "effective_from",
        "effective_to",
        "supersedes_document_id",
        "intake_request",
        "intake_request_sha256",
        "intake_decision",
        "source_object",
        "source_sha256",
        "source_bytes",
        "text_object",
        "text_sha256",
        "text_bytes",
        "extraction",
        "passages",
    }
)
OBJECT_RECORD_KEYS = frozenset({"kind", "path", "sha256", "bytes"})
PASSAGE_KEYS = frozenset({"passage_id", "ordinal", "sha256", "chars", "text"})
MEDIA_TYPES = frozenset({"application/pdf", "application/xml", "text/html", "text/plain"})
LANGUAGES = frozenset({"en", "hy", "ru"})
REVIEW_STATUSES = frozenset({"human_verified", "machine_extracted_unreviewed", "synthetic"})


class CorpusSnapshotError(RuntimeError):
    """The corpus snapshot input or stored evidence is unsafe or malformed."""


@dataclass(frozen=True)
class SnapshotResult:
    path: Path
    snapshot_id: str
    manifest_sha256: str
    document_count: int
    passage_count: int


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise CorpusSnapshotError("JSON contains a duplicate key")
        value[key] = item
    return value


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CorpusSnapshotError(f"could not load {path.name}") from exc
    if not isinstance(value, dict):
        raise CorpusSnapshotError(f"{path.name} must contain one JSON object")
    return value


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("ascii")


def _json_value(value: Any) -> Any:
    return json.loads(_canonical_json(value))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _reject_symlink_chain(path: Path, label: str) -> None:
    if path.is_symlink():
        raise CorpusSnapshotError(f"{label} cannot be a symbolic link")


def _input_path(spec_path: Path, value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or len(value) > 4096 or "\x00" in value:
        raise CorpusSnapshotError(f"{label} path is invalid")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = spec_path.parent / candidate
    _reject_symlink_chain(candidate, label)
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise CorpusSnapshotError(f"{label} does not exist") from exc
    try:
        mode = resolved.stat().st_mode
    except OSError as exc:
        raise CorpusSnapshotError(f"{label} cannot be inspected") from exc
    if not stat.S_ISREG(mode):
        raise CorpusSnapshotError(f"{label} must be a regular file")
    return resolved


def _read_limited(path: Path, maximum: int, label: str) -> bytes:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise CorpusSnapshotError(f"{label} cannot be inspected") from exc
    if size <= 0 or size > maximum:
        raise CorpusSnapshotError(f"{label} size is outside the allowed boundary")
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise CorpusSnapshotError(f"{label} cannot be read") from exc
    if len(data) != size:
        raise CorpusSnapshotError(f"{label} changed while it was read")
    return data


def _protected_location(path: Path, synthetic_only: bool, label: str) -> None:
    if synthetic_only:
        return
    repository = ROOT.resolve()
    private = (ROOT / "private").resolve()
    resolved = path.resolve()
    if _inside(resolved, repository) and not _inside(resolved, private):
        raise CorpusSnapshotError(f"non-synthetic {label} must stay outside Git or under private/")


def _protected_output_root(path: Path, synthetic_only: bool) -> Path:
    candidate = path.expanduser()
    _reject_symlink_chain(candidate, "output root")
    resolved = candidate.resolve(strict=False)
    _protected_location(resolved, synthetic_only, "output root")
    try:
        if resolved.exists():
            if not resolved.is_dir():
                raise CorpusSnapshotError("output root must be a directory")
            if resolved.stat().st_mode & 0o077:
                raise CorpusSnapshotError("existing output root must deny group and world access")
        else:
            resolved.mkdir(parents=True, mode=0o700)
        os.chmod(resolved, 0o700)
    except OSError as exc:
        raise CorpusSnapshotError("output root cannot be protected") from exc
    return resolved


def _safe_text(value: Any, label: str, maximum: int = 500) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise CorpusSnapshotError(f"{label} is invalid")
    if any(unicodedata.category(character) == "Cc" for character in value):
        raise CorpusSnapshotError(f"{label} contains a control character")
    return unicodedata.normalize("NFC", value.strip())


def _safe_timestamp(value: Any, label: str) -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise CorpusSnapshotError(f"{label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CorpusSnapshotError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CorpusSnapshotError(f"{label} requires a timezone")
    return value


def _safe_date(value: Any, label: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise CorpusSnapshotError(f"{label} is invalid")
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        raise CorpusSnapshotError(f"{label} is invalid") from exc
    return value


def _normalize_text(data: bytes) -> bytes:
    try:
        value = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CorpusSnapshotError("extracted text must be strict UTF-8") from exc
    value = unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    for character in value:
        if unicodedata.category(character) == "Cc" and character not in {"\n", "\t"}:
            raise CorpusSnapshotError("extracted text contains a prohibited control character")
    paragraphs = []
    for paragraph in re.split(r"\n[ \t]*\n+", value):
        normalized = re.sub(r"[ \t\n]+", " ", paragraph).strip()
        if normalized:
            paragraphs.append(normalized)
    if not paragraphs:
        raise CorpusSnapshotError("extracted text is empty after normalization")
    return ("\n\n".join(paragraphs) + "\n").encode("utf-8")


def _split_long_paragraph(paragraph: str) -> list[str]:
    words = paragraph.split(" ")
    chunks: list[str] = []
    current = ""
    for word in words:
        while len(word) > MAX_PASSAGE_CHARS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(word[:MAX_PASSAGE_CHARS])
            word = word[MAX_PASSAGE_CHARS:]
        candidate = word if not current else f"{current} {word}"
        if len(candidate) <= MAX_PASSAGE_CHARS:
            current = candidate
        else:
            chunks.append(current)
            current = word
    if current:
        chunks.append(current)
    return chunks


def chunk_text(normalized: bytes) -> tuple[str, ...]:
    value = normalized.decode("utf-8").rstrip("\n")
    chunks = []
    for paragraph in value.split("\n\n"):
        chunks.extend(
            [paragraph] if len(paragraph) <= MAX_PASSAGE_CHARS else _split_long_paragraph(paragraph)
        )
    if not chunks or any(not chunk or len(chunk) > MAX_PASSAGE_CHARS for chunk in chunks):
        raise CorpusSnapshotError("passage chunking failed")
    return tuple(chunks)


def _validate_extraction(value: Any, synthetic_only: bool) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) != EXTRACTION_KEYS:
        raise CorpusSnapshotError("extraction metadata has an invalid exact schema")
    result = {
        "method": _safe_text(value.get("method"), "extraction method", 128),
        "tool": _safe_text(value.get("tool"), "extraction tool", 128),
        "version": _safe_text(value.get("version"), "extraction version", 128),
        "performed_at": _safe_timestamp(value.get("performed_at"), "extraction timestamp"),
        "reviewed_by": _safe_text(value.get("reviewed_by"), "extraction reviewer", 256),
        "review_status": value.get("review_status"),
    }
    if result["review_status"] not in REVIEW_STATUSES:
        raise CorpusSnapshotError("extraction review status is invalid")
    if synthetic_only is not (result["review_status"] == "synthetic"):
        raise CorpusSnapshotError("synthetic status must match the corpus scope")
    return result


def _validate_spec(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != SPEC_KEYS:
        raise CorpusSnapshotError("corpus spec has an invalid exact schema")
    if value.get("schema_version") != 1 or value.get("contract_version") != CONTRACT_VERSION:
        raise CorpusSnapshotError("corpus spec version is unsupported")
    if not SAFE_ID.fullmatch(str(value.get("corpus_id", ""))) or not SAFE_ID.fullmatch(
        str(value.get("corpus_version", ""))
    ):
        raise CorpusSnapshotError("corpus identity is invalid")
    if (
        type(value.get("synthetic_only")) is not bool
        or value.get("development_only") is not True
        or value.get("production_release_enabled") is not False
    ):
        raise CorpusSnapshotError("corpus spec must remain development-only and production-disabled")
    _safe_timestamp(value.get("created_at"), "corpus creation timestamp")
    documents = value.get("documents")
    if not isinstance(documents, list) or not documents or not all(isinstance(item, dict) for item in documents):
        raise CorpusSnapshotError("corpus spec requires document objects")
    seen = set()
    normalized_documents = []
    for document in documents:
        if set(document) != DOCUMENT_SPEC_KEYS:
            raise CorpusSnapshotError("document spec has an invalid exact schema")
        document_id = document.get("document_id")
        if not isinstance(document_id, str) or not SAFE_ID.fullmatch(document_id) or document_id in seen:
            raise CorpusSnapshotError("document identity is invalid or duplicated")
        seen.add(document_id)
        language = document.get("language")
        media_type = document.get("source_media_type")
        jurisdiction = document.get("jurisdiction")
        supersedes = document.get("supersedes_document_id")
        if language not in LANGUAGES or media_type not in MEDIA_TYPES or jurisdiction != "AM":
            raise CorpusSnapshotError("document language, jurisdiction, or media type is unsupported")
        if supersedes is not None and (not isinstance(supersedes, str) or not SAFE_ID.fullmatch(supersedes)):
            raise CorpusSnapshotError("superseded document identity is invalid")
        normalized = dict(document)
        normalized.update(
            {
                "title": _safe_text(document.get("title"), "document title"),
                "official_identifier": _safe_text(
                    document.get("official_identifier"), "official identifier", 256
                ),
                "publication_date": _safe_date(document.get("publication_date"), "publication date"),
                "effective_from": _safe_date(document.get("effective_from"), "effective-from date"),
                "effective_to": _safe_date(
                    document.get("effective_to"), "effective-to date", optional=True
                ),
                "extraction": _validate_extraction(document.get("extraction"), value["synthetic_only"]),
            }
        )
        if normalized["effective_to"] is not None and normalized["effective_to"] < normalized["effective_from"]:
            raise CorpusSnapshotError("document effective period is reversed")
        normalized_documents.append(normalized)
    _validate_lineage(normalized_documents)
    result = dict(value)
    result["documents"] = sorted(normalized_documents, key=lambda item: item["document_id"])
    return result


def _validate_lineage(documents: list[dict[str, Any]]) -> None:
    by_id = {document["document_id"]: document for document in documents}
    for document in documents:
        previous_id = document.get("supersedes_document_id")
        if previous_id is None:
            continue
        if previous_id == document["document_id"] or previous_id not in by_id:
            raise CorpusSnapshotError("supersession must reference another document in the snapshot")
        previous = by_id[previous_id]
        if previous.get("effective_to") is None or previous["effective_to"] >= document["effective_from"]:
            raise CorpusSnapshotError("supersession requires a closed, non-overlapping prior effective period")
        if previous["publication_date"] > document["publication_date"]:
            raise CorpusSnapshotError("supersession publication order is invalid")
        for key in ("jurisdiction", "language", "source_id"):
            if key in previous and previous.get(key) != document.get(key):
                raise CorpusSnapshotError(f"supersession cannot cross document {key}")
    for start in by_id:
        seen = set()
        current: str | None = start
        while current is not None:
            if current in seen:
                raise CorpusSnapshotError("supersession lineage contains a cycle")
            seen.add(current)
            current = by_id[current].get("supersedes_document_id")


def _write_protected(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    try:
        with path.open("xb") as handle:
            handle.write(data)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise CorpusSnapshotError(f"could not write protected snapshot file {path.name}") from exc


def _object(stage: Path, records: dict[str, dict[str, Any]], kind: str, suffix: str, data: bytes) -> dict[str, Any]:
    digest = _sha256(data)
    relative = f"objects/{digest}.{suffix}"
    record = {"kind": kind, "path": relative, "sha256": digest, "bytes": len(data)}
    existing = records.get(relative)
    if existing is not None and existing != record:
        raise CorpusSnapshotError("content-addressed object collision")
    if existing is None:
        _write_protected(stage / relative, data)
        records[relative] = record
    return record


def _decision_value(decision: intake_policy.IntakeDecision) -> dict[str, Any]:
    return _json_value(asdict(decision))


def build_snapshot(spec_path: Path, output_root: Path = DEFAULT_OUTPUT_ROOT) -> SnapshotResult:
    spec_candidate = spec_path.expanduser()
    if not spec_candidate.is_absolute():
        spec_candidate = Path.cwd() / spec_candidate
    _reject_symlink_chain(spec_candidate, "corpus spec")
    try:
        spec_path = spec_candidate.resolve(strict=True)
    except OSError as exc:
        raise CorpusSnapshotError("corpus spec does not exist") from exc
    if not stat.S_ISREG(spec_path.stat().st_mode):
        raise CorpusSnapshotError("corpus spec must be a regular file")
    spec = _validate_spec(_load_json(spec_path))
    synthetic_only = spec["synthetic_only"]
    _protected_location(spec_path, synthetic_only, "corpus spec")
    destination_root = _protected_output_root(output_root, synthetic_only)
    authorization, policy = intake_policy.load_controls()
    authorization_sha256 = _sha256_file(intake_policy.AUTHORIZATION_PATH)
    policy_sha256 = _sha256_file(intake_policy.POLICY_PATH)
    stage = Path(tempfile.mkdtemp(prefix=".c2-build-", dir=destination_root))
    os.chmod(stage, 0o700)
    try:
        object_records: dict[str, dict[str, Any]] = {}
        document_records = []
        source_urls = set()
        passage_total = 0
        for document in spec["documents"]:
            request_path = _input_path(spec_path, document["request_file"], "intake request")
            source_path = _input_path(spec_path, document["source_file"], "source file")
            text_path = _input_path(spec_path, document["extracted_text_file"], "extracted text file")
            _protected_location(source_path, synthetic_only, "source file")
            _protected_location(text_path, synthetic_only, "extracted text file")
            request = _load_json(request_path)
            try:
                decision = intake_policy.evaluate(request)
            except intake_policy.IntakePolicyError as exc:
                raise CorpusSnapshotError(f"intake request denied for {document['document_id']}: {exc}") from exc
            if request.get("contains_verbatim_source_text") is not True or not {
                "local_immutable_storage",
                "retrieval",
            }.issubset(set(request.get("intended_uses", []))):
                raise CorpusSnapshotError("C2 body intake requires approved storage and retrieval uses")
            source_data = _read_limited(source_path, MAX_SOURCE_BYTES, "source file")
            extracted_data = _read_limited(text_path, MAX_TEXT_BYTES, "extracted text file")
            normalized_text = _normalize_text(extracted_data)
            passages = chunk_text(normalized_text)
            if synthetic_only:
                if document["source_media_type"] != "text/plain" or _normalize_text(source_data) != normalized_text:
                    raise CorpusSnapshotError("synthetic original and extracted text must be the same marked fixture")
                if any(not passage.startswith(SYNTHETIC_MARKER) for passage in passages):
                    raise CorpusSnapshotError("synthetic corpus passages require the explicit A1 marker")
            source_object = _object(stage, object_records, "source_original", "source", source_data)
            text_object = _object(stage, object_records, "normalized_utf8_text", "txt", normalized_text)
            request_bytes = _canonical_json(request)
            intake_digest = _sha256(request_bytes)
            passage_values = []
            for ordinal, text in enumerate(passages, start=1):
                passage_values.append(
                    {
                        "passage_id": f"{document['document_id']}.p{ordinal:04d}",
                        "ordinal": ordinal,
                        "sha256": _sha256(text.encode("utf-8")),
                        "chars": len(text),
                        "text": text,
                    }
                )
            payload = {
                "schema_version": 1,
                "contract_version": CONTRACT_VERSION,
                "synthetic_only": synthetic_only,
                "development_only": True,
                "production_release_enabled": False,
                "document_id": document["document_id"],
                "source_id": decision.source_id,
                "content_class": decision.content_class,
                "authority_class": decision.authority_class,
                "source_url": decision.source_url,
                "source_media_type": document["source_media_type"],
                "title": document["title"],
                "official_identifier": document["official_identifier"],
                "language": document["language"],
                "jurisdiction": document["jurisdiction"],
                "publication_date": document["publication_date"],
                "effective_from": document["effective_from"],
                "effective_to": document["effective_to"],
                "supersedes_document_id": document["supersedes_document_id"],
                "intake_request": request,
                "intake_request_sha256": intake_digest,
                "intake_decision": _decision_value(decision),
                "source_object": source_object["path"],
                "source_sha256": source_object["sha256"],
                "source_bytes": source_object["bytes"],
                "text_object": text_object["path"],
                "text_sha256": text_object["sha256"],
                "text_bytes": text_object["bytes"],
                "extraction": document["extraction"],
                "passages": passage_values,
            }
            payload_bytes = _canonical_json(payload)
            relative = f"documents/{document['document_id']}.json"
            _write_protected(stage / relative, payload_bytes)
            record = {
                key: payload[key]
                for key in DOCUMENT_RECORD_KEYS
                if key in payload and key not in {"file", "sha256", "bytes", "passage_count"}
            }
            record.update(
                {
                    "file": relative,
                    "sha256": _sha256(payload_bytes),
                    "bytes": len(payload_bytes),
                    "passage_count": len(passages),
                }
            )
            document_records.append(record)
            source_urls.add(decision.source_url)
            passage_total += len(passages)
        lineage = [
            {
                "document_id": document["document_id"],
                "supersedes_document_id": document["supersedes_document_id"],
            }
            for document in spec["documents"]
        ]
        manifest_base = {
            "schema_version": 1,
            "contract_version": CONTRACT_VERSION,
            "corpus_id": spec["corpus_id"],
            "corpus_version": spec["corpus_version"],
            "created_at": spec["created_at"],
            "synthetic_only": synthetic_only,
            "development_only": True,
            "production_release_enabled": False,
            "runtime_integration_enabled": False,
            "source_body_may_enter_git": False,
            "contains_external_source_text": not synthetic_only,
            "authorization_id": authorization["authorization_id"],
            "authorization_sha256": authorization_sha256,
            "policy_version": policy["policy_version"],
            "policy_sha256": policy_sha256,
            "document_count": len(document_records),
            "source_count": len(source_urls),
            "passage_count": passage_total,
            "documents": sorted(document_records, key=lambda item: item["document_id"]),
            "objects": sorted(object_records.values(), key=lambda item: item["path"]),
            "lineage": sorted(lineage, key=lambda item: item["document_id"]),
        }
        snapshot_id = _sha256(_canonical_json(manifest_base))
        manifest = {**manifest_base, "snapshot_id": snapshot_id}
        manifest_bytes = _canonical_json(manifest)
        _write_protected(stage / "manifest.json", manifest_bytes)
        checksums = []
        for path in sorted((item for item in stage.rglob("*") if item.is_file()), key=lambda item: item.as_posix()):
            relative = path.relative_to(stage).as_posix()
            checksums.append(f"{_sha256_file(path)}  {relative}")
        _write_protected(stage / "checksums.sha256", ("\n".join(checksums) + "\n").encode("ascii"))
        verify_snapshot(stage)
        target = destination_root / f"{spec['corpus_id']}-{spec['corpus_version']}-{snapshot_id[:12]}"
        _reject_symlink_chain(target, "snapshot target")
        if target.exists():
            existing = verify_snapshot(target)
            if (
                existing.snapshot_id != snapshot_id
                or (target / "manifest.json").read_bytes() != manifest_bytes
                or (target / "checksums.sha256").read_bytes() != (stage / "checksums.sha256").read_bytes()
            ):
                raise CorpusSnapshotError("existing snapshot target does not match the deterministic build")
            return existing
        stage.rename(target)
        return verify_snapshot(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def _parse_checksums(path: Path) -> dict[str, str]:
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise CorpusSnapshotError("snapshot checksums cannot be read") from exc
    values: dict[str, str] = {}
    for line in lines:
        match = CHECKSUM_LINE.fullmatch(line)
        if match is None:
            raise CorpusSnapshotError("snapshot checksum line is invalid")
        digest, relative = match.groups()
        pure = PurePosixPath(relative)
        if pure.is_absolute() or ".." in pure.parts or relative in values or "\\" in relative:
            raise CorpusSnapshotError("snapshot checksum path is invalid or duplicated")
        values[relative] = digest
    if not values or "manifest.json" not in values or "checksums.sha256" in values:
        raise CorpusSnapshotError("snapshot checksum inventory is incomplete")
    return values


def _snapshot_file(snapshot: Path, value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or "\\" in value:
        raise CorpusSnapshotError(f"{label} path is invalid")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts or pure.as_posix() != value:
        raise CorpusSnapshotError(f"{label} path is invalid")
    path = snapshot.joinpath(*pure.parts)
    if not path.is_file() or path.is_symlink():
        raise CorpusSnapshotError(f"{label} must identify a regular snapshot file")
    return path


def _verify_modes(snapshot: Path) -> None:
    for path in [snapshot, *snapshot.rglob("*")]:
        if path.is_symlink():
            raise CorpusSnapshotError("snapshot cannot contain symbolic links")
        try:
            mode = path.stat().st_mode
        except OSError as exc:
            raise CorpusSnapshotError("snapshot path cannot be inspected") from exc
        if path.is_dir():
            if mode & 0o077:
                raise CorpusSnapshotError("snapshot directories must deny group and world access")
        elif not stat.S_ISREG(mode) or mode & 0o077:
            raise CorpusSnapshotError("snapshot files must be regular and owner-only")


def _verify_document(
    snapshot: Path,
    manifest: dict[str, Any],
    record: dict[str, Any],
    objects: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if not isinstance(record, dict) or set(record) != DOCUMENT_RECORD_KEYS:
        raise CorpusSnapshotError("manifest document record has an invalid exact schema")
    if (
        not isinstance(record.get("document_id"), str)
        or not SAFE_ID.fullmatch(record["document_id"])
        or record.get("file") != f"documents/{record['document_id']}.json"
        or not SHA256_RE.fullmatch(str(record.get("sha256", "")))
        or not isinstance(record.get("bytes"), int)
        or record["bytes"] <= 0
    ):
        raise CorpusSnapshotError("manifest document identity is invalid")
    path = _snapshot_file(snapshot, record["file"], "document payload")
    if _sha256_file(path) != record["sha256"] or path.stat().st_size != record["bytes"]:
        raise CorpusSnapshotError("document payload identity does not match the manifest")
    payload = _load_json(path)
    if set(payload) != DOCUMENT_PAYLOAD_KEYS or payload.get("schema_version") != 1:
        raise CorpusSnapshotError("document payload has an invalid exact schema")
    if (
        payload.get("contract_version") != CONTRACT_VERSION
        or payload.get("synthetic_only") is not manifest["synthetic_only"]
        or payload.get("development_only") is not True
        or payload.get("production_release_enabled") is not False
    ):
        raise CorpusSnapshotError("document payload scope drifted")
    if (
        payload.get("language") not in LANGUAGES
        or payload.get("jurisdiction") != "AM"
        or payload.get("source_media_type") not in MEDIA_TYPES
        or _safe_date(payload.get("publication_date"), "publication date") is None
        or _safe_date(payload.get("effective_from"), "effective-from date") is None
    ):
        raise CorpusSnapshotError("document locale or date metadata is invalid")
    effective_to = _safe_date(payload.get("effective_to"), "effective-to date", optional=True)
    if effective_to is not None and effective_to < payload["effective_from"]:
        raise CorpusSnapshotError("document effective period is reversed")
    if _validate_extraction(payload.get("extraction"), manifest["synthetic_only"]) != payload.get("extraction"):
        raise CorpusSnapshotError("document extraction metadata is not canonical")
    for key in DOCUMENT_RECORD_KEYS - {"file", "sha256", "bytes", "passage_count"}:
        if payload.get(key) != record.get(key):
            raise CorpusSnapshotError(f"document metadata does not match the manifest: {key}")
    request = payload.get("intake_request")
    if _sha256(_canonical_json(request)) != payload.get("intake_request_sha256"):
        raise CorpusSnapshotError("document intake request hash does not match")
    try:
        decision = intake_policy.evaluate(request)
    except intake_policy.IntakePolicyError as exc:
        raise CorpusSnapshotError("stored intake request is no longer valid under the locked policy") from exc
    if _decision_value(decision) != payload.get("intake_decision"):
        raise CorpusSnapshotError("stored intake decision does not match policy evaluation")
    source_object = objects.get(payload.get("source_object"))
    text_object = objects.get(payload.get("text_object"))
    if (
        source_object is None
        or source_object.get("kind") != "source_original"
        or source_object.get("sha256") != payload.get("source_sha256")
        or source_object.get("bytes") != payload.get("source_bytes")
        or text_object is None
        or text_object.get("kind") != "normalized_utf8_text"
        or text_object.get("sha256") != payload.get("text_sha256")
        or text_object.get("bytes") != payload.get("text_bytes")
    ):
        raise CorpusSnapshotError("document objects do not match the content-addressed inventory")
    normalized = (snapshot / text_object["path"]).read_bytes()
    if _normalize_text(normalized) != normalized:
        raise CorpusSnapshotError("stored extracted text is not canonical")
    expected_chunks = chunk_text(normalized)
    if manifest["synthetic_only"] and any(not passage.startswith(SYNTHETIC_MARKER) for passage in expected_chunks):
        raise CorpusSnapshotError("synthetic snapshot passages require the explicit A1 marker")
    passages = payload.get("passages")
    if not isinstance(passages, list) or len(passages) != len(expected_chunks):
        raise CorpusSnapshotError("document passage inventory does not match")
    for ordinal, (passage, expected_text) in enumerate(zip(passages, expected_chunks, strict=True), start=1):
        if not isinstance(passage, dict) or set(passage) != PASSAGE_KEYS:
            raise CorpusSnapshotError("document passage has an invalid exact schema")
        if (
            passage.get("passage_id") != f"{payload['document_id']}.p{ordinal:04d}"
            or passage.get("ordinal") != ordinal
            or passage.get("text") != expected_text
            or passage.get("chars") != len(expected_text)
            or passage.get("sha256") != _sha256(expected_text.encode("utf-8"))
        ):
            raise CorpusSnapshotError("document passage identity does not match")
    if record.get("passage_count") != len(passages):
        raise CorpusSnapshotError("document passage count does not match")
    return payload


def verify_snapshot(snapshot: Path) -> SnapshotResult:
    _reject_symlink_chain(snapshot, "snapshot")
    try:
        resolved = snapshot.resolve(strict=True)
    except OSError as exc:
        raise CorpusSnapshotError("snapshot does not exist") from exc
    if not resolved.is_dir():
        raise CorpusSnapshotError("snapshot must be a directory")
    _verify_modes(resolved)
    manifest = _load_json(resolved / "manifest.json")
    if set(manifest) != MANIFEST_KEYS or manifest.get("schema_version") != 1:
        raise CorpusSnapshotError("snapshot manifest has an invalid exact schema")
    if (
        manifest.get("contract_version") != CONTRACT_VERSION
        or manifest.get("development_only") is not True
        or manifest.get("production_release_enabled") is not False
        or manifest.get("runtime_integration_enabled") is not False
        or manifest.get("source_body_may_enter_git") is not False
        or manifest.get("contains_external_source_text") is not (not manifest.get("synthetic_only"))
        or type(manifest.get("synthetic_only")) is not bool
    ):
        raise CorpusSnapshotError("snapshot manifest scope drifted")
    if (
        not SAFE_ID.fullmatch(str(manifest.get("corpus_id", "")))
        or not SAFE_ID.fullmatch(str(manifest.get("corpus_version", "")))
        or _safe_timestamp(manifest.get("created_at"), "corpus creation timestamp") != manifest.get("created_at")
    ):
        raise CorpusSnapshotError("snapshot corpus identity is invalid")
    _protected_location(resolved, manifest["synthetic_only"], "snapshot")
    snapshot_id = manifest.get("snapshot_id")
    base = dict(manifest)
    base.pop("snapshot_id")
    if not isinstance(snapshot_id, str) or not SHA256_RE.fullmatch(snapshot_id) or _sha256(
        _canonical_json(base)
    ) != snapshot_id:
        raise CorpusSnapshotError("snapshot identifier does not match the manifest")
    authorization, policy = intake_policy.load_controls()
    if (
        manifest.get("authorization_id") != authorization["authorization_id"]
        or manifest.get("authorization_sha256") != _sha256_file(intake_policy.AUTHORIZATION_PATH)
        or manifest.get("policy_version") != policy["policy_version"]
        or manifest.get("policy_sha256") != _sha256_file(intake_policy.POLICY_PATH)
    ):
        raise CorpusSnapshotError("snapshot policy provenance does not match the locked controls")
    checksums = _parse_checksums(resolved / "checksums.sha256")
    actual_files = {
        path.relative_to(resolved).as_posix() for path in resolved.rglob("*") if path.is_file()
    }
    if actual_files != set(checksums) | {"checksums.sha256"}:
        raise CorpusSnapshotError("snapshot file inventory does not match the checksum manifest")
    for relative, digest in checksums.items():
        if _sha256_file(resolved / relative) != digest:
            raise CorpusSnapshotError(f"snapshot checksum mismatch: {relative}")
    object_records = manifest.get("objects")
    if not isinstance(object_records, list) or not object_records:
        raise CorpusSnapshotError("snapshot object inventory is invalid")
    objects: dict[str, dict[str, Any]] = {}
    for record in object_records:
        expected_suffix = ".txt" if record.get("kind") == "normalized_utf8_text" else ".source"
        if (
            not isinstance(record, dict)
            or set(record) != OBJECT_RECORD_KEYS
            or record.get("kind") not in {"normalized_utf8_text", "source_original"}
            or not SHA256_RE.fullmatch(str(record.get("sha256", "")))
            or not isinstance(record.get("bytes"), int)
            or record["bytes"] <= 0
            or record.get("path") in objects
            or not str(record.get("path", "")).startswith("objects/")
            or not str(record.get("path", "")).endswith(expected_suffix)
        ):
            raise CorpusSnapshotError("snapshot object record is invalid")
        object_path = _snapshot_file(resolved, record["path"], "snapshot object")
        if _sha256_file(object_path) != record["sha256"] or object_path.stat().st_size != record["bytes"]:
            raise CorpusSnapshotError("snapshot object identity does not match")
        objects[record["path"]] = record
    if object_records != sorted(object_records, key=lambda item: item["path"]):
        raise CorpusSnapshotError("snapshot object inventory is not canonical")
    records = manifest.get("documents")
    if (
        not isinstance(records, list)
        or not records
        or manifest.get("document_count") != len(records)
        or len({record.get("document_id") for record in records if isinstance(record, dict)}) != len(records)
    ):
        raise CorpusSnapshotError("snapshot document inventory is invalid")
    if records != sorted(records, key=lambda item: item["document_id"]):
        raise CorpusSnapshotError("snapshot document inventory is not canonical")
    payloads = [_verify_document(resolved, manifest, record, objects) for record in records]
    _validate_lineage(payloads)
    expected_lineage = sorted(
        [
            {
                "document_id": payload["document_id"],
                "supersedes_document_id": payload["supersedes_document_id"],
            }
            for payload in payloads
        ],
        key=lambda item: item["document_id"],
    )
    if manifest.get("lineage") != expected_lineage:
        raise CorpusSnapshotError("snapshot lineage index does not match")
    passage_count = sum(record["passage_count"] for record in records)
    if manifest.get("passage_count") != passage_count:
        raise CorpusSnapshotError("snapshot aggregate passage count does not match")
    if manifest.get("source_count") != len({record["source_url"] for record in records}):
        raise CorpusSnapshotError("snapshot aggregate source count does not match")
    manifest_bytes = (resolved / "manifest.json").read_bytes()
    if _canonical_json(manifest) != manifest_bytes:
        raise CorpusSnapshotError("snapshot manifest is not canonical JSON")
    return SnapshotResult(
        path=resolved,
        snapshot_id=snapshot_id,
        manifest_sha256=_sha256(manifest_bytes),
        document_count=len(records),
        passage_count=passage_count,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="build one protected deterministic snapshot")
    build.add_argument("--spec", type=Path, required=True)
    build.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    verify = commands.add_parser("verify", help="verify one existing protected snapshot")
    verify.add_argument("--snapshot", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        result = (
            build_snapshot(arguments.spec, arguments.output_root)
            if arguments.command == "build"
            else verify_snapshot(arguments.snapshot)
        )
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "snapshot_id": result.snapshot_id,
                    "manifest_sha256": result.manifest_sha256,
                    "document_count": result.document_count,
                    "passage_count": result.passage_count,
                    "path": str(result.path),
                    "development_only": True,
                    "production_release_enabled": False,
                },
                sort_keys=True,
            )
        )
        return 0
    except (CorpusSnapshotError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"[copilot-c2] DENY {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
