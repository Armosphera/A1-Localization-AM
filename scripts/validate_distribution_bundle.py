#!/usr/bin/env python3
"""Validate A1 Suite source distribution integrity and production state."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

import a1_release_tuple
from release_files import (
    UnsafeReleasePath,
    normalized_relative_path,
    sha256_bytes,
    should_exclude,
)
from validate_odoo_source_lock import (
    DEFAULT_LOCK as ODOO_SOURCE_LOCK,
)
from validate_odoo_source_lock import (
    OdooSourceLockError,
)
from validate_odoo_source_lock import (
    validate_embedded as validate_embedded_odoo_source,
)

PRODUCT = "A1 Suite, built on Odoo Community 19"
TOP_PATTERN = re.compile(r"a1-suite-[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?-source")
MANIFEST = PurePosixPath("distribution/DISTRIBUTION_MANIFEST.json")
CHECKSUMS = PurePosixPath("distribution/CHECKSUMS.sha256")
SIGNED_TUPLE = PurePosixPath("source/release/a1-suite-release-tuple.json")
SIGNED_TUPLE_PUBLIC_KEY = PurePosixPath("source/release/a1-suite-successor-ed25519-public.pem")
REQUIRED_METADATA = {
    PurePosixPath("distribution/CORRESPONDING_SOURCE_NOTICE.md"),
    MANIFEST,
    PurePosixPath("distribution/LICENSE_INVENTORY.json"),
    PurePosixPath("distribution/SBOM.cdx.json"),
    CHECKSUMS,
}
REQUIRED_SOURCE_FILES = {
    PurePosixPath("source/AGENTS.md"),
    PurePosixPath("source/README.md"),
    PurePosixPath("source/VERSION"),
    PurePosixPath("source/addons_oca/pins.yml"),
    PurePosixPath("source/data/governance/distribution_bundle_policy.json"),
    PurePosixPath("source/data/governance/product_identity.json"),
    PurePosixPath("source/data/governance/python_dependency_license_lock.json"),
    PurePosixPath("source/mcp/a1-legacy-erp-mcp/package-lock.json"),
    PurePosixPath("source/mcp/a1-legal-rag-mcp/package-lock.json"),
    PurePosixPath("source/packaging/onprem/lock.json"),
    PurePosixPath("source/packaging/onprem/apply-egress-firewall.sh"),
    PurePosixPath("source/packaging/onprem/docker-compose.onprem.yml"),
    PurePosixPath("source/pyproject.toml"),
    PurePosixPath("source/requirements.txt"),
    PurePosixPath("source/scripts/validate_onprem_deployment.py"),
}
REQUIRED_SOURCE_PREFIXES = (
    PurePosixPath("source/addons_a1"),
    PurePosixPath("source/addons_oca"),
    PurePosixPath("source/packaging/onprem"),
    PurePosixPath("source/scripts"),
    PurePosixPath("source/tests"),
    PurePosixPath("source/vendor/python"),
    PurePosixPath("source/vendor/source"),
)
MAXIMUM_ARCHIVE_ENTRIES = 100000
MAXIMUM_UNCOMPRESSED_BYTES = 4294967296
PORTABLE_FILE_MODES = {"0644", "0755"}


class DistributionValidationError(ValueError):
    """Raised for any malformed, unsafe, or inconsistent bundle."""


def _validate_embedded_successor_tuple(
    files: dict[PurePosixPath, bytes],
    payloads: dict[PurePosixPath, dict[str, Any]],
    *,
    production_ready: bool,
    require_source_binding: bool = True,
) -> dict[str, Any] | None:
    tuple_present = SIGNED_TUPLE in files
    key_present = SIGNED_TUPLE_PUBLIC_KEY in files
    if not tuple_present and not key_present:
        if production_ready:
            raise DistributionValidationError("production bundle has no signed successor tuple")
        return None
    if not tuple_present or not key_present:
        raise DistributionValidationError("signed successor tuple or public key is incomplete")
    try:
        value = a1_release_tuple.verify_signed_payload(files[SIGNED_TUPLE], files[SIGNED_TUPLE_PUBLIC_KEY])
    except a1_release_tuple.A1ReleaseTupleError as exc:
        raise DistributionValidationError(f"embedded signed successor tuple is invalid: {exc}") from exc

    records: list[dict[str, Any]] = []
    for archive_path, record in sorted(payloads.items(), key=lambda item: item[0].as_posix()):
        if not archive_path.parts or archive_path.parts[0] != "source" or len(archive_path.parts) < 2:
            continue
        source_path = PurePosixPath(*archive_path.parts[1:])
        if source_path in a1_release_tuple.SOURCE_EXCLUSIONS:
            continue
        records.append(
            {
                "mode": record["mode"],
                "path": source_path.as_posix(),
                "sha256": record["sha256"],
                "size": record["size"],
            }
        )

    body = value["body"]
    # The tuple is a RELEASE identity: it pins the exact source manifest it was
    # signed against, so any branch that adds or edits a source file breaks this
    # binding by construction. Requiring it on routine builds means only a tree
    # identical to the signed one can ever pass, which blocks all feature work.
    # The signature above is verified unconditionally -- that is the integrity
    # property. This equality is the release-identity property, and callers that
    # are not validating a release candidate may skip it.
    source_bound = (
        body["source_file_count"] == len(records)
        and body["source_manifest_sha256"] == a1_release_tuple.manifest_sha256(records)
    )
    if require_source_binding and not source_bound:
        raise DistributionValidationError("embedded signed successor tuple does not match bundled source payloads")

    evidence_paths = {
        "h2_completion_sha256": PurePosixPath("source/data/review/translation_h2_completion.json"),
        "install_matrix_sha256": PurePosixPath("source/data/governance/odoo_install_matrix_v0.8.json"),
        "oca_pins_sha256": PurePosixPath("source/addons_oca/pins.yml"),
        "module_policy_sha256": PurePosixPath("source/release/module_policy.yml"),
        "odoo_source_lock_sha256": PurePosixPath("source/vendor/source/odoo-community-19-source.lock.json"),
    }
    for field, path in evidence_paths.items():
        if path not in files or hashlib.sha256(files[path]).hexdigest() != body[field]:
            raise DistributionValidationError(f"embedded signed successor tuple evidence differs: {path}")

    try:
        completion = json.loads(files[evidence_paths["h2_completion_sha256"]])
        matrix = json.loads(files[evidence_paths["install_matrix_sha256"]])
    except (KeyError, UnicodeError, json.JSONDecodeError) as exc:
        raise DistributionValidationError("signed successor public evidence is invalid JSON") from exc
    runtime = matrix.get("optional_docker_runtime", {})
    if (
        completion.get("graph_sha256") != body["h2_graph_sha256"]
        or completion.get("total_approved_decisions") != body["h2_total_approved_decisions"]
        or completion.get("total_approved_occurrences") != body["h2_total_approved_occurrences"]
        or runtime.get("odoo_image") != body["odoo_image_digest"]
        or runtime.get("postgres_image") != body["postgres_image_digest"]
    ):
        raise DistributionValidationError("embedded signed successor tuple semantic evidence differs")

    if production_ready and (
        body["git_worktree_clean"] is not True
        or body["production_release_approved"] is not True
        or body["promotion_ready"] is not True
        or body["required_holds"]
    ):
        raise DistributionValidationError("production bundle uses a candidate-only successor tuple")
    return {
        "git_worktree_clean": body["git_worktree_clean"],
        "production_release_approved": body["production_release_approved"],
        "promotion_ready": body["promotion_ready"],
        "required_holds": body["required_holds"],
        "source_file_count": body["source_file_count"],
        "source_manifest_sha256": body["source_manifest_sha256"],
        "status": body["status"],
        "tuple_sha256": hashlib.sha256(files[SIGNED_TUPLE]).hexdigest(),
    }


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DistributionValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _member_path(name: str) -> PurePosixPath:
    if "\\" in name:
        raise DistributionValidationError(f"backslash in archive member: {name}")
    try:
        return normalized_relative_path(name.rstrip("/"))
    except UnsafeReleasePath as exc:
        raise DistributionValidationError(str(exc)) from exc


def _payload_map(manifest: dict[str, Any]) -> dict[PurePosixPath, dict[str, Any]]:
    records = manifest.get("payloads")
    if not isinstance(records, list) or manifest.get("payload_count") != len(records):
        raise DistributionValidationError("manifest payload count is invalid")
    result: dict[PurePosixPath, dict[str, Any]] = {}
    for record in records:
        if not isinstance(record, dict) or set(record) != {"mode", "path", "sha256", "size"}:
            raise DistributionValidationError("manifest payload record shape is invalid")
        path = _member_path(record["path"])
        if path in result:
            raise DistributionValidationError(f"duplicate manifest payload: {path}")
        if (
            not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
            or not isinstance(record["size"], int)
            or record["size"] < 0
            or not re.fullmatch(r"[0-7]{4}", record["mode"])
            or record["mode"] not in PORTABLE_FILE_MODES
        ):
            raise DistributionValidationError(f"invalid manifest payload metadata: {path}")
        result[path] = record
    return result


def validate(
    path: Path,
    *,
    require_production_ready: bool = False,
    require_source_binding: bool = True,
) -> dict[str, Any]:
    path = path.resolve()
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise DistributionValidationError("bundle is not a readable ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAXIMUM_ARCHIVE_ENTRIES:
            raise DistributionValidationError("archive entry limit exceeded")
        if sum(info.file_size for info in infos) > MAXIMUM_UNCOMPRESSED_BYTES:
            raise DistributionValidationError("archive uncompressed-size limit exceeded")
        names = [info.filename for info in infos]
        if len(names) != len(set(names)):
            raise DistributionValidationError("archive contains duplicate member names")
        tops: set[str] = set()
        files: dict[PurePosixPath, bytes] = {}
        file_modes: dict[PurePosixPath, str] = {}
        total_bytes = 0
        for info in infos:
            member = _member_path(info.filename)
            tops.add(member.parts[0])
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise DistributionValidationError(f"archive symlink is forbidden: {member}")
            if info.is_dir():
                continue
            if not stat.S_ISREG(mode):
                raise DistributionValidationError(f"archive non-regular member is forbidden: {member}")
            permissions = stat.S_IMODE(mode)
            if f"{permissions:04o}" not in PORTABLE_FILE_MODES:
                raise DistributionValidationError(f"archive member mode is not portable: {member}")
            if len(member.parts) < 2:
                raise DistributionValidationError(f"member is outside the archive root: {member}")
            relative = PurePosixPath(*member.parts[1:])
            if relative.parts[0] == "source" and should_exclude(PurePosixPath(*relative.parts[1:])):
                raise DistributionValidationError(f"excluded source path is present: {relative}")
            payload = archive.read(info)
            files[relative] = payload
            file_modes[relative] = f"{permissions:04o}"
            total_bytes += len(payload)
        if len(tops) != 1:
            raise DistributionValidationError("archive must have exactly one top-level directory")
        top = next(iter(tops))
        if not TOP_PATTERN.fullmatch(top):
            raise DistributionValidationError(f"archive top-level identity is invalid: {top}")
        if not REQUIRED_METADATA.issubset(files):
            missing = sorted(str(item) for item in REQUIRED_METADATA - set(files))
            raise DistributionValidationError(f"required distribution metadata is missing: {missing}")
        if not REQUIRED_SOURCE_FILES.issubset(files):
            missing = sorted(str(item) for item in REQUIRED_SOURCE_FILES - set(files))
            raise DistributionValidationError(f"required source files are missing: {missing}")
        for prefix in REQUIRED_SOURCE_PREFIXES:
            if not any(prefix in path.parents for path in files):
                raise DistributionValidationError(f"required source tree is empty: {prefix}")

        try:
            manifest = json.loads(files[MANIFEST], object_pairs_hook=_strict_object)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise DistributionValidationError("distribution manifest is invalid JSON") from exc
        if (
            not isinstance(manifest, dict)
            or manifest.get("schema_version") != 1
            or manifest.get("artifact_kind") != "source-distribution"
            or manifest.get("product") != PRODUCT
            or manifest.get("archive_top") != top
            or manifest.get("bundle_complete") is not True
        ):
            raise DistributionValidationError("distribution manifest header is invalid")
        holds = manifest.get("holds")
        candidate_build = manifest.get("candidate_build")
        production_ready = manifest.get("production_release_ready")
        release_status = manifest.get("release_status")
        if not isinstance(holds, list) or type(candidate_build) is not bool or type(production_ready) is not bool:
            raise DistributionValidationError("distribution release state is invalid")
        if production_ready:
            if candidate_build or holds or release_status != "production":
                raise DistributionValidationError("production release state is internally inconsistent")
        elif not candidate_build or release_status != "candidate":
            raise DistributionValidationError("candidate release state is internally inconsistent")

        payloads = _payload_map(manifest)
        actual_payloads = set(files) - {MANIFEST, CHECKSUMS}
        if set(payloads) != actual_payloads:
            missing = sorted(str(item) for item in set(payloads) - actual_payloads)
            extras = sorted(str(item) for item in actual_payloads - set(payloads))
            raise DistributionValidationError(f"manifest/archive payload mismatch: missing={missing}, extras={extras}")
        for relative, record in payloads.items():
            payload = files[relative]
            if len(payload) != record["size"] or sha256_bytes(payload) != record["sha256"]:
                raise DistributionValidationError(f"payload hash or size mismatch: {relative}")
            if file_modes[relative] != record["mode"]:
                raise DistributionValidationError(f"payload mode mismatch: {relative}")

        signed_tuple = _validate_embedded_successor_tuple(
            files,
            payloads,
            production_ready=production_ready,
            require_source_binding=require_source_binding,
        )

        checksum_records: dict[PurePosixPath, str] = {}
        try:
            checksum_lines = files[CHECKSUMS].decode("utf-8").splitlines()
        except UnicodeError as exc:
            raise DistributionValidationError("checksum manifest is not UTF-8") from exc
        for line in checksum_lines:
            match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
            if not match:
                raise DistributionValidationError("checksum manifest line is invalid")
            relative = _member_path(match.group(2))
            if relative in checksum_records:
                raise DistributionValidationError(f"duplicate checksum path: {relative}")
            checksum_records[relative] = match.group(1)
        expected_checksum_paths = set(payloads) | {MANIFEST}
        if set(checksum_records) != expected_checksum_paths:
            raise DistributionValidationError("checksum path set does not match the archive")
        for relative, digest in checksum_records.items():
            if sha256_bytes(files[relative]) != digest:
                raise DistributionValidationError(f"checksum mismatch: {relative}")

        try:
            sbom = json.loads(files[PurePosixPath("distribution/SBOM.cdx.json")])
            inventory = json.loads(files[PurePosixPath("distribution/LICENSE_INVENTORY.json")])
        except (KeyError, UnicodeError, json.JSONDecodeError) as exc:
            raise DistributionValidationError("SBOM or license inventory is invalid") from exc
        if sbom.get("metadata", {}).get("component", {}).get("name") != PRODUCT:
            raise DistributionValidationError("SBOM product identity does not match")
        if inventory.get("product") != PRODUCT or not isinstance(inventory.get("components"), list):
            raise DistributionValidationError("license inventory header is invalid")

        embedded_odoo_lock = PurePosixPath("source") / ODOO_SOURCE_LOCK
        if embedded_odoo_lock in files:
            try:
                odoo_source = validate_embedded_odoo_source(files)
            except OdooSourceLockError as exc:
                raise DistributionValidationError(f"embedded Odoo source lock is invalid: {exc}") from exc
        elif production_ready:
            raise DistributionValidationError("production bundle has no embedded Odoo source lock")
        else:
            odoo_source = None

        if require_production_ready and (
            manifest.get("production_release_ready") is not True
            or manifest.get("release_status") != "production"
            or manifest.get("candidate_build") is not False
            or manifest.get("holds") != []
        ):
            raise DistributionValidationError("bundle is valid but is not production-release-ready")
        return {
            "archive": str(path),
            "archive_top": top,
            "file_count": len(files),
            "holds": holds,
            "odoo_corresponding_source": odoo_source,
            "production_release_ready": production_ready,
            "signed_successor_tuple": signed_tuple,
            "status": "PASS_DISTRIBUTION_BUNDLE",
            "uncompressed_bytes": total_bytes,
            "version": manifest.get("version"),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--require-production-ready", action="store_true")
    parser.add_argument(
        "--allow-unbound-source",
        action="store_true",
        help=(
            "skip the release-identity check that the embedded tuple pins this exact "
            "source manifest; the tuple signature is still verified. For routine "
            "branch builds, never for a release candidate."
        ),
    )
    arguments = parser.parse_args(argv)
    try:
        result = validate(
            arguments.bundle,
            require_production_ready=arguments.require_production_ready,
            require_source_binding=not arguments.allow_unbound_source,
        )
    except (DistributionValidationError, OSError) as exc:
        print(f"[A1] Distribution validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
