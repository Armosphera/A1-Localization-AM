#!/usr/bin/env python3
"""Issue and verify the signed A1 Suite successor-candidate release tuple."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from release_files import EXCLUDE_PATHS, iter_release_files, portable_source_mode, sha256_file  # noqa: E402

PRODUCT = "A1 Suite, built on Odoo Community 19"
TUPLE_PATH = Path("release/a1-suite-release-tuple.json")
PUBLIC_KEY_PATH = Path("release/a1-suite-successor-ed25519-public.pem")
MAX_JSON_BYTES = 512 * 1024
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
SOURCE_EXCLUSIONS = {
    PurePosixPath(TUPLE_PATH.as_posix()),
    *EXCLUDE_PATHS,
}
REQUIRED_HOLDS = (
    "native_linux_production_site_backup_restore_certification",
    "optional_customer_connector_provider_and_channel_certifications",
)
OWNER_AUTHORIZATION_KEYS = {
    "schema_version",
    "gate",
    "status",
    "issued_at",
    "owner",
    "authorization_scope",
    "non_waivable_limits",
    "provenance",
}
BODY_KEYS = {
    "approval_scope",
    "base_release",
    "engineering_evidence_sha256",
    "expires_at",
    "git_status_sha256",
    "git_worktree_clean",
    "h2_completion_sha256",
    "h2_graph_sha256",
    "h2_total_approved_decisions",
    "h2_total_approved_occurrences",
    "h3_completion_sha256",
    "install_matrix_sha256",
    "issued_at",
    "module_policy_sha256",
    "oca_pins_sha256",
    "odoo_image_digest",
    "odoo_source_lock_sha256",
    "owner_authorization_sha256",
    "owner_approval_provenance",
    "postgres_image_digest",
    "product",
    "production_release_approved",
    "promotion_ready",
    "release_effect",
    "required_holds",
    "schema_version",
    "source_file_count",
    "source_manifest_sha256",
    "source_revision",
    "source_state_kind",
    "status",
    "version",
}
TUPLE_KEYS = {"body", "public_key_sha256", "signature_algorithm", "signature_base64"}


class A1ReleaseTupleError(ValueError):
    """Raised when a successor tuple is unsafe, ambiguous, or stale."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise A1ReleaseTupleError(message)


def canonical_json(value: Any) -> bytes:
    try:
        return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    except (TypeError, ValueError) as exc:
        raise A1ReleaseTupleError("release tuple value is not canonically serializable") from exc


def _strict_json_bytes(payload: bytes, *, label: str) -> dict[str, Any]:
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
        raise A1ReleaseTupleError(f"{label} is not valid JSON") from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    _require(payload == canonical_json(value), f"{label} is not canonical JSON")
    return value


def _strict_json_file(path: Path, *, label: str, maximum: int = MAX_JSON_BYTES) -> dict[str, Any]:
    candidate = path.expanduser().absolute()
    _require(candidate.is_file() and not candidate.is_symlink(), f"{label} is missing or symbolic")
    payload = candidate.read_bytes()
    _require(len(payload) <= maximum, f"{label} exceeds its size limit")
    return _strict_json_bytes(payload, label=label)


def _canonical_timestamp(value: Any, *, field: str) -> dt.datetime:
    _require(isinstance(value, str), f"release tuple {field} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise A1ReleaseTupleError(f"release tuple {field} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"release tuple {field} lacks timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"release tuple {field} is not canonical UTC")
    return normalized


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def manifest_sha256(records: list[dict[str, Any]]) -> str:
    """Return the canonical digest used by signed source manifests."""
    return _sha256_json(records)


def _stable_record(path: Path, *, root: Path, relative: PurePosixPath) -> dict[str, Any]:
    before = path.lstat()
    payload = path.read_bytes()
    after = path.lstat()
    _require(
        stat.S_ISREG(after.st_mode)
        and not stat.S_ISLNK(after.st_mode)
        and (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
        == (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
        and len(payload) == after.st_size,
        f"source file changed while hashing: {relative}",
    )
    return {
        "mode": f"{portable_source_mode(path):04o}",
        "path": relative.as_posix(),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }


def source_manifest(root: Path) -> list[dict[str, Any]]:
    base = root.resolve()
    records = [
        _stable_record(path, root=base, relative=relative)
        for path, relative in iter_release_files(base)
        if relative not in SOURCE_EXCLUSIONS
    ]
    _require(records and len({item["path"] for item in records}) == len(records), "source manifest is empty or duplicated")
    return records


def _git(root: Path, *arguments: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *arguments],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise A1ReleaseTupleError("Git source identity cannot be resolved") from exc
    return result.stdout.strip()


def _source_scope_equal(root: Path, left: str, right: str, exclusions: list[str]) -> bool:
    """Return whether two revisions have identical signed-source trees."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "diff", "--quiet", left, right, "--", ".", *exclusions],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise A1ReleaseTupleError("Git signed-source comparison cannot be resolved") from exc
    _require(result.returncode in {0, 1}, "Git signed-source comparison failed")
    return result.returncode == 0


def source_status_lines(root: Path) -> list[str]:
    """Return sorted Git status lines that affect the signed source identity."""
    excluded = {item.as_posix() for item in SOURCE_EXCLUSIONS}
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain=v1", "--untracked-files=all"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
            env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise A1ReleaseTupleError("Git source status cannot be resolved") from exc
    lines = []
    for line in result.stdout.splitlines():
        path = line[3:].split(" -> ")[-1]
        if path not in excluded:
            lines.append(line)
    lines.sort()
    return lines


def _git_state(root: Path) -> tuple[str, bool]:
    lines = source_status_lines(root)
    return hashlib.sha256(("\n".join(lines) + ("\n" if lines else "")).encode()).hexdigest(), not lines


def source_revision(root: Path) -> str:
    """Return the newest commit that changes the signed source identity."""
    exclusions = [f":(exclude){path.as_posix()}" for path in sorted(SOURCE_EXCLUSIONS, key=str)]
    revision = _git(root, "rev-list", "-1", "HEAD", "--", ".", *exclusions)
    while REVISION_RE.fullmatch(revision) is not None:
        revision_and_parents = _git(root, "rev-list", "--parents", "-n", "1", revision).split()
        equivalent_parent = next(
            (
                parent
                for parent in revision_and_parents[1:]
                if _source_scope_equal(root, revision, parent, exclusions)
            ),
            None,
        )
        if equivalent_parent is None:
            break
        revision = _git(root, "rev-list", "-1", equivalent_parent, "--", ".", *exclusions)
    _require(REVISION_RE.fullmatch(revision) is not None, "Git signed-source revision is invalid")
    return revision


def _owner_file(path: Path, *, label: str, maximum: int = 1024 * 1024) -> bytes:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise A1ReleaseTupleError(f"{label} cannot be opened") from exc
    try:
        info = os.fstat(descriptor)
        _require(
            stat.S_ISREG(info.st_mode)
            and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and 0 < info.st_size <= maximum,
            f"{label} must be an owner-only mode 0600 regular file",
        )
        payload = os.read(descriptor, maximum + 1)
        after = os.fstat(descriptor)
        _require(
            len(payload) <= maximum
            and (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            f"{label} changed while being read",
        )
        return payload
    finally:
        os.close(descriptor)


def _write_new(path: Path, payload: bytes, *, mode: int, owner_parent: bool, label: str) -> Path:
    candidate = path.expanduser().absolute()
    parent = candidate.parent
    parent.mkdir(parents=True, exist_ok=True, mode=0o700 if owner_parent else 0o755)
    info = parent.lstat()
    _require(
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_uid == os.getuid()
        and (not owner_parent or not stat.S_IMODE(info.st_mode) & 0o077)
        and not candidate.exists()
        and not candidate.is_symlink(),
        f"{label} requires a new safe output path",
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, mode)
    except OSError as exc:
        raise A1ReleaseTupleError(f"{label} cannot be written") from exc
    return candidate


def generate_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
    key = Ed25519PrivateKey.generate()
    private_payload = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_payload = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private = _write_new(private_path, private_payload, mode=0o600, owner_parent=True, label="release private key")
    try:
        public = _write_new(public_path, public_payload, mode=0o644, owner_parent=False, label="release public key")
    except Exception:
        private.unlink(missing_ok=True)
        raise
    return private, public


def _public_key(payload: bytes) -> Ed25519PublicKey:
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise A1ReleaseTupleError("release public key is invalid") from exc
    _require(isinstance(key, Ed25519PublicKey), "release public key is not Ed25519")
    return key


def _private_key(payload: bytes) -> Ed25519PrivateKey:
    try:
        key = serialization.load_pem_private_key(payload, password=None)
    except (TypeError, ValueError) as exc:
        raise A1ReleaseTupleError("release private key is invalid") from exc
    _require(isinstance(key, Ed25519PrivateKey), "release private key is not Ed25519")
    return key


def owner_authorization_provenance(payload: bytes) -> str:
    """Validate the exact owner receipt and return its signed provenance text."""
    value = _strict_json_bytes(payload, label="owner authorization")
    _require(set(value) == OWNER_AUTHORIZATION_KEYS, "owner authorization fields drifted")
    issued_at = value.get("issued_at")
    _require(
        value.get("schema_version") == 1
        and value.get("gate") == "OWNER_BLANKET_REVIEW_AUTHORIZATION"
        and value.get("status") == "AUTHORIZED"
        and value.get("owner") == "Samvel Stepanyan"
        and isinstance(issued_at, str)
        and re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}", issued_at) is not None,
        "owner authorization identity is invalid",
    )
    for field in ("authorization_scope", "non_waivable_limits"):
        items = value.get(field)
        _require(
            isinstance(items, list)
            and bool(items)
            and all(isinstance(item, str) and item.strip() for item in items),
            f"owner authorization {field} is invalid",
        )
    expected = (
        f"Processed by AI under the owner's explicit {issued_at} blanket authorization "
        "in the active Codex task."
    )
    _require(value.get("provenance") == expected, "owner authorization provenance is invalid")
    return expected


def _public_json(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    _require(path.is_file() and not path.is_symlink(), f"required public evidence is missing: {relative}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise A1ReleaseTupleError(f"required public evidence is invalid: {relative}") from exc
    _require(isinstance(value, dict), f"required public evidence must be an object: {relative}")
    return value


def build_body(
    *,
    root: Path,
    authorization_sha256: str,
    engineering_evidence_sha256: str,
    owner_approval_provenance: str,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> dict[str, Any]:
    root = root.resolve()
    _require(SHA256_RE.fullmatch(authorization_sha256) is not None, "owner authorization hash is invalid")
    _require(SHA256_RE.fullmatch(engineering_evidence_sha256) is not None, "engineering evidence hash is invalid")
    _require(
        isinstance(owner_approval_provenance, str)
        and owner_approval_provenance.startswith("Processed by AI under the owner's explicit ")
        and owner_approval_provenance.endswith(" blanket authorization in the active Codex task."),
        "owner approval provenance is invalid",
    )
    issued = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expires = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(issued < expires <= issued + dt.timedelta(days=366), "successor tuple validity window is invalid")

    completion = _public_json(root, "data/review/translation_h2_completion.json")
    h3_completion = _public_json(root, "data/review/arlis_39n_coa_h3_completion.json")
    matrix = _public_json(root, "data/governance/odoo_install_matrix_v0.8.json")
    _require(
        completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("release_effect") == "PASS"
        and completion.get("exact_graph_review_pending_occurrences") == 0
        and completion.get("production_translation_approved") is True,
        "H2 completion is not release-eligible",
    )
    _require(
        h3_completion.get("status") == "PASS_H3_COMPLETE"
        and h3_completion.get("release_effect") == "PASS_REFERENCE_SEED_PROMOTED"
        and h3_completion.get("approved_row_count") == 961
        and h3_completion.get("pending_row_count") == 0
        and h3_completion.get("native_odoo_accounting_authorized") is False
        and h3_completion.get("promoted_seed_sha256")
        == sha256_file(root / "addons_a1/a1_l10n_am_coa_reference/data/a1.coa.account.csv"),
        "H3 completion is not release-eligible",
    )
    runtime = matrix.get("optional_docker_runtime", {})
    odoo_image = runtime.get("odoo_image")
    postgres_image = runtime.get("postgres_image")
    _require(
        isinstance(odoo_image, str)
        and "@sha256:" in odoo_image
        and isinstance(postgres_image, str)
        and "@sha256:" in postgres_image,
        "runtime image digests are not exact",
    )
    records = source_manifest(root)
    git_status_sha256, clean = _git_state(root)
    revision = source_revision(root)
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    _require(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?", version) is not None, "VERSION is invalid")
    return {
        "schema_version": 2,
        "status": "SIGNED_SUCCESSOR_CANDIDATE",
        "release_effect": "CLOSES_MISSING_SIGNED_SUCCESSOR_TUPLE",
        "approval_scope": "owner_authorized_local_successor_candidate",
        "production_release_approved": False,
        "promotion_ready": False,
        "product": PRODUCT,
        "version": version,
        "base_release": "v1.0.0",
        "issued_at": issued.isoformat().replace("+00:00", "Z"),
        "expires_at": expires.isoformat().replace("+00:00", "Z"),
        "source_revision": revision,
        "source_state_kind": "exact_content_manifest_over_current_worktree",
        "git_worktree_clean": clean,
        "git_status_sha256": git_status_sha256,
        "source_file_count": len(records),
        "source_manifest_sha256": _sha256_json(records),
        "owner_authorization_sha256": authorization_sha256,
        "engineering_evidence_sha256": engineering_evidence_sha256,
        "owner_approval_provenance": owner_approval_provenance,
        "h2_completion_sha256": sha256_file(root / "data/review/translation_h2_completion.json"),
        "h2_graph_sha256": completion["graph_sha256"],
        "h2_total_approved_decisions": completion["total_approved_decisions"],
        "h2_total_approved_occurrences": completion["total_approved_occurrences"],
        "h3_completion_sha256": sha256_file(root / "data/review/arlis_39n_coa_h3_completion.json"),
        "install_matrix_sha256": sha256_file(root / "data/governance/odoo_install_matrix_v0.8.json"),
        "oca_pins_sha256": sha256_file(root / "addons_oca/pins.yml"),
        "module_policy_sha256": sha256_file(root / "release/module_policy.yml"),
        "odoo_source_lock_sha256": sha256_file(root / "vendor/source/odoo-community-19-source.lock.json"),
        "odoo_image_digest": odoo_image,
        "postgres_image_digest": postgres_image,
        "required_holds": list(REQUIRED_HOLDS),
    }


def issue(body: dict[str, Any], *, private_key_payload: bytes, public_key_payload: bytes) -> dict[str, Any]:
    _validate_body(body, now=None)
    private = _private_key(private_key_payload)
    expected_public = private.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    _require(expected_public == public_key_payload, "release public and private keys do not match")
    signature = private.sign(canonical_json(body))
    return {
        "body": body,
        "public_key_sha256": hashlib.sha256(public_key_payload).hexdigest(),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(signature).decode("ascii"),
    }


def verify_signed_payload(
    tuple_payload: bytes,
    public_key_payload: bytes,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Verify canonical tuple bytes and their Ed25519 signature without a filesystem."""
    value = _strict_json_bytes(tuple_payload, label="signed successor tuple")
    _require(set(value) == TUPLE_KEYS, "signed successor tuple fields drifted")
    body = value.get("body")
    _validate_body(body, now=now)
    _require(
        hashlib.sha256(public_key_payload).hexdigest() == value["public_key_sha256"],
        "successor tuple public key identity differs",
    )
    _require(value["signature_algorithm"] == "Ed25519", "successor tuple signature algorithm is invalid")
    try:
        signature = base64.b64decode(value["signature_base64"], validate=True)
        _public_key(public_key_payload).verify(signature, canonical_json(body))
    except (ValueError, InvalidSignature) as exc:
        raise A1ReleaseTupleError("successor tuple signature is invalid") from exc
    return value


def _validate_body(body: Any, *, now: dt.datetime | None) -> None:
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "successor tuple body fields drifted")
    issued = _canonical_timestamp(body["issued_at"], field="issued_at")
    expires = _canonical_timestamp(body["expires_at"], field="expires_at")
    reference = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    _require(issued < expires and reference <= expires, "successor tuple is expired or has an invalid window")
    _require(
        body["schema_version"] == 2
        and body["status"] == "SIGNED_SUCCESSOR_CANDIDATE"
        and body["release_effect"] == "CLOSES_MISSING_SIGNED_SUCCESSOR_TUPLE"
        and body["approval_scope"] == "owner_authorized_local_successor_candidate"
        and body["production_release_approved"] is False
        and body["promotion_ready"] is False
        and body["product"] == PRODUCT
        and body["base_release"] == "v1.0.0"
        and body["source_state_kind"] == "exact_content_manifest_over_current_worktree"
        and type(body["git_worktree_clean"]) is bool
        and body["required_holds"] == list(REQUIRED_HOLDS),
        "successor tuple candidate boundary is invalid",
    )
    for field in (
        "engineering_evidence_sha256",
        "git_status_sha256",
        "h2_completion_sha256",
        "h2_graph_sha256",
        "h3_completion_sha256",
        "install_matrix_sha256",
        "module_policy_sha256",
        "oca_pins_sha256",
        "odoo_source_lock_sha256",
        "owner_authorization_sha256",
        "source_manifest_sha256",
    ):
        _require(isinstance(body[field], str) and SHA256_RE.fullmatch(body[field]), f"successor tuple {field} is invalid")
    _require(
        isinstance(body["source_file_count"], int)
        and body["source_file_count"] > 0
        and isinstance(body["h2_total_approved_decisions"], int)
        and body["h2_total_approved_decisions"] > 0
        and isinstance(body["h2_total_approved_occurrences"], int)
        and body["h2_total_approved_occurrences"] >= body["h2_total_approved_decisions"]
        and REVISION_RE.fullmatch(body["source_revision"]),
        "successor tuple counts or source revision are invalid",
    )


def validate_tuple(
    *,
    root: Path,
    tuple_path: Path | None = None,
    public_key_path: Path | None = None,
    authorization_path: Path | None = None,
    engineering_evidence_path: Path | None = None,
    extracted_source: bool = False,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    root = root.resolve()
    tuple_file = tuple_path or (root / TUPLE_PATH)
    public_file = public_key_path or (root / PUBLIC_KEY_PATH)
    _require(tuple_file.is_file() and not tuple_file.is_symlink(), "signed successor tuple is missing or symbolic")
    tuple_payload = tuple_file.read_bytes()
    _require(
        public_file.is_file()
        and not public_file.is_symlink()
        and public_file.stat().st_size <= 16 * 1024,
        "successor tuple public key is missing, symbolic, or oversized",
    )
    public_payload = public_file.read_bytes()
    value = verify_signed_payload(tuple_payload, public_payload, now=now)
    body = value["body"]

    records = source_manifest(root)
    completion = _public_json(root, "data/review/translation_h2_completion.json")
    h3_completion = _public_json(root, "data/review/arlis_39n_coa_h3_completion.json")
    _require(
        body["source_manifest_sha256"] == _sha256_json(records)
        and body["source_file_count"] == len(records)
        and body["h2_completion_sha256"] == sha256_file(root / "data/review/translation_h2_completion.json")
        and body["h2_graph_sha256"] == completion.get("graph_sha256")
        and body["h3_completion_sha256"] == sha256_file(root / "data/review/arlis_39n_coa_h3_completion.json")
        and h3_completion.get("promoted_seed_sha256")
        == sha256_file(root / "addons_a1/a1_l10n_am_coa_reference/data/a1.coa.account.csv")
        and body["install_matrix_sha256"] == sha256_file(root / "data/governance/odoo_install_matrix_v0.8.json")
        and body["oca_pins_sha256"] == sha256_file(root / "addons_oca/pins.yml")
        and body["module_policy_sha256"] == sha256_file(root / "release/module_policy.yml")
        and body["odoo_source_lock_sha256"] == sha256_file(root / "vendor/source/odoo-community-19-source.lock.json"),
        "successor tuple no longer matches the exact source or public evidence",
    )
    if extracted_source:
        git_metadata = root / ".git"
        _require(
            not git_metadata.exists()
            and not git_metadata.is_symlink()
            and body["git_worktree_clean"] is True
            and body["git_status_sha256"] == hashlib.sha256(b"").hexdigest(),
            "extracted source requires absent Git metadata and a signed clean-worktree state",
        )
    else:
        git_status_sha256, clean = _git_state(root)
        _require(
            body["git_status_sha256"] == git_status_sha256
            and body["git_worktree_clean"] is clean
            and body["source_revision"] == source_revision(root),
            "successor tuple no longer matches the exact Git source state",
        )
    if authorization_path is not None:
        authorization_payload = _owner_file(authorization_path, label="owner authorization")
        _require(
            hashlib.sha256(authorization_payload).hexdigest() == body["owner_authorization_sha256"],
            "successor tuple owner authorization hash differs",
        )
        _require(
            owner_authorization_provenance(authorization_payload) == body["owner_approval_provenance"],
            "successor tuple owner authorization provenance differs",
        )
    if engineering_evidence_path is not None:
        evidence_payload = _owner_file(engineering_evidence_path, label="engineering evidence")
        _require(
            hashlib.sha256(evidence_payload).hexdigest() == body["engineering_evidence_sha256"],
            "successor tuple engineering evidence hash differs",
        )
        evidence = _strict_json_bytes(evidence_payload, label="engineering evidence")
        _require(
            evidence.get("status") == "PASS_SUCCESSOR_TUPLE_ENGINEERING_PREFLIGHT"
            and evidence.get("release_effect") == "AUTHORIZE_SIGNED_CANDIDATE_TUPLE_ONLY",
            "successor tuple engineering evidence is not passing",
        )
    return value


def _timestamp(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include timezone")
    return parsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen")
    keygen.add_argument("--private-key", type=Path, required=True)
    keygen.add_argument("--public-key", type=Path, default=ROOT / PUBLIC_KEY_PATH)
    issue_parser = commands.add_parser("issue")
    issue_parser.add_argument("--private-key", type=Path, required=True)
    issue_parser.add_argument("--public-key", type=Path, default=ROOT / PUBLIC_KEY_PATH)
    issue_parser.add_argument("--authorization", type=Path, required=True)
    issue_parser.add_argument("--engineering-evidence", type=Path, required=True)
    issue_parser.add_argument("--output", type=Path, default=ROOT / TUPLE_PATH)
    issue_parser.add_argument("--issued-at", type=_timestamp, required=True)
    issue_parser.add_argument("--expires-at", type=_timestamp, required=True)
    issue_parser.add_argument("--acknowledge-candidate-holds", action="store_true")
    validate_parser = commands.add_parser("validate")
    validate_parser.add_argument("--tuple", type=Path, default=ROOT / TUPLE_PATH)
    validate_parser.add_argument("--public-key", type=Path, default=ROOT / PUBLIC_KEY_PATH)
    validate_parser.add_argument("--authorization", type=Path)
    validate_parser.add_argument("--engineering-evidence", type=Path)
    validate_parser.add_argument("--extracted-source", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        if args.command == "keygen":
            private, public = generate_keypair(args.private_key, args.public_key)
            print(f"[a1-release-tuple] PASS keygen public_key_sha256={sha256_file(public)} private_key={private}")
            return 0
        if args.command == "validate":
            value = validate_tuple(
                root=root,
                tuple_path=args.tuple,
                public_key_path=args.public_key,
                authorization_path=args.authorization,
                engineering_evidence_path=args.engineering_evidence,
                extracted_source=args.extracted_source,
            )
            print(f"[a1-release-tuple] PASS tuple_sha256={_sha256_json(value)} status={value['body']['status']}")
            return 0
        _require(args.acknowledge_candidate_holds is True, "--acknowledge-candidate-holds is required")
        authorization_payload = _owner_file(args.authorization, label="owner authorization")
        approval_provenance = owner_authorization_provenance(authorization_payload)
        engineering_payload = _owner_file(args.engineering_evidence, label="engineering evidence")
        engineering = _strict_json_bytes(engineering_payload, label="engineering evidence")
        _require(
            engineering.get("status") == "PASS_SUCCESSOR_TUPLE_ENGINEERING_PREFLIGHT"
            and engineering.get("release_effect") == "AUTHORIZE_SIGNED_CANDIDATE_TUPLE_ONLY",
            "engineering evidence does not authorize candidate tuple issuance",
        )
        public_payload = args.public_key.read_bytes()
        body = build_body(
            root=root,
            authorization_sha256=hashlib.sha256(authorization_payload).hexdigest(),
            engineering_evidence_sha256=hashlib.sha256(engineering_payload).hexdigest(),
            owner_approval_provenance=approval_provenance,
            issued_at=args.issued_at,
            expires_at=args.expires_at,
        )
        value = issue(
            body,
            private_key_payload=_owner_file(args.private_key, label="release private key", maximum=16 * 1024),
            public_key_payload=public_payload,
        )
        output = _write_new(args.output, canonical_json(value), mode=0o644, owner_parent=False, label="signed successor tuple")
        validate_tuple(
            root=root,
            tuple_path=output,
            public_key_path=args.public_key,
            authorization_path=args.authorization,
            engineering_evidence_path=args.engineering_evidence,
        )
        print(f"[a1-release-tuple] PASS issued={output} tuple_sha256={sha256_file(output)}")
        return 0
    except (OSError, A1ReleaseTupleError) as exc:
        print(f"[a1-release-tuple] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
