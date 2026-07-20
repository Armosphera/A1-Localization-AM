#!/usr/bin/env python3
"""Deterministic, citation-first legal corpus and retrieval engine for A1 Suite.

The module intentionally does not generate legal prose. It validates an
immutable corpus snapshot, builds a normalized SQLite read model, retrieves
eligible evidence, and refuses whenever freshness, authority, temporal status,
or source conflict controls are not satisfied. A language model may summarize
the returned evidence later, but it cannot bypass these controls.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import stat
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,127}\Z")
ACTIVE_STATUS = "active"
ALLOWED_STATUSES = frozenset({"active", "repealed", "superseded", "draft", "unknown", "source_index"})
ALLOWED_LANGUAGES = frozenset({"hy", "ru", "en", "mixed"})
ALLOWED_CORPUS_KINDS = frozenset({"synthetic_test", "controlled_development", "production"})
HIGH_RISK_TERMS = (
    "tax",
    "vat",
    "customs",
    "accounting",
    "penalty",
    "obligation",
    "հարկ",
    "աահ",
    "մաքս",
    "հաշվապահ",
    "տուգանք",
    "պարտավոր",
    "օրենս",
)
QUERY_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "for",
        "is",
        "of",
        "the",
        "to",
        "what",
        "which",
        "է",
        "են",
        "և",
        "համար",
        "ինչ",
        "որ",
        "որը",
        "ու",
    }
)


class CorpusContractError(ValueError):
    """The corpus cannot be trusted under the A1 legal-source contract."""


class SemanticRetriever(Protocol):
    @property
    def model_identity(self) -> dict[str, Any]: ...

    def retrieve(self, query: str, *, corpus_sha256: str, limit: int) -> list[dict[str, Any]]: ...


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CorpusContractError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _load_json(path: Path) -> Any:
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise CorpusContractError(f"required corpus file is unavailable: {path}") from exc
    if path.is_symlink() or not path.is_file() or info.st_size > 16 * 1024 * 1024:
        raise CorpusContractError(f"corpus file is unsafe or too large: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise CorpusContractError(f"corpus JSON is invalid: {path}") from exc


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CorpusContractError(message)


def _exact_keys(payload: dict[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(payload))
    extra = sorted(set(payload) - expected)
    _require(not missing and not extra, f"{label} keys differ: missing={missing}, extra={extra}")


def _iso_date(value: Any, label: str, *, optional: bool = False) -> str:
    if optional and value in {None, ""}:
        return ""
    _require(isinstance(value, str), f"{label} must be an ISO date")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise CorpusContractError(f"{label} must be an ISO date") from exc
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class SourcePolicy:
    source_key: str
    name: str
    authority: str
    source_type: str
    authority_class: str
    precedence: int
    allowed_hosts: list[str]
    allowed_path_prefixes: list[str]
    max_freshness_days: int
    can_support_answers: bool
    can_support_high_impact: bool
    content_capture_status: str
    redistribution_status: str


@dataclass(frozen=True)
class LegalDocument:
    id: str
    source_key: str
    title: str
    source_url: str
    source_type: str
    authority: str
    authority_class: str
    precedence: int
    status: str
    language: str
    retrieved_at: str
    status_checked_at: str
    effective_from: str
    effective_to: str
    act_number: str
    version_label: str
    citation_anchor: str
    text: str
    content_sha256: str
    tags: list[str]
    max_freshness_days: int
    can_support_answers: bool
    can_support_high_impact: bool
    conflict_group: str
    position_key: str
    conflict_resolved: bool


@dataclass(frozen=True)
class CorpusSnapshot:
    documents: list[LegalDocument]
    metadata: dict[str, Any]


def _load_policy_payload(payload: Any) -> tuple[dict[str, SourcePolicy], str]:
    _require(isinstance(payload, dict), "source policy must be an object")
    _exact_keys(payload, {"schema_version", "policy_id", "sources"}, "source policy")
    _require(payload["schema_version"] == 1, "source policy schema is unsupported")
    _require(isinstance(payload["policy_id"], str) and SAFE_ID_RE.fullmatch(payload["policy_id"]), "policy id is invalid")
    _require(isinstance(payload["sources"], list) and payload["sources"], "source policy must list sources")
    expected = {
        "source_key",
        "name",
        "authority",
        "source_type",
        "authority_class",
        "precedence",
        "allowed_hosts",
        "allowed_path_prefixes",
        "max_freshness_days",
        "can_support_answers",
        "can_support_high_impact",
        "content_capture_status",
        "redistribution_status",
    }
    sources: dict[str, SourcePolicy] = {}
    for index, raw in enumerate(payload["sources"]):
        _require(isinstance(raw, dict), f"source policy row {index} must be an object")
        _exact_keys(raw, expected, f"source policy row {index}")
        key = raw["source_key"]
        _require(isinstance(key, str) and SAFE_ID_RE.fullmatch(key), f"source policy row {index} key is invalid")
        _require(key not in sources, f"duplicate source policy key: {key}")
        _require(isinstance(raw["precedence"], int) and not isinstance(raw["precedence"], bool) and raw["precedence"] > 0, f"source {key} precedence is invalid")
        _require(isinstance(raw["max_freshness_days"], int) and 1 <= raw["max_freshness_days"] <= 366, f"source {key} freshness is invalid")
        for field in ("name", "authority", "source_type", "authority_class", "content_capture_status", "redistribution_status"):
            _require(isinstance(raw[field], str) and raw[field].strip(), f"source {key} {field} is invalid")
        for field in ("allowed_hosts", "allowed_path_prefixes"):
            _require(isinstance(raw[field], list) and raw[field], f"source {key} {field} must not be empty")
            _require(all(isinstance(item, str) and item.strip() for item in raw[field]), f"source {key} {field} is invalid")
        for field in ("can_support_answers", "can_support_high_impact"):
            _require(isinstance(raw[field], bool), f"source {key} {field} must be boolean")
        _require(not raw["can_support_high_impact"] or raw["can_support_answers"], f"source {key} high-impact policy is inconsistent")
        sources[key] = SourcePolicy(
            **{
                **raw,
                "allowed_hosts": sorted({str(host).lower() for host in raw["allowed_hosts"]}),
                "allowed_path_prefixes": sorted(set(raw["allowed_path_prefixes"])),
            }
        )
    return sources, _digest(payload)


def load_source_policy(path: Path) -> tuple[dict[str, SourcePolicy], str]:
    return _load_policy_payload(_load_json(path))


def _validate_source_url(source_url: str, policy: SourcePolicy) -> None:
    parsed = urlsplit(source_url)
    host = (parsed.hostname or "").lower()
    _require(parsed.scheme == "https" and not parsed.username and not parsed.password and parsed.port in {None, 443}, "source URL must use canonical HTTPS")
    _require(host in policy.allowed_hosts, f"source URL host is not allowed for {policy.source_key}")
    _require(any(parsed.path.startswith(prefix) for prefix in policy.allowed_path_prefixes), f"source URL path is not allowed for {policy.source_key}")
    _require(not parsed.fragment, "source URL fragments are not stable citation identities")


def _document_from_payload(payload: Any, policies: dict[str, SourcePolicy]) -> LegalDocument:
    _require(isinstance(payload, dict), "legal document must be an object")
    expected = {
        "schema_version",
        "id",
        "source_key",
        "title",
        "source_url",
        "status",
        "language",
        "retrieved_at",
        "status_checked_at",
        "effective_from",
        "effective_to",
        "act_number",
        "version_label",
        "citation_anchor",
        "text",
        "content_sha256",
        "tags",
        "conflict_group",
        "position_key",
        "conflict_resolved",
    }
    _exact_keys(payload, expected, "legal document")
    _require(payload["schema_version"] == 1, "legal document schema is unsupported")
    document_id = payload["id"]
    source_key = payload["source_key"]
    _require(isinstance(document_id, str) and SAFE_ID_RE.fullmatch(document_id), "legal document id is invalid")
    _require(isinstance(source_key, str) and source_key in policies, f"legal document {document_id} source is unregistered")
    policy = policies[source_key]
    _require(isinstance(payload["source_url"], str), f"legal document {document_id} source URL is invalid")
    _validate_source_url(payload["source_url"], policy)
    _require(payload["status"] in ALLOWED_STATUSES, f"legal document {document_id} status is unsupported")
    _require(payload["language"] in ALLOWED_LANGUAGES, f"legal document {document_id} language is unsupported")
    retrieved_at = _iso_date(payload["retrieved_at"], f"legal document {document_id} retrieved_at")
    status_checked_at = _iso_date(payload["status_checked_at"], f"legal document {document_id} status_checked_at")
    effective_from = _iso_date(payload["effective_from"], f"legal document {document_id} effective_from", optional=True)
    effective_to = _iso_date(payload["effective_to"], f"legal document {document_id} effective_to", optional=True)
    if effective_from and effective_to:
        _require(effective_from <= effective_to, f"legal document {document_id} effective dates are inverted")
    for field in ("title", "version_label", "citation_anchor", "text"):
        _require(isinstance(payload[field], str) and payload[field].strip(), f"legal document {document_id} {field} is invalid")
    _require(len(payload["text"].encode("utf-8")) <= 8 * 1024 * 1024, f"legal document {document_id} text is too large")
    _require(isinstance(payload["act_number"], str), f"legal document {document_id} act_number is invalid")
    _require(isinstance(payload["tags"], list) and payload["tags"], f"legal document {document_id} tags are invalid")
    _require(all(isinstance(tag, str) and tag.strip() for tag in payload["tags"]), f"legal document {document_id} tags are invalid")
    expected_content_hash = hashlib.sha256(payload["text"].encode("utf-8")).hexdigest()
    _require(payload["content_sha256"] == expected_content_hash, f"legal document {document_id} content hash differs")
    for field in ("conflict_group", "position_key"):
        _require(isinstance(payload[field], str), f"legal document {document_id} {field} is invalid")
    _require(isinstance(payload["conflict_resolved"], bool), f"legal document {document_id} conflict flag is invalid")
    _require(bool(payload["conflict_group"]) == bool(payload["position_key"]), f"legal document {document_id} conflict identity is incomplete")
    return LegalDocument(
        id=document_id,
        source_key=source_key,
        title=payload["title"].strip(),
        source_url=payload["source_url"],
        source_type=policy.source_type,
        authority=policy.authority,
        authority_class=policy.authority_class,
        precedence=policy.precedence,
        status=payload["status"],
        language=payload["language"],
        retrieved_at=retrieved_at,
        status_checked_at=status_checked_at,
        effective_from=effective_from,
        effective_to=effective_to,
        act_number=payload["act_number"],
        version_label=payload["version_label"],
        citation_anchor=payload["citation_anchor"],
        text=payload["text"],
        content_sha256=payload["content_sha256"],
        tags=sorted(set(payload["tags"])),
        max_freshness_days=policy.max_freshness_days,
        can_support_answers=policy.can_support_answers,
        can_support_high_impact=policy.can_support_high_impact,
        conflict_group=payload["conflict_group"],
        position_key=payload["position_key"],
        conflict_resolved=payload["conflict_resolved"],
    )


def _manifest_digest_basis(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": manifest["schema_version"],
        "corpus_id": manifest["corpus_id"],
        "corpus_kind": manifest["corpus_kind"],
        "as_of_date": manifest["as_of_date"],
        "generated_at": manifest["generated_at"],
        "source_policy_sha256": manifest["source_policy_sha256"],
        "production_approved": manifest["production_approved"],
        "documents": manifest["documents"],
    }


def build_manifest(
    *,
    policy_path: Path,
    documents_dir: Path,
    output: Path,
    corpus_id: str,
    corpus_kind: str,
    as_of_date: str,
    generated_at: str,
    production_approved: bool,
) -> dict[str, Any]:
    policies, policy_sha256 = load_source_policy(policy_path)
    _require(SAFE_ID_RE.fullmatch(corpus_id) is not None, "corpus id is invalid")
    _require(corpus_kind in ALLOWED_CORPUS_KINDS, "corpus kind is unsupported")
    _iso_date(as_of_date, "corpus as_of_date")
    _iso_date(generated_at, "corpus generated_at")
    _require(not production_approved or corpus_kind == "production", "only a production corpus may be approved")
    _require(documents_dir.is_dir() and not documents_dir.is_symlink(), "corpus documents directory is unsafe")
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for path in sorted(documents_dir.glob("*.json")):
        payload = _load_json(path)
        document = _document_from_payload(payload, policies)
        _require(document.id not in seen_ids, f"duplicate legal document id: {document.id}")
        seen_ids.add(document.id)
        relative = path.resolve().relative_to(output.parent.resolve()).as_posix()
        rows.append(
            {
                "document_id": document.id,
                "path": relative,
                "bytes": path.stat().st_size,
                "sha256": _sha256_file(path),
            }
        )
    _require(rows, "corpus documents directory is empty")
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "corpus_id": corpus_id,
        "corpus_kind": corpus_kind,
        "as_of_date": as_of_date,
        "generated_at": generated_at,
        "source_policy_sha256": policy_sha256,
        "production_approved": production_approved,
        "documents": rows,
        "corpus_sha256": "",
    }
    manifest["corpus_sha256"] = _digest(_manifest_digest_basis(manifest))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def load_corpus(manifest_path: Path, policy_path: Path) -> CorpusSnapshot:
    manifest = _load_json(manifest_path)
    _require(isinstance(manifest, dict), "corpus manifest must be an object")
    _exact_keys(
        manifest,
        {
            "schema_version",
            "corpus_id",
            "corpus_kind",
            "as_of_date",
            "generated_at",
            "source_policy_sha256",
            "production_approved",
            "documents",
            "corpus_sha256",
        },
        "corpus manifest",
    )
    _require(manifest["schema_version"] == 1, "corpus manifest schema is unsupported")
    _require(isinstance(manifest["corpus_id"], str) and SAFE_ID_RE.fullmatch(manifest["corpus_id"]), "corpus id is invalid")
    _require(manifest["corpus_kind"] in ALLOWED_CORPUS_KINDS, "corpus kind is unsupported")
    as_of_date = _iso_date(manifest["as_of_date"], "corpus as_of_date")
    _iso_date(manifest["generated_at"], "corpus generated_at")
    _require(isinstance(manifest["production_approved"], bool), "production approval flag must be boolean")
    _require(not manifest["production_approved"] or manifest["corpus_kind"] == "production", "production approval is inconsistent")
    _require(isinstance(manifest["corpus_sha256"], str) and SHA256_RE.fullmatch(manifest["corpus_sha256"]), "corpus hash is invalid")
    _require(manifest["corpus_sha256"] == _digest(_manifest_digest_basis(manifest)), "corpus manifest hash differs")
    policies, policy_sha256 = load_source_policy(policy_path)
    _require(manifest["source_policy_sha256"] == policy_sha256, "source policy hash differs from corpus manifest")
    _require(isinstance(manifest["documents"], list) and manifest["documents"], "corpus manifest has no documents")
    document_dir = manifest_path.parent / "documents"
    listed_paths: set[Path] = set()
    documents: list[LegalDocument] = []
    seen_ids: set[str] = set()
    for index, row in enumerate(manifest["documents"]):
        _require(isinstance(row, dict), f"corpus manifest document row {index} is invalid")
        _exact_keys(row, {"document_id", "path", "bytes", "sha256"}, f"corpus manifest document row {index}")
        _require(isinstance(row["document_id"], str) and SAFE_ID_RE.fullmatch(row["document_id"]), f"corpus manifest document row {index} id is invalid")
        _require(isinstance(row["path"], str) and row["path"], f"corpus manifest document row {index} path is invalid")
        relative = Path(row["path"])
        _require(not relative.is_absolute() and ".." not in relative.parts, f"corpus manifest document row {index} path is unsafe")
        path = (manifest_path.parent / relative).resolve()
        _require(path.parent == document_dir.resolve(), f"corpus manifest document row {index} must be in documents/")
        _require(path not in listed_paths, f"duplicate corpus document path: {relative}")
        listed_paths.add(path)
        _require(isinstance(row["bytes"], int) and not isinstance(row["bytes"], bool) and row["bytes"] > 0, f"corpus manifest document row {index} byte count is invalid")
        _require(isinstance(row["sha256"], str) and SHA256_RE.fullmatch(row["sha256"]), f"corpus manifest document row {index} hash is invalid")
        _require(path.stat().st_size == row["bytes"] and _sha256_file(path) == row["sha256"], f"corpus document differs from manifest: {relative}")
        document = _document_from_payload(_load_json(path), policies)
        _require(document.id == row["document_id"], f"corpus document identity differs: {relative}")
        _require(document.id not in seen_ids, f"duplicate corpus document id: {document.id}")
        seen_ids.add(document.id)
        _require(document.retrieved_at <= as_of_date and document.status_checked_at <= as_of_date, f"corpus document {document.id} contains future retrieval metadata")
        documents.append(document)
    actual_paths = {path.resolve() for path in document_dir.glob("*.json")}
    _require(actual_paths == listed_paths, "corpus documents directory contains an unlisted or missing JSON document")
    metadata = {
        "schema_version": 1,
        "corpus_id": manifest["corpus_id"],
        "corpus_kind": manifest["corpus_kind"],
        "corpus_sha256": manifest["corpus_sha256"],
        "source_policy_sha256": policy_sha256,
        "as_of_date": as_of_date,
        "generated_at": manifest["generated_at"],
        "production_approved": manifest["production_approved"],
        "document_count": len(documents),
    }
    return CorpusSnapshot(documents=documents, metadata=metadata)


def load_fixture(path: Path) -> list[LegalDocument]:
    payload = _load_json(path)
    _require(isinstance(payload, dict), "legal fixture must be an object")
    if set(payload) == {"schema_version", "manifest", "policy"}:
        _require(payload["schema_version"] == 1, "legal fixture schema is unsupported")
        _require(isinstance(payload["manifest"], str) and isinstance(payload["policy"], str), "legal fixture references are invalid")
        manifest = (path.parent / payload["manifest"]).resolve()
        policy = (path.parent / payload["policy"]).resolve()
        return load_corpus(manifest, policy).documents
    _exact_keys(payload, {"schema_version", "source_policy", "documents"}, "legal fixture")
    _require(payload["schema_version"] == 1, "legal fixture schema is unsupported")
    policies, _policy_hash = _load_policy_payload(payload["source_policy"])
    _require(isinstance(payload["documents"], list), "legal fixture documents must be a list")
    return [_document_from_payload(document, policies) for document in payload["documents"]]


def _default_metadata(docs: list[LegalDocument]) -> dict[str, Any]:
    material = [asdict(document) for document in sorted(docs, key=lambda item: item.id)]
    as_of_date = max((document.status_checked_at for document in docs), default=date.today().isoformat())
    return {
        "schema_version": 1,
        "corpus_id": "legacy-fixture-index",
        "corpus_kind": "synthetic_test",
        "corpus_sha256": _digest(material),
        "source_policy_sha256": _digest({"legacy_fixture": True}),
        "as_of_date": as_of_date,
        "generated_at": as_of_date,
        "production_approved": False,
        "document_count": len(docs),
    }


def _document_index_row(document: LegalDocument) -> tuple[Any, ...]:
    return (
        document.id,
        document.source_key,
        document.title,
        document.source_url,
        document.source_type,
        document.authority,
        document.authority_class,
        document.precedence,
        document.status,
        document.language,
        document.retrieved_at,
        document.status_checked_at,
        document.effective_from,
        document.effective_to,
        document.act_number,
        document.version_label,
        document.citation_anchor,
        document.text,
        document.content_sha256,
        json.dumps(document.tags, ensure_ascii=False, sort_keys=True),
        document.max_freshness_days,
        int(document.can_support_answers),
        int(document.can_support_high_impact),
        document.conflict_group,
        document.position_key,
        int(document.conflict_resolved),
    )


def _fts_index_row(document: LegalDocument) -> tuple[str, str, str, str]:
    return (document.id, document.title, document.text, " ".join(document.tags))


def _rows_digest(rows: Iterable[tuple[Any, ...]]) -> str:
    return _digest([list(row) for row in rows])


def create_index(db_path: Path, docs: Iterable[LegalDocument], metadata: dict[str, Any] | None = None) -> None:
    documents = sorted(docs, key=lambda item: item.id)
    index_metadata = dict(metadata or _default_metadata(documents))
    _require(isinstance(index_metadata.get("corpus_sha256"), str) and SHA256_RE.fullmatch(index_metadata["corpus_sha256"]), "index corpus hash is invalid")
    _require(index_metadata.get("document_count") == len(documents), "index document count differs from metadata")
    document_rows = [_document_index_row(document) for document in documents]
    fts_rows = [_fts_index_row(document) for document in documents]
    index_metadata["normalized_documents_sha256"] = _rows_digest(document_rows)
    index_metadata["fts_content_sha256"] = _rows_digest(fts_rows)
    db_path = db_path.expanduser()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.is_symlink():
        raise CorpusContractError("legal index target must not be a symlink")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{db_path.name}.", suffix=".tmp", dir=db_path.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with sqlite3.connect(temporary) as con:
            con.execute("PRAGMA journal_mode=DELETE")
            con.execute("PRAGMA synchronous=FULL")
            con.execute("CREATE TABLE legal_index_metadata (key TEXT PRIMARY KEY, value_json TEXT NOT NULL)")
            con.execute(
                """
                CREATE TABLE legal_documents (
                  id TEXT PRIMARY KEY,
                  source_key TEXT NOT NULL,
                  title TEXT NOT NULL,
                  source_url TEXT NOT NULL,
                  source_type TEXT NOT NULL,
                  authority TEXT NOT NULL,
                  authority_class TEXT NOT NULL,
                  precedence INTEGER NOT NULL,
                  status TEXT NOT NULL,
                  language TEXT NOT NULL,
                  retrieved_at TEXT NOT NULL,
                  status_checked_at TEXT NOT NULL,
                  effective_from TEXT NOT NULL,
                  effective_to TEXT NOT NULL,
                  act_number TEXT NOT NULL,
                  version_label TEXT NOT NULL,
                  citation_anchor TEXT NOT NULL,
                  text TEXT NOT NULL,
                  content_sha256 TEXT NOT NULL,
                  tags_json TEXT NOT NULL,
                  max_freshness_days INTEGER NOT NULL,
                  can_support_answers INTEGER NOT NULL,
                  can_support_high_impact INTEGER NOT NULL,
                  conflict_group TEXT NOT NULL,
                  position_key TEXT NOT NULL,
                  conflict_resolved INTEGER NOT NULL
                )
                """
            )
            con.execute("CREATE VIRTUAL TABLE legal_fts USING fts5(id UNINDEXED, title, text, tags)")
            for key, value in sorted(index_metadata.items()):
                con.execute("INSERT INTO legal_index_metadata VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False, sort_keys=True)))
            for document_row, fts_row in zip(document_rows, fts_rows, strict=True):
                con.execute(
                    "INSERT INTO legal_documents VALUES (" + ",".join("?" for _ in range(26)) + ")",
                    document_row,
                )
                con.execute("INSERT INTO legal_fts VALUES (?, ?, ?, ?)", fts_row)
            con.commit()
            integrity = con.execute("PRAGMA integrity_check").fetchone()
            _require(integrity == ("ok",), "legal index integrity check failed")
        os.chmod(temporary, 0o600)
        os.replace(temporary, db_path)
    finally:
        temporary.unlink(missing_ok=True)


def inspect_index(db_path: Path) -> dict[str, Any]:
    try:
        info = os.lstat(db_path)
    except OSError as exc:
        raise CorpusContractError("legal index is unavailable") from exc
    _require(
        not db_path.is_symlink()
        and db_path.is_file()
        and info.st_size > 0
        and stat.S_IMODE(info.st_mode) == 0o600,
        "legal index file is unsafe",
    )
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
            rows = con.execute("SELECT key, value_json FROM legal_index_metadata ORDER BY key").fetchall()
            documents = con.execute("SELECT * FROM legal_documents ORDER BY id").fetchall()
            fts_rows = con.execute("SELECT id, title, text, tags FROM legal_fts ORDER BY id").fetchall()
            integrity = con.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.Error as exc:
        raise CorpusContractError("legal index is invalid") from exc
    _require(integrity == ("ok",), "legal index integrity check failed")
    _require(rows, "legal index metadata is missing")
    try:
        metadata = {key: json.loads(value) for key, value in rows}
    except json.JSONDecodeError as exc:
        raise CorpusContractError("legal index metadata is invalid") from exc
    required = {
        "schema_version",
        "corpus_id",
        "corpus_kind",
        "corpus_sha256",
        "source_policy_sha256",
        "as_of_date",
        "production_approved",
        "document_count",
        "normalized_documents_sha256",
        "fts_content_sha256",
    }
    _require(required <= set(metadata), "legal index metadata is incomplete")
    _require(metadata["schema_version"] == 1, "legal index schema is unsupported")
    _require(isinstance(metadata["corpus_sha256"], str) and SHA256_RE.fullmatch(metadata["corpus_sha256"]), "legal index corpus hash is invalid")
    _require(
        isinstance(metadata["document_count"], int)
        and not isinstance(metadata["document_count"], bool)
        and metadata["document_count"] == len(documents) == len(fts_rows),
        "legal index document count differs",
    )
    _require(
        metadata["normalized_documents_sha256"] == _rows_digest(documents),
        "legal index normalized documents differ",
    )
    _require(metadata["fts_content_sha256"] == _rows_digest(fts_rows), "legal index search content differs")
    return metadata


def _risk_level(question: str, requested: str | None) -> str:
    if requested is not None:
        _require(requested in {"normal", "high"}, "legal risk level is unsupported")
        return requested
    lowered = question.casefold()
    return "high" if any(term in lowered for term in HIGH_RISK_TERMS) else "normal"


def _eligibility(row: Mapping[str, Any], *, as_of_date: date, risk_level: str) -> str:
    if row["status"] != ACTIVE_STATUS:
        return "source_status_not_active"
    effective_from = date.fromisoformat(row["effective_from"]) if row["effective_from"] else None
    effective_to = date.fromisoformat(row["effective_to"]) if row["effective_to"] else None
    if effective_from and effective_from > as_of_date:
        return "source_not_yet_effective"
    if effective_to and effective_to < as_of_date:
        return "source_no_longer_effective"
    checked = date.fromisoformat(row["status_checked_at"])
    freshness = (as_of_date - checked).days
    if freshness < 0:
        return "source_status_check_is_future_dated"
    if freshness > row["max_freshness_days"]:
        return "source_status_is_stale"
    if not row["can_support_answers"]:
        return "source_not_answer_eligible"
    if risk_level == "high" and not row["can_support_high_impact"]:
        return "source_authority_is_insufficient"
    return "eligible"


def _query_terms(query: str) -> list[str]:
    return [
        term.casefold()
        for term in re.split(r"[^\w\u0530-\u058f]+", query, flags=re.UNICODE)
        if len(term) > 1 and term.casefold() not in QUERY_STOP_WORDS
    ][:12]


def _lexical_query_rows(db_path: Path, query: str, *, maximum: int = 100) -> list[dict[str, Any]]:
    safe_terms = _query_terms(query)
    if not safe_terms:
        return []
    escaped = [term.replace('"', '""') for term in safe_terms[:12]]
    fts_query = " OR ".join(f'"{term}"' for term in escaped)
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as con:
            con.row_factory = sqlite3.Row
            rows = con.execute(
                """
                SELECT d.*, snippet(legal_fts, 2, '[', ']', '…', 48) AS snippet,
                       bm25(legal_fts) AS rank
                FROM legal_fts
                JOIN legal_documents d ON d.id = legal_fts.id
                WHERE legal_fts MATCH ?
                ORDER BY d.precedence ASC, rank ASC, d.id ASC
                LIMIT ?
                """,
                (fts_query, maximum),
            ).fetchall()
    except sqlite3.Error as exc:
        raise CorpusContractError("legal index query failed") from exc
    minimum_matches = 1 if len(safe_terms) <= 2 else 2
    filtered: list[dict[str, Any]] = []
    for row in rows:
        haystack = f"{row['title']} {row['text']} {row['tags_json']}".casefold()
        if sum(term in haystack for term in safe_terms) >= minimum_matches:
            materialized = dict(row)
            materialized["lexical_rank_position"] = len(filtered) + 1
            materialized["semantic_rank_position"] = None
            materialized["semantic_score"] = None
            materialized["retrieval_mode"] = "lexical"
            filtered.append(materialized)
    return filtered


def _semantic_snippet(text: str) -> str:
    words = text.split()
    return " ".join(words[:48]) + ("…" if len(words) > 48 else "")


def _semantic_query_rows(
    db_path: Path,
    query: str,
    *,
    corpus_sha256: str,
    retriever: SemanticRetriever,
    maximum: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    identity = retriever.model_identity
    _require(
        isinstance(identity, dict)
        and set(identity)
        == {
            "dimension",
            "minimum_cosine_score",
            "model_id",
            "model_lock_sha256",
            "model_revision",
            "query_normalizer",
        }
        and identity["model_id"] == "Metric-AI/armenian-text-embeddings-2-large"
        and identity["model_revision"] == "49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe"
        and identity["dimension"] == 1024
        and identity["minimum_cosine_score"] == 0.6
        and identity["query_normalizer"] == "transliterate-1.10.2-conservative-latin-armenian-v1"
        and isinstance(identity["model_lock_sha256"], str)
        and SHA256_RE.fullmatch(identity["model_lock_sha256"]) is not None,
        "semantic retriever identity is invalid",
    )
    hits = retriever.retrieve(query, corpus_sha256=corpus_sha256, limit=maximum)
    _require(isinstance(hits, list) and len(hits) <= maximum, "semantic result shape is invalid")
    seen: set[str] = set()
    ordered_ids: list[str] = []
    by_id: dict[str, dict[str, Any]] = {}
    for index, hit in enumerate(hits, start=1):
        _require(isinstance(hit, dict) and set(hit) == {"content_sha256", "document_id", "score"}, "semantic hit shape is invalid")
        document_id = hit["document_id"]
        score = hit["score"]
        _require(
            isinstance(document_id, str)
            and SAFE_ID_RE.fullmatch(document_id) is not None
            and document_id not in seen,
            "semantic hit document identity is invalid",
        )
        _require(
            isinstance(hit["content_sha256"], str) and SHA256_RE.fullmatch(hit["content_sha256"]) is not None,
            "semantic hit content identity is invalid",
        )
        _require(
            isinstance(score, (int, float))
            and not isinstance(score, bool)
            and math.isfinite(float(score))
            and identity["minimum_cosine_score"] <= float(score) <= 1.0001,
            "semantic hit score is invalid",
        )
        seen.add(document_id)
        ordered_ids.append(document_id)
        by_id[document_id] = {**hit, "semantic_rank_position": index}
    rows_by_id: dict[str, dict[str, Any]] = {}
    if ordered_ids:
        placeholders = ",".join("?" for _ in ordered_ids)
        try:
            with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as connection:
                connection.row_factory = sqlite3.Row
                rows = connection.execute(
                    f"SELECT * FROM legal_documents WHERE id IN ({placeholders}) ORDER BY id",  # noqa: S608
                    ordered_ids,
                ).fetchall()
        except sqlite3.Error as exc:
            raise CorpusContractError("semantic legal index query failed") from exc
        rows_by_id = {row["id"]: dict(row) for row in rows}
        _require(set(rows_by_id) == set(ordered_ids), "semantic retriever returned an unknown document")
    materialized: list[dict[str, Any]] = []
    for document_id in ordered_ids:
        row = rows_by_id[document_id]
        hit = by_id[document_id]
        _require(row["content_sha256"] == hit["content_sha256"], "semantic document content identity differs")
        row.update(
            {
                "lexical_rank_position": None,
                "rank": -float(hit["score"]),
                "retrieval_mode": "semantic",
                "semantic_rank_position": hit["semantic_rank_position"],
                "semantic_score": float(hit["score"]),
                "snippet": _semantic_snippet(row["text"]),
            }
        )
        materialized.append(row)
    return materialized, {
        "mode": "hybrid_ate2_lexical",
        "model_id": identity["model_id"],
        "model_lock_sha256": identity["model_lock_sha256"],
        "model_revision": identity["model_revision"],
        "minimum_cosine_score": identity["minimum_cosine_score"],
        "query_normalizer": identity["query_normalizer"],
        "semantic_used": True,
    }


def _query_rows(
    db_path: Path,
    query: str,
    *,
    corpus_sha256: str,
    semantic_retriever: SemanticRetriever | None = None,
    maximum: int = 100,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    lexical = _lexical_query_rows(db_path, query, maximum=maximum)
    if semantic_retriever is None:
        return lexical, {
            "mode": "lexical",
            "model_id": "",
            "model_lock_sha256": "",
            "model_revision": "",
            "semantic_used": False,
        }
    semantic, retrieval = _semantic_query_rows(
        db_path,
        query,
        corpus_sha256=corpus_sha256,
        retriever=semantic_retriever,
        maximum=maximum,
    )
    merged: dict[str, dict[str, Any]] = {}
    fusion: dict[str, float] = {}
    for rows, field in ((lexical, "lexical_rank_position"), (semantic, "semantic_rank_position")):
        for row in rows:
            position = row[field]
            fusion[row["id"]] = fusion.get(row["id"], 0.0) + 1.0 / (60.0 + float(position))
            existing = merged.get(row["id"])
            if existing is None:
                merged[row["id"]] = dict(row)
            else:
                if field == "semantic_rank_position":
                    existing["semantic_rank_position"] = row["semantic_rank_position"]
                    existing["semantic_score"] = row["semantic_score"]
                existing["retrieval_mode"] = "hybrid"
    for document_id, row in merged.items():
        row["rank"] = -fusion[document_id]
    ordered = sorted(merged.values(), key=lambda row: (row["precedence"], row["rank"], row["id"]))
    return ordered[:maximum], retrieval


def _public_hit(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "source_key": row["source_key"],
        "title": row["title"],
        "source_url": row["source_url"],
        "source_type": row["source_type"],
        "authority": row["authority"],
        "authority_class": row["authority_class"],
        "status": row["status"],
        "status_checked_at": row["status_checked_at"],
        "effective_from": row["effective_from"],
        "effective_to": row["effective_to"],
        "act_number": row["act_number"],
        "version_label": row["version_label"],
        "citation_anchor": row["citation_anchor"],
        "content_sha256": row["content_sha256"],
        "snippet": row["snippet"],
        "rank": row["rank"],
        "retrieval_mode": row["retrieval_mode"],
        "semantic_score": row["semantic_score"],
        "conflict_group": row["conflict_group"],
        "position_key": row["position_key"],
        "conflict_resolved": bool(row["conflict_resolved"]),
    }


def search(
    db_path: Path,
    query: str,
    limit: int = 5,
    *,
    as_of_date: str | None = None,
    risk_level: str | None = None,
    semantic_retriever: SemanticRetriever | None = None,
) -> list[dict[str, Any]]:
    _require(isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= 20, "legal search limit is invalid")
    metadata = inspect_index(db_path)
    effective_date = date.fromisoformat(_iso_date(as_of_date or metadata["as_of_date"], "answer as_of_date"))
    risk = _risk_level(query, risk_level)
    rows, _retrieval = _query_rows(
        db_path,
        query,
        corpus_sha256=metadata["corpus_sha256"],
        semantic_retriever=semantic_retriever,
    )
    return [_public_hit(row) for row in rows if _eligibility(row, as_of_date=effective_date, risk_level=risk) == "eligible"][:limit]


def _refusal(
    *,
    reason_code: str,
    as_of_date: str,
    corpus_sha256: str,
    risk_level: str,
    retrieval: dict[str, Any],
) -> dict[str, Any]:
    return {
        "refusal": True,
        "reason_code": reason_code,
        "conclusion": "Հուսալի պատասխան ձևավորելու համար գործող և բավարար հեղինակություն ունեցող աղբյուր չի գտնվել։",
        "basis": [],
        "citations": [],
        "as_of_date": as_of_date,
        "corpus_sha256": corpus_sha256,
        "risk_level": risk_level,
        "retrieval": retrieval,
        "disclaimer": "Սա իրավաբանական խորհրդատվություն չէ։ Գործելուց առաջ ստուգեք պաշտոնական աղբյուրը և մասնագիտական եզրակացությունը։",
    }


def answer(
    db_path: Path,
    question: str,
    *,
    as_of_date: str | None = None,
    risk_level: str | None = None,
    semantic_retriever: SemanticRetriever | None = None,
) -> dict[str, Any]:
    _require(isinstance(question, str) and question.strip(), "legal question is empty")
    metadata = inspect_index(db_path)
    answer_date = _iso_date(as_of_date or metadata["as_of_date"], "answer as_of_date")
    effective_date = date.fromisoformat(answer_date)
    risk = _risk_level(question, risk_level)
    rows, retrieval = _query_rows(
        db_path,
        question,
        corpus_sha256=metadata["corpus_sha256"],
        semantic_retriever=semantic_retriever,
    )
    if not rows:
        return _refusal(
            reason_code="no_matching_source",
            as_of_date=answer_date,
            corpus_sha256=metadata["corpus_sha256"],
            risk_level=risk,
            retrieval=retrieval,
        )
    eligible: list[dict[str, Any]] = []
    rejected_reasons: list[str] = []
    for row in rows:
        reason = _eligibility(row, as_of_date=effective_date, risk_level=risk)
        if reason == "eligible":
            eligible.append(row)
        else:
            rejected_reasons.append(reason)
    if not eligible:
        reason = rejected_reasons[0] if len(set(rejected_reasons)) == 1 else "no_current_authoritative_source"
        return _refusal(
            reason_code=reason,
            as_of_date=answer_date,
            corpus_sha256=metadata["corpus_sha256"],
            risk_level=risk,
            retrieval=retrieval,
        )
    conflict_positions: dict[str, set[str]] = {}
    unresolved_groups: set[str] = set()
    for row in eligible:
        group = row["conflict_group"]
        if group:
            conflict_positions.setdefault(group, set()).add(row["position_key"])
            if not row["conflict_resolved"]:
                unresolved_groups.add(group)
    if any(len(positions) > 1 and group in unresolved_groups for group, positions in conflict_positions.items()):
        return _refusal(
            reason_code="unresolved_source_conflict",
            as_of_date=answer_date,
            corpus_sha256=metadata["corpus_sha256"],
            risk_level=risk,
            retrieval=retrieval,
        )
    hits = [_public_hit(row) for row in eligible[:5]]
    return {
        "refusal": False,
        "reason_code": "grounded_retrieval",
        "conclusion": "Գտնվել են գործող և հղումներով հաստատված աղբյուրներ։ Արդյունքը պահանջում է մասնագիտական մեկնաբանություն մինչև կիրառումը։",
        "basis": [hit["snippet"] for hit in hits],
        "citations": [
            {
                "document_id": hit["id"],
                "source_key": hit["source_key"],
                "title": hit["title"],
                "source_url": hit["source_url"],
                "authority": hit["authority"],
                "authority_class": hit["authority_class"],
                "status": hit["status"],
                "status_checked_at": hit["status_checked_at"],
                "effective_from": hit["effective_from"],
                "effective_to": hit["effective_to"],
                "act_number": hit["act_number"],
                "version_label": hit["version_label"],
                "citation_anchor": hit["citation_anchor"],
                "content_sha256": hit["content_sha256"],
            }
            for hit in hits
        ],
        "as_of_date": answer_date,
        "corpus_sha256": metadata["corpus_sha256"],
        "risk_level": risk,
        "retrieval": retrieval,
        "disclaimer": "Սա իրավաբանական խորհրդատվություն չէ։ Գործելուց առաջ ստուգեք պաշտոնական աղբյուրը և մասնագիտական եզրակացությունը։",
    }


def evaluate(
    db_path: Path,
    cases_path: Path,
    *,
    semantic_retriever: SemanticRetriever | None = None,
) -> dict[str, Any]:
    payload = _load_json(cases_path)
    _require(isinstance(payload, dict), "legal evaluation pack must be an object")
    _exact_keys(payload, {"schema_version", "evaluation_id", "corpus_sha256", "as_of_date", "cases"}, "legal evaluation pack")
    _require(payload["schema_version"] == 1, "legal evaluation schema is unsupported")
    metadata = inspect_index(db_path)
    _require(payload["corpus_sha256"] == metadata["corpus_sha256"], "legal evaluation corpus hash differs")
    _iso_date(payload["as_of_date"], "legal evaluation as_of_date")
    _require(isinstance(payload["cases"], list) and payload["cases"], "legal evaluation has no cases")
    results: list[dict[str, Any]] = []
    expected_keys = {
        "id",
        "question",
        "risk_level",
        "expected_refusal",
        "expected_reason_code",
        "required_document_ids",
        "required_source_keys",
        "forbidden_source_keys",
    }
    for index, case in enumerate(payload["cases"]):
        _require(isinstance(case, dict), f"legal evaluation case {index} is invalid")
        _exact_keys(case, expected_keys, f"legal evaluation case {index}")
        _require(isinstance(case["id"], str) and SAFE_ID_RE.fullmatch(case["id"]), f"legal evaluation case {index} id is invalid")
        _require(isinstance(case["question"], str) and case["question"].strip(), f"legal evaluation case {case['id']} question is invalid")
        _require(isinstance(case["expected_refusal"], bool), f"legal evaluation case {case['id']} refusal is invalid")
        for field in ("required_document_ids", "required_source_keys", "forbidden_source_keys"):
            _require(isinstance(case[field], list) and all(isinstance(item, str) for item in case[field]), f"legal evaluation case {case['id']} {field} is invalid")
        result = answer(
            db_path,
            case["question"],
            as_of_date=payload["as_of_date"],
            risk_level=case["risk_level"],
            semantic_retriever=semantic_retriever,
        )
        citations = result["citations"]
        document_ids = {citation["document_id"] for citation in citations}
        source_keys = {citation["source_key"] for citation in citations}
        checks = {
            "refusal": result["refusal"] is case["expected_refusal"],
            "reason_code": not case["expected_reason_code"] or result["reason_code"] == case["expected_reason_code"],
            "required_documents": set(case["required_document_ids"]) <= document_ids,
            "required_sources": set(case["required_source_keys"]) <= source_keys,
            "forbidden_sources": not (set(case["forbidden_source_keys"]) & source_keys),
            "citation_completeness": result["refusal"] or all(citation.get("content_sha256") and citation.get("citation_anchor") for citation in citations),
        }
        results.append({"id": case["id"], "passed": all(checks.values()), "checks": checks, "reason_code": result["reason_code"]})
    passed = sum(1 for result in results if result["passed"])
    return {
        "schema_version": 1,
        "evaluation_id": payload["evaluation_id"],
        "corpus_sha256": metadata["corpus_sha256"],
        "as_of_date": payload["as_of_date"],
        "case_count": len(results),
        "passed_count": passed,
        "failed_count": len(results) - passed,
        "pass_rate": passed / len(results),
        "status": "PASS_SYNTHETIC_CONTRACT_EVALUATION" if passed == len(results) else "HOLD_LEGAL_EVALUATION_FAILURE",
        "production_approval_effect": "none",
        "results": results,
    }


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A1 Legal RAG corpus and retrieval engine")
    sub = parser.add_subparsers(dest="cmd", required=True)
    manifest_parser = sub.add_parser("manifest")
    manifest_parser.add_argument("--policy", required=True)
    manifest_parser.add_argument("--documents-dir", required=True)
    manifest_parser.add_argument("--output", required=True)
    manifest_parser.add_argument("--corpus-id", required=True)
    manifest_parser.add_argument("--corpus-kind", choices=sorted(ALLOWED_CORPUS_KINDS), required=True)
    manifest_parser.add_argument("--as-of-date", required=True)
    manifest_parser.add_argument("--generated-at", required=True)
    manifest_parser.add_argument("--production-approved", action="store_true")
    validate_parser = sub.add_parser("validate-corpus")
    validate_parser.add_argument("--manifest", required=True)
    validate_parser.add_argument("--policy", required=True)
    index_parser = sub.add_parser("index")
    source = index_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--fixture")
    source.add_argument("--manifest")
    index_parser.add_argument("--policy")
    index_parser.add_argument("--db", required=True)
    search_parser = sub.add_parser("search")
    search_parser.add_argument("--db", required=True)
    search_parser.add_argument("--query", required=True)
    search_parser.add_argument("--as-of-date")
    search_parser.add_argument("--risk-level", choices=("normal", "high"))
    answer_parser = sub.add_parser("answer")
    answer_parser.add_argument("--db", required=True)
    answer_parser.add_argument("--question", required=True)
    answer_parser.add_argument("--as-of-date")
    answer_parser.add_argument("--risk-level", choices=("normal", "high"))
    evaluate_parser = sub.add_parser("evaluate")
    evaluate_parser.add_argument("--db", required=True)
    evaluate_parser.add_argument("--cases", required=True)
    evaluate_parser.add_argument("--output")
    args = parser.parse_args(argv)
    if args.cmd == "manifest":
        result = build_manifest(
            policy_path=Path(args.policy),
            documents_dir=Path(args.documents_dir),
            output=Path(args.output),
            corpus_id=args.corpus_id,
            corpus_kind=args.corpus_kind,
            as_of_date=args.as_of_date,
            generated_at=args.generated_at,
            production_approved=args.production_approved,
        )
    elif args.cmd == "validate-corpus":
        snapshot = load_corpus(Path(args.manifest), Path(args.policy))
        result = {"status": "PASS_LEGAL_CORPUS_CONTRACT", **snapshot.metadata}
    elif args.cmd == "index":
        if args.manifest:
            if not args.policy:
                parser.error("--policy is required with --manifest")
            snapshot = load_corpus(Path(args.manifest), Path(args.policy))
            create_index(Path(args.db), snapshot.documents, snapshot.metadata)
            result = {
                "ok": True,
                "db": args.db,
                "index_sha256": _sha256_file(Path(args.db)),
                **snapshot.metadata,
            }
        else:
            create_index(Path(args.db), load_fixture(Path(args.fixture)))
            result = {"ok": True, "db": args.db, "index_sha256": _sha256_file(Path(args.db))}
    elif args.cmd == "search":
        result = {"hits": search(Path(args.db), args.query, as_of_date=args.as_of_date, risk_level=args.risk_level)}
    elif args.cmd == "answer":
        result = answer(Path(args.db), args.question, as_of_date=args.as_of_date, risk_level=args.risk_level)
    else:
        result = evaluate(Path(args.db), Path(args.cases))
        if args.output:
            _write_json(Path(args.output), result)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result.get("status") != "HOLD_LEGAL_EVALUATION_FAILURE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
