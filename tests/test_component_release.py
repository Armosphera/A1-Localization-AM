from __future__ import annotations

import copy
import hashlib
import json
import stat
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

import pytest
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import component_release as release  # noqa: E402

EPOCH = 1_700_000_000


def _candidate(tmp_path: Path, name: str = "candidate.zip") -> Path:
    output = tmp_path / name
    result = release.build_bundle(ROOT, output, candidate=True, epoch=EPOCH)
    assert result["status"] == "PASS_COMPONENT_BUNDLE_BUILD"
    assert result["provider_enabled"] is False
    assert result["customer_activation_approved"] is False
    return output


def _rewrite_archive(source: Path, destination: Path, replacements: dict[str, bytes]) -> None:
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(destination, "x") as rewritten:
        for info in original.infolist():
            payload = b"" if info.is_dir() else original.read(info)
            rewritten.writestr(info, replacements.get(info.filename, payload))


def _signing_fixture() -> tuple[bytes, bytes]:
    private = Ed25519PrivateKey.generate()
    private_payload = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_payload = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_payload, public_payload


def _tuple_fixture(now: datetime | None = None) -> tuple[dict, bytes, bytes, dict, str, list[dict], dict]:
    tracked_policy, _raw, _policy_sha256 = release._read_policy(ROOT)
    source = release.source_payloads(ROOT, tracked_policy)
    records = release.source_records(source)
    runtime = release.runtime_evidence_from_payloads(source, tracked_policy)
    private_payload, public_payload = _signing_fixture()
    policy = copy.deepcopy(tracked_policy)
    policy["signing"]["public_key_sha256"] = release.sha256_bytes(public_payload)
    policy_sha256 = release.sha256_bytes(release.canonical_json(policy))
    issued = (now or datetime.now(timezone.utc)).replace(microsecond=0) - timedelta(minutes=1)
    body = release.build_tuple_body(
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime,
        source_revision="a" * 40,
        owner_authorization_sha256=hashlib.sha256(b"owner-authorized provider-disabled component").hexdigest(),
        issued_at=issued,
        expires_at=issued + timedelta(days=30),
    )
    signed = release.issue_tuple(
        body,
        private_key_payload=private_payload,
        public_key_payload=public_payload,
    )
    return signed, private_payload, public_payload, policy, policy_sha256, records, runtime


def test_component_release_state_is_provider_disabled_and_exact() -> None:
    result = release.inspect_release_state(ROOT)

    assert result["status"] == "PASS_COMPONENT_RELEASE_STATE"
    assert result["component"] == "a1_whatsapp_bridge"
    assert result["provider_enabled"] is False
    assert result["production_runtime_enabled"] is False
    assert result["customer_activation_approved"] is False
    assert "signed_component_release_tuple_missing" in result["holds"]
    assert result["runtime_evidence"]["platforms"] == ["linux/amd64", "linux/arm64"]


def test_candidate_bundle_is_byte_reproducible_and_not_a_signed_release(tmp_path: Path) -> None:
    first = _candidate(tmp_path, "first.zip")
    second = _candidate(tmp_path, "second.zip")

    assert first.read_bytes() == second.read_bytes()
    result = release.validate_bundle(first, root=ROOT)
    assert result["status"] == "PASS_COMPONENT_BUNDLE"
    assert result["component_distribution_ready"] is False
    assert "signed_component_release_tuple_missing" in result["holds"]
    with pytest.raises(release.ComponentReleaseError, match="not a signed release"):
        release.validate_bundle(first, root=ROOT, require_signed_release=True)


def test_owner_only_archive_is_accepted_and_symlinked_archive_is_rejected(tmp_path: Path) -> None:
    bundle = _candidate(tmp_path)
    bundle.chmod(0o600)
    assert release.validate_bundle(bundle, root=ROOT)["status"] == "PASS_COMPONENT_BUNDLE"

    linked = tmp_path / "linked.zip"
    linked.symlink_to(bundle)
    with pytest.raises(release.ComponentReleaseError, match="cannot be read"):
        release.validate_bundle(linked, root=ROOT)


def test_candidate_contains_exact_source_sbom_licenses_and_activation_boundary(tmp_path: Path) -> None:
    bundle = _candidate(tmp_path)
    policy, _raw, _digest = release._read_policy(ROOT)
    top = policy["archive_top"]

    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read(f"{top}/{release.MANIFEST_PATH.as_posix()}"))
        sbom = json.loads(archive.read(f"{top}/{release.SBOM_PATH.as_posix()}"))
        inventory = json.loads(archive.read(f"{top}/{release.LICENSE_INVENTORY_PATH.as_posix()}"))
        notice = archive.read(f"{top}/{release.NOTICE_PATH.as_posix()}").decode("utf-8")

    assert manifest["source_file_count"] > 25
    assert manifest["provider_enabled"] is False
    assert manifest["customer_activation_approved"] is False
    assert {item["name"] for item in sbom["components"]} == {
        "a1_agent",
        "a1_whatsapp_bridge",
        "cffi",
        "cryptography",
        "pycparser",
    }
    assert all(item["license_expression"] != "NOASSERTION" for item in inventory["components"])
    assert f"{top}/source/licenses/LGPL-3.0-only.txt" in names
    assert f"{top}/source/licenses/GPL-3.0-only.txt" in names
    assert "Installation does not authorize provider access" in notice
    assert "exact_customer_waba_and_phone_registration" in notice


def test_restore_reconstructs_exact_source_without_sensitive_paths(tmp_path: Path) -> None:
    bundle = _candidate(tmp_path)
    destination = tmp_path / "restored"
    result = release.restore_bundle(bundle, destination, root=ROOT)

    assert result["status"] == "PASS_COMPONENT_BUNDLE_RESTORE"
    assert (destination / "source/services/a1_whatsapp_bridge/VERSION").read_bytes() == (
        ROOT / "services/a1_whatsapp_bridge/VERSION"
    ).read_bytes()
    restored_files = {
        path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()
    }
    assert not any(path.startswith(("source/private/", "source/secrets/")) for path in restored_files)
    assert not any("credential" in path.casefold() for path in restored_files)
    with pytest.raises(release.ComponentReleaseError, match="destination must be new"):
        release.restore_bundle(bundle, destination, root=ROOT)


def test_validator_rejects_tamper_duplicate_traversal_and_symlink(tmp_path: Path) -> None:
    bundle = _candidate(tmp_path)
    policy, _raw, _digest = release._read_policy(ROOT)
    source_name = f"{policy['archive_top']}/source/services/a1_whatsapp_bridge/VERSION"

    tampered = tmp_path / "tampered.zip"
    _rewrite_archive(bundle, tampered, {source_name: b"9.9.9\n"})
    with pytest.raises(release.ComponentReleaseError, match="hash, size, or mode differs"):
        release.validate_bundle(tampered, root=ROOT)

    duplicate = tmp_path / "duplicate.zip"
    duplicate.write_bytes(bundle.read_bytes())
    with pytest.warns(UserWarning, match="Duplicate name"), zipfile.ZipFile(duplicate, "a") as archive:
        archive.writestr(source_name, b"duplicate")
    with pytest.raises(release.ComponentReleaseError, match="duplicate names"):
        release.validate_bundle(duplicate, root=ROOT)

    traversal = tmp_path / "traversal.zip"
    with zipfile.ZipFile(traversal, "x") as archive:
        archive.writestr(f"{policy['archive_top']}/../escape", b"no")
    with pytest.raises(release.ComponentReleaseError, match="unsafe"):
        release.validate_bundle(traversal, root=ROOT)

    symbolic = tmp_path / "symlink.zip"
    info = zipfile.ZipInfo(f"{policy['archive_top']}/source/link")
    info.create_system = 3
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(symbolic, "x") as archive:
        archive.writestr(info, b"target")
    with pytest.raises(release.ComponentReleaseError, match="type, mode, or size"):
        release.validate_bundle(symbolic, root=ROOT)


def test_signature_binds_source_runtime_policy_revision_and_expiry() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    signed, _private, public, policy, policy_sha256, records, runtime = _tuple_fixture(now)
    payload = release.canonical_json(signed)

    verified = release.verify_tuple(
        payload,
        public,
        policy=policy,
        policy_sha256=policy_sha256,
        records=records,
        runtime_evidence=runtime,
        source_revision="a" * 40,
        now=now,
    )
    assert verified["body"]["component_distribution_approved"] is True
    assert verified["body"]["provider_enabled"] is False
    assert verified["body"]["customer_activation_approved"] is False

    tampered = copy.deepcopy(signed)
    tampered["body"]["source_file_count"] += 1
    with pytest.raises(release.ComponentReleaseError, match="no longer matches"):
        release.verify_tuple(
            release.canonical_json(tampered),
            public,
            policy=policy,
            policy_sha256=policy_sha256,
            records=records,
            runtime_evidence=runtime,
            source_revision="a" * 40,
            now=now,
        )

    _wrong_private, wrong_public = _signing_fixture()
    with pytest.raises(release.ComponentReleaseError, match="policy trust root"):
        release.verify_tuple(
            payload,
            wrong_public,
            policy=policy,
            policy_sha256=policy_sha256,
            records=records,
            runtime_evidence=runtime,
            source_revision="a" * 40,
            now=now,
        )

    with pytest.raises(release.ComponentReleaseError, match="expired"):
        release.verify_tuple(
            payload,
            public,
            policy=policy,
            policy_sha256=policy_sha256,
            records=records,
            runtime_evidence=runtime,
            source_revision="a" * 40,
            now=now + timedelta(days=31),
        )


def test_key_generation_is_owner_only_exclusive_and_usable(tmp_path: Path) -> None:
    private_path = tmp_path / "owner" / "private.pem"
    public_path = tmp_path / "public.pem"
    private, public = release.generate_keypair(private_path, public_path)

    assert stat.S_IMODE(private.stat().st_mode) == 0o600
    assert stat.S_IMODE(public.stat().st_mode) == 0o644
    assert isinstance(release._private_key(private.read_bytes()), Ed25519PrivateKey)
    with pytest.raises(release.ComponentReleaseError, match="new safe output path"):
        release.generate_keypair(private_path, tmp_path / "other-public.pem")


def test_production_build_refuses_missing_tuple_and_output_inside_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release, "_git_state", lambda _root, _policy: (release.sha256_bytes(b""), True, "a" * 40))
    with pytest.raises(release.ComponentReleaseError, match="signed_component_release_tuple_missing"):
        release.build_bundle(ROOT, tmp_path / "release.zip", epoch=EPOCH)

    inside = ROOT / ".a1-component-test-output.zip"
    inside.unlink(missing_ok=True)
    try:
        with pytest.raises(release.ComponentReleaseError, match="outside the source tree"):
            release.build_bundle(ROOT, inside, candidate=True, epoch=EPOCH)
    finally:
        inside.unlink(missing_ok=True)


@pytest.mark.parametrize(
    "name",
    ["../escape", "/absolute", "a/../../escape", "a\\windows", "", "."],
)
def test_archive_member_rejects_unsafe_paths(name: str) -> None:
    with pytest.raises(release.ComponentReleaseError):
        release._archive_member(name)


def test_source_manifest_has_unique_normalized_records_and_no_ephemeral_paths() -> None:
    policy, _raw, _digest = release._read_policy(ROOT)
    source = release.source_payloads(ROOT, policy)
    records = release.source_records(source)

    assert records == sorted(records, key=lambda item: item["path"])
    assert len({item["path"] for item in records}) == len(records)
    assert all(PurePosixPath(item["path"]).parts[0] not in {"private", "secrets"} for item in records)
    assert all("__pycache__" not in item["path"] for item in records)
    assert release.manifest_sha256(records) == release.manifest_sha256(copy.deepcopy(records))


def test_component_policy_pins_the_exact_tracked_public_key() -> None:
    policy, _raw, _digest = release._read_policy(ROOT)
    key_path = ROOT / policy["signing"]["public_key_path"]

    assert release.sha256_bytes(key_path.read_bytes()) == policy["signing"]["public_key_sha256"]


def test_runtime_evidence_rejects_component_bundle_overclaim() -> None:
    policy, _raw, _digest = release._read_policy(ROOT)
    source = release.source_payloads(ROOT, policy)
    changed = dict(source)
    release_path = PurePosixPath(policy["runtime_evidence"]["development_release_path"])
    development = yaml.safe_load(changed[release_path][0])
    development["component_bundle"]["provider_enabled"] = True
    changed[release_path] = (yaml.safe_dump(development, sort_keys=False).encode(), 0o644)

    with pytest.raises(release.ComponentReleaseError, match="incomplete, stale, or over-claimed"):
        release.runtime_evidence_from_payloads(changed, policy)


def test_cli_inspect_is_part_of_the_supported_contract(capsys: pytest.CaptureFixture[str]) -> None:
    assert release.main(["--root", str(ROOT), "inspect"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "PASS_COMPONENT_RELEASE_STATE"
    assert result["provider_enabled"] is False
