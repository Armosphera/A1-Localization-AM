from __future__ import annotations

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

import component_install as installer  # noqa: E402
import component_release as release  # noqa: E402

EPOCH = 1_700_000_000


def _install_root(tmp_path: Path) -> Path:
    parent = tmp_path / "owner"
    parent.mkdir(mode=0o700)
    root = parent / "component"
    result = installer.initialize(root, source_root=ROOT)
    assert result["status"] == "PASS_COMPONENT_INSTALL_INITIALIZE"
    return root


def _git(root: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"},
    )


def _copy_component_source(destination: Path) -> Path:
    destination.mkdir(mode=0o700)
    policy, _raw, _digest = release._read_policy(ROOT)
    for relative, (payload, mode) in release.source_payloads(ROOT, policy).items():
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        target.chmod(mode)
    _git(destination, "init", "-q")
    _git(destination, "config", "user.email", "component-tests@invalid.example")
    _git(destination, "config", "user.name", "A1 Component Tests")
    _git(destination, "add", ".")
    _git(destination, "commit", "-q", "-m", "component fixture")
    return destination


def _candidate(root: Path, output: Path) -> Path:
    release.build_bundle(root, output, candidate=True, epoch=EPOCH)
    return output


@pytest.fixture(scope="module")
def candidate_bundle(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _candidate(ROOT, tmp_path_factory.mktemp("component-candidate") / "candidate.zip")


def test_initialize_is_idempotent_owner_controlled_and_provider_disabled(tmp_path: Path) -> None:
    root = _install_root(tmp_path)
    second = installer.initialize(root, source_root=ROOT)
    status = installer.status(root, source_root=ROOT)

    assert second["created"] is False
    assert status["status"] == "PASS_COMPONENT_INSTALL_STATUS"
    assert status["installed_release_count"] == 0
    assert status["provider_enabled"] is False
    assert status["production_runtime_enabled"] is False
    assert stat.S_IMODE((root / installer.STATE_NAME).stat().st_mode) == 0o600
    assert stat.S_IMODE((root / installer.AUDIT_NAME).stat().st_mode) == 0o600
    assert stat.S_IMODE((root / installer.LOCK_NAME).stat().st_mode) == 0o600


def test_missing_initialization_audit_fails_closed(tmp_path: Path) -> None:
    root = _install_root(tmp_path)
    (root / installer.AUDIT_NAME).write_bytes(b"")

    with pytest.raises(installer.ComponentInstallError, match="initialization audit is missing"):
        installer.status(root, source_root=ROOT)
    with pytest.raises(installer.ComponentInstallError, match="initialization audit is missing"):
        installer.initialize(root, source_root=ROOT)


def test_production_install_refuses_unsigned_candidate(candidate_bundle: Path, tmp_path: Path) -> None:
    root = _install_root(tmp_path)

    with pytest.raises(installer.ComponentInstallError, match="not a signed release"):
        installer.install_bundle(
            candidate_bundle,
            root,
            source_root=ROOT,
            acknowledge_provider_disabled=True,
        )
    assert installer.status(root, source_root=ROOT)["installed_release_count"] == 0


def test_candidate_install_requires_separate_acknowledgement(candidate_bundle: Path, tmp_path: Path) -> None:
    root = _install_root(tmp_path)

    with pytest.raises(installer.ComponentInstallError, match="acknowledgement"):
        installer.install_bundle(
            candidate_bundle,
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
        )


def test_candidate_install_is_atomic_audited_idempotent_and_inactive_provider(
    candidate_bundle: Path, tmp_path: Path
) -> None:
    root = _install_root(tmp_path)
    installed = installer.install_bundle(
        candidate_bundle,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    repeated = installer.install_bundle(
        candidate_bundle,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    status = installer.status(root, source_root=ROOT)

    assert installed["status"] == "PASS_COMPONENT_INSTALL"
    assert installed["component_distribution_ready"] is False
    assert repeated["status"] == "PASS_COMPONENT_INSTALL_IDEMPOTENT"
    assert repeated["changed"] is False
    assert status["active_candidate"] is True
    assert status["installed_release_count"] == 1
    assert status["audit_events"] == 3
    assert os.readlink(root / installer.CURRENT_NAME) == f"releases/{installed['active_release_id']}"
    assert not (root / installer.TRANSACTION_NAME).exists()
    assert not (root / "etc").exists()
    assert not (root / "credentials").exists()


def test_install_uses_one_stable_archive_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bundle = _candidate(ROOT, tmp_path / "snapshot.zip")
    expected_bundle_sha256 = release.sha256_bytes(bundle.read_bytes())
    original_read_archive = release._read_archive

    def replace_after_snapshot(*args: object, **kwargs: object) -> tuple[dict, dict, dict, str]:
        snapshot = original_read_archive(*args, **kwargs)
        bundle.write_bytes(b"replaced after validated snapshot")
        return snapshot

    monkeypatch.setattr(release, "_read_archive", replace_after_snapshot)
    root = _install_root(tmp_path)
    result = installer.install_bundle(
        bundle,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    state = json.loads((root / installer.STATE_NAME).read_text(encoding="utf-8"))

    assert result["status"] == "PASS_COMPONENT_INSTALL"
    assert state["installed_releases"][0]["bundle_sha256"] == expected_bundle_sha256
    assert installer.status(root, source_root=ROOT)["active_release_id"] == result["active_release_id"]


def test_tampered_bundle_never_creates_a_release(candidate_bundle: Path, tmp_path: Path) -> None:
    root = _install_root(tmp_path)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(candidate_bundle) as source, zipfile.ZipFile(tampered, "x") as destination:
        for info in source.infolist():
            payload = b"" if info.is_dir() else source.read(info)
            if info.filename.endswith("/source/services/a1_whatsapp_bridge/VERSION"):
                payload = b"9.9.9\n"
            destination.writestr(info, payload)

    with pytest.raises(installer.ComponentInstallError, match="hash, size, or mode differs"):
        installer.install_bundle(
            tampered,
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
            acknowledge_provider_disabled=True,
        )
    assert installer.status(root, source_root=ROOT)["installed_release_count"] == 0


@pytest.mark.parametrize("phase", ["prepared", "release_ready", "link_switched"])
def test_interrupted_install_recovers_to_previous_state(
    candidate_bundle: Path, tmp_path: Path, phase: str
) -> None:
    root = _install_root(tmp_path)

    def fail(current: str) -> None:
        if current == phase:
            raise RuntimeError(f"fault after {phase}")

    with pytest.raises(RuntimeError, match=phase):
        installer.install_bundle(
            candidate_bundle,
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
            acknowledge_provider_disabled=True,
            fault_injector=fail,
        )
    status = installer.status(root, source_root=ROOT)
    assert status["active_release_id"] is None
    assert status["installed_release_count"] == 0
    assert not (root / installer.CURRENT_NAME).exists()
    assert not (root / installer.TRANSACTION_NAME).exists()


@pytest.mark.parametrize("phase", ["state_written", "state_committed"])
def test_post_state_interruption_recovers_committed_install(
    candidate_bundle: Path, tmp_path: Path, phase: str
) -> None:
    root = _install_root(tmp_path)

    def fail(current: str) -> None:
        if current == phase:
            raise RuntimeError(f"fault after {phase}")

    with pytest.raises(RuntimeError, match=phase):
        installer.install_bundle(
            candidate_bundle,
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
            acknowledge_provider_disabled=True,
            fault_injector=fail,
        )
    status = installer.status(root, source_root=ROOT)
    assert status["active_release_id"] is not None
    assert status["installed_release_count"] == 1
    assert status["active_candidate"] is True


def test_two_slots_support_explicit_candidate_rollback(tmp_path: Path) -> None:
    source_root = _copy_component_source(tmp_path / "component-source")
    first = _candidate(source_root, tmp_path / "first.zip")
    readme = source_root / "services/a1_whatsapp_bridge/README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\nSecond test release.\n", encoding="utf-8")
    _git(source_root, "add", str(readme.relative_to(source_root)))
    _git(source_root, "commit", "-q", "-m", "second component fixture")
    second = _candidate(source_root, tmp_path / "second.zip")
    root = _install_root(tmp_path)

    first_result = installer.install_bundle(
        first,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    second_result = installer.install_bundle(
        second,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    with pytest.raises(installer.ComponentInstallError, match="explicit development approval"):
        installer.rollback(root, source_root=ROOT, acknowledge_provider_disabled=True)
    rolled_back = installer.rollback(
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    status = installer.status(root, source_root=ROOT)

    assert first_result["active_release_id"] != second_result["active_release_id"]
    assert rolled_back["active_release_id"] == first_result["active_release_id"]
    assert status["active_release_id"] == first_result["active_release_id"]
    assert status["installed_release_count"] == 2
    assert status["generation"] == 3


def test_interrupted_rollback_restores_the_active_pointer(tmp_path: Path) -> None:
    source_root = _copy_component_source(tmp_path / "component-source")
    first = _candidate(source_root, tmp_path / "first.zip")
    readme = source_root / "services/a1_whatsapp_bridge/README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\nRollback fault release.\n", encoding="utf-8")
    _git(source_root, "add", str(readme.relative_to(source_root)))
    _git(source_root, "commit", "-q", "-m", "rollback component fixture")
    second = _candidate(source_root, tmp_path / "second.zip")
    root = _install_root(tmp_path)
    installer.install_bundle(
        first,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    active = installer.install_bundle(
        second,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )["active_release_id"]

    def fail(current: str) -> None:
        if current == "link_switched":
            raise RuntimeError("rollback fault")

    with pytest.raises(RuntimeError, match="rollback fault"):
        installer.rollback(
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
            acknowledge_provider_disabled=True,
            fault_injector=fail,
        )
    status = installer.status(root, source_root=ROOT)
    assert status["active_release_id"] == active
    assert status["generation"] == 2


def test_post_state_interruption_recovers_committed_rollback(tmp_path: Path) -> None:
    source_root = _copy_component_source(tmp_path / "component-source")
    first = _candidate(source_root, tmp_path / "first.zip")
    readme = source_root / "services/a1_whatsapp_bridge/README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\nCommitted rollback release.\n", encoding="utf-8")
    _git(source_root, "add", str(readme.relative_to(source_root)))
    _git(source_root, "commit", "-q", "-m", "committed rollback fixture")
    second = _candidate(source_root, tmp_path / "second.zip")
    root = _install_root(tmp_path)
    first_id = installer.install_bundle(
        first,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )["active_release_id"]
    installer.install_bundle(
        second,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )

    def fail(current: str) -> None:
        if current == "state_written":
            raise RuntimeError("rollback state written")

    with pytest.raises(RuntimeError, match="state written"):
        installer.rollback(
            root,
            source_root=ROOT,
            allow_unsigned_candidate=True,
            acknowledge_provider_disabled=True,
            fault_injector=fail,
        )
    status = installer.status(root, source_root=ROOT)
    assert status["active_release_id"] == first_id
    assert status["generation"] == 3


def test_state_audit_and_pointer_tamper_fail_closed(candidate_bundle: Path, tmp_path: Path) -> None:
    root = _install_root(tmp_path)
    installed = installer.install_bundle(
        candidate_bundle,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )

    state_path = root / installer.STATE_NAME
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["provider_enabled"] = True
    state_path.write_bytes(release.canonical_json(state))
    with pytest.raises(installer.ComponentInstallError, match="activation boundary"):
        installer.status(root, source_root=ROOT)
    state["provider_enabled"] = False
    state_path.write_bytes(release.canonical_json(state))

    audit_path = root / installer.AUDIT_NAME
    audit = audit_path.read_bytes()
    audit_path.write_bytes(audit.replace(b'"result":"committed"', b'"result":"no_change"', 1))
    with pytest.raises(installer.ComponentInstallError, match="audit chain"):
        installer.status(root, source_root=ROOT)
    audit_path.write_bytes(audit)

    current = root / installer.CURRENT_NAME
    current.unlink()
    current.symlink_to("releases/not-installed")
    with pytest.raises(installer.ComponentInstallError, match="does not exist|pointer"):
        installer.status(root, source_root=ROOT)
    current.unlink()
    current.symlink_to(f"releases/{installed['active_release_id']}")
    assert installer.status(root, source_root=ROOT)["provider_enabled"] is False


def test_installed_payload_tamper_fails_closed(candidate_bundle: Path, tmp_path: Path) -> None:
    root = _install_root(tmp_path)
    installed = installer.install_bundle(
        candidate_bundle,
        root,
        source_root=ROOT,
        allow_unsigned_candidate=True,
        acknowledge_provider_disabled=True,
    )
    readme = (
        root
        / installer.RELEASES_NAME
        / installed["active_release_id"]
        / "source/services/a1_whatsapp_bridge/README.md"
    )
    readme.write_bytes(readme.read_bytes() + b"\ntampered\n")

    with pytest.raises(installer.ComponentInstallError, match="payload differs"):
        installer.status(root, source_root=ROOT)


def test_symlinked_or_group_writable_install_root_is_rejected(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir(mode=0o700)
    linked = tmp_path / "linked"
    linked.symlink_to(real, target_is_directory=True)
    with pytest.raises(installer.ComponentInstallError, match="non-symlink"):
        installer.initialize(linked, source_root=ROOT)

    real.chmod(0o777)
    with pytest.raises(installer.ComponentInstallError, match="owner-controlled"):
        installer.initialize(real, source_root=ROOT)


def test_cli_status_emits_bounded_value_free_state(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _install_root(tmp_path)
    assert installer.main(["--source-root", str(ROOT), "--install-root", str(root), "status"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert set(result) == {
        "active_candidate",
        "active_release_id",
        "audit_events",
        "component",
        "component_distribution_ready",
        "customer_activation_approved",
        "generation",
        "installed_release_count",
        "policy_sha256",
        "production_runtime_enabled",
        "provider_enabled",
        "recovery_performed",
        "status",
    }
    assert result["provider_enabled"] is False
