"""Atomic, signed, immutable inbox for Armsoft online API evidence.

The inbox is deliberately one-way. It persists complete source bundles but has
no cursor advancement, publication, projection, Odoo, MCP, or model execution
capability. Downstream staging must independently validate and reconcile a
verified bundle before using it.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import stat
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .canonical import canonical_json, digest
from .errors import ContractError
from .online_api import ApiDatasetBundle
from .version import SUPPORTED_INBOX_CONNECTOR_VERSIONS, __version__

INBOX_SCHEMA_VERSION = "1.0"
CONNECTOR_NAME = "a1_armsoft_mirror"
CONNECTOR_VERSION = __version__
SIGNATURE_DOMAIN = b"A1-ARMSOFT-ONLINE-INBOX-V1\x00"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_BUNDLE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
PAGE_PATH_RE = re.compile(r"pages/[0-9]{6}\.json\.gz\Z")
CHECKSUM_LINE_RE = re.compile(r"([0-9a-f]{64})  ([A-Za-z0-9_./-]+)\Z")
MAX_KEY_BYTES = 16 * 1024
MAX_MANIFEST_BYTES = 32 * 1024 * 1024
MAX_CHECKSUM_BYTES = 2 * 1024 * 1024
MAX_SIGNATURE_BYTES = 32 * 1024
MAX_PAGE_BYTES = 20 * 1024 * 1024
MAX_COMPRESSED_PAGE_BYTES = MAX_PAGE_BYTES + 128 * 1024
MAX_PAGES = 10_000

MANIFEST_KEYS = frozenset(
    {
        "api_bundle_content_sha256",
        "bundle_id",
        "connector",
        "contract",
        "controls",
        "dataset",
        "extraction",
        "normalized_projection_sha256",
        "page_count",
        "pages",
        "row_count",
        "schema_version",
        "source",
    }
)
PAGE_KEYS = frozenset(
    {
        "compressed_bytes",
        "compressed_sha256",
        "path",
        "raw_bytes",
        "raw_sha256",
        "request_sha256",
        "source_page_index",
        "source_path",
    }
)
CONTROL_VALUES = MappingProxyType(
    {
        "api_key_persisted": False,
        "mcp_required": False,
        "model_required": False,
        "normalized_projection_created": False,
        "production_cursor_advanced": False,
        "publication_eligible": False,
        "raw_pages_complete": True,
        "source_write_capability": False,
    }
)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("Armsoft online inbox JSON contains a duplicate object key")
        result[key] = value
    return result


def _absolute(path: Path, *, label: str) -> Path:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute():
        raise ContractError(f"{label} path must be absolute")
    return Path(os.path.abspath(str(expanded)))


def _inspect_owner_directory(path: Path, *, label: str) -> None:
    candidate = _absolute(path, label=label)
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise ContractError(f"{label} cannot be inspected") from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ContractError(f"{label} must be an owner-only mode 0700 directory")


def _read_owner_file(path: Path, *, label: str, maximum: int) -> bytes:
    candidate = _absolute(path, label=label)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ContractError(f"{label} cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or not 0 < before.st_size <= maximum
        ):
            raise ContractError(f"{label} must be an owner-only mode 0600 regular file")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        identity_before = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        if len(payload) > maximum or identity_before != identity_after:
            raise ContractError(f"{label} changed while it was read")
        return payload
    finally:
        os.close(descriptor)


def _write_new_owner_file(path: Path, payload: bytes, *, label: str) -> Path:
    candidate = _absolute(path, label=label)
    _inspect_owner_directory(candidate.parent, label=f"{label} parent")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise ContractError(f"{label} cannot be written") from exc
    return candidate


def _fsync_directory(path: Path, *, label: str) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ContractError(f"{label} cannot be synchronized") from exc


def _load_canonical_json(path: Path, *, label: str, maximum: int) -> tuple[dict[str, Any], bytes]:
    payload = _read_owner_file(path, label=label, maximum=maximum)
    try:
        text = payload.decode("utf-8")
        value = json.loads(text, object_pairs_hook=_strict_object)
    except ContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ContractError(f"{label} cannot be parsed") from exc
    if not isinstance(value, dict) or text != canonical_json(value) + "\n":
        raise ContractError(f"{label} is not canonical JSON")
    return value, payload


def _load_private_key(path: Path) -> Ed25519PrivateKey:
    payload = _read_owner_file(path, label="Armsoft online inbox private key", maximum=MAX_KEY_BYTES)
    try:
        key = serialization.load_pem_private_key(payload, password=None)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft online inbox private key is invalid") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise ContractError("Armsoft online inbox key must be Ed25519")
    return key


def _load_public_key(path: Path) -> Ed25519PublicKey:
    payload = _read_owner_file(path, label="Armsoft online inbox public key", maximum=MAX_KEY_BYTES)
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ContractError("Armsoft online inbox public key is invalid") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise ContractError("Armsoft online inbox key must be Ed25519")
    return key


def _public_key_sha256(key: Ed25519PublicKey) -> str:
    raw = key.public_bytes(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def _signature_payload(manifest_bytes: bytes, checksum_bytes: bytes) -> bytes:
    return SIGNATURE_DOMAIN + manifest_bytes + b"\x00" + checksum_bytes


def _deterministic_gzip(payload: bytes) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=buffer, mtime=0) as stream:
        stream.write(payload)
    return buffer.getvalue()


def _projection_sha256(bundle: ApiDatasetBundle) -> str:
    hasher = hashlib.sha256()
    hasher.update(b"[")
    for index, row in enumerate(bundle.rows):
        if index:
            hasher.update(b",")
        hasher.update(
            canonical_json(
                {
                    "business_identity_sha256": row.business_identity_sha256,
                    "content_sha256": row.content_sha256,
                    "source_position": row.source_position,
                    "values": dict(row.values),
                }
            ).encode("utf-8")
        )
    hasher.update(b"]")
    return hasher.hexdigest()


def _validate_source_bundle(bundle: ApiDatasetBundle) -> None:
    if bundle.publication_eligible is not False:
        raise ContractError("Armsoft online inbox refuses a publication-eligible source bundle")
    if bundle.session_closed is not True:
        raise ContractError("Armsoft online inbox requires a closed API pagination session")
    if not bundle.pages or len(bundle.pages) > MAX_PAGES:
        raise ContractError("Armsoft online inbox page count is outside the bounded contract")
    for expected_index, page in enumerate(bundle.pages):
        if page.page_index != expected_index:
            raise ContractError("Armsoft online inbox source pages are not contiguous")
        if not 0 < len(page.raw_body) <= MAX_PAGE_BYTES or page.response_bytes != len(page.raw_body):
            raise ContractError("Armsoft online inbox source page size is invalid")
        if page.response_sha256 != hashlib.sha256(page.raw_body).hexdigest():
            raise ContractError("Armsoft online inbox source page digest is invalid")
        if not SHA256_RE.fullmatch(page.request_sha256):
            raise ContractError("Armsoft online inbox source request digest is invalid")
    for row in bundle.rows:
        if not SHA256_RE.fullmatch(row.source_position):
            raise ContractError("Armsoft online inbox normalized row position is invalid")
        if not SHA256_RE.fullmatch(row.content_sha256):
            raise ContractError("Armsoft online inbox normalized row digest is invalid")
        if row.content_sha256 != digest(dict(row.values)):
            raise ContractError("Armsoft online inbox normalized row content changed")
        if row.business_identity_sha256 is not None and not SHA256_RE.fullmatch(row.business_identity_sha256):
            raise ContractError("Armsoft online inbox normalized row identity is invalid")


def generate_online_inbox_keypair(private_key_path: Path, public_key_path: Path) -> tuple[Path, Path]:
    """Create a new owner-only Ed25519 keypair for inbox bundle signing."""

    private_key = Ed25519PrivateKey.generate()
    private_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_result = _write_new_owner_file(
        private_key_path, private_bytes, label="Armsoft online inbox private key"
    )
    try:
        public_result = _write_new_owner_file(
            public_key_path, public_bytes, label="Armsoft online inbox public key"
        )
    except Exception:
        private_result.unlink(missing_ok=True)
        raise
    return private_result, public_result


@dataclass(frozen=True)
class InboxBundleReceipt:
    bundle_id: str
    path: Path
    api_bundle_content_sha256: str
    manifest_sha256: str
    checksums_sha256: str
    signature_sha256: str
    page_count: int
    row_count: int
    idempotent: bool


@dataclass(frozen=True)
class VerifiedApiInboxBundle:
    receipt: InboxBundleReceipt
    manifest: Mapping[str, Any]
    raw_pages: tuple[bytes, ...]


class ImmutableApiInbox:
    """Owner-only atomic store for signed Armsoft API source bundles."""

    def __init__(self, root: Path) -> None:
        self.root = _absolute(root, label="Armsoft online inbox")
        _inspect_owner_directory(self.root, label="Armsoft online inbox")

    @staticmethod
    def _bundle_id(bundle: ApiDatasetBundle, requested: str | None) -> str:
        value = requested or f"api-{bundle.content_sha256[:32]}"
        if not SAFE_BUNDLE_ID_RE.fullmatch(value):
            raise ContractError("Armsoft online inbox bundle identity is invalid")
        return value

    @staticmethod
    def _manifest(
        bundle: ApiDatasetBundle,
        *,
        bundle_id: str,
        page_metadata: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "api_bundle_content_sha256": bundle.content_sha256,
            "bundle_id": bundle_id,
            "connector": {"name": CONNECTOR_NAME, "version": CONNECTOR_VERSION},
            "contract": {
                "online_contract_sha256": bundle.contract_sha256,
                "openapi_sha256": bundle.openapi_sha256,
            },
            "controls": dict(CONTROL_VALUES),
            "dataset": bundle.dataset,
            "extraction": {
                "extraction_id": bundle.extraction_id,
                "fetched_at": bundle.fetched_at,
                "proposed_cursor": bundle.proposed_cursor,
                "request_parameters": dict(bundle.request_parameters),
                "session_closed": bundle.session_closed,
            },
            "normalized_projection_sha256": _projection_sha256(bundle),
            "page_count": len(bundle.pages),
            "pages": page_metadata,
            "row_count": len(bundle.rows),
            "schema_version": INBOX_SCHEMA_VERSION,
            "source": {
                "company_code": bundle.source_company_code,
                "edition": bundle.source_edition,
                "product": bundle.source_product,
                "profile_id": bundle.profile_id,
                "profile_sha256": bundle.profile_sha256,
                "source_build": bundle.source_build,
                "source_version": bundle.source_version,
                "version_response": bundle.source_version_response,
            },
        }

    @staticmethod
    def _checksum_bytes(entries: Mapping[str, str]) -> bytes:
        return "".join(f"{entries[path]}  {path}\n" for path in sorted(entries)).encode("ascii")

    @staticmethod
    def _receipt(
        path: Path,
        manifest: Mapping[str, Any],
        manifest_bytes: bytes,
        checksum_bytes: bytes,
        signature_bytes: bytes,
        *,
        idempotent: bool,
    ) -> InboxBundleReceipt:
        return InboxBundleReceipt(
            bundle_id=str(manifest["bundle_id"]),
            path=path,
            api_bundle_content_sha256=str(manifest["api_bundle_content_sha256"]),
            manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
            checksums_sha256=hashlib.sha256(checksum_bytes).hexdigest(),
            signature_sha256=hashlib.sha256(signature_bytes).hexdigest(),
            page_count=int(manifest["page_count"]),
            row_count=int(manifest["row_count"]),
            idempotent=idempotent,
        )

    def incomplete_entries(self) -> tuple[str, ...]:
        """Report interrupted locks/partials without mutating forensic evidence."""

        _inspect_owner_directory(self.root, label="Armsoft online inbox")
        result: list[str] = []
        with os.scandir(self.root) as entries:
            for entry in entries:
                if entry.name.startswith(".") and (".partial-" in entry.name or entry.name.endswith(".lock")):
                    result.append(entry.name)
        return tuple(sorted(result))

    def publish(
        self,
        bundle: ApiDatasetBundle,
        *,
        private_key_path: Path,
        bundle_id: str | None = None,
    ) -> InboxBundleReceipt:
        """Write and atomically expose one complete, self-verified source bundle."""

        _inspect_owner_directory(self.root, label="Armsoft online inbox")
        _validate_source_bundle(bundle)
        selected_id = self._bundle_id(bundle, bundle_id)
        final_path = self.root / selected_id
        private_key = _load_private_key(private_key_path)
        public_key = private_key.public_key()
        if final_path.exists() or final_path.is_symlink():
            existing = self._verify_directory(final_path, public_key=public_key, expected_bundle_id=selected_id)
            if existing.receipt.api_bundle_content_sha256 != bundle.content_sha256:
                raise ContractError("Armsoft online inbox bundle identity already contains different evidence")
            return replace(existing.receipt, idempotent=True)

        lock_path = self.root / f".{selected_id}.lock"
        lock_payload = (canonical_json({"bundle_id": selected_id, "process_id": os.getpid()}) + "\n").encode()
        _write_new_owner_file(lock_path, lock_payload, label="Armsoft online inbox publication lock")
        partial_path = self.root / f".{selected_id}.partial-{uuid.uuid4().hex}"
        try:
            if final_path.exists() or final_path.is_symlink():
                existing = self._verify_directory(final_path, public_key=public_key, expected_bundle_id=selected_id)
                if existing.receipt.api_bundle_content_sha256 != bundle.content_sha256:
                    raise ContractError("Armsoft online inbox bundle identity already contains different evidence")
                return replace(existing.receipt, idempotent=True)
            os.mkdir(partial_path, 0o700)
            os.chmod(partial_path, 0o700)
            pages_path = partial_path / "pages"
            os.mkdir(pages_path, 0o700)
            os.chmod(pages_path, 0o700)
            page_metadata: list[dict[str, Any]] = []
            checksum_entries: dict[str, str] = {}
            for ordinal, page in enumerate(bundle.pages, start=1):
                relative_path = f"pages/{ordinal:06d}.json.gz"
                compressed = _deterministic_gzip(page.raw_body)
                if len(compressed) > MAX_COMPRESSED_PAGE_BYTES:
                    raise ContractError("Armsoft online inbox compressed page exceeds its size limit")
                compressed_sha256 = hashlib.sha256(compressed).hexdigest()
                _write_new_owner_file(
                    partial_path / relative_path,
                    compressed,
                    label="Armsoft online inbox source page",
                )
                checksum_entries[relative_path] = compressed_sha256
                page_metadata.append(
                    {
                        "compressed_bytes": len(compressed),
                        "compressed_sha256": compressed_sha256,
                        "path": relative_path,
                        "raw_bytes": page.response_bytes,
                        "raw_sha256": page.response_sha256,
                        "request_sha256": page.request_sha256,
                        "source_page_index": page.page_index,
                        "source_path": page.path,
                    }
                )
            _fsync_directory(pages_path, label="Armsoft online inbox pages directory")
            manifest = self._manifest(bundle, bundle_id=selected_id, page_metadata=page_metadata)
            manifest_bytes = (canonical_json(manifest) + "\n").encode("utf-8")
            if len(manifest_bytes) > MAX_MANIFEST_BYTES:
                raise ContractError("Armsoft online inbox manifest exceeds its size limit")
            _write_new_owner_file(
                partial_path / "manifest.json",
                manifest_bytes,
                label="Armsoft online inbox manifest",
            )
            checksum_entries["manifest.json"] = hashlib.sha256(manifest_bytes).hexdigest()
            checksum_bytes = self._checksum_bytes(checksum_entries)
            if len(checksum_bytes) > MAX_CHECKSUM_BYTES:
                raise ContractError("Armsoft online inbox checksum manifest exceeds its size limit")
            _write_new_owner_file(
                partial_path / "checksums.sha256",
                checksum_bytes,
                label="Armsoft online inbox checksum manifest",
            )
            signed_payload = _signature_payload(manifest_bytes, checksum_bytes)
            signature = private_key.sign(signed_payload)
            signature_document = {
                "algorithm": "Ed25519",
                "checksums_sha256": hashlib.sha256(checksum_bytes).hexdigest(),
                "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
                "public_key_sha256": _public_key_sha256(public_key),
                "value": base64.b64encode(signature).decode("ascii"),
            }
            signature_bytes = (canonical_json(signature_document) + "\n").encode("utf-8")
            _write_new_owner_file(
                partial_path / "manifest.ed25519",
                signature_bytes,
                label="Armsoft online inbox signature",
            )
            _fsync_directory(partial_path, label="Armsoft online inbox partial bundle")
            self._verify_directory(
                partial_path,
                public_key=public_key,
                expected_bundle_id=selected_id,
                final_name_required=False,
            )
            os.rename(partial_path, final_path)
            _fsync_directory(self.root, label="Armsoft online inbox")
            verified = self._verify_directory(final_path, public_key=public_key, expected_bundle_id=selected_id)
            return verified.receipt
        except Exception:
            if partial_path.exists() and not partial_path.is_symlink():
                shutil.rmtree(partial_path)
            raise
        finally:
            if lock_path.exists() and not lock_path.is_symlink():
                lock_path.unlink()
                _fsync_directory(self.root, label="Armsoft online inbox")

    def verify(
        self,
        bundle_id: str,
        *,
        public_key_path: Path,
        include_raw_pages: bool = False,
    ) -> VerifiedApiInboxBundle:
        if not SAFE_BUNDLE_ID_RE.fullmatch(bundle_id):
            raise ContractError("Armsoft online inbox bundle identity is invalid")
        _inspect_owner_directory(self.root, label="Armsoft online inbox")
        return self._verify_directory(
            self.root / bundle_id,
            public_key=_load_public_key(public_key_path),
            expected_bundle_id=bundle_id,
            include_raw_pages=include_raw_pages,
        )

    @staticmethod
    def _validate_manifest(manifest: dict[str, Any], *, expected_bundle_id: str) -> None:
        if set(manifest) != MANIFEST_KEYS:
            raise ContractError("Armsoft online inbox manifest shape is invalid")
        if manifest["schema_version"] != INBOX_SCHEMA_VERSION or manifest["bundle_id"] != expected_bundle_id:
            raise ContractError("Armsoft online inbox manifest identity is invalid")
        if not SAFE_BUNDLE_ID_RE.fullmatch(expected_bundle_id):
            raise ContractError("Armsoft online inbox manifest bundle identity is invalid")
        for field in ("api_bundle_content_sha256", "normalized_projection_sha256"):
            if not isinstance(manifest[field], str) or not SHA256_RE.fullmatch(manifest[field]):
                raise ContractError("Armsoft online inbox manifest digest is invalid")
        connector = manifest["connector"]
        if (
            not isinstance(connector, dict)
            or set(connector) != {"name", "version"}
            or connector["name"] != CONNECTOR_NAME
            or connector["version"] not in SUPPORTED_INBOX_CONNECTOR_VERSIONS
        ):
            raise ContractError("Armsoft online inbox connector identity drifted")
        contract = manifest["contract"]
        if not isinstance(contract, dict) or set(contract) != {"online_contract_sha256", "openapi_sha256"}:
            raise ContractError("Armsoft online inbox contract binding is invalid")
        if any(not isinstance(value, str) or not SHA256_RE.fullmatch(value) for value in contract.values()):
            raise ContractError("Armsoft online inbox contract digest is invalid")
        if manifest["controls"] != dict(CONTROL_VALUES):
            raise ContractError("Armsoft online inbox safety controls drifted")
        if not isinstance(manifest["dataset"], str) or not manifest["dataset"]:
            raise ContractError("Armsoft online inbox dataset is invalid")
        extraction = manifest["extraction"]
        extraction_keys = {
            "extraction_id",
            "fetched_at",
            "proposed_cursor",
            "request_parameters",
            "session_closed",
        }
        if not isinstance(extraction, dict) or set(extraction) != extraction_keys:
            raise ContractError("Armsoft online inbox extraction shape is invalid")
        if extraction["session_closed"] is not True or not isinstance(extraction["request_parameters"], dict):
            raise ContractError("Armsoft online inbox extraction controls are invalid")
        source = manifest["source"]
        source_keys = {
            "company_code",
            "edition",
            "product",
            "profile_id",
            "profile_sha256",
            "source_build",
            "source_version",
            "version_response",
        }
        if not isinstance(source, dict) or set(source) != source_keys:
            raise ContractError("Armsoft online inbox source identity shape is invalid")
        if not isinstance(source["profile_sha256"], str) or not SHA256_RE.fullmatch(source["profile_sha256"]):
            raise ContractError("Armsoft online inbox source profile digest is invalid")
        if any(not isinstance(value, str) or not value for key, value in source.items() if key != "profile_sha256"):
            raise ContractError("Armsoft online inbox source identity is invalid")
        page_count = manifest["page_count"]
        row_count = manifest["row_count"]
        if (
            isinstance(page_count, bool)
            or not isinstance(page_count, int)
            or not 0 < page_count <= MAX_PAGES
            or isinstance(row_count, bool)
            or not isinstance(row_count, int)
            or row_count < 0
        ):
            raise ContractError("Armsoft online inbox manifest counts are invalid")
        pages = manifest["pages"]
        if not isinstance(pages, list) or len(pages) != page_count:
            raise ContractError("Armsoft online inbox page inventory is invalid")
        for ordinal, page in enumerate(pages, start=1):
            if not isinstance(page, dict) or set(page) != PAGE_KEYS:
                raise ContractError("Armsoft online inbox page metadata shape is invalid")
            expected_path = f"pages/{ordinal:06d}.json.gz"
            if page["path"] != expected_path or not PAGE_PATH_RE.fullmatch(page["path"]):
                raise ContractError("Armsoft online inbox page path is invalid")
            if page["source_page_index"] != ordinal - 1:
                raise ContractError("Armsoft online inbox source page order is invalid")
            for field in ("compressed_sha256", "raw_sha256", "request_sha256"):
                if not isinstance(page[field], str) or not SHA256_RE.fullmatch(page[field]):
                    raise ContractError("Armsoft online inbox page digest is invalid")
            if (
                isinstance(page["raw_bytes"], bool)
                or not isinstance(page["raw_bytes"], int)
                or not 0 < page["raw_bytes"] <= MAX_PAGE_BYTES
                or isinstance(page["compressed_bytes"], bool)
                or not isinstance(page["compressed_bytes"], int)
                or not 0 < page["compressed_bytes"] <= MAX_COMPRESSED_PAGE_BYTES
                or not isinstance(page["source_path"], str)
                or not page["source_path"].startswith("/")
            ):
                raise ContractError("Armsoft online inbox page metadata is invalid")

    @staticmethod
    def _parse_checksums(payload: bytes) -> dict[str, str]:
        try:
            text = payload.decode("ascii")
        except UnicodeError as exc:
            raise ContractError("Armsoft online inbox checksum manifest is invalid") from exc
        if not text.endswith("\n"):
            raise ContractError("Armsoft online inbox checksum manifest is not canonical")
        result: dict[str, str] = {}
        for line in text.splitlines():
            match = CHECKSUM_LINE_RE.fullmatch(line)
            if match is None or match.group(2) in result:
                raise ContractError("Armsoft online inbox checksum manifest is invalid")
            result[match.group(2)] = match.group(1)
        expected = "".join(f"{result[path]}  {path}\n" for path in sorted(result))
        if text != expected:
            raise ContractError("Armsoft online inbox checksum manifest is not sorted")
        return result

    @staticmethod
    def _raw_page(compressed: bytes, *, maximum: int) -> bytes:
        chunks: list[bytes] = []
        total = 0
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(compressed), mode="rb") as stream:
                while True:
                    chunk = stream.read(min(64 * 1024, maximum + 1 - total))
                    if not chunk:
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                    if total > maximum:
                        raise ContractError("Armsoft online inbox page expands beyond its size limit")
        except ContractError:
            raise
        except (EOFError, OSError) as exc:
            raise ContractError("Armsoft online inbox page compression is invalid") from exc
        raw = b"".join(chunks)
        if _deterministic_gzip(raw) != compressed:
            raise ContractError("Armsoft online inbox page compression is not deterministic")
        return raw

    def _verify_directory(
        self,
        path: Path,
        *,
        public_key: Ed25519PublicKey,
        expected_bundle_id: str,
        include_raw_pages: bool = False,
        final_name_required: bool = True,
    ) -> VerifiedApiInboxBundle:
        candidate = _absolute(path, label="Armsoft online inbox bundle")
        _inspect_owner_directory(candidate, label="Armsoft online inbox bundle")
        if final_name_required and candidate.name != expected_bundle_id:
            raise ContractError("Armsoft online inbox bundle directory identity is invalid")
        expected_children = {"checksums.sha256", "manifest.ed25519", "manifest.json", "pages"}
        if {entry.name for entry in os.scandir(candidate)} != expected_children:
            raise ContractError("Armsoft online inbox bundle contains an unexpected entry")
        _inspect_owner_directory(candidate / "pages", label="Armsoft online inbox pages")
        manifest, manifest_bytes = _load_canonical_json(
            candidate / "manifest.json",
            label="Armsoft online inbox manifest",
            maximum=MAX_MANIFEST_BYTES,
        )
        self._validate_manifest(manifest, expected_bundle_id=expected_bundle_id)
        checksum_bytes = _read_owner_file(
            candidate / "checksums.sha256",
            label="Armsoft online inbox checksum manifest",
            maximum=MAX_CHECKSUM_BYTES,
        )
        checksums = self._parse_checksums(checksum_bytes)
        page_paths = [str(page["path"]) for page in manifest["pages"]]
        expected_checksums = {"manifest.json", *page_paths}
        if set(checksums) != expected_checksums:
            raise ContractError("Armsoft online inbox checksum inventory is incomplete")
        if checksums["manifest.json"] != hashlib.sha256(manifest_bytes).hexdigest():
            raise ContractError("Armsoft online inbox manifest checksum is invalid")
        page_entries = {entry.name for entry in os.scandir(candidate / "pages")}
        if page_entries != {Path(page).name for page in page_paths}:
            raise ContractError("Armsoft online inbox page directory contains an unexpected entry")
        signature, signature_bytes = _load_canonical_json(
            candidate / "manifest.ed25519",
            label="Armsoft online inbox signature",
            maximum=MAX_SIGNATURE_BYTES,
        )
        signature_keys = {
            "algorithm",
            "checksums_sha256",
            "manifest_sha256",
            "public_key_sha256",
            "value",
        }
        if not isinstance(signature, dict) or set(signature) != signature_keys:
            raise ContractError("Armsoft online inbox signature shape is invalid")
        if (
            signature["algorithm"] != "Ed25519"
            or signature["manifest_sha256"] != hashlib.sha256(manifest_bytes).hexdigest()
            or signature["checksums_sha256"] != hashlib.sha256(checksum_bytes).hexdigest()
            or signature["public_key_sha256"] != _public_key_sha256(public_key)
        ):
            raise ContractError("Armsoft online inbox signature binding is invalid")
        try:
            signature_value = base64.b64decode(signature["value"], validate=True)
            public_key.verify(signature_value, _signature_payload(manifest_bytes, checksum_bytes))
        except (TypeError, ValueError, InvalidSignature) as exc:
            raise ContractError("Armsoft online inbox signature is invalid") from exc
        raw_pages: list[bytes] = []
        for page in manifest["pages"]:
            relative_path = str(page["path"])
            compressed = _read_owner_file(
                candidate / relative_path,
                label="Armsoft online inbox source page",
                maximum=MAX_COMPRESSED_PAGE_BYTES,
            )
            compressed_sha256 = hashlib.sha256(compressed).hexdigest()
            if (
                len(compressed) != page["compressed_bytes"]
                or compressed_sha256 != page["compressed_sha256"]
                or compressed_sha256 != checksums[relative_path]
            ):
                raise ContractError("Armsoft online inbox compressed page checksum is invalid")
            raw = self._raw_page(compressed, maximum=MAX_PAGE_BYTES)
            if len(raw) != page["raw_bytes"] or hashlib.sha256(raw).hexdigest() != page["raw_sha256"]:
                raise ContractError("Armsoft online inbox raw page checksum is invalid")
            if include_raw_pages:
                raw_pages.append(raw)
        receipt = self._receipt(
            candidate,
            manifest,
            manifest_bytes,
            checksum_bytes,
            signature_bytes,
            idempotent=False,
        )
        return VerifiedApiInboxBundle(
            receipt=receipt,
            manifest=MappingProxyType(manifest),
            raw_pages=tuple(raw_pages),
        )
