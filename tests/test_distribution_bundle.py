from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_distribution_bundle as builder  # noqa: E402
import release_files  # noqa: E402
import validate_distribution_bundle as validator  # noqa: E402


def _policy() -> dict:
    return {
        "schema_version": 1,
        "product": builder.PRODUCT,
        "artifact_kind": "source-distribution",
        "archive_top_format": "a1-suite-{version}-source",
        "required_source_paths": [],
        "required_metadata_paths": [
            "distribution/CORRESPONDING_SOURCE_NOTICE.md",
            "distribution/DISTRIBUTION_MANIFEST.json",
            "distribution/LICENSE_INVENTORY.json",
            "distribution/SBOM.cdx.json",
            "distribution/CHECKSUMS.sha256",
        ],
        "production_evidence": {
            "armenian_h2_report": "h2.md",
            "signed_release_tuple": "tuple.json",
            "odoo_source_lock": "odoo.lock.json",
        },
        "upstream_odoo": {
            "edition": "Community",
            "major_version": "19",
            "license": "LGPL-3.0-only",
            "image_lock_path": "image-lock.json",
            "official_license_url": "https://www.odoo.com/documentation/19.0/legal/licenses.html",
            "source_repository": "https://github.com/odoo/odoo",
        },
        "maximum_archive_entries": 100000,
        "maximum_uncompressed_bytes": 4294967296,
    }


def _sbom() -> dict:
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "metadata": {
            "component": {
                "type": "application",
                "name": builder.PRODUCT,
                "version": "1.0.0",
            }
        },
        "components": [],
    }


def _fixture_root(tmp_path: Path) -> Path:
    root = tmp_path / "source-tree"
    (root / "data/governance").mkdir(parents=True)
    (root / "data/governance/distribution_bundle_policy.json").write_text(
        json.dumps(_policy()), encoding="utf-8"
    )
    (root / "VERSION").write_text("1.0.0\n", encoding="utf-8")
    (root / "README.md").write_text("A1 Suite fixture\n", encoding="utf-8")
    (root / "AGENTS.md").write_text("A1 Suite fixture\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname='a1-suite'\nversion='1.0.0'\n", encoding="utf-8")
    (root / "requirements.txt").write_text("fixture==1.0.0\n", encoding="utf-8")
    required_files = {
        "addons_a1/a1_fixture/__manifest__.py": "{'name': 'fixture', 'license': 'LGPL-3'}\n",
        "addons_oca/pins.yml": "schema_version: 1\n",
        "addons_oca/fixture/__manifest__.py": "{'name': 'fixture', 'license': 'AGPL-3'}\n",
        "data/governance/product_identity.json": "{}\n",
        "data/governance/python_dependency_license_lock.json": "{}\n",
        "mcp/a1-legacy-erp-mcp/package-lock.json": "{}\n",
        "mcp/a1-legal-rag-mcp/package-lock.json": "{}\n",
        "packaging/onprem/docker-compose.onprem.yml": "services: {}\n",
        "packaging/onprem/apply-egress-firewall.sh": "#!/bin/sh\nexit 0\n",
        "packaging/onprem/lock.json": "{}\n",
        "scripts/fixture.py": "pass\n",
        "scripts/validate_onprem_deployment.py": "pass\n",
        "tests/test_fixture.py": "def test_fixture(): pass\n",
        "vendor/python/fixture.whl": "fixture\n",
        "vendor/source/fixture.tar.gz": "fixture\n",
    }
    for relative, content in required_files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def _candidate_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "candidate.zip") -> Path:
    root = _fixture_root(tmp_path)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    monkeypatch.setattr(
        builder,
        "_production_holds",
        lambda _root, _policy: (
            [{"code": "armenian_h2_pending", "detail": "pending_decisions=1"}],
            {"armenian_h2_pending": 1, "checks": {}, "dirty_path_count": 1},
        ),
    )
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())
    output = tmp_path / name
    result = builder.build_bundle(root, output, candidate=True, epoch=1700000000)
    assert not result["production_release_ready"]
    return output


@pytest.mark.parametrize(
    "path",
    [
        "private/customer.dump",
        "secrets/token",
        "ArmSoftDB Armosphera/database.bak",
        ".ruff_cache/cache",
        "i18n/.runtime-addons/base/hy.po",
        "i18n/.runtime-code-report.json",
        "i18n/.work/catalog.po",
        "runtime/candidate-build.log",
        "RELEASE_MANIFEST.json",
        "GATES.md",
        "PARITY.md",
        "docs/CURRENT_COMPLETION_AUDIT.md",
        "docs/HANDOFF.md",
        "release/a1-suite-promotion-attestation.json",
        "data/release/rc1_runtime_evidence_intake_run-001.json",
    ],
)
def test_release_selector_excludes_sensitive_and_generated_paths(path: str) -> None:
    assert release_files.should_exclude(Path(path))


def test_release_selector_keeps_runtime_intake_template() -> None:
    assert not release_files.should_exclude(Path("data/release/rc1_runtime_evidence_intake_template.json"))


def test_release_selector_keeps_only_the_required_runtime_log_fixture() -> None:
    fixture = Path("data/evidence/sample_v0.9/docker-compose.full.log")
    assert not release_files.should_exclude(fixture)
    assert release_files.should_exclude(Path("data/evidence/runtime/live/docker-compose.full.log"))


def test_release_selector_rejects_included_symlink(tmp_path: Path) -> None:
    target = tmp_path / "target.txt"
    target.write_text("target", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(target)
    with pytest.raises(release_files.UnsafeReleasePath, match="symlink"):
        list(release_files.iter_release_files(tmp_path))


def test_candidate_bundle_is_reproducible_and_records_holds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = _candidate_bundle(tmp_path, monkeypatch, "first.zip")
    root = tmp_path / "source-tree"
    os.utime(root / "README.md", (1800000000, 1800000000))
    second = tmp_path / "second.zip"
    builder.build_bundle(root, second, candidate=True, epoch=1700000000)

    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()
    result = validator.validate(first)
    assert result["status"] == "PASS_DISTRIBUTION_BUNDLE"
    assert result["holds"] == [{"code": "armenian_h2_pending", "detail": "pending_decisions=1"}]
    with pytest.raises(validator.DistributionValidationError, match="not production-release-ready"):
        validator.validate(first, require_production_ready=True)


def test_detached_status_surfaces_cannot_change_bundle_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fixture_root(tmp_path)
    detached = (
        "GATES.md",
        "PARITY.md",
        "docs/CURRENT_COMPLETION_AUDIT.md",
        "docs/HANDOFF.md",
        "release/a1-suite-promotion-attestation.json",
    )
    for relative in detached:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("before\n", encoding="utf-8")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    monkeypatch.setattr(
        builder,
        "_production_holds",
        lambda _root, _policy: ([{"code": "open_gate", "detail": "candidate"}], {}),
    )
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())

    first = tmp_path / "before-status.zip"
    builder.build_bundle(root, first, candidate=True, epoch=1700000000)
    for relative in detached:
        (root / relative).write_text("after\n", encoding="utf-8")
    second = tmp_path / "after-status.zip"
    builder.build_bundle(root, second, candidate=True, epoch=1700000000)

    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()
    with zipfile.ZipFile(second) as archive:
        names = set(archive.namelist())
    assert not any(any(name.endswith(f"/source/{relative}") for name in names) for relative in detached)


def test_excluded_attestation_cannot_change_embedded_validation_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fixture_root(tmp_path)
    (root / "h2.md").write_text(
        "Production readiness is **PASS**: 0 candidate(s) remain.\n",
        encoding="utf-8",
    )
    (root / "tuple.json").write_text("{}\n", encoding="utf-8")
    (root / "odoo.lock.json").write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    monkeypatch.setattr(builder, "source_status_lines", lambda _root: [])
    monkeypatch.setattr(
        builder,
        "validate_tuple",
        lambda **_kwargs: {
            "body": {
                "git_worktree_clean": True,
                "production_release_approved": False,
                "promotion_ready": False,
                "required_holds": ["native_linux_production_site_backup_restore_certification"],
                "source_file_count": 1,
                "source_manifest_sha256": "a" * 64,
                "source_revision": "b" * 40,
                "status": "SIGNED_SUCCESSOR_CANDIDATE",
            }
        },
    )

    def command(_root: Path, arguments: list[str]) -> tuple[bool, str]:
        if "scripts/validate_product_identity.py" in arguments:
            scanned = sum(path.is_file() for path in root.rglob("*"))
            return True, json.dumps(
                {
                    "historical_artifacts": 0,
                    "product_name": "A1 Suite",
                    "public_attribution": builder.PRODUCT,
                    "required_surfaces": 1,
                    "scanned_files": scanned,
                    "status": "PASS_PRODUCT_IDENTITY",
                },
                sort_keys=True,
            )
        return True, "fixture"

    monkeypatch.setattr(builder, "_command", command)
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())

    first = tmp_path / "before-attestation.zip"
    builder.build_bundle(root, first, candidate=True, epoch=1700000000)
    attestation = root / "release/a1-suite-promotion-attestation.json"
    attestation.parent.mkdir(parents=True)
    attestation.write_text('{"status":"detached"}\n', encoding="utf-8")
    second = tmp_path / "after-attestation.zip"
    builder.build_bundle(root, second, candidate=True, epoch=1700000000)

    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()


def test_excluded_attestation_commit_cannot_change_bundle_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fixture_root(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.email", "release-test@example.invalid"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "A1 Release Test"], cwd=root, check=True)
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture source"], cwd=root, check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    monkeypatch.delenv("SOURCE_DATE_EPOCH", raising=False)
    monkeypatch.setattr(
        builder,
        "_production_holds",
        lambda _root, _policy: (
            [{"code": "open_gate", "detail": "candidate"}],
            {"signed_release_tuple": {"source_revision": revision, "valid": True}},
        ),
    )
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())

    first = tmp_path / "before-attestation-commit.zip"
    builder.build_bundle(root, first, candidate=True)
    attestation = root / "release/a1-suite-promotion-attestation.json"
    attestation.parent.mkdir(parents=True)
    attestation.write_text('{"status":"detached"}\n', encoding="utf-8")
    subprocess.run(["git", "add", str(attestation.relative_to(root))], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", "detached attestation"], cwd=root, check=True)
    second = tmp_path / "after-attestation-commit.zip"
    builder.build_bundle(root, second, candidate=True)

    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()


def test_bundle_normalizes_source_modes_for_unprivileged_linux_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fixture_root(tmp_path)
    (root / "README.md").chmod(0o600)
    executable = root / "packaging/onprem/apply-egress-firewall.sh"
    executable.chmod(0o700)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    monkeypatch.setattr(
        builder,
        "_production_holds",
        lambda _root, _policy: ([{"code": "open_gate", "detail": "candidate"}], {}),
    )
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())
    output = tmp_path / "portable.zip"

    builder.build_bundle(root, output, candidate=True, epoch=1700000000)
    validator.validate(output)

    with zipfile.ZipFile(output) as archive:
        top = "a1-suite-1.0.0-source/"
        manifest = json.loads(archive.read(f"{top}distribution/DISTRIBUTION_MANIFEST.json"))
        records = {record["path"]: record for record in manifest["payloads"]}
        assert records["source/README.md"]["mode"] == "0644"
        assert records["source/packaging/onprem/apply-egress-firewall.sh"]["mode"] == "0755"
        assert stat.S_IMODE(archive.getinfo(f"{top}source/README.md").external_attr >> 16) == 0o644
        assert (
            stat.S_IMODE(
                archive.getinfo(f"{top}source/packaging/onprem/apply-egress-firewall.sh").external_attr >> 16
            )
            == 0o755
        )


def test_validator_rejects_nonportable_source_mode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _candidate_bundle(tmp_path, monkeypatch)
    tampered = tmp_path / "nonportable-mode.zip"
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(tampered, "w") as rewritten:
        for info in original.infolist():
            payload = original.read(info)
            if info.filename.endswith("/source/README.md"):
                info.external_attr = (stat.S_IFREG | 0o600) << 16
            rewritten.writestr(info, payload)

    with pytest.raises(validator.DistributionValidationError, match="member mode is not portable"):
        validator.validate(tampered)


def test_validator_rejects_manifest_archive_mode_disagreement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _candidate_bundle(tmp_path, monkeypatch)
    tampered = tmp_path / "mode-disagreement.zip"
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(tampered, "w") as rewritten:
        for info in original.infolist():
            payload = original.read(info)
            if info.filename.endswith("/source/README.md"):
                info.external_attr = (stat.S_IFREG | 0o755) << 16
            rewritten.writestr(info, payload)

    with pytest.raises(validator.DistributionValidationError, match="payload mode mismatch"):
        validator.validate(tampered)


def test_production_build_refuses_open_holds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _fixture_root(tmp_path)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    monkeypatch.setattr(
        builder,
        "_production_holds",
        lambda _root, _policy: ([{"code": "open_gate", "detail": "review required"}], {}),
    )
    monkeypatch.setattr(builder, "_generate_sbom", lambda _root, _version, _temp: _sbom())
    with pytest.raises(builder.DistributionBuildError, match="production bundle gates failed"):
        builder.build_bundle(root, tmp_path / "production.zip", epoch=1700000000)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Production readiness is **PASS**: 0 candidate(s) remain.\n", 0),
        ("Production readiness is **HOLD**: 12 candidate(s) remain.\n", 12),
    ],
)
def test_h2_readiness_parser_accepts_consistent_pass_and_hold(tmp_path: Path, line: str, expected: int) -> None:
    evidence = tmp_path / "h2.md"
    evidence.write_text(line, encoding="utf-8")
    assert builder._h2_pending(evidence) == expected


def test_h2_readiness_parser_rejects_state_count_disagreement(tmp_path: Path) -> None:
    evidence = tmp_path / "h2.md"
    evidence.write_text("Production readiness is **PASS**: 3 candidate(s) remain.\n", encoding="utf-8")
    with pytest.raises(builder.DistributionBuildError, match="disagree"):
        builder._h2_pending(evidence)


def test_production_holds_verify_tuple_and_preserve_candidate_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fixture_root(tmp_path)
    (root / "h2.md").write_text(
        "Production readiness is **PASS**: 0 candidate(s) remain.\n",
        encoding="utf-8",
    )
    (root / "tuple.json").write_text("{}\n", encoding="utf-8")
    (root / "odoo.lock.json").write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(builder, "source_status_lines", lambda _root: [])
    monkeypatch.setattr(builder, "_command", lambda _root, _command: (True, "PASS"))
    monkeypatch.setattr(
        builder,
        "validate_tuple",
        lambda **_kwargs: {
            "body": {
                "git_worktree_clean": True,
                "production_release_approved": False,
                "promotion_ready": False,
                "required_holds": ["full_arlis_coa_h3_review_and_hash_bound_promotion"],
                "source_file_count": 1,
                "source_manifest_sha256": "a" * 64,
                "source_revision": "b" * 40,
                "status": "SIGNED_SUCCESSOR_CANDIDATE",
            }
        },
    )

    holds, context = builder._production_holds(root, _policy())

    assert context["armenian_h2_pending"] == 0
    assert context["dirty_path_count"] == 0
    assert context["signed_release_tuple"]["valid"] is True
    assert {item["code"] for item in holds} == {
        "signed_release_tuple_candidate_only",
        "signed_release_tuple_required_hold",
    }


def test_embedded_tuple_boundary_rejects_partial_presence() -> None:
    files = {validator.SIGNED_TUPLE: b"{}\n"}
    with pytest.raises(validator.DistributionValidationError, match="incomplete"):
        validator._validate_embedded_successor_tuple(files, {}, production_ready=False)


def test_bundle_output_cannot_be_an_included_source_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _fixture_root(tmp_path)
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1700000000")
    with pytest.raises(builder.DistributionBuildError, match="inside the source tree"):
        builder.build_bundle(root, root / "bundle.zip", candidate=True, epoch=1700000000)


def test_validator_rejects_duplicate_and_tampered_members(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = _candidate_bundle(tmp_path, monkeypatch)
    duplicate = tmp_path / "duplicate.zip"
    duplicate.write_bytes(source.read_bytes())
    with pytest.warns(UserWarning, match="Duplicate name"), zipfile.ZipFile(duplicate, "a") as archive:
        archive.writestr("a1-suite-1.0.0-source/source/README.md", b"duplicate")
    with pytest.raises(validator.DistributionValidationError, match="duplicate member"):
        validator.validate(duplicate)

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(tampered, "w") as rewritten:
        for info in original.infolist():
            payload = original.read(info)
            if info.filename.endswith("/source/README.md"):
                payload = b"tampered\n"
            rewritten.writestr(info, payload)
    with pytest.raises(validator.DistributionValidationError, match="payload hash or size mismatch"):
        validator.validate(tampered)


def test_validator_rejects_path_traversal_and_symlink(tmp_path: Path) -> None:
    traversal = tmp_path / "traversal.zip"
    with zipfile.ZipFile(traversal, "w") as archive:
        archive.writestr("a1-suite-1.0.0-source/../escape", b"no")
    with pytest.raises(validator.DistributionValidationError, match="not normalized"):
        validator.validate(traversal)

    symlink = tmp_path / "symlink.zip"
    info = zipfile.ZipInfo("a1-suite-1.0.0-source/source/link")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(symlink, "w") as archive:
        archive.writestr(info, b"target")
    with pytest.raises(validator.DistributionValidationError, match="symlink"):
        validator.validate(symlink)
