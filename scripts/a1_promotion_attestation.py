#!/usr/bin/env python3
"""Issue and validate a detached, value-free A1 promotion attestation."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

try:
    from scripts import a1_release_tuple
    from scripts.validate_distribution_bundle import DistributionValidationError
    from scripts.validate_distribution_bundle import validate as validate_bundle
except ModuleNotFoundError as exc:  # Direct python scripts/... execution.
    if exc.name != "scripts":
        raise
    import a1_release_tuple  # type: ignore[no-redef]
    from validate_distribution_bundle import (  # type: ignore[no-redef]
        DistributionValidationError,
    )
    from validate_distribution_bundle import (
        validate as validate_bundle,
    )

PRODUCT = a1_release_tuple.PRODUCT
ATTESTATION_PATH = Path("release/a1-suite-promotion-attestation.json")
PUBLIC_KEY_PATH = a1_release_tuple.PUBLIC_KEY_PATH
MAX_JSON_BYTES = 1024 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}")
REVISION_RE = re.compile(r"[0-9a-f]{40}")

BODY_KEYS = {
    "bundle_file_count",
    "bundle_payload_count",
    "bundle_sha256",
    "component_holds",
    "engineering_receipt_sha256",
    "expires_at",
    "issued_at",
    "product",
    "production_release_approved",
    "promotion_ready",
    "rebuild_bundle_sha256",
    "release_effect",
    "required_holds",
    "restore_receipt_sha256",
    "restore_status",
    "schema_version",
    "source_file_count",
    "source_manifest_sha256",
    "source_revision",
    "status",
    "tuple_sha256",
    "value_free",
    "verification",
}
WRAPPER_KEYS = {"body", "public_key_sha256", "signature_algorithm", "signature_base64"}
VERIFICATION_KEYS = {
    "default_install",
    "default_upgrade",
    "deterministic_rebuild",
    "full_pytest_passed",
    "governance",
    "make_test",
    "optional_install",
    "optional_upgrade",
    "pre_commit",
    "restore",
    "translation",
}
LIFECYCLE_KEYS = {"module_count", "post_tests", "status"}
TRANSLATION_KEYS = {"entry_count", "graph_sha256", "module_count", "status"}


class PromotionAttestationError(ValueError):
    """Raised when promotion evidence is incomplete, ambiguous, or stale."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PromotionAttestationError(message)


def canonical_json(value: Any) -> bytes:
    return a1_release_tuple.canonical_json(value)


def _strict_object(payload: bytes, *, label: str, canonical: bool) -> dict[str, Any]:
    _require(0 < len(payload) <= MAX_JSON_BYTES, f"{label} size is invalid")

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            _require(key not in result, f"{label} contains duplicate key {key}")
            result[key] = value
        return result

    try:
        value = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PromotionAttestationError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    if canonical:
        _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _regular_payload(path: Path, *, label: str, owner_only: bool = False) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise PromotionAttestationError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        _require(stat.S_ISREG(before.st_mode), f"{label} is not a regular file")
        if owner_only:
            _require(stat.S_IMODE(before.st_mode) & 0o077 == 0, f"{label} is not owner-only")
        _require(0 < before.st_size <= MAX_JSON_BYTES, f"{label} size is invalid")
        payload = b""
        while len(payload) < before.st_size:
            chunk = os.read(descriptor, min(64 * 1024, before.st_size - len(payload)))
            _require(bool(chunk), f"{label} changed while reading")
            payload += chunk
        after = os.fstat(descriptor)
        _require(
            (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns),
            f"{label} changed while reading",
        )
        return payload
    finally:
        os.close(descriptor)


def _sha256_file(path: Path) -> str:
    return a1_release_tuple.sha256_file(path.expanduser().absolute())


def _timestamp(value: Any, *, field: str) -> dt.datetime:
    _require(isinstance(value, str), f"promotion attestation {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PromotionAttestationError(f"promotion attestation {field} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"promotion attestation {field} lacks timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(
        value == normalized.isoformat().replace("+00:00", "Z"),
        f"promotion attestation {field} is not canonical UTC",
    )
    return normalized


def _validate_lifecycle(value: Any, *, label: str, require_modules: bool) -> None:
    _require(isinstance(value, dict) and set(value) == LIFECYCLE_KEYS, f"{label} fields drifted")
    module_count = value["module_count"]
    _require(
        value["status"] == "PASS"
        and type(value["post_tests"]) is int
        and value["post_tests"] > 0
        and type(module_count) is int
        and (module_count > 0 if require_modules else module_count >= 0),
        f"{label} is not passing",
    )


def _validate_body(body: Any, *, now: dt.datetime | None = None) -> None:
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "promotion attestation body fields drifted")
    issued = _timestamp(body["issued_at"], field="issued_at")
    expires = _timestamp(body["expires_at"], field="expires_at")
    reference = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(
        issued <= reference + dt.timedelta(minutes=5)
        and issued < expires
        and expires - issued <= dt.timedelta(days=366)
        and reference <= expires,
        "promotion attestation is expired or has an invalid window",
    )
    _require(
        body["schema_version"] == 1
        and body["status"] == "SIGNED_SUCCESSOR_PROMOTION_ATTESTATION"
        and body["release_effect"] == "ATTESTS_EXACT_CANDIDATE_ENGINEERING_ONLY"
        and body["product"] == PRODUCT
        and body["production_release_approved"] is False
        and body["promotion_ready"] is False
        and body["value_free"] is True
        and body["restore_status"] == "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK",
        "promotion attestation boundary is invalid",
    )
    for field in (
        "bundle_sha256",
        "engineering_receipt_sha256",
        "rebuild_bundle_sha256",
        "restore_receipt_sha256",
        "source_manifest_sha256",
        "tuple_sha256",
    ):
        _require(isinstance(body[field], str) and SHA256_RE.fullmatch(body[field]), f"{field} is invalid")
    _require(body["bundle_sha256"] == body["rebuild_bundle_sha256"], "deterministic rebuild hash differs")
    _require(isinstance(body["source_revision"], str) and REVISION_RE.fullmatch(body["source_revision"]), "source revision is invalid")
    for field in ("bundle_file_count", "bundle_payload_count", "source_file_count"):
        _require(type(body[field]) is int and body[field] > 0, f"{field} is invalid")
    _require(body["bundle_file_count"] == body["bundle_payload_count"] + 2, "bundle file counts are inconsistent")
    _require(
        isinstance(body["required_holds"], list)
        and body["required_holds"]
        and len(set(body["required_holds"])) == len(body["required_holds"])
        and all(isinstance(item, str) and item for item in body["required_holds"]),
        "required holds are invalid",
    )
    _require(
        isinstance(body["component_holds"], list)
        and len(set(body["component_holds"])) == len(body["component_holds"])
        and all(isinstance(item, str) and item for item in body["component_holds"])
        and set(body["required_holds"]).issubset(body["component_holds"]),
        "component holds are invalid",
    )
    verification = body["verification"]
    _require(isinstance(verification, dict) and set(verification) == VERIFICATION_KEYS, "verification fields drifted")
    _require(
        type(verification["full_pytest_passed"]) is int
        and verification["full_pytest_passed"] > 0
        and verification["deterministic_rebuild"] == "PASS_BYTE_IDENTICAL"
        and verification["make_test"] == "PASS"
        and verification["pre_commit"] == "PASS"
        and verification["governance"] == "PASS",
        "host verification is not passing",
    )
    _validate_lifecycle(verification["default_install"], label="default install", require_modules=True)
    _validate_lifecycle(verification["default_upgrade"], label="default upgrade", require_modules=False)
    _validate_lifecycle(verification["optional_install"], label="optional install", require_modules=True)
    _validate_lifecycle(verification["optional_upgrade"], label="optional upgrade", require_modules=False)
    _validate_lifecycle(verification["restore"], label="restore", require_modules=True)
    translation = verification["translation"]
    _require(isinstance(translation, dict) and set(translation) == TRANSLATION_KEYS, "translation fields drifted")
    _require(
        translation["status"] == "PASS"
        and type(translation["module_count"]) is int
        and translation["module_count"] > 0
        and type(translation["entry_count"]) is int
        and translation["entry_count"] > 0
        and isinstance(translation["graph_sha256"], str)
        and SHA256_RE.fullmatch(translation["graph_sha256"]),
        "translation verification is invalid",
    )


def sign_body(body: dict[str, Any], *, private_key_payload: bytes, public_key_payload: bytes) -> dict[str, Any]:
    _validate_body(body)
    private_key = a1_release_tuple._private_key(private_key_payload)
    public_key = a1_release_tuple._public_key(public_key_payload)
    derived_public = private_key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    supplied_public = public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    _require(derived_public == supplied_public, "promotion private and public keys do not match")
    return {
        "body": body,
        "public_key_sha256": hashlib.sha256(public_key_payload).hexdigest(),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private_key.sign(canonical_json(body))).decode("ascii"),
    }


def verify_signed_payload(
    payload: bytes,
    public_key_payload: bytes,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    value = _strict_object(payload, label="promotion attestation", canonical=True)
    _require(set(value) == WRAPPER_KEYS, "promotion attestation wrapper fields drifted")
    _require(value["signature_algorithm"] == "Ed25519", "promotion signature algorithm is invalid")
    _require(
        value["public_key_sha256"] == hashlib.sha256(public_key_payload).hexdigest(),
        "promotion public key identity differs",
    )
    _validate_body(value["body"], now=now)
    try:
        signature = base64.b64decode(value["signature_base64"], validate=True)
        a1_release_tuple._public_key(public_key_payload).verify(signature, canonical_json(value["body"]))
    except (ValueError, InvalidSignature) as exc:
        raise PromotionAttestationError("promotion attestation signature is invalid") from exc
    return value


def _restore_evidence(path: Path, *, tuple_sha256: str, bundle_sha256: str, source_body: dict[str, Any]) -> tuple[dict[str, Any], str]:
    payload = _regular_payload(path, label="restore receipt", owner_only=True)
    value = _strict_object(payload, label="restore receipt", canonical=False)
    checks = value.get("checks")
    identity = value.get("release_identity")
    _require(
        value.get("schema_version") == 1
        and value.get("product") == PRODUCT
        and value.get("status") == "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK"
        and value.get("release_artifact_sha256") == bundle_sha256
        and value.get("tuple_sha256") == tuple_sha256
        and isinstance(checks, dict)
        and checks.get("accounting_and_valuation_invariants") == "PASS"
        and checks.get("database_probe_restored") == "PASS"
        and checks.get("filestore_probe_restored") == "PASS"
        and checks.get("post_restore_upgrade") == "PASS"
        and checks.get("source_mutated_after_backup") is True
        and checks.get("source_volumes_destroyed_before_restore") is True
        and isinstance(checks.get("exact_installed_module_count"), int)
        and checks["exact_installed_module_count"] > 0
        and isinstance(identity, dict)
        and identity.get("tuple_sha256") == tuple_sha256
        and identity.get("source_manifest_sha256") == source_body["source_manifest_sha256"]
        and identity.get("source_file_count") == source_body["source_file_count"],
        "restore receipt does not bind the exact passing candidate",
    )
    return value, hashlib.sha256(payload).hexdigest()


def _engineering_evidence(
    path: Path,
    *,
    tuple_sha256: str,
    bundle_sha256: str,
    bundle_file_count: int,
    restore_receipt_sha256: str,
    source_body: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    payload = _regular_payload(path, label="final engineering receipt", owner_only=True)
    value = _strict_object(payload, label="final engineering receipt", canonical=True)
    artifacts = value.get("artifacts")
    release_state = value.get("release_state")
    verification = value.get("verification")
    _require(isinstance(artifacts, dict), "final engineering receipt artifacts are invalid")
    _require(isinstance(release_state, dict), "final engineering receipt release state is invalid")
    _require(isinstance(verification, dict), "final engineering receipt verification is invalid")
    tuple_artifact = artifacts.get("release_tuple")
    candidate_artifact = artifacts.get("candidate_bundle")
    restore_artifact = artifacts.get("restore_rollback")
    full_pytest = verification.get("full_pytest")
    translation = verification.get("translation")
    _require(isinstance(tuple_artifact, dict), "final engineering release tuple artifact is invalid")
    _require(isinstance(candidate_artifact, dict), "final engineering candidate bundle artifact is invalid")
    _require(isinstance(restore_artifact, dict), "final engineering restore artifact is invalid")
    _require(isinstance(full_pytest, dict), "final engineering pytest evidence is invalid")
    _require(isinstance(translation, dict), "final engineering translation evidence is invalid")
    lifecycle = verification.get("odoo_lifecycle") if isinstance(verification, dict) else None
    _require(
        value.get("schema_version") == 1
        and value.get("product") == PRODUCT
        and value.get("status") == "PASS_SIGNED_SUCCESSOR_CANDIDATE_RELEASE_ENGINEERING"
        and tuple_artifact.get("tuple_sha256") == tuple_sha256
        and tuple_artifact.get("production_release_approved") is False
        and tuple_artifact.get("promotion_ready") is False
        and candidate_artifact.get("archive_sha256") == bundle_sha256
        and candidate_artifact.get("rebuild_archive_sha256") == bundle_sha256
        and candidate_artifact.get("byte_identical") is True
        and candidate_artifact.get("file_count") == bundle_file_count
        and candidate_artifact.get("payload_count") == bundle_file_count - 2
        and candidate_artifact.get("validation_status") == "PASS_DISTRIBUTION_BUNDLE"
        and restore_artifact.get("evidence_sha256") == restore_receipt_sha256
        and restore_artifact.get("status") == "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK"
        and release_state.get("signed_source_revision") == source_body["source_revision"]
        and release_state.get("signed_source_manifest_sha256") == source_body["source_manifest_sha256"]
        and release_state.get("signed_source_file_count") == source_body["source_file_count"]
        and release_state.get("worktree_clean") is True
        and full_pytest.get("status") == "PASS"
        and full_pytest.get("passed") == full_pytest.get("collected")
        and type(full_pytest.get("passed")) is int
        and full_pytest["passed"] > 0
        and isinstance(lifecycle, dict)
        and lifecycle.get("status") == "PASS"
        and translation.get("status") == "PASS",
        "final engineering receipt does not bind the exact passing candidate",
    )
    for field in (
        "governance_final_log_sha256",
        "make_test_final_log_sha256",
        "pre_commit_final_log_sha256",
    ):
        _require(SHA256_RE.fullmatch(str(verification.get(field, ""))) is not None, f"engineering {field} is invalid")
    for name, require_modules in (
        ("default_install", True),
        ("default_upgrade", False),
        ("optional_install", True),
        ("optional_upgrade", False),
    ):
        result = lifecycle.get(name)
        _require(isinstance(result, dict), f"engineering {name} evidence is missing")
        _require(
            result.get("status") == "PASS"
            and type(result.get("module_count")) is int
            and (result["module_count"] > 0 if require_modules else result["module_count"] >= 0)
            and type(result.get("post_tests")) is int
            and result["post_tests"] > 0
            and SHA256_RE.fullmatch(str(result.get("log_sha256", ""))) is not None,
            f"engineering {name} evidence is invalid",
        )
    holds = value.get("holds_retained")
    _require(
        isinstance(holds, list)
        and len(set(holds)) == len(holds)
        and all(isinstance(item, str) and item for item in holds)
        and set(source_body["required_holds"]).issubset(holds),
        "final engineering receipt does not retain required holds",
    )
    return value, hashlib.sha256(payload).hexdigest()


def prepare_body(
    *,
    root: Path,
    tuple_path: Path,
    public_key_path: Path,
    bundle_path: Path,
    rebuild_bundle_path: Path,
    restore_receipt_path: Path,
    engineering_receipt_path: Path,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict[str, Any]:
    root = root.resolve()
    tuple_file = tuple_path.expanduser().absolute()
    public_file = public_key_path.expanduser().absolute()
    signed_tuple = a1_release_tuple.validate_tuple(
        root=root,
        tuple_path=tuple_file,
        public_key_path=public_file,
    )
    source_body = signed_tuple["body"]
    tuple_sha256 = _sha256_file(tuple_file)
    bundle_file = bundle_path.expanduser().absolute()
    _require(bundle_file.is_file() and not bundle_file.is_symlink(), "candidate bundle is missing or symbolic")
    try:
        bundle = validate_bundle(bundle_file)
    except DistributionValidationError as exc:
        raise PromotionAttestationError(f"candidate bundle validation failed: {exc}") from exc
    bundle_sha256 = _sha256_file(bundle_file)
    embedded = bundle.get("signed_successor_tuple")
    _require(
        bundle.get("status") == "PASS_DISTRIBUTION_BUNDLE"
        and bundle.get("production_release_ready") is False
        and isinstance(embedded, dict)
        and embedded.get("tuple_sha256") == tuple_sha256
        and embedded.get("source_manifest_sha256") == source_body["source_manifest_sha256"]
        and embedded.get("source_file_count") == source_body["source_file_count"],
        "candidate bundle does not contain the exact signed tuple",
    )
    rebuild_bundle_file = rebuild_bundle_path.expanduser().absolute()
    _require(
        rebuild_bundle_file.is_file() and not rebuild_bundle_file.is_symlink(),
        "deterministic rebuild bundle is missing or symbolic",
    )
    try:
        rebuild_bundle = validate_bundle(rebuild_bundle_file)
    except DistributionValidationError as exc:
        raise PromotionAttestationError(f"deterministic rebuild validation failed: {exc}") from exc
    rebuild_bundle_sha256 = _sha256_file(rebuild_bundle_file)
    rebuild_embedded = rebuild_bundle.get("signed_successor_tuple")
    _require(
        rebuild_bundle_sha256 == bundle_sha256
        and rebuild_bundle.get("status") == "PASS_DISTRIBUTION_BUNDLE"
        and rebuild_bundle.get("production_release_ready") is False
        and rebuild_bundle.get("file_count") == bundle["file_count"]
        and isinstance(rebuild_embedded, dict)
        and rebuild_embedded.get("tuple_sha256") == tuple_sha256
        and rebuild_embedded.get("source_manifest_sha256") == source_body["source_manifest_sha256"]
        and rebuild_embedded.get("source_file_count") == source_body["source_file_count"],
        "deterministic rebuild is not byte-identical or does not contain the exact signed tuple",
    )
    restore, restore_sha256 = _restore_evidence(
        restore_receipt_path,
        tuple_sha256=tuple_sha256,
        bundle_sha256=bundle_sha256,
        source_body=source_body,
    )
    engineering, engineering_sha256 = _engineering_evidence(
        engineering_receipt_path,
        tuple_sha256=tuple_sha256,
        bundle_sha256=bundle_sha256,
        bundle_file_count=bundle["file_count"],
        restore_receipt_sha256=restore_sha256,
        source_body=source_body,
    )
    engineering_artifacts = engineering["artifacts"]
    engineering_verification = engineering["verification"]
    lifecycle = engineering_verification["odoo_lifecycle"]
    translation = engineering_verification["translation"]
    verification = {
        "default_install": {
            "module_count": lifecycle["default_install"]["module_count"],
            "post_tests": lifecycle["default_install"]["post_tests"],
            "status": "PASS",
        },
        "default_upgrade": {
            "module_count": lifecycle["default_upgrade"]["module_count"],
            "post_tests": lifecycle["default_upgrade"]["post_tests"],
            "status": "PASS",
        },
        "deterministic_rebuild": "PASS_BYTE_IDENTICAL",
        "full_pytest_passed": engineering_verification["full_pytest"]["passed"],
        "governance": "PASS",
        "make_test": "PASS",
        "optional_install": {
            "module_count": lifecycle["optional_install"]["module_count"],
            "post_tests": lifecycle["optional_install"]["post_tests"],
            "status": "PASS",
        },
        "optional_upgrade": {
            "module_count": lifecycle["optional_upgrade"]["module_count"],
            "post_tests": lifecycle["optional_upgrade"]["post_tests"],
            "status": "PASS",
        },
        "pre_commit": "PASS",
        "restore": {
            "module_count": restore["checks"]["exact_installed_module_count"],
            "post_tests": engineering_artifacts["restore_rollback"]["post_restore_tests"],
            "status": "PASS",
        },
        "translation": {
            "entry_count": translation["entry_count"],
            "graph_sha256": translation["graph_sha256"],
            "module_count": translation["module_count"],
            "status": "PASS",
        },
    }
    body = {
        "bundle_file_count": bundle["file_count"],
        "bundle_payload_count": bundle["file_count"] - 2,
        "bundle_sha256": bundle_sha256,
        "component_holds": engineering["holds_retained"],
        "engineering_receipt_sha256": engineering_sha256,
        "expires_at": expires_at.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "issued_at": issued_at.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "product": PRODUCT,
        "production_release_approved": False,
        "promotion_ready": False,
        "rebuild_bundle_sha256": rebuild_bundle_sha256,
        "release_effect": "ATTESTS_EXACT_CANDIDATE_ENGINEERING_ONLY",
        "required_holds": source_body["required_holds"],
        "restore_receipt_sha256": restore_sha256,
        "restore_status": restore["status"],
        "schema_version": 1,
        "source_file_count": source_body["source_file_count"],
        "source_manifest_sha256": source_body["source_manifest_sha256"],
        "source_revision": source_body["source_revision"],
        "status": "SIGNED_SUCCESSOR_PROMOTION_ATTESTATION",
        "tuple_sha256": tuple_sha256,
        "value_free": True,
        "verification": verification,
    }
    _validate_body(body, now=issued_at)
    return body


def validate_attestation(
    *,
    root: Path,
    attestation_path: Path | None = None,
    public_key_path: Path | None = None,
    bundle_path: Path | None = None,
    rebuild_bundle_path: Path | None = None,
    restore_receipt_path: Path | None = None,
    engineering_receipt_path: Path | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    attestation_file = (attestation_path or (root / ATTESTATION_PATH)).expanduser().absolute()
    public_file = (public_key_path or (root / PUBLIC_KEY_PATH)).expanduser().absolute()
    attestation_payload = _regular_payload(attestation_file, label="promotion attestation")
    public_payload = _regular_payload(public_file, label="promotion public key")
    value = verify_signed_payload(attestation_payload, public_payload, now=now)
    body = value["body"]
    tuple_file = root / a1_release_tuple.TUPLE_PATH
    signed_tuple = a1_release_tuple.validate_tuple(root=root, public_key_path=public_file)
    source_body = signed_tuple["body"]
    tuple_sha256 = _sha256_file(tuple_file)
    _require(
        body["tuple_sha256"] == tuple_sha256
        and body["source_revision"] == source_body["source_revision"]
        and body["source_manifest_sha256"] == source_body["source_manifest_sha256"]
        and body["source_file_count"] == source_body["source_file_count"]
        and body["required_holds"] == source_body["required_holds"],
        "promotion attestation no longer matches the exact signed source",
    )
    if bundle_path is not None:
        bundle_file = bundle_path.expanduser().absolute()
        try:
            bundle = validate_bundle(bundle_file)
        except DistributionValidationError as exc:
            raise PromotionAttestationError(f"candidate bundle validation failed: {exc}") from exc
        _require(
            body["bundle_sha256"] == _sha256_file(bundle_file)
            and body["bundle_file_count"] == bundle["file_count"]
            and bundle.get("signed_successor_tuple", {}).get("tuple_sha256") == tuple_sha256,
            "promotion attestation bundle binding differs",
        )
    _require(
        (bundle_path is None) == (rebuild_bundle_path is None),
        "bundle and deterministic rebuild must be supplied together",
    )
    if rebuild_bundle_path is not None:
        rebuild_bundle_file = rebuild_bundle_path.expanduser().absolute()
        try:
            rebuild_bundle = validate_bundle(rebuild_bundle_file)
        except DistributionValidationError as exc:
            raise PromotionAttestationError(f"deterministic rebuild validation failed: {exc}") from exc
        _require(
            body["rebuild_bundle_sha256"] == _sha256_file(rebuild_bundle_file)
            and body["rebuild_bundle_sha256"] == body["bundle_sha256"]
            and body["bundle_file_count"] == rebuild_bundle["file_count"]
            and rebuild_bundle.get("signed_successor_tuple", {}).get("tuple_sha256") == tuple_sha256,
            "promotion attestation deterministic rebuild binding differs",
        )
    if restore_receipt_path is not None:
        _, restore_sha256 = _restore_evidence(
            restore_receipt_path,
            tuple_sha256=tuple_sha256,
            bundle_sha256=body["bundle_sha256"],
            source_body=source_body,
        )
        _require(body["restore_receipt_sha256"] == restore_sha256, "promotion restore receipt hash differs")
    if engineering_receipt_path is not None:
        _, engineering_sha256 = _engineering_evidence(
            engineering_receipt_path,
            tuple_sha256=tuple_sha256,
            bundle_sha256=body["bundle_sha256"],
            bundle_file_count=body["bundle_file_count"],
            restore_receipt_sha256=body["restore_receipt_sha256"],
            source_body=source_body,
        )
        _require(body["engineering_receipt_sha256"] == engineering_sha256, "promotion engineering receipt hash differs")
    return {
        "bundle_sha256": body["bundle_sha256"],
        "production_release_approved": False,
        "promotion_ready": False,
        "required_holds": body["required_holds"],
        "source_manifest_sha256": body["source_manifest_sha256"],
        "status": "PASS_SUCCESSOR_PROMOTION_ATTESTATION",
        "tuple_sha256": body["tuple_sha256"],
        "verification": body["verification"],
    }


def _write_exclusive(path: Path, payload: bytes) -> Path:
    candidate = path.expanduser().absolute()
    _require(candidate.parent.is_dir() and not candidate.parent.is_symlink(), "attestation output parent is unsafe")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, 0o600)
    except OSError as exc:
        raise PromotionAttestationError("attestation output already exists or is unsafe") from exc
    try:
        os.fchmod(descriptor, 0o600)
        written = 0
        while written < len(payload):
            written += os.write(descriptor, payload[written:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return candidate


def _time_argument(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include timezone")
    return parsed


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    commands = value.add_subparsers(dest="command", required=True)
    issue = commands.add_parser("issue", help="issue a detached candidate engineering attestation")
    issue.add_argument("--root", type=Path, default=Path("."))
    issue.add_argument("--private-key", type=Path, required=True)
    issue.add_argument("--public-key", type=Path, default=PUBLIC_KEY_PATH)
    issue.add_argument("--tuple", type=Path, default=a1_release_tuple.TUPLE_PATH)
    issue.add_argument("--bundle", type=Path, required=True)
    issue.add_argument("--rebuild-bundle", type=Path, required=True)
    issue.add_argument("--restore-receipt", type=Path, required=True)
    issue.add_argument("--engineering-receipt", type=Path, required=True)
    issue.add_argument("--output", type=Path, required=True)
    issue.add_argument("--issued-at", type=_time_argument, required=True)
    issue.add_argument("--expires-at", type=_time_argument, required=True)
    issue.add_argument("--acknowledge-candidate-holds", action="store_true")
    validate = commands.add_parser("validate", help="validate the tracked detached attestation")
    validate.add_argument("--root", type=Path, default=Path("."))
    validate.add_argument("--attestation", type=Path)
    validate.add_argument("--public-key", type=Path)
    validate.add_argument("--bundle", type=Path)
    validate.add_argument("--rebuild-bundle", type=Path)
    validate.add_argument("--restore-receipt", type=Path)
    validate.add_argument("--engineering-receipt", type=Path)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "issue":
            _require(arguments.acknowledge_candidate_holds is True, "--acknowledge-candidate-holds is required")
            root = arguments.root.resolve()
            body = prepare_body(
                root=root,
                tuple_path=(root / arguments.tuple) if not arguments.tuple.is_absolute() else arguments.tuple,
                public_key_path=(root / arguments.public_key) if not arguments.public_key.is_absolute() else arguments.public_key,
                bundle_path=arguments.bundle,
                rebuild_bundle_path=arguments.rebuild_bundle,
                restore_receipt_path=arguments.restore_receipt,
                engineering_receipt_path=arguments.engineering_receipt,
                issued_at=arguments.issued_at,
                expires_at=arguments.expires_at,
            )
            private_payload = _regular_payload(arguments.private_key, label="promotion private key", owner_only=True)
            public_path = (root / arguments.public_key) if not arguments.public_key.is_absolute() else arguments.public_key
            public_payload = _regular_payload(public_path, label="promotion public key")
            signed = sign_body(body, private_key_payload=private_payload, public_key_payload=public_payload)
            output = _write_exclusive(arguments.output, canonical_json(signed))
            result = {
                "attestation_sha256": _sha256_file(output),
                "bundle_sha256": body["bundle_sha256"],
                "output": str(output),
                "production_release_approved": False,
                "status": "PASS_PROMOTION_ATTESTATION_ISSUED",
                "tuple_sha256": body["tuple_sha256"],
            }
        else:
            result = validate_attestation(
                root=arguments.root,
                attestation_path=arguments.attestation,
                public_key_path=arguments.public_key,
                bundle_path=arguments.bundle,
                rebuild_bundle_path=arguments.rebuild_bundle,
                restore_receipt_path=arguments.restore_receipt,
                engineering_receipt_path=arguments.engineering_receipt,
            )
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except (OSError, PromotionAttestationError, a1_release_tuple.A1ReleaseTupleError) as exc:
        print(json.dumps({"reason": str(exc), "status": "FAIL_CLOSED"}, ensure_ascii=True, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
