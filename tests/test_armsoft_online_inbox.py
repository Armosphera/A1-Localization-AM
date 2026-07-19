from __future__ import annotations

import base64
import hashlib
import json
import os
import stat
import sys
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_armsoft_mirror"
sys.path.insert(0, str(CONNECTOR_ROOT))

import a1_armsoft_mirror.online_inbox as online_inbox_module  # noqa: E402
from a1_armsoft_mirror import (  # noqa: E402
    ApiDatasetBundle,
    ApiPageEvidence,
    ApiProjectedRow,
    ContractError,
    ImmutableApiInbox,
    generate_online_inbox_keypair,
)
from a1_armsoft_mirror.canonical import canonical_json, digest  # noqa: E402


def _owner_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path


def _owner_file(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _bundle(*, extraction_id: str = "synthetic-inbox-1", raw_body: bytes | None = None) -> ApiDatasetBundle:
    raw = raw_body or b'{"data":[{"code":"M-1","id":1}],"hasMore":false,"id":"synthetic"}'
    raw_sha256 = hashlib.sha256(raw).hexdigest()
    values = MappingProxyType({"code": "M-1", "id": 1})
    row = ApiProjectedRow(
        source_position=digest({"page_response_sha256": raw_sha256, "row_index": 0}),
        business_identity_sha256=digest({"dataset": "materials", "identity": {"id": 1}}),
        content_sha256=digest(dict(values)),
        values=values,
    )
    page = ApiPageEvidence(
        page_index=0,
        path="/v1/directories/materials/list",
        request_sha256=hashlib.sha256(b"{}").hexdigest(),
        response_sha256=raw_sha256,
        response_bytes=len(raw),
        raw_body=raw,
    )
    return ApiDatasetBundle(
        extraction_id=extraction_id,
        profile_id="synthetic-accountant9-profile",
        profile_sha256="1" * 64,
        source_company_code="SYNTHETIC-COMPANY",
        source_product="Armsoft Accountant",
        source_edition="Accountant 9",
        source_version="9.0.0",
        source_build="SYNTHETIC-BUILD-1",
        contract_sha256="2" * 64,
        openapi_sha256="3" * 64,
        source_version_response="9.0.0",
        dataset="materials",
        fetched_at="2026-07-18T08:00:00Z",
        request_parameters=MappingProxyType({"showAlsoClosed": True}),
        pages=(page,),
        rows=(row,),
        proposed_cursor="2026-07-18T07:00:00Z",
        session_closed=True,
        publication_eligible=False,
    )


def _setup(tmp_path: Path) -> tuple[ImmutableApiInbox, Path, Path]:
    inbox_root = _owner_directory(tmp_path / "inbox")
    key_root = _owner_directory(tmp_path / "keys")
    private_key = key_root / "online-inbox-private.pem"
    public_key = key_root / "online-inbox-public.pem"
    generate_online_inbox_keypair(private_key, public_key)
    return ImmutableApiInbox(inbox_root), private_key, public_key


def _assert_mode(path: Path, expected: int) -> None:
    assert stat.S_IMODE(os.lstat(path).st_mode) == expected


def test_atomic_signed_bundle_round_trip_has_exact_structure_and_controls(tmp_path):
    inbox, private_key, public_key = _setup(tmp_path)
    bundle = _bundle()

    receipt = inbox.publish(bundle, private_key_path=private_key)
    verified = inbox.verify(receipt.bundle_id, public_key_path=public_key, include_raw_pages=True)

    assert receipt.idempotent is False
    assert verified.raw_pages == (bundle.pages[0].raw_body,)
    assert verified.receipt.api_bundle_content_sha256 == bundle.content_sha256
    assert set(path.name for path in receipt.path.iterdir()) == {
        "checksums.sha256",
        "manifest.ed25519",
        "manifest.json",
        "pages",
    }
    assert set(path.name for path in (receipt.path / "pages").iterdir()) == {"000001.json.gz"}
    _assert_mode(receipt.path, 0o700)
    _assert_mode(receipt.path / "pages", 0o700)
    for path in (
        receipt.path / "checksums.sha256",
        receipt.path / "manifest.ed25519",
        receipt.path / "manifest.json",
        receipt.path / "pages/000001.json.gz",
    ):
        _assert_mode(path, 0o600)
    compressed = (receipt.path / "pages/000001.json.gz").read_bytes()
    second = inbox.publish(
        replace(bundle, extraction_id="synthetic-inbox-compression-proof"),
        private_key_path=private_key,
        bundle_id="compression-proof",
    )
    assert compressed == (second.path / "pages/000001.json.gz").read_bytes()
    assert compressed[4:8] == bytes(4)
    assert compressed[9] == 255
    assert verified.manifest["source"]["company_code"] == "SYNTHETIC-COMPANY"
    assert verified.manifest["normalized_projection_sha256"] == digest(
        [
            {
                "business_identity_sha256": bundle.rows[0].business_identity_sha256,
                "content_sha256": bundle.rows[0].content_sha256,
                "source_position": bundle.rows[0].source_position,
                "values": dict(bundle.rows[0].values),
            }
        ]
    )
    assert verified.manifest["controls"] == {
        "api_key_persisted": False,
        "mcp_required": False,
        "model_required": False,
        "normalized_projection_created": False,
        "production_cursor_advanced": False,
        "publication_eligible": False,
        "raw_pages_complete": True,
        "source_write_capability": False,
    }
    assert inbox.incomplete_entries() == ()


def test_previous_connector_evidence_remains_verifiable_after_upgrade(tmp_path, monkeypatch):
    inbox, private_key, public_key = _setup(tmp_path)
    monkeypatch.setattr(online_inbox_module, "CONNECTOR_VERSION", "0.1.0")
    receipt = inbox.publish(_bundle(extraction_id="historical-connector-evidence"), private_key_path=private_key)

    monkeypatch.setattr(online_inbox_module, "CONNECTOR_VERSION", "0.2.0")
    verified = inbox.verify(receipt.bundle_id, public_key_path=public_key)

    assert verified.manifest["connector"] == {
        "name": "a1_armsoft_mirror",
        "version": "0.1.0",
    }


def test_bundle_metadata_never_persists_api_key_and_needs_no_model_or_mcp(tmp_path, monkeypatch):
    inbox, private_key, public_key = _setup(tmp_path)
    monkeypatch.delenv("A1_MCP_ENABLED", raising=False)
    monkeypatch.delenv("A1_MODEL_ENABLED", raising=False)
    monkeypatch.setenv("A1_ARMSOFT_API_KEY", "must-not-be-written")

    receipt = inbox.publish(_bundle(), private_key_path=private_key)
    inbox.verify(receipt.bundle_id, public_key_path=public_key)

    metadata = b"".join(
        (receipt.path / name).read_bytes()
        for name in ("manifest.json", "checksums.sha256", "manifest.ed25519")
    )
    assert b"must-not-be-written" not in metadata
    assert b"apiKey" not in metadata


def test_republishing_the_same_evidence_is_idempotent(tmp_path):
    inbox, private_key, public_key = _setup(tmp_path)
    bundle = _bundle()

    first = inbox.publish(bundle, private_key_path=private_key)
    second = inbox.publish(bundle, private_key_path=private_key)

    assert second.path == first.path
    assert second.idempotent is True
    assert second.manifest_sha256 == first.manifest_sha256
    assert inbox.verify(first.bundle_id, public_key_path=public_key).receipt.manifest_sha256 == first.manifest_sha256


def test_existing_bundle_identity_cannot_be_reused_for_different_evidence(tmp_path):
    inbox, private_key, public_key = _setup(tmp_path)
    first_bundle = _bundle()
    first = inbox.publish(first_bundle, private_key_path=private_key, bundle_id="fixed-bundle")

    with pytest.raises(ContractError, match="different evidence"):
        inbox.publish(
            replace(first_bundle, extraction_id="synthetic-inbox-2"),
            private_key_path=private_key,
            bundle_id="fixed-bundle",
        )

    assert inbox.verify(first.bundle_id, public_key_path=public_key).receipt.api_bundle_content_sha256 == (
        first_bundle.content_sha256
    )


@pytest.mark.parametrize("target", ["page", "manifest", "checksums", "signature"])
def test_tampered_bundle_is_rejected(tmp_path, target):
    inbox, private_key, public_key = _setup(tmp_path)
    receipt = inbox.publish(_bundle(), private_key_path=private_key)
    if target == "page":
        path = receipt.path / "pages/000001.json.gz"
        payload = bytearray(path.read_bytes())
        payload[-1] ^= 1
        _owner_file(path, bytes(payload))
    elif target == "manifest":
        path = receipt.path / "manifest.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["row_count"] = 2
        _owner_file(path, (canonical_json(payload) + "\n").encode())
    elif target == "checksums":
        path = receipt.path / "checksums.sha256"
        payload = path.read_text(encoding="ascii")
        replacement = ("0" if payload[0] != "0" else "1") + payload[1:]
        _owner_file(path, replacement.encode("ascii"))
    else:
        path = receipt.path / "manifest.ed25519"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["value"] = base64.b64encode(bytes(64)).decode("ascii")
        _owner_file(path, (canonical_json(payload) + "\n").encode())

    with pytest.raises(ContractError):
        inbox.verify(receipt.bundle_id, public_key_path=public_key)


def test_wrong_public_key_is_rejected(tmp_path):
    inbox, private_key, _public_key = _setup(tmp_path)
    receipt = inbox.publish(_bundle(), private_key_path=private_key)
    second_key_root = _owner_directory(tmp_path / "second-keys")
    second_private = second_key_root / "private.pem"
    second_public = second_key_root / "public.pem"
    generate_online_inbox_keypair(second_private, second_public)

    with pytest.raises(ContractError, match="signature binding"):
        inbox.verify(receipt.bundle_id, public_key_path=second_public)


def test_extra_entries_symlinks_and_unsafe_permissions_are_rejected(tmp_path):
    inbox, private_key, public_key = _setup(tmp_path)
    first = inbox.publish(_bundle(), private_key_path=private_key, bundle_id="extra-entry")
    _owner_file(first.path / "unexpected.txt", b"unexpected")
    with pytest.raises(ContractError, match="unexpected entry"):
        inbox.verify(first.bundle_id, public_key_path=public_key)

    second = inbox.publish(_bundle(extraction_id="second"), private_key_path=private_key, bundle_id="symlink-page")
    target = _owner_file(tmp_path / "external-page.gz", b"not-a-page")
    page = second.path / "pages/000001.json.gz"
    page.unlink()
    page.symlink_to(target)
    with pytest.raises(ContractError):
        inbox.verify(second.bundle_id, public_key_path=public_key)

    third = inbox.publish(_bundle(extraction_id="third"), private_key_path=private_key, bundle_id="bad-mode")
    (third.path / "manifest.json").chmod(0o644)
    with pytest.raises(ContractError, match="mode 0600"):
        inbox.verify(third.bundle_id, public_key_path=public_key)


def test_manifest_path_traversal_is_rejected_before_file_access(tmp_path):
    inbox, private_key, public_key = _setup(tmp_path)
    receipt = inbox.publish(_bundle(), private_key_path=private_key)
    manifest_path = receipt.path / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["pages"][0]["path"] = "../outside.json.gz"
    _owner_file(manifest_path, (canonical_json(manifest) + "\n").encode())

    with pytest.raises(ContractError, match="page path"):
        inbox.verify(receipt.bundle_id, public_key_path=public_key)


def test_handled_partial_write_is_removed_and_never_published(tmp_path, monkeypatch):
    inbox, private_key, _public_key = _setup(tmp_path)
    original = online_inbox_module._write_new_owner_file

    def fail_manifest(path, payload, *, label):
        if label == "Armsoft online inbox manifest":
            raise ContractError("synthetic disk failure")
        return original(path, payload, label=label)

    monkeypatch.setattr(online_inbox_module, "_write_new_owner_file", fail_manifest)
    with pytest.raises(ContractError, match="synthetic disk failure"):
        inbox.publish(_bundle(), private_key_path=private_key)

    assert tuple(inbox.root.iterdir()) == ()
    assert inbox.incomplete_entries() == ()


def test_crash_artifacts_are_visible_and_never_deleted_automatically(tmp_path):
    inbox, private_key, _public_key = _setup(tmp_path)
    partial = _owner_directory(inbox.root / ".api-stale.partial-dead")
    lock = _owner_file(inbox.root / ".api-stale.lock", b"stale\n")

    assert inbox.incomplete_entries() == (lock.name, partial.name)
    with pytest.raises(ContractError):
        inbox.publish(_bundle(), private_key_path=private_key, bundle_id="api-stale")
    assert partial.exists()
    assert lock.exists()


def test_oversized_source_page_is_rejected_before_any_inbox_write(tmp_path):
    inbox, private_key, _public_key = _setup(tmp_path)
    oversized = b"x" * (online_inbox_module.MAX_PAGE_BYTES + 1)

    with pytest.raises(ContractError, match="page size"):
        inbox.publish(_bundle(raw_body=oversized), private_key_path=private_key)

    assert tuple(inbox.root.iterdir()) == ()


def test_invalid_normalized_row_hash_is_rejected(tmp_path):
    inbox, private_key, _public_key = _setup(tmp_path)
    bundle = _bundle()
    invalid_row = replace(bundle.rows[0], content_sha256="f" * 64)

    with pytest.raises(ContractError, match="row content changed"):
        inbox.publish(replace(bundle, rows=(invalid_row,)), private_key_path=private_key)

    assert tuple(inbox.root.iterdir()) == ()
