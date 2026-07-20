"""Fail-closed detached promotion attestation tests."""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import stat
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import a1_promotion_attestation as promotion
from scripts import a1_release_tuple, release_files

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 64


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


def _body() -> dict:
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    lifecycle = {"module_count": 129, "post_tests": 13, "status": "PASS"}
    return {
        "bundle_file_count": 102,
        "bundle_payload_count": 100,
        "bundle_sha256": "1" * 64,
        "component_holds": [
            "native_linux_production_site_backup_restore_certification",
            "optional_customer_connector_provider_and_channel_certifications",
            "native_amd64_ate2_runtime_certification",
        ],
        "engineering_receipt_sha256": "2" * 64,
        "expires_at": (now + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z"),
        "issued_at": now.isoformat().replace("+00:00", "Z"),
        "product": promotion.PRODUCT,
        "production_release_approved": False,
        "promotion_ready": False,
        "rebuild_bundle_sha256": "1" * 64,
        "release_effect": "ATTESTS_EXACT_CANDIDATE_ENGINEERING_ONLY",
        "required_holds": list(a1_release_tuple.REQUIRED_HOLDS),
        "restore_receipt_sha256": "3" * 64,
        "restore_status": "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK",
        "schema_version": 1,
        "source_file_count": 42,
        "source_manifest_sha256": "4" * 64,
        "source_revision": "5" * 40,
        "status": "SIGNED_SUCCESSOR_PROMOTION_ATTESTATION",
        "tuple_sha256": "6" * 64,
        "value_free": True,
        "verification": {
            "default_install": lifecycle,
            "default_upgrade": {"module_count": 0, "post_tests": 91, "status": "PASS"},
            "deterministic_rebuild": "PASS_BYTE_IDENTICAL",
            "full_pytest_passed": 973,
            "governance": "PASS",
            "make_test": "PASS",
            "optional_install": {"module_count": 158, "post_tests": 15, "status": "PASS"},
            "optional_upgrade": {"module_count": 0, "post_tests": 106, "status": "PASS"},
            "pre_commit": "PASS",
            "restore": {"module_count": 129, "post_tests": 91, "status": "PASS"},
            "translation": {
                "entry_count": 32025,
                "graph_sha256": "7" * 64,
                "module_count": 129,
                "status": "PASS",
            },
        },
    }


def test_signed_attestation_is_canonical_tamper_denying_and_candidate_only() -> None:
    private, public = _keys()
    value = promotion.sign_body(_body(), private_key_payload=private, public_key_payload=public)
    payload = promotion.canonical_json(value)

    verified = promotion.verify_signed_payload(payload, public)
    assert verified["body"]["production_release_approved"] is False
    assert verified["body"]["promotion_ready"] is False

    tampered = copy.deepcopy(value)
    tampered["body"]["verification"]["full_pytest_passed"] = 974
    with pytest.raises(promotion.PromotionAttestationError, match="signature is invalid"):
        promotion.verify_signed_payload(promotion.canonical_json(tampered), public)


def test_attestation_rejects_overclaim_missing_holds_and_count_drift() -> None:
    private, public = _keys()
    for mutation, message in (
        (lambda body: body.update({"production_release_approved": True}), "boundary is invalid"),
        (lambda body: body.update({"required_holds": []}), "required holds are invalid"),
        (lambda body: body.update({"bundle_file_count": 103}), "file counts are inconsistent"),
        (lambda body: body.update({"rebuild_bundle_sha256": "9" * 64}), "rebuild hash differs"),
    ):
        body = _body()
        mutation(body)
        with pytest.raises(promotion.PromotionAttestationError, match=message):
            promotion.sign_body(body, private_key_payload=private, public_key_payload=public)


def test_attestation_rejects_wrong_key_and_noncanonical_payload() -> None:
    private, public = _keys()
    value = promotion.sign_body(_body(), private_key_payload=private, public_key_payload=public)
    _other_private, other_public = _keys()
    with pytest.raises(promotion.PromotionAttestationError, match="public key identity differs"):
        promotion.verify_signed_payload(promotion.canonical_json(value), other_public)
    with pytest.raises(promotion.PromotionAttestationError, match="not canonical JSON"):
        promotion.verify_signed_payload(json.dumps(value, indent=2).encode(), public)


def test_attestation_rejects_future_issuance() -> None:
    private, public = _keys()
    body = _body()
    reference = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    body["issued_at"] = (reference + dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    body["expires_at"] = (reference + dt.timedelta(days=30)).isoformat().replace("+00:00", "Z")
    with pytest.raises(promotion.PromotionAttestationError, match="invalid window"):
        promotion.sign_body(body, private_key_payload=private, public_key_payload=public)


def test_attestation_output_is_owner_only_and_exclusive(tmp_path: Path) -> None:
    path = tmp_path / "attestation.json"
    promotion._write_exclusive(path, b"{}\n")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(promotion.PromotionAttestationError, match="already exists or is unsafe"):
        promotion._write_exclusive(path, b"{}\n")


def _source_body() -> dict:
    return {
        "required_holds": list(a1_release_tuple.REQUIRED_HOLDS),
        "source_file_count": 42,
        "source_manifest_sha256": "4" * 64,
        "source_revision": "5" * 40,
    }


def _private_evidence(
    tmp_path: Path,
    *,
    tuple_sha256: str,
    bundle_sha256: str,
) -> tuple[Path, Path]:
    source = _source_body()
    restore = {
        "checks": {
            "accounting_and_valuation_invariants": "PASS",
            "database_probe_restored": "PASS",
            "exact_installed_module_count": 129,
            "filestore_probe_restored": "PASS",
            "post_restore_upgrade": "PASS",
            "source_mutated_after_backup": True,
            "source_volumes_destroyed_before_restore": True,
        },
        "product": promotion.PRODUCT,
        "release_artifact_sha256": bundle_sha256,
        "release_identity": {
            "source_file_count": source["source_file_count"],
            "source_manifest_sha256": source["source_manifest_sha256"],
            "tuple_sha256": tuple_sha256,
        },
        "schema_version": 1,
        "status": "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK",
        "tuple_sha256": tuple_sha256,
    }
    restore_path = tmp_path / "restore.json"
    restore_path.write_text(json.dumps(restore, sort_keys=True), encoding="utf-8")
    restore_path.chmod(0o600)
    restore_sha256 = hashlib.sha256(restore_path.read_bytes()).hexdigest()
    lifecycle = {
        "default_install": {
            "log_sha256": "8" * 64,
            "module_count": 129,
            "post_tests": 13,
            "status": "PASS",
        },
        "default_upgrade": {
            "log_sha256": "9" * 64,
            "module_count": 0,
            "post_tests": 91,
            "status": "PASS",
        },
        "optional_install": {
            "log_sha256": "a" * 64,
            "module_count": 158,
            "post_tests": 15,
            "status": "PASS",
        },
        "optional_upgrade": {
            "log_sha256": "b" * 64,
            "module_count": 0,
            "post_tests": 106,
            "status": "PASS",
        },
        "status": "PASS",
    }
    engineering = {
        "artifacts": {
            "candidate_bundle": {
                "archive_sha256": bundle_sha256,
                "byte_identical": True,
                "file_count": 102,
                "payload_count": 100,
                "rebuild_archive_sha256": bundle_sha256,
                "validation_status": "PASS_DISTRIBUTION_BUNDLE",
            },
            "release_tuple": {
                "production_release_approved": False,
                "promotion_ready": False,
                "tuple_sha256": tuple_sha256,
            },
            "restore_rollback": {
                "evidence_sha256": restore_sha256,
                "post_restore_tests": 91,
                "status": "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK",
            },
        },
        "holds_retained": [
            *a1_release_tuple.REQUIRED_HOLDS,
            "native_amd64_ate2_runtime_certification",
        ],
        "product": promotion.PRODUCT,
        "release_state": {
            "signed_source_file_count": source["source_file_count"],
            "signed_source_manifest_sha256": source["source_manifest_sha256"],
            "signed_source_revision": source["source_revision"],
            "worktree_clean": True,
        },
        "schema_version": 1,
        "status": "PASS_SIGNED_SUCCESSOR_CANDIDATE_RELEASE_ENGINEERING",
        "verification": {
            "full_pytest": {"collected": 973, "passed": 973, "status": "PASS"},
            "governance_final_log_sha256": "c" * 64,
            "make_test_final_log_sha256": "d" * 64,
            "odoo_lifecycle": lifecycle,
            "pre_commit_final_log_sha256": "e" * 64,
            "translation": {
                "entry_count": 32025,
                "graph_sha256": "7" * 64,
                "module_count": 129,
                "status": "PASS",
            },
        },
    }
    engineering_path = tmp_path / "engineering.json"
    engineering_path.write_bytes(promotion.canonical_json(engineering))
    engineering_path.chmod(0o600)
    return restore_path, engineering_path


def test_prepare_body_binds_exact_bundle_restore_and_lifecycle(tmp_path: Path, monkeypatch) -> None:
    tuple_path = tmp_path / "tuple.json"
    tuple_path.write_text("tuple", encoding="utf-8")
    tuple_sha256 = hashlib.sha256(tuple_path.read_bytes()).hexdigest()
    public_path = tmp_path / "public.pem"
    public_path.write_text("public", encoding="utf-8")
    bundle_path = tmp_path / "bundle.zip"
    bundle_path.write_text("bundle", encoding="utf-8")
    rebuild_bundle_path = tmp_path / "bundle-rebuild.zip"
    rebuild_bundle_path.write_text("bundle", encoding="utf-8")
    bundle_sha256 = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    restore_path, engineering_path = _private_evidence(
        tmp_path,
        tuple_sha256=tuple_sha256,
        bundle_sha256=bundle_sha256,
    )
    source = _source_body()
    monkeypatch.setattr(
        promotion.a1_release_tuple,
        "validate_tuple",
        lambda **_kwargs: {"body": source},
    )
    monkeypatch.setattr(
        promotion,
        "validate_bundle",
        lambda _path: {
            "file_count": 102,
            "production_release_ready": False,
            "signed_successor_tuple": {
                "source_file_count": source["source_file_count"],
                "source_manifest_sha256": source["source_manifest_sha256"],
                "tuple_sha256": tuple_sha256,
            },
            "status": "PASS_DISTRIBUTION_BUNDLE",
        },
    )
    issued = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    body = promotion.prepare_body(
        root=tmp_path,
        tuple_path=tuple_path,
        public_key_path=public_path,
        bundle_path=bundle_path,
        rebuild_bundle_path=rebuild_bundle_path,
        restore_receipt_path=restore_path,
        engineering_receipt_path=engineering_path,
        issued_at=issued,
        expires_at=issued + dt.timedelta(days=30),
    )

    assert body["tuple_sha256"] == tuple_sha256
    assert body["bundle_sha256"] == bundle_sha256
    assert body["rebuild_bundle_sha256"] == bundle_sha256
    assert body["verification"]["deterministic_rebuild"] == "PASS_BYTE_IDENTICAL"
    assert body["verification"]["default_install"] == {
        "module_count": 129,
        "post_tests": 13,
        "status": "PASS",
    }
    assert body["verification"]["optional_install"]["module_count"] == 158
    assert body["verification"]["restore"]["post_tests"] == 91


def test_prepare_body_rejects_non_identical_rebuild(tmp_path: Path, monkeypatch) -> None:
    tuple_path = tmp_path / "tuple.json"
    tuple_path.write_text("tuple", encoding="utf-8")
    public_path = tmp_path / "public.pem"
    public_path.write_text("public", encoding="utf-8")
    bundle_path = tmp_path / "bundle.zip"
    bundle_path.write_text("bundle-a", encoding="utf-8")
    rebuild_path = tmp_path / "bundle-rebuild.zip"
    rebuild_path.write_text("bundle-b", encoding="utf-8")
    source = _source_body()
    tuple_sha256 = hashlib.sha256(tuple_path.read_bytes()).hexdigest()
    restore_path, engineering_path = _private_evidence(
        tmp_path,
        tuple_sha256=tuple_sha256,
        bundle_sha256=hashlib.sha256(bundle_path.read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(promotion.a1_release_tuple, "validate_tuple", lambda **_kwargs: {"body": source})
    monkeypatch.setattr(
        promotion,
        "validate_bundle",
        lambda _path: {
            "file_count": 102,
            "production_release_ready": False,
            "signed_successor_tuple": {
                "source_file_count": source["source_file_count"],
                "source_manifest_sha256": source["source_manifest_sha256"],
                "tuple_sha256": tuple_sha256,
            },
            "status": "PASS_DISTRIBUTION_BUNDLE",
        },
    )
    issued = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    with pytest.raises(promotion.PromotionAttestationError, match="not byte-identical"):
        promotion.prepare_body(
            root=tmp_path,
            tuple_path=tuple_path,
            public_key_path=public_path,
            bundle_path=bundle_path,
            rebuild_bundle_path=rebuild_path,
            restore_receipt_path=restore_path,
            engineering_receipt_path=engineering_path,
            issued_at=issued,
            expires_at=issued + dt.timedelta(days=30),
        )


def test_full_validation_routes_bundle_count_only_to_engineering_evidence(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "release").mkdir()
    tuple_path = tmp_path / a1_release_tuple.TUPLE_PATH
    tuple_path.write_text("tuple", encoding="utf-8")
    tuple_sha256 = hashlib.sha256(tuple_path.read_bytes()).hexdigest()
    attestation_path = tmp_path / "attestation.json"
    attestation_path.write_text("attestation", encoding="utf-8")
    public_path = tmp_path / "public.pem"
    public_path.write_text("public", encoding="utf-8")
    bundle_path = tmp_path / "bundle.zip"
    bundle_path.write_text("bundle", encoding="utf-8")
    rebuild_path = tmp_path / "bundle-rebuild.zip"
    rebuild_path.write_text("bundle", encoding="utf-8")
    restore_path = tmp_path / "restore.json"
    restore_path.write_text("restore", encoding="utf-8")
    engineering_path = tmp_path / "engineering.json"
    engineering_path.write_text("engineering", encoding="utf-8")
    body = _body()
    source = _source_body()
    bundle_sha256 = hashlib.sha256(bundle_path.read_bytes()).hexdigest()
    body.update(
        {
            "bundle_sha256": bundle_sha256,
            "rebuild_bundle_sha256": bundle_sha256,
            "restore_receipt_sha256": "8" * 64,
            "engineering_receipt_sha256": "9" * 64,
            "source_file_count": source["source_file_count"],
            "source_manifest_sha256": source["source_manifest_sha256"],
            "source_revision": source["source_revision"],
            "tuple_sha256": tuple_sha256,
        }
    )
    monkeypatch.setattr(promotion, "verify_signed_payload", lambda *_args, **_kwargs: {"body": body})
    monkeypatch.setattr(promotion.a1_release_tuple, "validate_tuple", lambda **_kwargs: {"body": source})
    monkeypatch.setattr(
        promotion,
        "validate_bundle",
        lambda _path: {
            "file_count": 102,
            "signed_successor_tuple": {"tuple_sha256": tuple_sha256},
        },
    )
    evidence_calls: list[tuple[str, dict]] = []

    def restore_evidence(_path, *, tuple_sha256, bundle_sha256, source_body):
        evidence_calls.append(
            (
                "restore",
                {
                    "bundle_sha256": bundle_sha256,
                    "source_body": source_body,
                    "tuple_sha256": tuple_sha256,
                },
            )
        )
        return {}, body["restore_receipt_sha256"]

    def engineering_evidence(
        _path,
        *,
        tuple_sha256,
        bundle_sha256,
        bundle_file_count,
        restore_receipt_sha256,
        source_body,
    ):
        evidence_calls.append(
            (
                "engineering",
                {
                    "bundle_file_count": bundle_file_count,
                    "bundle_sha256": bundle_sha256,
                    "restore_receipt_sha256": restore_receipt_sha256,
                    "source_body": source_body,
                    "tuple_sha256": tuple_sha256,
                },
            )
        )
        return {}, body["engineering_receipt_sha256"]

    monkeypatch.setattr(promotion, "_restore_evidence", restore_evidence)
    monkeypatch.setattr(promotion, "_engineering_evidence", engineering_evidence)

    result = promotion.validate_attestation(
        root=tmp_path,
        attestation_path=attestation_path,
        public_key_path=public_path,
        bundle_path=bundle_path,
        rebuild_bundle_path=rebuild_path,
        restore_receipt_path=restore_path,
        engineering_receipt_path=engineering_path,
    )

    assert result["status"] == "PASS_SUCCESSOR_PROMOTION_ATTESTATION"
    assert [name for name, _value in evidence_calls] == ["restore", "engineering"]
    assert evidence_calls[1][1]["bundle_file_count"] == 102


def test_promotion_attestation_is_detached_from_source_and_bundle() -> None:
    assert release_files.should_exclude(promotion.ATTESTATION_PATH)
    assert promotion.ATTESTATION_PATH in a1_release_tuple.SOURCE_EXCLUSIONS


@pytest.mark.skipif(not (ROOT / promotion.ATTESTATION_PATH).is_file(), reason="attestation is issued after promotion")
def test_current_promotion_attestation_validates_against_exact_source() -> None:
    result = promotion.validate_attestation(root=ROOT)
    assert result["status"] == "PASS_SUCCESSOR_PROMOTION_ATTESTATION"
    assert result["production_release_approved"] is False
