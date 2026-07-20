#!/usr/bin/env python3
"""Build and verify a protected article-aware legal RAG development corpus."""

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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.engine import legal_rag_engine  # noqa: E402
from scripts import legal_corpus_snapshot  # noqa: E402

CONTRACT_VERSION = "0.1.0-dev"
DEFAULT_OUTPUT_ROOT = ROOT / "private" / "legal_rag_domain"
SAFE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,127}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
ARTICLE_RE = re.compile(r"^\s*\N{SCALES}?\s*Հոդված\s+([0-9]+(?:[.\u2024][0-9]+)*)[.\u2024]?\s*$")
CHECKSUM_RE = re.compile(r"([0-9a-f]{64})  ([a-zA-Z0-9._/-]+)\Z")
SPEC_KEYS = {
    "schema_version",
    "contract_version",
    "corpus_id",
    "created_at",
    "as_of_date",
    "development_only",
    "production_approved",
    "runtime_integration_enabled",
    "source_body_may_enter_git",
    "source_snapshot",
    "source_policy",
    "max_fragment_chars",
    "documents",
}
DOCUMENT_SPEC_KEYS = {
    "source_document_id",
    "source_key",
    "extraction_receipt",
    "extraction_receipt_sha256",
    "act_number",
    "version_label",
    "source_status",
    "tags",
    "pending_controls",
}
RECEIPT_KEYS = {
    "schema_version",
    "contract_version",
    "bundle_id",
    "status",
    "created_at",
    "as_of_date",
    "corpus_id",
    "corpus_kind",
    "development_only",
    "production_approved",
    "runtime_integration_enabled",
    "source_body_may_enter_git",
    "contains_external_source_text",
    "spec_sha256",
    "source_snapshot_id",
    "source_snapshot_manifest_sha256",
    "source_snapshot_document_count",
    "source_snapshot_passage_count",
    "source_policy_sha256",
    "manifest_sha256",
    "runtime_corpus_sha256",
    "runtime_document_count",
    "article_count",
    "article_identity_sha256",
    "document_records_sha256",
    "source_documents",
    "pending_controls",
    "checksums_sha256",
    "production_approval_effect",
}


class DomainCorpusError(RuntimeError):
    """The source snapshot or article-aware runtime bundle is not trustworthy."""


@dataclass(frozen=True)
class DomainCorpusResult:
    path: Path
    bundle_id: str
    manifest_sha256: str
    document_count: int
    article_count: int


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DomainCorpusError("JSON contains a duplicate key")
        result[key] = value
    return result


def _load_json(path: Path, *, maximum: int = 64 * 1024 * 1024) -> dict[str, Any]:
    try:
        info = os.lstat(path)
        raw = path.read_bytes()
    except OSError as exc:
        raise DomainCorpusError(f"could not load {path.name}") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or not 0 < len(raw) <= maximum:
        raise DomainCorpusError(f"{path.name} is unsafe or too large")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DomainCorpusError(f"{path.name} is invalid JSON") from exc
    if not isinstance(value, dict):
        raise DomainCorpusError(f"{path.name} must contain one object")
    return value


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise DomainCorpusError(f"could not hash {path.name}") from exc
    return digest.hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise DomainCorpusError(message)


def _exact_keys(value: dict[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    _require(not missing and not extra, f"{label} fields differ: missing={missing}, extra={extra}")


def _iso_date(value: Any, label: str) -> str:
    _require(isinstance(value, str), f"{label} must be an ISO date")
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        raise DomainCorpusError(f"{label} must be an ISO date") from exc
    return value


def _iso_timestamp(value: Any, label: str) -> str:
    _require(isinstance(value, str) and len(value) <= 64, f"{label} must be a timestamp")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DomainCorpusError(f"{label} must be a timestamp") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{label} requires a timezone")
    return value


def _absolute_without_symlinks(path: Path, label: str) -> Path:
    absolute = path.expanduser().absolute()
    try:
        info = os.lstat(absolute)
    except FileNotFoundError:
        return absolute
    except OSError as exc:
        raise DomainCorpusError(f"{label} path cannot be inspected") from exc
    _require(not stat.S_ISLNK(info.st_mode), f"{label} path cannot contain symbolic links")
    return absolute


def _safe_path(spec_path: Path, value: Any, label: str) -> Path:
    _require(isinstance(value, str) and value and len(value) <= 4096 and "\x00" not in value, f"{label} is invalid")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = spec_path.parent / candidate
    candidate = _absolute_without_symlinks(candidate, label)
    try:
        resolved = candidate.resolve(strict=True)
        mode = os.lstat(resolved).st_mode
    except OSError as exc:
        raise DomainCorpusError(f"{label} is unavailable") from exc
    _require(not stat.S_ISLNK(mode), f"{label} cannot be a symbolic link")
    return resolved


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _protected_private_file(path: Path, *, synthetic_only: bool, label: str) -> None:
    info = os.lstat(path)
    _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), f"{label} must be a regular file")
    if synthetic_only:
        _require(stat.S_IMODE(info.st_mode) & 0o022 == 0, f"{label} is writable by group or world")
        return
    _require(_inside(path, ROOT / "private"), f"non-synthetic {label} must stay under private/")
    _require(stat.S_IMODE(info.st_mode) == 0o600, f"non-synthetic {label} must use mode 0600")


def _protected_root(path: Path, *, synthetic_only: bool) -> Path:
    candidate = _absolute_without_symlinks(path, "output root").resolve(strict=False)
    if not synthetic_only:
        _require(_inside(candidate, ROOT / "private"), "non-synthetic output must stay under private/")
    try:
        candidate.mkdir(parents=True, exist_ok=True, mode=0o700)
        info = os.lstat(candidate)
        _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), "output root is unsafe")
        os.chmod(candidate, 0o700)
    except OSError as exc:
        raise DomainCorpusError("output root cannot be protected") from exc
    return candidate


def _load_spec(path: Path) -> tuple[dict[str, Any], str]:
    value = _load_json(path)
    _exact_keys(value, SPEC_KEYS, "domain corpus spec")
    _require(value["schema_version"] == 1 and value["contract_version"] == CONTRACT_VERSION, "domain corpus spec version differs")
    _require(isinstance(value["corpus_id"], str) and SAFE_ID_RE.fullmatch(value["corpus_id"]) is not None, "domain corpus id is invalid")
    _iso_timestamp(value["created_at"], "domain corpus created_at")
    _iso_date(value["as_of_date"], "domain corpus as_of_date")
    _require(
        value["development_only"] is True
        and value["production_approved"] is False
        and value["runtime_integration_enabled"] is False
        and value["source_body_may_enter_git"] is False,
        "domain corpus must remain development-only, production-disabled, and outside runtime",
    )
    _require(type(value["max_fragment_chars"]) is int and 256 <= value["max_fragment_chars"] <= 2_000, "fragment limit is invalid")
    documents = value["documents"]
    _require(isinstance(documents, list) and documents, "domain corpus spec requires documents")
    seen: set[str] = set()
    for index, document in enumerate(documents):
        _require(isinstance(document, dict), f"domain document {index} must be an object")
        _exact_keys(document, DOCUMENT_SPEC_KEYS, f"domain document {index}")
        source_id = document["source_document_id"]
        _require(isinstance(source_id, str) and SAFE_ID_RE.fullmatch(source_id) is not None and source_id not in seen, f"domain document {index} id is invalid or duplicated")
        seen.add(source_id)
        _require(isinstance(document["source_key"], str) and SAFE_ID_RE.fullmatch(document["source_key"]) is not None, f"domain document {source_id} source key is invalid")
        _require(isinstance(document["extraction_receipt_sha256"], str) and SHA256_RE.fullmatch(document["extraction_receipt_sha256"]) is not None, f"domain document {source_id} receipt hash is invalid")
        for field in ("act_number", "version_label"):
            _require(isinstance(document[field], str) and document[field].strip(), f"domain document {source_id} {field} is invalid")
        _require(document["source_status"] in legal_rag_engine.ALLOWED_STATUSES, f"domain document {source_id} status is invalid")
        for field in ("tags", "pending_controls"):
            _require(isinstance(document[field], list) and all(isinstance(item, str) and item.strip() for item in document[field]), f"domain document {source_id} {field} is invalid")
        _require(len(set(document["tags"])) == len(document["tags"]), f"domain document {source_id} tags are duplicated")
        _require(len(set(document["pending_controls"])) == len(document["pending_controls"]), f"domain document {source_id} controls are duplicated")
    return value, _sha256_file(path)


def _normalize_article(value: str) -> str:
    return value.replace("\u2024", ".")


def _article_id(text: str) -> str | None:
    match = ARTICLE_RE.fullmatch(unicodedata.normalize("NFC", text))
    return _normalize_article(match.group(1)) if match else None


def _split_text(text: str, maximum: int) -> list[str]:
    if len(text) <= maximum:
        return [text]
    words = text.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        while len(word) > maximum:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(word[:maximum])
            word = word[maximum:]
        candidate = word if not current else f"{current} {word}"
        if len(candidate) <= maximum:
            current = candidate
        else:
            chunks.append(current)
            current = word
    if current:
        chunks.append(current)
    _require(chunks and all(0 < len(item) <= maximum for item in chunks), "fragment splitting failed")
    return chunks


def _group_fragments(passages: list[dict[str, Any]], maximum: int) -> tuple[list[dict[str, Any]], list[str]]:
    current_article = "intro"
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    current_items: list[tuple[str, str]] = []
    article_ids: list[str] = []
    for passage in passages:
        _require(isinstance(passage, dict) and set(passage) == {"passage_id", "ordinal", "sha256", "chars", "text"}, "source passage fields differ")
        text = passage["text"]
        _require(isinstance(text, str) and text and hashlib.sha256(text.encode()).hexdigest() == passage["sha256"], "source passage hash differs")
        next_article = _article_id(text)
        if next_article is not None:
            if current_items:
                groups.append((current_article, current_items))
            current_article = next_article
            article_ids.append(next_article)
            current_items = []
        current_items.append((passage["passage_id"], text))
    if current_items:
        groups.append((current_article, current_items))
    _require(groups and len(article_ids) == len(set(article_ids)), "article headings are empty or duplicated")
    fragments: list[dict[str, Any]] = []
    for article, items in groups:
        fragment_texts: list[str] = []
        passage_ids: list[str] = []
        for passage_id, text in items:
            for part in _split_text(text, maximum):
                candidate = part if not fragment_texts else "\n\n".join([*fragment_texts, part])
                if len(candidate) <= maximum:
                    fragment_texts.append(part)
                    if passage_id not in passage_ids:
                        passage_ids.append(passage_id)
                else:
                    fragments.append({"article": article, "text": "\n\n".join(fragment_texts), "passage_ids": passage_ids})
                    fragment_texts = [part]
                    passage_ids = [passage_id]
        if fragment_texts:
            fragments.append({"article": article, "text": "\n\n".join(fragment_texts), "passage_ids": passage_ids})
    _require(fragments and all(0 < len(item["text"]) <= maximum for item in fragments), "article fragment grouping failed")
    return fragments, article_ids


def _receipt_articles(receipt: dict[str, Any], *, synthetic_only: bool) -> list[str]:
    if "article_ids" in receipt:
        values = receipt["article_ids"]
    elif "article_numbers" in receipt:
        values = receipt["article_numbers"]
    elif synthetic_only:
        return []
    else:
        raise DomainCorpusError("extraction receipt does not bind article identities")
    _require(isinstance(values, list), "extraction receipt article identities are invalid")
    result = [_normalize_article(str(value)) for value in values]
    _require(result and len(result) == len(set(result)), "extraction receipt article identities are empty or duplicated")
    return result


def _write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    try:
        with path.open("xb") as handle:
            handle.write(data)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise DomainCorpusError(f"could not write protected file {path.name}") from exc


def _source_documents(spec_path: Path, spec: dict[str, Any], snapshot_path: Path, manifest: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    records_by_id = {item["document_id"]: item for item in manifest["documents"]}
    _require(len(records_by_id) == len(manifest["documents"]), "source snapshot document identities are duplicated")
    output_documents: list[dict[str, Any]] = []
    source_receipts: list[dict[str, Any]] = []
    all_articles: list[str] = []
    for config in sorted(spec["documents"], key=lambda item: item["source_document_id"]):
        source_id = config["source_document_id"]
        _require(source_id in records_by_id, f"source snapshot is missing {source_id}")
        record = records_by_id[source_id]
        source_document = _load_json(snapshot_path / record["file"])
        receipt_path = _safe_path(spec_path, config["extraction_receipt"], f"{source_id} extraction receipt")
        _protected_private_file(receipt_path, synthetic_only=manifest["synthetic_only"], label=f"{source_id} extraction receipt")
        receipt_sha256 = _sha256_file(receipt_path)
        _require(receipt_sha256 == config["extraction_receipt_sha256"], f"{source_id} extraction receipt hash differs")
        receipt = _load_json(receipt_path)
        for field in ("source_sha256", "text_sha256", "review_status", "performed_at", "production_release_enabled", "runtime_integration_enabled", "source_body_may_enter_git"):
            _require(field in receipt, f"{source_id} extraction receipt lacks {field}")
        _require(receipt["source_sha256"] == record["source_sha256"] and receipt["text_sha256"] == record["text_sha256"], f"{source_id} extraction receipt source identity differs")
        _require(receipt["review_status"] == record["extraction"]["review_status"], f"{source_id} extraction review status differs")
        _require(receipt["production_release_enabled"] is False and receipt["runtime_integration_enabled"] is False and receipt["source_body_may_enter_git"] is False, f"{source_id} extraction receipt overclaims release scope")
        _iso_timestamp(receipt["performed_at"], f"{source_id} extraction performed_at")
        if receipt["review_status"] != "human_verified" or config["pending_controls"]:
            _require(config["source_status"] == "unknown", f"{source_id} must remain unknown until review and pending controls are closed")
        fragments, article_ids = _group_fragments(source_document["passages"], spec["max_fragment_chars"])
        expected_articles = _receipt_articles(receipt, synthetic_only=manifest["synthetic_only"])
        _require(article_ids == expected_articles, f"{source_id} article identities differ from extraction receipt")
        per_article: dict[str, int] = {}
        for fragment in fragments:
            article = fragment["article"]
            per_article[article] = per_article.get(article, 0) + 1
            fragment_number = per_article[article]
            article_key = "intro" if article == "intro" else f"article-{article}"
            document_id = f"{source_id}.{article_key}.fragment-{fragment_number:03d}"
            _require(SAFE_ID_RE.fullmatch(document_id) is not None, f"runtime document id is invalid: {document_id}")
            first_passage = fragment["passage_ids"][0].rsplit(".", 1)[-1]
            last_passage = fragment["passage_ids"][-1].rsplit(".", 1)[-1]
            anchor_section = "ներածական մաս" if article == "intro" else f"հոդված {article}"
            anchor = f"{config['act_number']}, {anchor_section}, հատված {fragment_number} ({first_passage}-{last_passage})"
            title_section = "ներածական մաս" if article == "intro" else f"Հոդված {article}"
            text = fragment["text"]
            output_documents.append(
                {
                    "schema_version": 1,
                    "id": document_id,
                    "source_key": config["source_key"],
                    "title": f"{source_document['title']} - {title_section}",
                    "source_url": source_document["source_url"],
                    "status": config["source_status"],
                    "language": source_document["language"],
                    "retrieved_at": receipt["performed_at"][:10],
                    "status_checked_at": receipt["performed_at"][:10],
                    "effective_from": source_document["effective_from"],
                    "effective_to": source_document["effective_to"] or "",
                    "act_number": config["act_number"],
                    "version_label": config["version_label"],
                    "citation_anchor": anchor,
                    "text": text,
                    "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "tags": sorted({*config["tags"], f"article:{article}", f"source-document:{source_id}"}),
                    "conflict_group": "",
                    "position_key": "",
                    "conflict_resolved": False,
                }
            )
        source_receipts.append(
            {
                "source_document_id": source_id,
                "source_key": config["source_key"],
                "source_sha256": record["source_sha256"],
                "text_sha256": record["text_sha256"],
                "extraction_receipt_sha256": receipt_sha256,
                "review_status": receipt["review_status"],
                "source_status": config["source_status"],
                "article_count": len(article_ids),
                "fragment_count": len(fragments),
                "pending_controls": sorted(config["pending_controls"]),
            }
        )
        all_articles.extend(f"{source_id}:{article}" for article in article_ids)
    _require(set(records_by_id) == {item["source_document_id"] for item in spec["documents"]}, "source snapshot contains an unconfigured document")
    return output_documents, source_receipts, all_articles


def _checksums(stage: Path) -> bytes:
    paths = [stage / "manifest.json", *sorted((stage / "documents").glob("*.json"))]
    return "".join(f"{_sha256_file(path)}  {path.relative_to(stage).as_posix()}\n" for path in paths).encode()


def build_domain_corpus(spec_path: Path, output_root: Path = DEFAULT_OUTPUT_ROOT) -> DomainCorpusResult:
    spec_path = _absolute_without_symlinks(spec_path, "domain corpus spec").resolve(strict=True)
    spec, spec_sha256 = _load_spec(spec_path)
    snapshot_path = _safe_path(spec_path, spec["source_snapshot"], "source snapshot")
    try:
        snapshot_result = legal_corpus_snapshot.verify_snapshot(snapshot_path)
    except legal_corpus_snapshot.CorpusSnapshotError as exc:
        raise DomainCorpusError(f"source snapshot verification failed: {exc}") from exc
    manifest_path = snapshot_path / "manifest.json"
    manifest = _load_json(manifest_path)
    synthetic_only = manifest["synthetic_only"]
    _protected_private_file(spec_path, synthetic_only=synthetic_only, label="domain corpus spec")
    _require(manifest["development_only"] is True and manifest["production_release_enabled"] is False and manifest["runtime_integration_enabled"] is False, "source snapshot overclaims release scope")
    policy_path = _safe_path(spec_path, spec["source_policy"], "source policy")
    _require(stat.S_ISREG(os.lstat(policy_path).st_mode), "source policy must be a regular file")
    output_root = _protected_root(output_root, synthetic_only=synthetic_only)
    documents, source_receipts, article_ids = _source_documents(spec_path, spec, snapshot_path, manifest)
    _require(documents and len({item["id"] for item in documents}) == len(documents), "runtime documents are empty or duplicated")
    stage = Path(tempfile.mkdtemp(prefix=".domain-build-", dir=output_root))
    os.chmod(stage, 0o700)
    try:
        documents_dir = stage / "documents"
        documents_dir.mkdir(mode=0o700)
        for document in sorted(documents, key=lambda item: item["id"]):
            _write_file(documents_dir / f"{document['id']}.json", _canonical_json(document))
        try:
            runtime_manifest = legal_rag_engine.build_manifest(
                policy_path=policy_path,
                documents_dir=documents_dir,
                output=stage / "manifest.json",
                corpus_id=spec["corpus_id"],
                corpus_kind="controlled_development",
                as_of_date=spec["as_of_date"],
                generated_at=spec["created_at"][:10],
                production_approved=False,
            )
            os.chmod(stage / "manifest.json", 0o600)
            legal_rag_engine.load_corpus(stage / "manifest.json", policy_path)
        except legal_rag_engine.CorpusContractError as exc:
            raise DomainCorpusError(f"runtime corpus contract failed: {exc}") from exc
        checksum_bytes = _checksums(stage)
        _write_file(stage / "checksums.sha256", checksum_bytes)
        pending_controls = sorted({control for item in source_receipts for control in item["pending_controls"]})
        receipt_basis = {
            "schema_version": 1,
            "contract_version": CONTRACT_VERSION,
            "status": "PASS_CONTROLLED_DEVELOPMENT_RETRIEVAL_CORPUS",
            "created_at": spec["created_at"],
            "as_of_date": spec["as_of_date"],
            "corpus_id": spec["corpus_id"],
            "corpus_kind": "controlled_development",
            "development_only": True,
            "production_approved": False,
            "runtime_integration_enabled": False,
            "source_body_may_enter_git": False,
            "contains_external_source_text": not synthetic_only,
            "spec_sha256": spec_sha256,
            "source_snapshot_id": snapshot_result.snapshot_id,
            "source_snapshot_manifest_sha256": snapshot_result.manifest_sha256,
            "source_snapshot_document_count": snapshot_result.document_count,
            "source_snapshot_passage_count": snapshot_result.passage_count,
            "source_policy_sha256": _sha256_file(policy_path),
            "manifest_sha256": _sha256_file(stage / "manifest.json"),
            "runtime_corpus_sha256": runtime_manifest["corpus_sha256"],
            "runtime_document_count": len(documents),
            "article_count": len(article_ids),
            "article_identity_sha256": _digest(article_ids),
            "document_records_sha256": _digest(runtime_manifest["documents"]),
            "source_documents": source_receipts,
            "pending_controls": pending_controls,
            "checksums_sha256": hashlib.sha256(checksum_bytes).hexdigest(),
            "production_approval_effect": "none",
        }
        bundle_id = _digest(receipt_basis)
        receipt = {**receipt_basis, "bundle_id": bundle_id}
        _write_file(stage / "receipt.json", _canonical_json(receipt))
        destination = output_root / f"{spec['corpus_id']}-{bundle_id[:12]}"
        if destination.exists():
            existing = verify_domain_corpus(destination)
            _require(existing.bundle_id == bundle_id, "existing domain corpus differs")
            return existing
        stage.rename(destination)
        directory_fd = os.open(output_root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        stage = destination
        return verify_domain_corpus(destination)
    finally:
        if stage.exists() and stage.name.startswith(".domain-build-"):
            shutil.rmtree(stage)


def verify_domain_corpus(path: Path) -> DomainCorpusResult:
    path = _absolute_without_symlinks(path, "domain corpus").resolve(strict=True)
    info = os.lstat(path)
    _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o700, "domain corpus directory is unsafe")
    receipt = _load_json(path / "receipt.json")
    _exact_keys(receipt, RECEIPT_KEYS, "domain corpus receipt")
    _require(receipt["schema_version"] == 1 and receipt["contract_version"] == CONTRACT_VERSION, "domain corpus receipt version differs")
    _require(receipt["status"] == "PASS_CONTROLLED_DEVELOPMENT_RETRIEVAL_CORPUS", "domain corpus status differs")
    _require(receipt["development_only"] is True and receipt["production_approved"] is False and receipt["runtime_integration_enabled"] is False and receipt["source_body_may_enter_git"] is False, "domain corpus receipt overclaims release scope")
    bundle_id = receipt["bundle_id"]
    _require(isinstance(bundle_id, str) and SHA256_RE.fullmatch(bundle_id) is not None, "domain corpus bundle id is invalid")
    receipt_basis = {key: value for key, value in receipt.items() if key != "bundle_id"}
    _require(_digest(receipt_basis) == bundle_id, "domain corpus receipt digest differs")
    _require(path.name == f"{receipt['corpus_id']}-{bundle_id[:12]}", "domain corpus directory identity differs")
    for item in path.rglob("*"):
        item_info = os.lstat(item)
        if stat.S_ISDIR(item_info.st_mode):
            _require(not stat.S_ISLNK(item_info.st_mode) and stat.S_IMODE(item_info.st_mode) == 0o700, "domain corpus subdirectory is unsafe")
        else:
            _require(stat.S_ISREG(item_info.st_mode) and not stat.S_ISLNK(item_info.st_mode) and stat.S_IMODE(item_info.st_mode) == 0o600, "domain corpus file is unsafe")
    checksum_path = path / "checksums.sha256"
    try:
        checksum_bytes = checksum_path.read_bytes()
        checksum_text = checksum_bytes.decode("ascii")
    except (OSError, UnicodeError) as exc:
        raise DomainCorpusError("domain corpus checksums are invalid") from exc
    _require(hashlib.sha256(checksum_bytes).hexdigest() == receipt["checksums_sha256"], "domain corpus checksum file differs")
    listed: dict[str, str] = {}
    for line in checksum_text.splitlines():
        match = CHECKSUM_RE.fullmatch(line)
        _require(match is not None and match.group(2) not in listed, "domain corpus checksum row is invalid or duplicated")
        listed[match.group(2)] = match.group(1)
    expected_paths = {"manifest.json", *[item.relative_to(path).as_posix() for item in (path / "documents").glob("*.json")]}
    _require(set(listed) == expected_paths, "domain corpus checksum inventory differs")
    for relative, expected in listed.items():
        target = path / relative
        _require(target.resolve().is_relative_to(path) and _sha256_file(target) == expected, f"domain corpus file differs: {relative}")
    _require(_sha256_file(path / "manifest.json") == receipt["manifest_sha256"], "domain corpus manifest hash differs")
    manifest = _load_json(path / "manifest.json")
    _require(manifest["corpus_sha256"] == receipt["runtime_corpus_sha256"], "runtime corpus hash differs")
    _require(len(manifest["documents"]) == receipt["runtime_document_count"], "runtime corpus document count differs")
    _require(_digest(manifest["documents"]) == receipt["document_records_sha256"], "runtime document records differ")
    _require(sum(item["article_count"] for item in receipt["source_documents"]) == receipt["article_count"], "domain corpus article count differs")
    return DomainCorpusResult(
        path=path,
        bundle_id=bundle_id,
        manifest_sha256=receipt["manifest_sha256"],
        document_count=receipt["runtime_document_count"],
        article_count=receipt["article_count"],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    build = subparsers.add_parser("build")
    build.add_argument("--spec", required=True, type=Path)
    build.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    verify = subparsers.add_parser("verify")
    verify.add_argument("--bundle", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        result = build_domain_corpus(args.spec, args.output_root) if args.command == "build" else verify_domain_corpus(args.bundle)
    except (DomainCorpusError, OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "status": "PASS",
                "path": str(result.path),
                "bundle_id": result.bundle_id,
                "manifest_sha256": result.manifest_sha256,
                "document_count": result.document_count,
                "article_count": result.article_count,
                "production_approved": False,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
