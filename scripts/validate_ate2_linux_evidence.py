#!/usr/bin/env python3
"""Independently validate an exact-model ATE-2 Linux runtime receipt."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import stat
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from rag.engine.ate2_semantic_retrieval import (  # noqa: E402
    EXPECTED_MINIMUM_COSINE_SCORE,
    EXPECTED_MODEL_ID,
    EXPECTED_QUERY_NORMALIZER,
    load_ate2_lock,
)
from rag.engine.legal_rag_engine import load_corpus  # noqa: E402
from scripts.a1_release_tuple import (  # noqa: E402
    manifest_sha256,
    source_manifest,
    source_revision,
    source_status_lines,
)

CERT_ROOT = ROOT / "packaging/copilot_semantic_linux"
CERT_LOCK_PATH = CERT_ROOT / "lock.json"
CERT_LOCK_DIGEST_PATH = CERT_ROOT / "lock.sha256"
MODEL_LOCK_PATH = ROOT / "data/governance/ate2_legal_semantic_lock_v1.json"
SOURCE_POLICY_PATH = ROOT / "data/governance/legal_rag_source_policy_v1.json"
CORPUS_MANIFEST_PATH = ROOT / "rag/fixtures/legal_corpus_v1/manifest.json"
MAX_EVIDENCE_BYTES = 4 * 1024 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
IMAGE_ID_RE = re.compile(r"sha256:[0-9a-f]{64}\Z")
PLATFORMS = {"linux/amd64", "linux/arm64"}
EXPECTED_QUERIES = {
    "armenian_coa": "arlis-coa-39n",
    "armenian_tax": "arlis-tax-code-article-1",
    "transliterated_coa": "arlis-coa-39n",
}


class EvidenceError(ValueError):
    """Raised when runtime evidence is malformed, stale, or overclaims."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceError(message)


def canonical_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    except (TypeError, ValueError) as exc:
        raise EvidenceError("ATE-2 evidence is not canonically serializable") from exc


def _strict_json_bytes(
    payload: bytes,
    *,
    label: str,
    maximum: int,
    require_canonical: bool = True,
) -> dict[str, Any]:
    _require(0 < len(payload) <= maximum, f"{label} size is invalid")

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            _require(key not in result, f"{label} contains duplicate key {key}")
            result[key] = value
        return result

    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise EvidenceError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    if require_canonical:
        _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _read_regular(
    path: Path,
    *,
    label: str,
    maximum: int,
    require_canonical: bool = True,
) -> tuple[dict[str, Any], bytes]:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise EvidenceError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        _require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= maximum, f"{label} file is unsafe")
        payload = bytearray()
        while len(payload) <= maximum:
            chunk = os.read(descriptor, min(1024 * 1024, maximum + 1 - len(payload)))
            if not chunk:
                break
            payload.extend(chunk)
        after = os.fstat(descriptor)
        _require(
            (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
            and len(payload) == after.st_size,
            f"{label} changed while being read",
        )
    finally:
        os.close(descriptor)
    raw = bytes(payload)
    return _strict_json_bytes(
        raw,
        label=label,
        maximum=maximum,
        require_canonical=require_canonical,
    ), raw


def _load_certification_lock() -> tuple[dict[str, Any], str]:
    lock, raw = _read_regular(
        CERT_LOCK_PATH,
        label="ATE-2 certification lock",
        maximum=1024 * 1024,
        require_canonical=False,
    )
    digest = hashlib.sha256(raw).hexdigest()
    recorded = CERT_LOCK_DIGEST_PATH.read_text(encoding="ascii").strip().split()
    _require(recorded == [digest, "lock.json"], "ATE-2 certification lock digest differs")
    _require(
        lock.get("schema_version") == 1
        and lock.get("certification_version") == "0.1.0"
        and lock.get("production_enabled") is False
        and lock.get("expected_platforms") == ["linux/amd64", "linux/arm64"],
        "ATE-2 certification lock contract differs",
    )
    return lock, digest


def _timestamp(value: Any) -> None:
    _require(isinstance(value, str), "ATE-2 evidence timestamp is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError as exc:
        raise EvidenceError("ATE-2 evidence timestamp is invalid") from exc
    normalized = parsed.astimezone(dt.UTC).replace(microsecond=0)
    _require(
        parsed.tzinfo is not None
        and parsed.utcoffset() is not None
        and value == normalized.isoformat(),
        "ATE-2 evidence timestamp is not canonical UTC",
    )


def _number(value: Any, *, field: str, maximum: float | int | None = None) -> float:
    _require(isinstance(value, (int, float)) and not isinstance(value, bool), f"ATE-2 {field} is invalid")
    result = float(value)
    _require(math.isfinite(result) and result >= 0, f"ATE-2 {field} is invalid")
    if maximum is not None:
        _require(result <= maximum, f"ATE-2 {field} exceeds the certification threshold")
    return result


def _validate_queries(value: Any) -> list[dict[str, Any]]:
    _require(isinstance(value, list) and len(value) == len(EXPECTED_QUERIES), "ATE-2 query evidence differs")
    observed: dict[str, str] = {}
    summaries: list[dict[str, Any]] = []
    required = {"duration_seconds", "expected_document_id", "name", "top_document_id", "top_score"}
    for item in value:
        _require(isinstance(item, dict) and set(item) == required, "ATE-2 query evidence fields differ")
        name = item["name"]
        expected = item["expected_document_id"]
        _require(
            isinstance(name, str)
            and name in EXPECTED_QUERIES
            and name not in observed
            and expected == EXPECTED_QUERIES[name]
            and item["top_document_id"] == expected,
            "ATE-2 query result differs",
        )
        duration = _number(item["duration_seconds"], field="query duration")
        score = _number(item["top_score"], field="query score", maximum=1.0)
        _require(score >= EXPECTED_MINIMUM_COSINE_SCORE, "ATE-2 query score is below the locked floor")
        observed[name] = expected
        summaries.append(
            {
                "duration_seconds": duration,
                "name": name,
                "top_document_id": expected,
                "top_score": score,
            }
        )
    _require(observed == EXPECTED_QUERIES, "ATE-2 query coverage differs")
    return sorted(summaries, key=lambda item: item["name"])


def _validate_measured(value: Any, thresholds: Mapping[str, Any]) -> dict[str, float | int]:
    required = {"cold_load_seconds", "index_seconds", "peak_rss_bytes", "query_mean_seconds", "query_p95_seconds"}
    _require(isinstance(value, dict) and set(value) == required, "ATE-2 measured fields differ")
    _require(
        isinstance(value["peak_rss_bytes"], int) and not isinstance(value["peak_rss_bytes"], bool),
        "ATE-2 peak RSS is invalid",
    )
    measured: dict[str, float | int] = {
        "cold_load_seconds": _number(
            value["cold_load_seconds"], field="cold load", maximum=thresholds["cold_load_max_seconds"]
        ),
        "index_seconds": _number(
            value["index_seconds"], field="index duration", maximum=thresholds["four_document_index_max_seconds"]
        ),
        "peak_rss_bytes": int(
            _number(value["peak_rss_bytes"], field="peak RSS", maximum=thresholds["peak_rss_max_bytes"])
        ),
        "query_mean_seconds": _number(value["query_mean_seconds"], field="query mean"),
        "query_p95_seconds": _number(
            value["query_p95_seconds"], field="query p95", maximum=thresholds["query_p95_max_seconds"]
        ),
    }
    _require(
        measured["query_mean_seconds"] <= measured["query_p95_seconds"],
        "ATE-2 query timing relationship differs",
    )
    return measured


def _validate_runtime(
    runtime: Any,
    *,
    cert_lock: Mapping[str, Any],
    cert_lock_sha256: str,
    model_lock: Mapping[str, Any],
    model_lock_sha256: str,
    corpus_sha256: str,
    platform: str,
) -> dict[str, Any]:
    required = {
        "authority_refusal",
        "certification_lock_sha256",
        "corpus_sha256",
        "dependencies",
        "document_count",
        "index_sha256",
        "measured",
        "minimum_cosine_score",
        "model_id",
        "model_lock_sha256",
        "model_revision",
        "model_snapshot_tree_sha256",
        "platform",
        "production_approval_effect",
        "python_version",
        "queries",
        "query_normalizer",
        "schema_version",
        "status",
    }
    _require(isinstance(runtime, dict) and set(runtime) == required, "ATE-2 runtime receipt fields differ")
    expected_dependencies = {
        "huggingface-hub": model_lock["runtime"]["huggingface_hub"],
        "safetensors": model_lock["runtime"]["safetensors"],
        "tokenizers": model_lock["runtime"]["tokenizers"],
        "torch": model_lock["runtime"]["torch"],
        "transformers": model_lock["runtime"]["transformers"],
    }
    _require(
        runtime["schema_version"] == 1
        and runtime["status"] == "PASS_EXACT_ATE2_LINUX_RUNTIME_CANDIDATE"
        and runtime["platform"] == platform
        and runtime["certification_lock_sha256"] == cert_lock_sha256
        and runtime["model_lock_sha256"] == model_lock_sha256
        and runtime["model_snapshot_tree_sha256"] == cert_lock["model_snapshot_tree_sha256"]
        and runtime["model_id"] == EXPECTED_MODEL_ID
        and runtime["model_revision"] == model_lock["model"]["revision"]
        and runtime["minimum_cosine_score"] == EXPECTED_MINIMUM_COSINE_SCORE
        and runtime["query_normalizer"] == EXPECTED_QUERY_NORMALIZER
        and runtime["python_version"] == cert_lock["python_version"]
        and runtime["production_approval_effect"] == "none"
        and runtime["document_count"] == 4
        and runtime["corpus_sha256"] == corpus_sha256
        and runtime["dependencies"] == expected_dependencies
        and runtime["authority_refusal"] == {"passed": True, "reason_code": "source_authority_is_insufficient"}
        and isinstance(runtime["index_sha256"], str)
        and SHA256_RE.fullmatch(runtime["index_sha256"]) is not None,
        "ATE-2 runtime receipt contract differs",
    )
    return {
        "dependencies": expected_dependencies,
        "index_sha256": runtime["index_sha256"],
        "measured": _validate_measured(runtime["measured"], cert_lock["candidate_thresholds"]),
        "queries": _validate_queries(runtime["queries"]),
    }


def validate_evidence(payload: Mapping[str, Any], *, require_native_platform: str | None = None) -> dict[str, Any]:
    required = {
        "certification_lock_sha256",
        "generated_at",
        "host_paths_recorded",
        "model_snapshot_tree_sha256",
        "production_approval_effect",
        "results",
        "schema_version",
        "status",
    }
    _require(set(payload) == required, "ATE-2 evidence fields differ")
    _timestamp(payload["generated_at"])
    cert_lock, cert_lock_sha256 = _load_certification_lock()
    model_lock, model_lock_sha256 = load_ate2_lock(MODEL_LOCK_PATH)
    corpus_sha256 = load_corpus(CORPUS_MANIFEST_PATH, SOURCE_POLICY_PATH).metadata["corpus_sha256"]
    _require(
        payload["schema_version"] == 1
        and payload["status"] == "PASS_ATE2_LINUX_RUNTIME_CANDIDATE"
        and payload["certification_lock_sha256"] == cert_lock_sha256
        and cert_lock["model_lock_sha256"] == model_lock_sha256
        and model_lock["model"]["snapshot_tree_sha256"] == cert_lock["model_snapshot_tree_sha256"]
        and payload["model_snapshot_tree_sha256"] == cert_lock["model_snapshot_tree_sha256"]
        and payload["production_approval_effect"] == "none"
        and payload["host_paths_recorded"] is False,
        "ATE-2 evidence contract differs",
    )
    _require(isinstance(payload["results"], list) and 0 < len(payload["results"]) <= 2, "ATE-2 results differ")
    if require_native_platform is not None:
        _require(require_native_platform in PLATFORMS, "ATE-2 required native platform is unsupported")

    platforms: list[dict[str, Any]] = []
    seen: set[str] = set()
    result_fields = {"container_controls_passed", "image_id", "native_execution", "platform", "runtime", "status"}
    for result in payload["results"]:
        _require(isinstance(result, dict) and set(result) == result_fields, "ATE-2 result fields differ")
        platform = result["platform"]
        native = result["native_execution"]
        _require(
            platform in PLATFORMS
            and platform not in seen
            and isinstance(native, bool)
            and result["status"] == ("PASS_NATIVE" if native else "PASS_EMULATED")
            and result["container_controls_passed"] is True
            and isinstance(result["image_id"], str)
            and IMAGE_ID_RE.fullmatch(result["image_id"]) is not None,
            "ATE-2 platform result differs",
        )
        runtime_summary = _validate_runtime(
            result["runtime"],
            cert_lock=cert_lock,
            cert_lock_sha256=cert_lock_sha256,
            model_lock=model_lock,
            model_lock_sha256=model_lock_sha256,
            corpus_sha256=corpus_sha256,
            platform=platform,
        )
        seen.add(platform)
        platforms.append(
            {
                "image_id": result["image_id"],
                "native_execution": native,
                "platform": platform,
                "runtime": runtime_summary,
                "status": result["status"],
            }
        )

    if require_native_platform is not None:
        matches = [item for item in platforms if item["platform"] == require_native_platform]
        _require(
            len(matches) == 1 and matches[0]["native_execution"] is True and matches[0]["status"] == "PASS_NATIVE",
            f"ATE-2 evidence does not prove native {require_native_platform}",
        )
    return {
        "certification_lock_sha256": cert_lock_sha256,
        "evidence_generated_at": payload["generated_at"],
        "model_snapshot_tree_sha256": cert_lock["model_snapshot_tree_sha256"],
        "platforms": sorted(platforms, key=lambda item: item["platform"]),
        "production_approval_effect": "none",
        "schema_version": 1,
        "status": "PASS_VALIDATED_ATE2_LINUX_EVIDENCE",
        "value_free": True,
    }


def _bind_source(summary: dict[str, Any], root: Path) -> None:
    _require(root.resolve() == ROOT.resolve(), "ATE-2 source binding root differs")
    dirty = source_status_lines(root)
    _require(not dirty, "ATE-2 source binding requires a clean signed-source worktree")
    records = source_manifest(root)
    summary.update(
        {
            "source_file_count": len(records),
            "source_manifest_sha256": manifest_sha256(records),
            "source_revision": source_revision(root),
            "validator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        }
    )


def _write_new(path: Path, payload: Mapping[str, Any]) -> None:
    candidate = path.expanduser()
    _require(candidate.is_absolute() and not candidate.exists() and not candidate.is_symlink(), "summary target is unsafe")
    candidate.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent_info = os.lstat(candidate.parent)
    _require(
        stat.S_ISDIR(parent_info.st_mode)
        and not stat.S_ISLNK(parent_info.st_mode)
        and stat.S_IMODE(parent_info.st_mode) & 0o077 == 0,
        "summary parent is unsafe",
    )
    candidate.parent.chmod(0o700)
    descriptor = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(canonical_json(payload))
            handle.flush()
            os.fsync(handle.fileno())
    except Exception:
        candidate.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--require-native-platform", choices=sorted(PLATFORMS))
    parser.add_argument("--bind-source", action="store_true")
    parser.add_argument("--summary-output", type=Path)
    arguments = parser.parse_args()
    try:
        payload, raw = _read_regular(arguments.evidence, label="ATE-2 Linux evidence", maximum=MAX_EVIDENCE_BYTES)
        summary = validate_evidence(payload, require_native_platform=arguments.require_native_platform)
        summary["evidence_sha256"] = hashlib.sha256(raw).hexdigest()
        if arguments.bind_source:
            _bind_source(summary, ROOT)
        if arguments.summary_output is not None:
            _write_new(arguments.summary_output, summary)
    except (EvidenceError, OSError, ValueError) as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
