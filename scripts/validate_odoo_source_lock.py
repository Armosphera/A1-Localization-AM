#!/usr/bin/env python3
"""Validate the exact Odoo Community source bound to the pinned runtime image."""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
import re
import sys
import tarfile
from collections.abc import Callable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

PRODUCT = "A1 Suite, built on Odoo Community 19"
DEFAULT_LOCK = "vendor/source/odoo-community-19-source.lock.json"
IMAGE_MATRIX = "data/governance/odoo_install_matrix_v0.8.json"
SHA1 = re.compile(r"[0-9a-f]{40}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
IMAGE_DIGEST = re.compile(r"sha256:([0-9a-f]{64})\Z")
PACKAGE_VERSION = re.compile(r"19\.0\.([0-9]{8})\Z")
MAX_SOURCE_BYTES = 1024 * 1024 * 1024
MAX_EVIDENCE_BYTES = 16 * 1024 * 1024

TOP_LEVEL_KEYS = {
    "schema_version",
    "product",
    "status",
    "odoo",
    "runtime_image",
    "docker_recipe",
    "binary_package",
    "corresponding_source",
    "debian_metadata",
    "provenance_chain",
}
PROVENANCE_CHAIN = [
    "oci_index_digest_to_docker_recipe_revision",
    "docker_recipe_to_binary_package_sha1",
    "debian_changes_to_binary_package_sha256",
    "debian_changes_to_source_archive_sha256",
    "source_archive_release_metadata_to_odoo_git_commit",
]


class OdooSourceLockError(ValueError):
    """Raised when corresponding-source evidence is missing or inconsistent."""


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise OdooSourceLockError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _require_shape(value: Any, keys: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        actual = sorted(value) if isinstance(value, dict) else type(value).__name__
        raise OdooSourceLockError(f"{label} shape is invalid: {actual}")
    return value


def _safe_relative(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise OdooSourceLockError(f"{label} is not a safe relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise OdooSourceLockError(f"{label} is not a safe relative path")
    return value


def _artifact_bytes(
    reader: Callable[[str], bytes], record: Any, label: str, *, vendor_only: bool = True
) -> bytes:
    record = _require_shape(record, {"path", "url", "size", "sha256"}, label)
    path = _safe_relative(record["path"], f"{label}.path")
    if vendor_only and not path.startswith("vendor/source/"):
        raise OdooSourceLockError(f"{label}.path must be under vendor/source")
    if not isinstance(record["url"], str) or not record["url"].startswith("https://"):
        raise OdooSourceLockError(f"{label}.url must use HTTPS")
    if (
        not isinstance(record["size"], int)
        or record["size"] < 1
        or record["size"] > MAX_EVIDENCE_BYTES
    ):
        raise OdooSourceLockError(f"{label}.size is invalid")
    if not isinstance(record["sha256"], str) or not SHA256.fullmatch(record["sha256"]):
        raise OdooSourceLockError(f"{label}.sha256 is invalid")
    payload = reader(path)
    if len(payload) != record["size"]:
        raise OdooSourceLockError(f"{label} size mismatch")
    if hashlib.sha256(payload).hexdigest() != record["sha256"]:
        raise OdooSourceLockError(f"{label} SHA-256 mismatch")
    return payload


def _parse_debian_fields(payload: bytes, label: str) -> dict[str, str]:
    try:
        lines = payload.decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise OdooSourceLockError(f"{label} is not UTF-8") from exc
    fields: dict[str, str] = {}
    current: str | None = None
    for line in lines:
        if line.startswith((" ", "\t")):
            if current is None:
                raise OdooSourceLockError(f"{label} has an orphan continuation line")
            fields[current] += "\n" + line.strip()
            continue
        if not line:
            continue
        if ":" not in line:
            raise OdooSourceLockError(f"{label} has a malformed field")
        key, value = line.split(":", 1)
        if key in fields:
            raise OdooSourceLockError(f"{label} has duplicate field {key}")
        fields[key] = value.strip()
        current = key
    return fields


def _checksums(value: str, algorithm: str, label: str) -> dict[str, tuple[str, int]]:
    pattern = SHA1 if algorithm == "sha1" else SHA256
    result: dict[str, tuple[str, int]] = {}
    for line in value.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 3 or not pattern.fullmatch(parts[0]) or not parts[1].isdigit():
            raise OdooSourceLockError(f"{label} has a malformed checksum row")
        filename = PurePosixPath(parts[2])
        if filename.name != parts[2] or parts[2] in result:
            raise OdooSourceLockError(f"{label} has an unsafe or duplicate filename")
        result[parts[2]] = (parts[0], int(parts[1]))
    if not result:
        raise OdooSourceLockError(f"{label} is empty")
    return result


def _require_checksum(
    table: Mapping[str, tuple[str, int]], filename: str, digest: str, size: int, label: str
) -> None:
    if table.get(filename) != (digest, size):
        raise OdooSourceLockError(f"{label} does not bind {filename}")


def _release_metadata(payload: bytes, release: str) -> tuple[str, str]:
    try:
        tree = ast.parse(payload.decode("utf-8"))
    except (UnicodeError, SyntaxError) as exc:
        raise OdooSourceLockError("Odoo release metadata is invalid Python") from exc
    source_commit: str | None = None
    suffix: str | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "repos_heads" for target in node.targets
        ):
            try:
                heads = ast.literal_eval(node.value)
            except (TypeError, ValueError) as exc:
                raise OdooSourceLockError("Odoo repos_heads cannot be parsed") from exc
            if isinstance(heads, dict):
                source_commit = heads.get("odoo")
        if (
            isinstance(node, ast.AugAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "version"
            and isinstance(node.op, ast.Add)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            suffix = node.value.value
    if not isinstance(source_commit, str) or not SHA1.fullmatch(source_commit):
        raise OdooSourceLockError("Odoo source commit is absent from release metadata")
    if suffix != f"-{release}":
        raise OdooSourceLockError("Odoo release suffix does not match the package release")
    return source_commit, suffix


def _tar_member(archive: tarfile.TarFile, name: str, limit: int) -> bytes:
    try:
        member = archive.getmember(name)
    except KeyError as exc:
        raise OdooSourceLockError(f"source archive member is missing: {name}") from exc
    if not member.isfile() or member.size > limit:
        raise OdooSourceLockError(f"source archive member is unsafe: {name}")
    stream = archive.extractfile(member)
    if stream is None:
        raise OdooSourceLockError(f"source archive member cannot be read: {name}")
    return stream.read(limit + 1)


def _validate_source_archive(payload: bytes, source: dict[str, Any], odoo: dict[str, Any], release: str) -> None:
    root = source["archive_root"]
    if root != "src/":
        raise OdooSourceLockError("source archive root must be src/")
    try:
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:xz") as archive:
            for member in archive.getmembers():
                path = PurePosixPath(member.name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or (member.name != root.rstrip("/") and not member.name.startswith(root))
                ):
                    raise OdooSourceLockError(f"unsafe source archive member: {member.name}")
            release_payload = _tar_member(archive, source["release_metadata_member"], 1024 * 1024)
            license_payload = _tar_member(archive, source["license_member"], 1024 * 1024)
            changelog_payload = _tar_member(archive, source["changelog_member"], 1024 * 1024)
    except tarfile.TarError as exc:
        raise OdooSourceLockError("source archive is not a valid xz tar archive") from exc
    source_commit, _suffix = _release_metadata(release_payload, release)
    if source_commit != odoo["source_commit"]:
        raise OdooSourceLockError("source archive Git commit does not match the lock")
    if hashlib.sha256(license_payload).hexdigest() != source["license_sha256"]:
        raise OdooSourceLockError("source archive license hash does not match the lock")
    expected_changelog = f"odoo ({odoo['package_version']}) stable; urgency=low\n".encode()
    if not changelog_payload.startswith(expected_changelog):
        raise OdooSourceLockError("source archive changelog version does not match the lock")


def _validate_lock(lock: dict[str, Any], reader: Callable[[str], bytes]) -> dict[str, Any]:
    _require_shape(lock, TOP_LEVEL_KEYS, "source lock")
    if (
        lock["schema_version"] != 1
        or lock["product"] != PRODUCT
        or lock["status"] != "verified_corresponding_source"
        or lock["provenance_chain"] != PROVENANCE_CHAIN
    ):
        raise OdooSourceLockError("source lock header or provenance chain is invalid")

    odoo = _require_shape(
        lock["odoo"],
        {
            "edition",
            "series",
            "package_version",
            "source_repository",
            "source_commit",
            "source_commit_url",
            "license",
        },
        "odoo",
    )
    version_match = PACKAGE_VERSION.fullmatch(str(odoo["package_version"]))
    if (
        odoo["edition"] != "Community"
        or odoo["series"] != "19.0"
        or odoo["source_repository"] != "https://github.com/odoo/odoo"
        or odoo["license"] != "LGPL-3.0-only"
        or not isinstance(odoo["source_commit"], str)
        or not SHA1.fullmatch(odoo["source_commit"])
        or odoo["source_commit_url"]
        != f"https://github.com/odoo/odoo/commit/{odoo['source_commit']}"
        or version_match is None
    ):
        raise OdooSourceLockError("Odoo identity is invalid")
    release = version_match.group(1)

    runtime = _require_shape(
        lock["runtime_image"],
        {"reference", "tag", "index_digest", "index_path", "index_size", "index_sha256", "platforms"},
        "runtime_image",
    )
    digest_match = IMAGE_DIGEST.fullmatch(str(runtime["index_digest"]))
    if digest_match is None or runtime["reference"] != f"odoo:19@{runtime['index_digest']}":
        raise OdooSourceLockError("runtime image reference is invalid")
    if runtime["tag"] != f"19.0-{release}" or runtime["index_sha256"] != digest_match.group(1):
        raise OdooSourceLockError("runtime image tag or index hash is invalid")
    index_path = _safe_relative(runtime["index_path"], "runtime_image.index_path")
    if not index_path.startswith("vendor/source/"):
        raise OdooSourceLockError("runtime image index must be under vendor/source")
    if (
        not isinstance(runtime["index_size"], int)
        or runtime["index_size"] < 1
        or runtime["index_size"] > MAX_EVIDENCE_BYTES
    ):
        raise OdooSourceLockError("runtime image index size is invalid")
    index_payload = reader(index_path)
    if len(index_payload) != runtime["index_size"] or hashlib.sha256(index_payload).hexdigest() != runtime["index_sha256"]:
        raise OdooSourceLockError("runtime image OCI index does not match its digest")

    recipe = _require_shape(
        lock["docker_recipe"],
        {
            "repository",
            "commit",
            "path",
            "evidence_path",
            "evidence_size",
            "evidence_sha256",
            "odoo_release",
            "odoo_package_sha1",
        },
        "docker_recipe",
    )
    if (
        recipe["repository"] != "https://github.com/odoo/docker"
        or recipe["path"] != "19.0/Dockerfile"
        or recipe["odoo_release"] != release
        or not isinstance(recipe["commit"], str)
        or not SHA1.fullmatch(recipe["commit"])
        or not isinstance(recipe["odoo_package_sha1"], str)
        or not SHA1.fullmatch(recipe["odoo_package_sha1"])
    ):
        raise OdooSourceLockError("official Docker recipe identity is invalid")
    recipe_path = _safe_relative(recipe["evidence_path"], "docker_recipe.evidence_path")
    if not recipe_path.startswith("vendor/source/"):
        raise OdooSourceLockError("Docker recipe evidence must be under vendor/source")
    recipe_payload = reader(recipe_path)
    if (
        len(recipe_payload) != recipe["evidence_size"]
        or hashlib.sha256(recipe_payload).hexdigest() != recipe["evidence_sha256"]
    ):
        raise OdooSourceLockError("Docker recipe evidence hash or size mismatch")
    recipe_text = recipe_payload.decode("utf-8")
    required_recipe_snippets = {
        "ENV ODOO_VERSION=19.0",
        f"ARG ODOO_RELEASE={release}",
        f"ARG ODOO_SHA={recipe['odoo_package_sha1']}",
        "curl -o odoo.deb -sSL http://nightly.odoo.com/${ODOO_VERSION}/nightly/deb/odoo_${ODOO_VERSION}.${ODOO_RELEASE}_all.deb",
        'echo "${ODOO_SHA} odoo.deb" | sha1sum -c -',
    }
    if any(snippet not in recipe_text for snippet in required_recipe_snippets):
        raise OdooSourceLockError("Docker recipe does not pin the expected Odoo package")

    try:
        index = json.loads(index_payload, object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise OdooSourceLockError("runtime image OCI index is invalid JSON") from exc
    if (
        not isinstance(index, dict)
        or index.get("schemaVersion") != 2
        or index.get("mediaType") != "application/vnd.oci.image.index.v1+json"
        or not isinstance(index.get("manifests"), list)
    ):
        raise OdooSourceLockError("runtime image OCI index header is invalid")
    actual_platforms: list[dict[str, str]] = []
    expected_source = f"https://github.com/odoo/docker.git#{recipe['commit']}:19.0"
    for manifest in index["manifests"]:
        platform = manifest.get("platform", {}) if isinstance(manifest, dict) else {}
        if platform.get("os") == "unknown":
            continue
        annotations = manifest.get("annotations", {})
        if (
            annotations.get("org.opencontainers.image.revision") != recipe["commit"]
            or annotations.get("org.opencontainers.image.source") != expected_source
            or annotations.get("org.opencontainers.image.version") != runtime["tag"]
            or annotations.get("org.opencontainers.image.url") != "https://hub.docker.com/_/odoo"
        ):
            raise OdooSourceLockError("runtime platform annotation does not match the Docker recipe")
        actual_platforms.append(
            {
                "os": platform.get("os", ""),
                "architecture": platform.get("architecture", ""),
                "variant": platform.get("variant", ""),
                "manifest_digest": manifest.get("digest", ""),
            }
        )
    expected_platforms = runtime["platforms"]
    if not isinstance(expected_platforms, list) or not expected_platforms:
        raise OdooSourceLockError("runtime platform lock is empty")
    for platform in expected_platforms:
        _require_shape(platform, {"os", "architecture", "variant", "manifest_digest"}, "runtime platform")
        if not IMAGE_DIGEST.fullmatch(str(platform["manifest_digest"])):
            raise OdooSourceLockError("runtime platform digest is invalid")
    def platform_key(item: dict[str, str]) -> tuple[str, str, str, str]:
        return item["os"], item["architecture"], item["variant"], item["manifest_digest"]

    if sorted(actual_platforms, key=platform_key) != sorted(expected_platforms, key=platform_key):
        raise OdooSourceLockError("runtime platform manifests do not match the lock")

    binary = _require_shape(
        lock["binary_package"], {"filename", "url", "size", "sha1", "sha256"}, "binary_package"
    )
    expected_binary = f"odoo_19.0.{release}_all.deb"
    if (
        binary["filename"] != expected_binary
        or binary["url"] != f"http://nightly.odoo.com/19.0/nightly/deb/{expected_binary}"
        or binary["sha1"] != recipe["odoo_package_sha1"]
        or not SHA256.fullmatch(str(binary["sha256"]))
        or not isinstance(binary["size"], int)
        or binary["size"] < 1
    ):
        raise OdooSourceLockError("binary package identity is invalid")

    source = _require_shape(
        lock["corresponding_source"],
        {
            "filename",
            "path",
            "url",
            "size",
            "sha1",
            "sha256",
            "archive_root",
            "release_metadata_member",
            "license_member",
            "license_sha256",
            "changelog_member",
        },
        "corresponding_source",
    )
    source_filename = f"odoo_19.0.{release}.tar.xz"
    if (
        source["filename"] != source_filename
        or source["path"] != f"vendor/source/{source_filename}"
        or source["url"] != f"https://nightly.odoo.com/19.0/nightly/deb/{source_filename}"
        or not SHA1.fullmatch(str(source["sha1"]))
        or not SHA256.fullmatch(str(source["sha256"]))
        or not SHA256.fullmatch(str(source["license_sha256"]))
        or not isinstance(source["size"], int)
        or source["size"] < 1
        or source["size"] > MAX_SOURCE_BYTES
    ):
        raise OdooSourceLockError("corresponding source identity is invalid")
    source_payload = reader(_safe_relative(source["path"], "corresponding_source.path"))
    if len(source_payload) != source["size"] or hashlib.sha256(source_payload).hexdigest() != source["sha256"]:
        raise OdooSourceLockError("corresponding source archive hash or size mismatch")
    _validate_source_archive(source_payload, source, odoo, release)

    metadata = _require_shape(lock["debian_metadata"], {"dsc", "changes"}, "debian_metadata")
    dsc_record = metadata["dsc"]
    changes_record = metadata["changes"]
    dsc_filename = f"odoo_19.0.{release}.dsc"
    changes_filename = f"odoo_19.0.{release}_amd64.changes"
    nightly_base = "https://nightly.odoo.com/19.0/nightly/deb/"
    if (
        not isinstance(dsc_record, dict)
        or dsc_record.get("path") != f"vendor/source/{dsc_filename}"
        or dsc_record.get("url") != nightly_base + dsc_filename
        or not isinstance(changes_record, dict)
        or changes_record.get("path") != f"vendor/source/{changes_filename}"
        or changes_record.get("url") != nightly_base + changes_filename
    ):
        raise OdooSourceLockError("Debian metadata is not on the approved official channel")
    dsc_payload = _artifact_bytes(reader, metadata["dsc"], "debian_metadata.dsc")
    changes_payload = _artifact_bytes(reader, metadata["changes"], "debian_metadata.changes")
    dsc = _parse_debian_fields(dsc_payload, "DSC metadata")
    changes = _parse_debian_fields(changes_payload, "changes metadata")
    if (
        dsc.get("Format") != "3.0 (native)"
        or dsc.get("Source") != "odoo"
        or dsc.get("Version") != odoo["package_version"]
        or dsc.get("Vcs-Git") != odoo["source_repository"]
        or changes.get("Source") != "odoo"
        or changes.get("Version") != odoo["package_version"]
    ):
        raise OdooSourceLockError("Debian metadata identity does not match the lock")
    dsc_sha1 = _checksums(dsc.get("Checksums-Sha1", ""), "sha1", "DSC SHA-1 table")
    dsc_sha256 = _checksums(dsc.get("Checksums-Sha256", ""), "sha256", "DSC SHA-256 table")
    changes_sha1 = _checksums(changes.get("Checksums-Sha1", ""), "sha1", "changes SHA-1 table")
    changes_sha256 = _checksums(changes.get("Checksums-Sha256", ""), "sha256", "changes SHA-256 table")
    _require_checksum(dsc_sha1, source_filename, source["sha1"], source["size"], "DSC SHA-1 table")
    _require_checksum(dsc_sha256, source_filename, source["sha256"], source["size"], "DSC SHA-256 table")
    _require_checksum(changes_sha1, source_filename, source["sha1"], source["size"], "changes SHA-1 table")
    _require_checksum(
        changes_sha256, source_filename, source["sha256"], source["size"], "changes SHA-256 table"
    )
    _require_checksum(changes_sha1, binary["filename"], binary["sha1"], binary["size"], "changes SHA-1 table")
    _require_checksum(
        changes_sha256, binary["filename"], binary["sha256"], binary["size"], "changes SHA-256 table"
    )
    _require_checksum(
        changes_sha256,
        PurePosixPath(dsc_record["path"]).name,
        dsc_record["sha256"],
        dsc_record["size"],
        "changes SHA-256 table",
    )

    matrix_payload = reader(IMAGE_MATRIX)
    try:
        matrix = json.loads(matrix_payload, object_pairs_hook=_strict_object)
        compose_path = _safe_relative(matrix["optional_docker_runtime"]["compose_file"], "compose path")
        matrix_image = matrix["optional_docker_runtime"]["odoo_image"]
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise OdooSourceLockError("Odoo install matrix is invalid") from exc
    if matrix_image != runtime["reference"]:
        raise OdooSourceLockError("Odoo install matrix image does not match the source lock")
    try:
        compose_text = reader(compose_path).decode("utf-8")
    except UnicodeError as exc:
        raise OdooSourceLockError("Odoo install compose is not UTF-8") from exc
    if f"image: {runtime['reference']}" not in compose_text:
        raise OdooSourceLockError("Odoo install compose image does not match the source lock")

    return {
        "status": "PASS_ODOO_CORRESPONDING_SOURCE",
        "image_digest": runtime["index_digest"],
        "package_version": odoo["package_version"],
        "platform_count": len(expected_platforms),
        "source_commit": odoo["source_commit"],
        "source_sha256": source["sha256"],
    }


def validate(root: Path, lock_path: str = DEFAULT_LOCK) -> dict[str, Any]:
    root = root.resolve()
    cache: dict[str, bytes] = {}

    def reader(relative: str) -> bytes:
        relative = _safe_relative(relative, "artifact path")
        if relative in cache:
            return cache[relative]
        path = root / relative
        try:
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
                raise OdooSourceLockError(f"artifact is missing or unsafe: {relative}")
            cache[relative] = path.read_bytes()
        except OSError as exc:
            raise OdooSourceLockError(f"artifact cannot be read: {relative}") from exc
        return cache[relative]

    try:
        lock = json.loads(reader(lock_path), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise OdooSourceLockError("Odoo source lock is invalid JSON") from exc
    return _validate_lock(lock, reader)


def validate_embedded(files: Mapping[PurePosixPath, bytes]) -> dict[str, Any]:
    def reader(relative: str) -> bytes:
        key = PurePosixPath("source") / _safe_relative(relative, "embedded artifact path")
        try:
            return files[key]
        except KeyError as exc:
            raise OdooSourceLockError(f"embedded artifact is missing: {relative}") from exc

    try:
        lock = json.loads(reader(DEFAULT_LOCK), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise OdooSourceLockError("embedded Odoo source lock is invalid JSON") from exc
    return _validate_lock(lock, reader)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--lock", default=DEFAULT_LOCK)
    arguments = parser.parse_args(argv)
    try:
        result = validate(arguments.root, arguments.lock)
    except (OdooSourceLockError, OSError) as exc:
        print(f"[A1] Odoo corresponding-source validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
