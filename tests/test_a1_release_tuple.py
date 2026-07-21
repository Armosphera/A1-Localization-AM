"""Fail-closed A1 Suite successor tuple tests."""

from __future__ import annotations

import base64
import copy
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import a1_release_tuple as release_tuple

ROOT = Path(__file__).resolve().parents[1]


def _keys() -> tuple[bytes, bytes]:
    key = Ed25519PrivateKey.generate()
    return (
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
        key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        ),
    )


def _owner_authorization(*, issued_at: str = "2026-07-19") -> bytes:
    return release_tuple.canonical_json(
        {
            "schema_version": 1,
            "gate": "OWNER_BLANKET_REVIEW_AUTHORIZATION",
            "status": "AUTHORIZED",
            "issued_at": issued_at,
            "owner": "Samvel Stepanyan",
            "authorization_scope": ["Owner-side review decisions."],
            "non_waivable_limits": ["Engineering gates remain independent."],
            "provenance": (
                f"Processed by AI under the owner's explicit {issued_at} blanket authorization "
                "in the active Codex task."
            ),
        }
    )


def test_owner_authorization_provenance_is_exact_and_date_bound():
    payload = _owner_authorization()
    assert release_tuple.owner_authorization_provenance(payload).endswith(
        "2026-07-19 blanket authorization in the active Codex task."
    )

    value = json.loads(payload)
    value["provenance"] = value["provenance"].replace("2026-07-19", "2026-07-18")
    with pytest.raises(release_tuple.A1ReleaseTupleError, match="provenance is invalid"):
        release_tuple.owner_authorization_provenance(release_tuple.canonical_json(value))


def _body() -> dict:
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    body = {field: "" for field in release_tuple.BODY_KEYS}
    body.update(
        {
            "schema_version": 2,
            "status": "SIGNED_SUCCESSOR_CANDIDATE",
            "release_effect": "CLOSES_MISSING_SIGNED_SUCCESSOR_TUPLE",
            "approval_scope": "owner_authorized_local_successor_candidate",
            "production_release_approved": False,
            "promotion_ready": False,
            "product": release_tuple.PRODUCT,
            "version": "1.0.0",
            "base_release": "v1.0.0",
            "issued_at": now.isoformat().replace("+00:00", "Z"),
            "expires_at": (now + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
            "source_revision": "a" * 40,
            "source_state_kind": "exact_content_manifest_over_current_worktree",
            "git_worktree_clean": False,
            "source_file_count": 1,
            "h2_total_approved_decisions": 9_504,
            "h2_total_approved_occurrences": 12_036,
            "odoo_image_digest": "odoo:19@sha256:" + "b" * 64,
            "postgres_image_digest": "postgres:16@sha256:" + "c" * 64,
            "owner_approval_provenance": "synthetic",
            "required_holds": list(release_tuple.REQUIRED_HOLDS),
        }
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
        body[field] = "d" * 64
    return body


def test_signature_is_ed25519_and_tamper_denying():
    private, public = _keys()
    value = release_tuple.issue(_body(), private_key_payload=private, public_key_payload=public)
    signature = base64.b64decode(value["signature_base64"], validate=True)
    release_tuple._public_key(public).verify(signature, release_tuple.canonical_json(value["body"]))

    tampered = copy.deepcopy(value)
    tampered["body"]["version"] = "1.0.1"
    with pytest.raises(InvalidSignature):
        release_tuple._public_key(public).verify(
            base64.b64decode(tampered["signature_base64"], validate=True),
            release_tuple.canonical_json(tampered["body"]),
        )


def test_signed_payload_verifier_rejects_tampering_and_wrong_key():
    private, public = _keys()
    value = release_tuple.issue(_body(), private_key_payload=private, public_key_payload=public)
    payload = release_tuple.canonical_json(value)

    assert release_tuple.verify_signed_payload(payload, public)["body"]["status"] == "SIGNED_SUCCESSOR_CANDIDATE"

    tampered = copy.deepcopy(value)
    tampered["body"]["version"] = "1.0.1"
    with pytest.raises(release_tuple.A1ReleaseTupleError, match="signature is invalid"):
        release_tuple.verify_signed_payload(release_tuple.canonical_json(tampered), public)

    _other_private, other_public = _keys()
    with pytest.raises(release_tuple.A1ReleaseTupleError, match="public key identity differs"):
        release_tuple.verify_signed_payload(payload, other_public)


def test_wrong_public_key_is_rejected_at_issue():
    private, _public = _keys()
    _other_private, other_public = _keys()
    with pytest.raises(release_tuple.A1ReleaseTupleError, match="do not match"):
        release_tuple.issue(_body(), private_key_payload=private, public_key_payload=other_public)


def test_source_manifest_excludes_private_tuple_and_generated_status_surfaces():
    paths = {item["path"] for item in release_tuple.source_manifest(ROOT)}
    assert "private" not in {Path(path).parts[0] for path in paths}
    assert "i18n/.runtime-code-report.json" not in paths
    assert release_tuple.TUPLE_PATH.as_posix() not in paths
    assert {item.as_posix() for item in release_tuple.SOURCE_EXCLUSIONS}.isdisjoint(paths)


def test_source_manifest_uses_portable_modes_for_restrictive_local_files(tmp_path: Path):
    regular = tmp_path / "source.txt"
    executable = tmp_path / "run.sh"
    regular.write_text("source\n", encoding="utf-8")
    executable.write_text("#!/bin/sh\n", encoding="utf-8")
    regular.chmod(0o600)
    executable.chmod(0o700)

    records = {item["path"]: item for item in release_tuple.source_manifest(tmp_path)}

    assert records["source.txt"]["mode"] == "0644"
    assert records["run.sh"]["mode"] == "0755"


def test_source_status_preserves_leading_porcelain_column_and_excludes_generated_surfaces(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "a1@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "A1 Test"], check=True)
    (tmp_path / "GATES.md").write_text("before\n", encoding="utf-8")
    (tmp_path / "source.txt").write_text("before\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "GATES.md", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "fixture"], check=True)

    (tmp_path / "GATES.md").write_text("after\n", encoding="utf-8")
    assert release_tuple.source_status_lines(tmp_path) == []

    (tmp_path / "source.txt").write_text("after\n", encoding="utf-8")
    assert release_tuple.source_status_lines(tmp_path) == [" M source.txt"]


def test_source_revision_ignores_evidence_only_commits(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "a1@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "A1 Test"], check=True)
    (tmp_path / "GATES.md").write_text("before\n", encoding="utf-8")
    (tmp_path / "source.txt").write_text("before\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "GATES.md", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "source fixture"], check=True)
    source_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    (tmp_path / "GATES.md").write_text("evidence only\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "GATES.md"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "evidence fixture"], check=True)
    assert release_tuple.source_revision(tmp_path) == source_commit

    (tmp_path / "source.txt").write_text("after\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "source update"], check=True)
    assert release_tuple.source_revision(tmp_path) == subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_source_revision_ignores_source_equivalent_merge_commit(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "a1@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "A1 Test"], check=True)
    (tmp_path / "source.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "base"], check=True)
    base_branch = subprocess.run(
        ["git", "-C", str(tmp_path), "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "feature"], check=True)
    (tmp_path / "source.txt").write_text("feature\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "feature source"], check=True)
    feature_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", base_branch], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "merge", "--no-ff", "-qm", "merge feature", "feature"], check=True)
    assert release_tuple.source_revision(tmp_path) == feature_commit


def test_source_revision_retains_merge_with_combined_source_changes(tmp_path: Path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "a1@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "A1 Test"], check=True)
    (tmp_path / "source.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "base"], check=True)
    base_branch = subprocess.run(
        ["git", "-C", str(tmp_path), "branch", "--show-current"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "feature"], check=True)
    (tmp_path / "source.txt").write_text("feature\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "source.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "feature source"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", base_branch], check=True)
    (tmp_path / "other.txt").write_text("main\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "other.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "main source"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "merge", "--no-ff", "-qm", "merge feature", "feature"], check=True)
    merge_commit = subprocess.run(
        ["git", "-C", str(tmp_path), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    assert release_tuple.source_revision(tmp_path) == merge_commit


@pytest.mark.skipif(not (ROOT / release_tuple.TUPLE_PATH).is_file(), reason="successor tuple is issued after preflight")
def test_current_successor_tuple_validates_against_the_exact_source():
    value = release_tuple.validate_tuple(root=ROOT)
    assert value["body"]["source_revision"] == release_tuple.source_revision(ROOT)
    assert value["body"]["status"] == "SIGNED_SUCCESSOR_CANDIDATE"
    assert value["body"]["release_effect"] == "CLOSES_MISSING_SIGNED_SUCCESSOR_TUPLE"
    assert value["body"]["production_release_approved"] is False


def _extracted_tuple_root(tmp_path: Path, *, clean: bool = True) -> tuple[Path, list[dict], Path, Path]:
    extracted = tmp_path / "source"
    required = (
        "data/review/translation_h2_completion.json",
        "data/review/arlis_39n_coa_h3_completion.json",
        "addons_a1/a1_l10n_am_coa_reference/data/a1.coa.account.csv",
        "data/governance/odoo_install_matrix_v0.8.json",
        "addons_oca/pins.yml",
        "release/module_policy.yml",
        "vendor/source/odoo-community-19-source.lock.json",
    )
    for relative in required:
        source = ROOT / relative
        target = extracted / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
    records = release_tuple.source_manifest(ROOT)
    completion = json.loads((extracted / required[0]).read_text(encoding="utf-8"))
    body = _body()
    body.update(
        {
            "git_status_sha256": hashlib.sha256(b"" if clean else b" M source.txt\n").hexdigest(),
            "git_worktree_clean": clean,
            "h2_completion_sha256": release_tuple.sha256_file(extracted / required[0]),
            "h2_graph_sha256": completion["graph_sha256"],
            "h3_completion_sha256": release_tuple.sha256_file(extracted / required[1]),
            "install_matrix_sha256": release_tuple.sha256_file(extracted / required[3]),
            "oca_pins_sha256": release_tuple.sha256_file(extracted / required[4]),
            "module_policy_sha256": release_tuple.sha256_file(extracted / required[5]),
            "odoo_source_lock_sha256": release_tuple.sha256_file(extracted / required[6]),
            "source_file_count": len(records),
            "source_manifest_sha256": release_tuple.manifest_sha256(records),
        }
    )
    private, public = _keys()
    tuple_path = tmp_path / "tuple.json"
    public_key_path = tmp_path / "public.pem"
    tuple_path.write_bytes(
        release_tuple.canonical_json(release_tuple.issue(body, private_key_payload=private, public_key_payload=public))
    )
    public_key_path.write_bytes(public)
    return extracted, records, tuple_path, public_key_path


def test_extracted_successor_source_validates_without_git_metadata(tmp_path, monkeypatch) -> None:
    extracted, records, tuple_path, public_key_path = _extracted_tuple_root(tmp_path)
    monkeypatch.setattr(release_tuple, "source_manifest", lambda _root: records)
    monkeypatch.setattr(
        release_tuple,
        "_git_state",
        lambda _root: (_ for _ in ()).throw(AssertionError("Git status must not be read for extracted source")),
    )
    monkeypatch.setattr(
        release_tuple,
        "source_revision",
        lambda _root: (_ for _ in ()).throw(AssertionError("Git revision must not be read for extracted source")),
    )

    value = release_tuple.validate_tuple(
        root=extracted,
        tuple_path=tuple_path,
        public_key_path=public_key_path,
        extracted_source=True,
    )

    assert value["body"]["git_worktree_clean"] is True


def test_extracted_successor_source_rejects_git_metadata(tmp_path, monkeypatch) -> None:
    extracted, records, tuple_path, public_key_path = _extracted_tuple_root(tmp_path)
    monkeypatch.setattr(release_tuple, "source_manifest", lambda _root: records)
    (extracted / ".git").mkdir()

    with pytest.raises(release_tuple.A1ReleaseTupleError, match="absent Git metadata"):
        release_tuple.validate_tuple(
            root=extracted,
            tuple_path=tuple_path,
            public_key_path=public_key_path,
            extracted_source=True,
        )


def test_extracted_successor_source_rejects_tuple_signed_from_dirty_worktree(tmp_path, monkeypatch) -> None:
    extracted, records, tuple_path, public_key_path = _extracted_tuple_root(tmp_path, clean=False)
    monkeypatch.setattr(release_tuple, "source_manifest", lambda _root: records)

    with pytest.raises(release_tuple.A1ReleaseTupleError, match="signed clean-worktree state"):
        release_tuple.validate_tuple(
            root=extracted,
            tuple_path=tuple_path,
            public_key_path=public_key_path,
            extracted_source=True,
        )
