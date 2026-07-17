from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fetch_odoo_source  # noqa: E402
import validate_odoo_source_lock as validator  # noqa: E402


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def _tar_payload(release: str, source_commit: str, license_payload: bytes) -> bytes:
    output = io.BytesIO()
    members = {
        "src/LICENSE": license_payload,
        "src/debian/changelog": f"odoo (19.0.{release}) stable; urgency=low\n".encode(),
        "src/odoo/release.py": (
            "version = '19.0'\n"
            f"version += '-{release}'\n"
            f"repos_heads = {{'odoo': '{source_commit}', 'enterprise': '{'f' * 40}'}}\n"
        ).encode(),
    }
    with tarfile.open(fileobj=output, mode="w:xz") as archive:
        root = tarfile.TarInfo("src")
        root.type = tarfile.DIRTYPE
        root.mtime = 0
        archive.addfile(root)
        for name, payload in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mtime = 0
            archive.addfile(info, io.BytesIO(payload))
    return output.getvalue()


def _fixture_root(tmp_path: Path) -> tuple[Path, dict]:
    root = tmp_path / "tree"
    vendor = root / "vendor/source"
    release = "20260101"
    package_version = f"19.0.{release}"
    source_commit = "a" * 40
    docker_commit = "b" * 40
    binary_sha1 = "c" * 40
    binary_sha256 = "d" * 64
    binary_size = 123456
    source_name = f"odoo_{package_version}.tar.xz"
    dsc_name = f"odoo_{package_version}.dsc"
    changes_name = f"odoo_{package_version}_amd64.changes"
    binary_name = f"odoo_{package_version}_all.deb"
    license_payload = b"LGPL-3.0-only fixture\n"
    source_payload = _tar_payload(release, source_commit, license_payload)
    source_sha1 = hashlib.sha1(source_payload).hexdigest()
    source_sha256 = hashlib.sha256(source_payload).hexdigest()

    dsc_payload = (
        "Format: 3.0 (native)\n"
        "Source: odoo\n"
        f"Version: {package_version}\n"
        "Vcs-Git: https://github.com/odoo/odoo\n"
        "Checksums-Sha1:\n"
        f" {source_sha1} {len(source_payload)} {source_name}\n"
        "Checksums-Sha256:\n"
        f" {source_sha256} {len(source_payload)} {source_name}\n"
    ).encode()
    dsc_sha256 = hashlib.sha256(dsc_payload).hexdigest()
    changes_payload = (
        "Format: 1.8\n"
        "Source: odoo\n"
        f"Version: {package_version}\n"
        "Checksums-Sha1:\n"
        f" {source_sha1} {len(source_payload)} {source_name}\n"
        f" {binary_sha1} {binary_size} {binary_name}\n"
        "Checksums-Sha256:\n"
        f" {dsc_sha256} {len(dsc_payload)} {dsc_name}\n"
        f" {source_sha256} {len(source_payload)} {source_name}\n"
        f" {binary_sha256} {binary_size} {binary_name}\n"
    ).encode()

    recipe_payload = (
        "FROM ubuntu:noble\n"
        "ENV ODOO_VERSION=19.0\n"
        f"ARG ODOO_RELEASE={release}\n"
        f"ARG ODOO_SHA={binary_sha1}\n"
        "RUN curl -o odoo.deb -sSL http://nightly.odoo.com/${ODOO_VERSION}/nightly/deb/"
        "odoo_${ODOO_VERSION}.${ODOO_RELEASE}_all.deb \\\n"
        '    && echo "${ODOO_SHA} odoo.deb" | sha1sum -c -\n'
    ).encode()
    platform_digest = "sha256:" + "e" * 64
    index = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {
                "mediaType": "application/vnd.oci.image.manifest.v1+json",
                "size": 100,
                "digest": platform_digest,
                "platform": {"os": "linux", "architecture": "amd64"},
                "annotations": {
                    "org.opencontainers.image.revision": docker_commit,
                    "org.opencontainers.image.source": (
                        f"https://github.com/odoo/docker.git#{docker_commit}:19.0"
                    ),
                    "org.opencontainers.image.version": f"19.0-{release}",
                    "org.opencontainers.image.url": "https://hub.docker.com/_/odoo",
                },
            }
        ],
    }
    index_payload = json.dumps(index, separators=(",", ":"), sort_keys=True).encode()
    index_sha256 = hashlib.sha256(index_payload).hexdigest()
    image_digest = f"sha256:{index_sha256}"
    image_reference = f"odoo:19@{image_digest}"

    paths = {
        source_name: source_payload,
        dsc_name: dsc_payload,
        changes_name: changes_payload,
        "recipe.Dockerfile": recipe_payload,
        "image-index.json": index_payload,
    }
    for name, payload in paths.items():
        _write(vendor / name, payload)
    compose = root / "packaging/compose.yml"
    _write(compose, f"services:\n  odoo:\n    image: {image_reference}\n".encode())
    matrix = {
        "optional_docker_runtime": {
            "odoo_image": image_reference,
            "compose_file": "packaging/compose.yml",
        }
    }
    _write(root / validator.IMAGE_MATRIX, (json.dumps(matrix) + "\n").encode())

    lock = {
        "schema_version": 1,
        "product": validator.PRODUCT,
        "status": "verified_corresponding_source",
        "odoo": {
            "edition": "Community",
            "series": "19.0",
            "package_version": package_version,
            "source_repository": "https://github.com/odoo/odoo",
            "source_commit": source_commit,
            "source_commit_url": f"https://github.com/odoo/odoo/commit/{source_commit}",
            "license": "LGPL-3.0-only",
        },
        "runtime_image": {
            "reference": image_reference,
            "tag": f"19.0-{release}",
            "index_digest": image_digest,
            "index_path": "vendor/source/image-index.json",
            "index_size": len(index_payload),
            "index_sha256": index_sha256,
            "platforms": [
                {
                    "os": "linux",
                    "architecture": "amd64",
                    "variant": "",
                    "manifest_digest": platform_digest,
                }
            ],
        },
        "docker_recipe": {
            "repository": "https://github.com/odoo/docker",
            "commit": docker_commit,
            "path": "19.0/Dockerfile",
            "evidence_path": "vendor/source/recipe.Dockerfile",
            "evidence_size": len(recipe_payload),
            "evidence_sha256": hashlib.sha256(recipe_payload).hexdigest(),
            "odoo_release": release,
            "odoo_package_sha1": binary_sha1,
        },
        "binary_package": {
            "filename": binary_name,
            "url": f"http://nightly.odoo.com/19.0/nightly/deb/{binary_name}",
            "size": binary_size,
            "sha1": binary_sha1,
            "sha256": binary_sha256,
        },
        "corresponding_source": {
            "filename": source_name,
            "path": f"vendor/source/{source_name}",
            "url": f"https://nightly.odoo.com/19.0/nightly/deb/{source_name}",
            "size": len(source_payload),
            "sha1": source_sha1,
            "sha256": source_sha256,
            "archive_root": "src/",
            "release_metadata_member": "src/odoo/release.py",
            "license_member": "src/LICENSE",
            "license_sha256": hashlib.sha256(license_payload).hexdigest(),
            "changelog_member": "src/debian/changelog",
        },
        "debian_metadata": {
            "dsc": {
                "path": f"vendor/source/{dsc_name}",
                "url": f"https://nightly.odoo.com/19.0/nightly/deb/{dsc_name}",
                "size": len(dsc_payload),
                "sha256": dsc_sha256,
            },
            "changes": {
                "path": f"vendor/source/{changes_name}",
                "url": f"https://nightly.odoo.com/19.0/nightly/deb/{changes_name}",
                "size": len(changes_payload),
                "sha256": hashlib.sha256(changes_payload).hexdigest(),
            },
        },
        "provenance_chain": validator.PROVENANCE_CHAIN,
    }
    _write(root / validator.DEFAULT_LOCK, (json.dumps(lock, indent=2) + "\n").encode())
    return root, lock


def test_exact_source_lock_validates_filesystem_and_embedded_bundle(tmp_path: Path) -> None:
    root, _lock = _fixture_root(tmp_path)
    result = validator.validate(root)
    assert result["status"] == "PASS_ODOO_CORRESPONDING_SOURCE"
    assert result["platform_count"] == 1

    files = {
        PurePosixPath("source") / path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }
    assert validator.validate_embedded(files)["source_commit"] == "a" * 40


def test_source_lock_rejects_tampered_archive(tmp_path: Path) -> None:
    root, lock = _fixture_root(tmp_path)
    source = root / lock["corresponding_source"]["path"]
    source.write_bytes(source.read_bytes() + b"tampered")
    with pytest.raises(validator.OdooSourceLockError, match="hash or size mismatch"):
        validator.validate(root)


def test_source_lock_rejects_semantic_commit_mismatch(tmp_path: Path) -> None:
    root, lock = _fixture_root(tmp_path)
    lock["odoo"]["source_commit"] = "9" * 40
    lock["odoo"]["source_commit_url"] = f"https://github.com/odoo/odoo/commit/{'9' * 40}"
    _write(root / validator.DEFAULT_LOCK, (json.dumps(lock) + "\n").encode())
    with pytest.raises(validator.OdooSourceLockError, match="Git commit"):
        validator.validate(root)


def test_source_lock_rejects_runtime_image_drift(tmp_path: Path) -> None:
    root, _lock = _fixture_root(tmp_path)
    matrix_path = root / validator.IMAGE_MATRIX
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    matrix["optional_docker_runtime"]["odoo_image"] = "odoo:19@sha256:" + "0" * 64
    _write(matrix_path, (json.dumps(matrix) + "\n").encode())
    with pytest.raises(validator.OdooSourceLockError, match="install matrix image"):
        validator.validate(root)


def test_source_lock_rejects_missing_platform(tmp_path: Path) -> None:
    root, lock = _fixture_root(tmp_path)
    lock["runtime_image"]["platforms"] = []
    _write(root / validator.DEFAULT_LOCK, (json.dumps(lock) + "\n").encode())
    with pytest.raises(validator.OdooSourceLockError, match="platform lock is empty"):
        validator.validate(root)


def test_fetch_check_uses_only_verified_local_archive(tmp_path: Path) -> None:
    root, lock = _fixture_root(tmp_path)
    path = fetch_odoo_source.fetch(root, validator.DEFAULT_LOCK, check=True)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == lock["corresponding_source"]["sha256"]


def test_source_lock_rejects_unapproved_metadata_origin(tmp_path: Path) -> None:
    root, lock = _fixture_root(tmp_path)
    lock["debian_metadata"]["changes"]["url"] = "https://example.invalid/changes"
    _write(root / validator.DEFAULT_LOCK, (json.dumps(lock) + "\n").encode())
    with pytest.raises(validator.OdooSourceLockError, match="approved official channel"):
        validator.validate(root)
