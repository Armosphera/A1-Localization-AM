from __future__ import annotations

import hashlib
import json
import stat
import subprocess
from pathlib import Path

import pytest

from scripts.backup_restore import canonical_json
from scripts.run_a1_linux_release_certification import (
    REMAINING_HOLDS,
    LinuxReleaseCertificationError,
    _assert_native_execution_context,
    build_receipt,
    container_execution_evidence,
    inspect_native_linux_host,
    load_lock,
    preflight_certification_outputs,
    production_certification_defaults,
    validate_compose,
    validate_receipt_payload,
    validate_restore_evidence,
)

ROOT = Path(__file__).resolve().parents[1]


def _host() -> dict[str, object]:
    return {
        "cgroup_version": "2",
        "docker_api_version": "1.51",
        "docker_compose_version": "2.39.1",
        "docker_rootless": False,
        "docker_server_version": "28.3.2",
        "execution_environment": "native_linux_host",
        "kernel_release": "6.8.0-63-generic",
        "os_id": "ubuntu",
        "os_version_id": "24.04",
        "platform": "linux/amd64",
    }


def _identity() -> dict[str, object]:
    return {
        "archive_sha256": "1" * 64,
        "installed_module_count": 129,
        "source_file_count": 3484,
        "source_manifest_sha256": "2" * 64,
        "source_revision": "3" * 40,
        "tuple_sha256": "4" * 64,
        "version": "1.0.0",
    }


def _verified() -> dict[str, object]:
    return {
        "filestore_file_count": 455,
        "manifest": {"operator": "site-operator", "site": "site-001"},
        "manifest_sha256": "5" * 64,
    }


def _restore() -> dict[str, object]:
    return {"checks": {"exact_installed_module_count": 129}}


def _restore_evidence(identity: dict[str, object], verified: dict[str, object]) -> dict[str, object]:
    return {
        "backup": {
            "filestore_file_count": verified["filestore_file_count"],
            "manifest_sha256": verified["manifest_sha256"],
        },
        "checks": {
            "accounting_and_valuation_invariants": "PASS",
            "exact_installed_module_count": identity["installed_module_count"],
            "external_integrations_enabled": False,
            "filestore_inventory_restored": "PASS",
            "fresh_target_volumes": True,
            "post_restore_upgrade": "PASS",
            "restored_filestore_file_count": verified["filestore_file_count"],
            "validation_volumes_destroyed": True,
        },
        "generated_at": "2026-07-18T08:00:00Z",
        "product": "A1 Suite, built on Odoo Community 19",
        "release_artifact_sha256": identity["archive_sha256"],
        "release_identity": {
            "archive_top": "a1-suite-1.0.0-source",
            "candidate_holds": [],
            "source_file_count": identity["source_file_count"],
            "source_manifest_sha256": identity["source_manifest_sha256"],
            "status": "PASS_DISTRIBUTION_BUNDLE",
            "tuple_sha256": identity["tuple_sha256"],
        },
        "schema_version": 1,
        "source_database": "a1_source",
        "status": "PASS_DEPLOYED_SITE_BACKUP_RESTORE",
        "target_database": "a1_restored",
        "tuple_sha256": identity["tuple_sha256"],
    }


def test_linux_release_lock_binds_images_support_files_and_no_public_ports() -> None:
    lock, lock_sha256 = load_lock(ROOT)

    assert lock_sha256 == (ROOT / "packaging/a1_linux_release_cert/lock.sha256").read_text().split()[0]
    assert lock["supported_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["receipt_policy"]["actual_backup_required"] is True
    assert lock["receipt_policy"]["containerized_runner_permitted"] is False
    assert lock["receipt_policy"]["synthetic_dr_satisfies_production_site_gate"] is False
    validate_compose(ROOT / "packaging/odoo_install_test/docker-compose.install-test.yml", images=lock["images"])


def test_native_linux_probe_rejects_non_linux_before_invoking_docker(monkeypatch) -> None:
    monkeypatch.setattr("scripts.run_a1_linux_release_certification.platform.system", lambda: "Darwin")
    monkeypatch.setattr(
        "scripts.run_a1_linux_release_certification._run",
        lambda *_args, **_kwargs: pytest.fail("Docker must not run off native Linux"),
    )

    with pytest.raises(LinuxReleaseCertificationError, match="native Linux host"):
        inspect_native_linux_host(docker="docker")


def test_native_linux_probe_rejects_docker_architecture_mismatch(monkeypatch) -> None:
    monkeypatch.setattr("scripts.run_a1_linux_release_certification.platform.system", lambda: "Linux")
    monkeypatch.setattr("scripts.run_a1_linux_release_certification.platform.machine", lambda: "x86_64")
    monkeypatch.setattr("scripts.run_a1_linux_release_certification._os_release", lambda: ("ubuntu", "24.04"))
    monkeypatch.setattr("scripts.run_a1_linux_release_certification._assert_native_execution_context", lambda **_kw: None)

    def fake_run(command, **_kwargs):
        assert command[:2] == ["docker", "version"]
        return subprocess.CompletedProcess(command, 0, json.dumps({"Os": "linux", "Arch": "arm64"}), "")

    monkeypatch.setattr("scripts.run_a1_linux_release_certification._run", fake_run)
    with pytest.raises(LinuxReleaseCertificationError, match="architectures differ"):
        inspect_native_linux_host(docker="docker")


def test_native_linux_probe_rejects_container_marker_before_proc_reads(tmp_path) -> None:
    marker = tmp_path / ".dockerenv"
    marker.write_text("container\n", encoding="utf-8")

    assert "container marker" in container_execution_evidence(
        marker_paths=(marker,),
        cgroup_path=tmp_path / "missing-cgroup",
        mountinfo_path=tmp_path / "missing-mountinfo",
    )


@pytest.mark.parametrize("cgroup", ["0::/docker/abc\n", "0::/system.slice/docker-abc.scope\n", "0::/kubepods.slice/pod\n"])
def test_native_linux_probe_rejects_container_cgroup(tmp_path, cgroup) -> None:
    cgroup_path = tmp_path / "cgroup"
    cgroup_path.write_text(cgroup, encoding="utf-8")
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text("24 1 8:1 / / rw,relatime - ext4 /dev/vda1 rw\n", encoding="utf-8")

    assert "container cgroup" in container_execution_evidence(
        marker_paths=(),
        cgroup_path=cgroup_path,
        mountinfo_path=mountinfo,
    )


def test_native_linux_probe_accepts_virtual_machine_style_host_proc(tmp_path) -> None:
    cgroup = tmp_path / "cgroup"
    cgroup.write_text("0::/init.scope\n", encoding="utf-8")
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text("24 1 8:1 / / rw,relatime - ext4 /dev/vda1 rw\n", encoding="utf-8")

    assert container_execution_evidence(marker_paths=(), cgroup_path=cgroup, mountinfo_path=mountinfo) is None


def test_native_linux_probe_rejects_container_root_filesystem(tmp_path) -> None:
    cgroup = tmp_path / "cgroup"
    cgroup.write_text("0::/\n", encoding="utf-8")
    mountinfo = tmp_path / "mountinfo"
    mountinfo.write_text("24 1 0:42 / / rw,relatime - overlay overlay rw\n", encoding="utf-8")

    assert "container-style root filesystem" in container_execution_evidence(
        marker_paths=(),
        cgroup_path=cgroup,
        mountinfo_path=mountinfo,
    )


def test_native_linux_probe_rejects_wsl_before_container_probe(monkeypatch) -> None:
    monkeypatch.setattr(
        "scripts.run_a1_linux_release_certification.container_execution_evidence",
        lambda: pytest.fail("container probe must not run for WSL"),
    )

    with pytest.raises(LinuxReleaseCertificationError, match="WSL"):
        _assert_native_execution_context(kernel_release="6.6.87.2-microsoft-standard-WSL2")


def test_native_linux_probe_rejects_systemd_reported_container(monkeypatch) -> None:
    monkeypatch.setattr("scripts.run_a1_linux_release_certification.container_execution_evidence", lambda: None)
    monkeypatch.setattr("scripts.run_a1_linux_release_certification.shutil.which", lambda _name: "/usr/bin/probe")
    monkeypatch.setattr(
        "scripts.run_a1_linux_release_certification.subprocess.run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(["probe"], 0, "", ""),
    )

    with pytest.raises(LinuxReleaseCertificationError, match="systemd reports"):
        _assert_native_execution_context(kernel_release="6.8.0-63-generic")


def test_site_receipt_is_private_minimized_and_keeps_non_site_holds() -> None:
    receipt = build_receipt(
        host=_host(),
        identity=_identity(),
        lock_sha256="6" * 64,
        restore_evidence=_restore(),
        restore_evidence_sha256="7" * 64,
        verified=_verified(),
        site_class="production",
        generated_at="2026-07-18T08:00:00Z",
    )

    assert receipt["status"] == "PASS_NATIVE_LINUX_SITE_DR"
    assert receipt["production_go_live_approved"] is False
    assert receipt["remaining_holds"] == REMAINING_HOLDS
    assert "site-001" not in canonical_json(receipt).decode()
    assert "site-operator" not in canonical_json(receipt).decode()
    validate_receipt_payload(
        receipt,
        identity=_identity(),
        lock_sha256="6" * 64,
        restore=receipt["restore"],
    )

    receipt["production_go_live_approved"] = True
    with pytest.raises(LinuxReleaseCertificationError, match="invalid or over-claims"):
        validate_receipt_payload(
            receipt,
            identity=_identity(),
            lock_sha256="6" * 64,
            restore=receipt["restore"],
        )


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("host", "platform"), "linux/s390x"),
        (("host", "execution_environment"), "container"),
        (("host", "kernel_release"), "invalid version with spaces"),
        (("artifact", "source_revision"), "not-a-git-object"),
        (("restore", "evidence_sha256"), "not-a-sha256"),
        (("site_binding_sha256",), "not-a-sha256"),
    ],
)
def test_site_receipt_rejects_tampered_identity(path, value) -> None:
    receipt = build_receipt(
        host=_host(),
        identity=_identity(),
        lock_sha256="6" * 64,
        restore_evidence=_restore(),
        restore_evidence_sha256="7" * 64,
        verified=_verified(),
        site_class="production",
        generated_at="2026-07-18T08:00:00Z",
    )
    target = receipt
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value

    with pytest.raises(LinuxReleaseCertificationError, match="invalid or over-claims"):
        validate_receipt_payload(
            receipt,
            identity=_identity(),
            lock_sha256="6" * 64,
            restore=receipt["restore"],
        )


def test_restore_evidence_requires_validation_volume_destruction(tmp_path) -> None:
    identity = _identity()
    verified = _verified()
    evidence = _restore_evidence(identity, verified)
    path = tmp_path / "site-restore.json"
    path.write_bytes(canonical_json(evidence))
    path.chmod(0o600)
    assert validate_restore_evidence(path, identity=identity, verified=verified) == evidence

    evidence["checks"]["validation_volumes_destroyed"] = False
    path.write_bytes(canonical_json(evidence))

    with pytest.raises(LinuxReleaseCertificationError, match="not a passing exact backup restore"):
        validate_restore_evidence(path, identity=identity, verified=verified)


def test_linux_certification_operator_surface_is_fail_closed() -> None:
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    runner = (ROOT / "scripts/run_a1_linux_release_certification.py").read_text(encoding="utf-8")
    runbook = (ROOT / "docs/backup_restore_dr_runbook.md").read_text(encoding="utf-8")
    status = (ROOT / "release/a1_suite_linux_development.yml").read_text(encoding="utf-8")

    assert "a1-linux-site-certify" in makefile
    assert "a1-linux-production-certify" in makefile
    assert "certify-production" in runner
    assert "validate-production-receipt" in runner
    assert "--acknowledge-native-linux" in runner
    assert "--acknowledge-isolated-target" in runner
    assert "--acknowledge-integrations-disabled" in runner
    assert "actual quiesced site backup" in runbook.lower()
    assert "containerized_runner_permitted: false" in status
    assert "synthetic_candidate_dr_satisfies_site_gate: false" in status
    assert "validation_volumes_destroyed_required: true" in status
    assert stat.S_IMODE((ROOT / "scripts/run_a1_linux_release_certification.py").stat().st_mode) & 0o111


def test_production_defaults_need_only_backup_and_do_not_reuse_customer_values(tmp_path, monkeypatch) -> None:
    backup = tmp_path / "actual-backup"
    backup.mkdir()
    monkeypatch.setattr(
        "scripts.run_a1_linux_release_certification.verify_backup",
        lambda _path: {
            "manifest": {
                "operator": "Named Operator",
                "site": "Named Customer",
                "source_database": "customer_live_database",
            },
            "manifest_sha256": "a" * 64,
        },
    )

    defaults = production_certification_defaults(backup)

    assert defaults == {
        "backup_dir": backup.absolute(),
        "evidence_dir": tmp_path / "a1-production-site-cert-aaaaaaaaaaaa",
        "receipt": tmp_path / "a1-production-site-cert-aaaaaaaaaaaa/native-linux-site-receipt.json",
        "restore_evidence": tmp_path / "a1-production-site-cert-aaaaaaaaaaaa/deployed-site-restore.json",
        "site_class": "production",
        "target_database": "a1_cert_aaaaaaaaaaaaaaaa",
    }
    serialized = repr(defaults)
    assert "Named Customer" not in serialized
    assert "Named Operator" not in serialized
    assert "customer_live_database" not in serialized


def test_production_output_preflight_is_owner_only_and_outside_backup(tmp_path) -> None:
    backup = tmp_path / "actual-backup"
    backup.mkdir()
    evidence = tmp_path / "private-evidence"
    restore = evidence / "restore.json"
    receipt = evidence / "receipt.json"

    preflight_certification_outputs(backup_dir=backup, restore_evidence=restore, receipt=receipt)

    assert stat.S_IMODE(evidence.stat().st_mode) == 0o700
    with pytest.raises(LinuxReleaseCertificationError, match="inside the immutable backup"):
        preflight_certification_outputs(
            backup_dir=backup,
            restore_evidence=backup / "restore.json",
            receipt=receipt,
        )


def test_production_output_preflight_rejects_insecure_or_existing_outputs(tmp_path) -> None:
    backup = tmp_path / "actual-backup"
    backup.mkdir()
    insecure = tmp_path / "insecure"
    insecure.mkdir(mode=0o755)
    insecure.chmod(0o755)
    restore = insecure / "restore.json"
    receipt = insecure / "receipt.json"

    with pytest.raises(LinuxReleaseCertificationError, match="owner-only"):
        preflight_certification_outputs(backup_dir=backup, restore_evidence=restore, receipt=receipt)

    secure = tmp_path / "secure"
    secure.mkdir(mode=0o700)
    existing = secure / "restore.json"
    existing.write_text("existing\n", encoding="utf-8")
    with pytest.raises(LinuxReleaseCertificationError, match="already exists"):
        preflight_certification_outputs(
            backup_dir=backup,
            restore_evidence=existing,
            receipt=secure / "receipt.json",
        )


def test_production_defaults_and_outputs_canonicalize_symlinked_ancestors(tmp_path, monkeypatch) -> None:
    backup = tmp_path / "actual-backup"
    backup.mkdir()
    backup_alias = tmp_path / "backup-alias"
    backup_alias.symlink_to(backup, target_is_directory=True)
    monkeypatch.setattr(
        "scripts.run_a1_linux_release_certification.verify_backup",
        lambda _path: {
            "manifest": {"source_database": "a1_live"},
            "manifest_sha256": "b" * 64,
        },
    )

    defaults = production_certification_defaults(backup_alias)

    assert defaults["backup_dir"] == backup.resolve()
    assert defaults["evidence_dir"] == tmp_path / "a1-production-site-cert-bbbbbbbbbbbb"

    evidence = tmp_path / "private-evidence"
    evidence.mkdir(mode=0o700)
    evidence_alias = tmp_path / "evidence-alias"
    evidence_alias.symlink_to(evidence, target_is_directory=True)
    restore, receipt = preflight_certification_outputs(
        backup_dir=backup_alias,
        restore_evidence=evidence_alias / "restore.json",
        receipt=evidence_alias / "receipt.json",
    )
    assert restore == evidence / "restore.json"
    assert receipt == evidence / "receipt.json"


def test_production_output_preflight_rejects_alias_into_backup(tmp_path) -> None:
    backup = tmp_path / "actual-backup"
    backup.mkdir()
    alias = tmp_path / "backup-alias"
    alias.symlink_to(backup, target_is_directory=True)

    with pytest.raises(LinuxReleaseCertificationError, match="inside the immutable backup"):
        preflight_certification_outputs(
            backup_dir=backup,
            restore_evidence=alias / "restore.json",
            receipt=tmp_path / "receipt.json",
        )


def test_lock_digest_is_canonical() -> None:
    payload = (ROOT / "packaging/a1_linux_release_cert/lock.json").read_bytes()
    value = json.loads(payload)
    assert payload == canonical_json(value)
    assert (ROOT / "packaging/a1_linux_release_cert/lock.sha256").read_text(encoding="ascii") == (
        f"{hashlib.sha256(payload).hexdigest()}  lock.json\n"
    )
