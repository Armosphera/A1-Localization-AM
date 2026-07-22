"""Atomic signed inbox for complete read-only bank API page bundles."""

from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .client import BankFetchResult
from .errors import BankSyncError
from .onboarding import RuntimeOnboardingProfile, canonical_json

CONNECTOR_VERSION = "0.3.0"
SIGNATURE_DOMAIN = b"A1-BANK-READONLY-INBOX-V1\x00"
SAFE_BUNDLE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
MAX_KEY_BYTES = 16 * 1024
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
MAX_PAGE_BYTES = 20 * 1024 * 1024
MAX_CHECKSUM_BYTES = 4 * 1024 * 1024
MAX_BUNDLE_FILES = 20_005
PAGE_PATH_RE = re.compile(r"pages/[0-9]{6}\.json\.gz\Z")
MANIFEST_KEYS = {
    "account_count",
    "bundle_id",
    "connector",
    "connector_version",
    "contract_sha256",
    "controls_sha256",
    "fetched_at",
    "from_date",
    "page_count",
    "pages",
    "production_enabled",
    "profile_binding_sha256",
    "raw_pages_complete",
    "result_content_sha256",
    "schema_version",
    "source_write_capability",
    "to_date",
    "transaction_count",
}


def _owner_directory(path: Path, *, create: bool) -> Path:
    expanded = Path(path).expanduser()
    if not expanded.is_absolute() or expanded.is_symlink() or expanded.parent.is_symlink():
        raise BankSyncError("inbox_path_invalid", "bank inbox path must be absolute and non-symbolic")
    candidate = Path(os.path.abspath(str(expanded)))
    if not candidate.exists() and create:
        parent = os.lstat(candidate.parent)
        if (
            not stat.S_ISDIR(parent.st_mode)
            or stat.S_ISLNK(parent.st_mode)
            or parent.st_uid != os.getuid()
            or stat.S_IMODE(parent.st_mode) & 0o077
        ):
            raise BankSyncError("inbox_parent_unsafe", "bank inbox parent must be owner-only")
        candidate.mkdir(mode=0o700)
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise BankSyncError("inbox_missing", "bank inbox directory is unavailable") from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or stat.S_ISLNK(metadata.st_mode)
        or metadata.st_uid != os.getuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise BankSyncError("inbox_permissions", "bank inbox must be an owner-only mode 0700 directory")
    return candidate


def _owner_file(path: Path, *, maximum: int) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise BankSyncError("signing_key_unavailable", "bank inbox signing key cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or stat.S_IMODE(before.st_mode) not in {0o400, 0o600}
            or not 0 < before.st_size <= maximum
        ):
            raise BankSyncError(
                "signing_key_permissions",
                "bank inbox signing key must be owner-only mode 0400 or 0600",
            )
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
        if len(payload) > maximum or (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise BankSyncError("signing_key_changed", "bank inbox signing key changed while read")
        return payload
    finally:
        os.close(descriptor)


def _write(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, mode)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def _gzip(payload: bytes) -> bytes:
    return gzip.compress(payload, compresslevel=9, mtime=0)


def _gunzip_bounded(payload: bytes) -> bytes:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(payload), mode="rb") as stream:
            raw = stream.read(MAX_PAGE_BYTES + 1)
    except OSError as exc:
        raise BankSyncError("bundle_page_invalid", "bank inbox page is not valid gzip") from exc
    if len(raw) > MAX_PAGE_BYTES:
        raise BankSyncError("bundle_page_invalid", "bank inbox raw page exceeds its byte limit")
    return raw


def _canonical_date(value: Any) -> dt.date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if value == parsed.isoformat() else None


def _canonical_timestamp(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return False
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    return value == normalized.isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class BankInboxReceipt:
    bundle_id: str
    path: Path
    manifest_sha256: str
    content_sha256: str
    page_count: int
    account_count: int
    transaction_count: int


class ImmutableBankInbox:
    def __init__(self, root: Path, *, signing_key_path: Path) -> None:
        self.root = _owner_directory(root, create=True)
        key_payload = _owner_file(Path(signing_key_path).expanduser(), maximum=MAX_KEY_BYTES)
        try:
            key = serialization.load_pem_private_key(key_payload, password=None)
        except (TypeError, ValueError) as exc:
            raise BankSyncError("signing_key_invalid", "bank inbox signing key is invalid") from exc
        if not isinstance(key, Ed25519PrivateKey):
            raise BankSyncError("signing_key_invalid", "bank inbox signing key must be Ed25519")
        self._key = key
        self._public_sha256 = hashlib.sha256(
            key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        ).hexdigest()

    def publish(
        self,
        *,
        bundle_id: str,
        result: BankFetchResult,
        profile: RuntimeOnboardingProfile,
        contract_sha256: str,
        from_date: str,
        to_date: str,
        fetched_at: str,
    ) -> BankInboxReceipt:
        if not SAFE_BUNDLE_ID_RE.fullmatch(bundle_id):
            raise BankSyncError("bundle_id_invalid", "bank inbox bundle identity is invalid")
        if not SHA256_RE.fullmatch(contract_sha256):
            raise BankSyncError("contract_hash_invalid", "bank API contract hash is invalid")
        target = self.root / bundle_id
        if target.exists() or target.is_symlink():
            return self.verify(target, expected_content_sha256=result.content_sha256)
        temporary = Path(tempfile.mkdtemp(prefix=f".{bundle_id}.", dir=self.root))
        temporary.chmod(0o700)
        try:
            pages_dir = temporary / "pages"
            pages_dir.mkdir(mode=0o700)
            page_records: list[dict[str, Any]] = []
            checksums: dict[str, str] = {}
            for index, page in enumerate(result.pages, start=1):
                path = f"pages/{index:06d}.json.gz"
                compressed = _gzip(page.payload)
                _write(temporary / path, compressed)
                checksums[path] = hashlib.sha256(compressed).hexdigest()
                page_records.append(
                    {
                        "compressed_sha256": checksums[path],
                        "operation": page.operation,
                        "page_index": page.page_index,
                        "path": path,
                        "raw_bytes": len(page.payload),
                        "raw_sha256": page.raw_sha256,
                        "request_sha256": page.request_sha256,
                    }
                )
            manifest = {
                "account_count": len(result.accounts),
                "bundle_id": bundle_id,
                "connector": "a1_bank_readonly",
                "connector_version": CONNECTOR_VERSION,
                "contract_sha256": contract_sha256,
                "controls_sha256": hashlib.sha256(
                    canonical_json(
                        {key: value.as_payload() for key, value in sorted(result.controls_by_account.items())}
                    ).encode("utf-8")
                ).hexdigest(),
                "fetched_at": fetched_at,
                "from_date": from_date,
                "page_count": len(result.pages),
                "pages": page_records,
                "production_enabled": False,
                "profile_binding_sha256": profile.profile_binding_sha256,
                "raw_pages_complete": True,
                "result_content_sha256": result.content_sha256,
                "schema_version": 1,
                "source_write_capability": False,
                "to_date": to_date,
                "transaction_count": len(result.transactions),
            }
            manifest_payload = (canonical_json(manifest) + "\n").encode("utf-8")
            if len(manifest_payload) > MAX_MANIFEST_BYTES:
                raise BankSyncError("bundle_manifest_oversized", "bank inbox manifest is oversized")
            _write(temporary / "manifest.json", manifest_payload)
            checksums["manifest.json"] = hashlib.sha256(manifest_payload).hexdigest()
            public_payload = self._key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
            _write(temporary / "public_key.pem", public_payload)
            checksums["public_key.pem"] = hashlib.sha256(public_payload).hexdigest()
            signature = self._key.sign(SIGNATURE_DOMAIN + manifest_payload)
            _write(temporary / "signature.ed25519", base64.b64encode(signature) + b"\n")
            checksums["signature.ed25519"] = hashlib.sha256(
                (temporary / "signature.ed25519").read_bytes()
            ).hexdigest()
            checksum_payload = "".join(
                f"{checksum}  {path}\n" for path, checksum in sorted(checksums.items())
            ).encode("ascii")
            _write(temporary / "checksums.sha256", checksum_payload)
            os.rename(temporary, target)
            directory_descriptor = os.open(
                self.root,
                os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0),
            )
            try:
                os.fsync(directory_descriptor)
            finally:
                os.close(directory_descriptor)
            return self.verify(target, expected_content_sha256=result.content_sha256)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise

    def verify(self, path: Path, *, expected_content_sha256: str | None = None) -> BankInboxReceipt:
        bundle = _owner_directory(path, create=False)
        expected_files = {
            "checksums.sha256",
            "manifest.json",
            "public_key.pem",
            "signature.ed25519",
        }
        actual_files: set[str] = set()
        entries = list(bundle.rglob("*"))
        if len(entries) > MAX_BUNDLE_FILES:
            raise BankSyncError("bundle_inventory_invalid", "bank inbox file inventory is oversized")
        directories: set[str] = set()
        for item in entries:
            metadata = os.lstat(item)
            relative = item.relative_to(bundle).as_posix()
            if stat.S_ISLNK(metadata.st_mode):
                raise BankSyncError("bundle_inventory_invalid", "bank inbox contains a symbolic link")
            if stat.S_ISDIR(metadata.st_mode):
                if metadata.st_uid != os.getuid() or stat.S_IMODE(metadata.st_mode) != 0o700:
                    raise BankSyncError("bundle_inventory_invalid", "bank inbox directory permissions differ")
                directories.add(relative)
                continue
            if not stat.S_ISREG(metadata.st_mode):
                raise BankSyncError("bundle_inventory_invalid", "bank inbox contains a special file")
            actual_files.add(relative)
        if directories != {"pages"}:
            raise BankSyncError("bundle_inventory_invalid", "bank inbox directory inventory differs")
        checksum_path = bundle / "checksums.sha256"
        if checksum_path.stat().st_size > MAX_CHECKSUM_BYTES:
            raise BankSyncError("bundle_checksums_invalid", "bank inbox checksums are oversized")
        checksum_lines = checksum_path.read_text(encoding="ascii").splitlines()
        checksums: dict[str, str] = {}
        for line in checksum_lines:
            try:
                checksum, name = line.split("  ", 1)
            except ValueError as exc:
                raise BankSyncError("bundle_checksums_invalid", "bank inbox checksums are invalid") from exc
            if not SHA256_RE.fullmatch(checksum) or name in checksums:
                raise BankSyncError("bundle_checksums_invalid", "bank inbox checksums are invalid")
            checksums[name] = checksum
        if set(checksums) != actual_files - {"checksums.sha256"} or not expected_files <= actual_files:
            raise BankSyncError("bundle_inventory_invalid", "bank inbox file inventory is invalid")
        for name, checksum in checksums.items():
            candidate = bundle / name
            metadata = os.lstat(candidate)
            maximum = MAX_PAGE_BYTES + 1024 if PAGE_PATH_RE.fullmatch(name) else MAX_MANIFEST_BYTES
            if (
                not stat.S_ISREG(metadata.st_mode)
                or stat.S_ISLNK(metadata.st_mode)
                or metadata.st_uid != os.getuid()
                or stat.S_IMODE(metadata.st_mode) != 0o600
                or metadata.st_size > maximum
                or hashlib.sha256(candidate.read_bytes()).hexdigest() != checksum
            ):
                raise BankSyncError("bundle_checksum_mismatch", "bank inbox file integrity check failed")
        manifest_payload = (bundle / "manifest.json").read_bytes()
        if len(manifest_payload) > MAX_MANIFEST_BYTES:
            raise BankSyncError("bundle_manifest_oversized", "bank inbox manifest is oversized")
        try:
            manifest = json.loads(manifest_payload)
        except (UnicodeError, ValueError) as exc:
            raise BankSyncError("bundle_manifest_invalid", "bank inbox manifest is invalid") from exc
        if manifest_payload != (canonical_json(manifest) + "\n").encode("utf-8"):
            raise BankSyncError("bundle_manifest_noncanonical", "bank inbox manifest is not canonical")
        if not isinstance(manifest, dict):
            raise BankSyncError("bundle_manifest_invalid", "bank inbox manifest is not an object")
        try:
            public_payload = (bundle / "public_key.pem").read_bytes()
            if hashlib.sha256(public_payload).hexdigest() != self._public_sha256:
                raise ValueError("public key differs")
            public = serialization.load_pem_public_key(public_payload)
            signature = base64.b64decode(
                (bundle / "signature.ed25519").read_bytes().strip(), validate=True
            )
            if not isinstance(public, Ed25519PublicKey):
                raise ValueError("not Ed25519")
            public.verify(signature, SIGNATURE_DOMAIN + manifest_payload)
        except (TypeError, ValueError, InvalidSignature) as exc:
            raise BankSyncError("bundle_signature_invalid", "bank inbox signature is invalid") from exc
        pages = manifest.get("pages")
        from_date = _canonical_date(manifest.get("from_date"))
        to_date = _canonical_date(manifest.get("to_date"))
        if (
            set(manifest) != MANIFEST_KEYS
            or manifest.get("schema_version") != 1
            or manifest.get("connector") != "a1_bank_readonly"
            or manifest.get("connector_version") != CONNECTOR_VERSION
            or not SHA256_RE.fullmatch(manifest.get("contract_sha256", ""))
            or not SHA256_RE.fullmatch(manifest.get("controls_sha256", ""))
            or not SHA256_RE.fullmatch(manifest.get("profile_binding_sha256", ""))
            or not _canonical_timestamp(manifest.get("fetched_at"))
            or from_date is None
            or to_date is None
            or from_date > to_date
            or manifest.get("production_enabled") is not False
            or manifest.get("source_write_capability") is not False
            or manifest.get("raw_pages_complete") is not True
            or not isinstance(pages, list)
            or type(manifest.get("page_count")) is not int
            or manifest.get("page_count") != len(pages)
            or manifest.get("bundle_id") != bundle.name
        ):
            raise BankSyncError("bundle_manifest_invalid", "bank inbox safety controls are invalid")
        page_paths = [page.get("path") for page in pages if isinstance(page, dict)]
        expected_page_paths = {name for name in actual_files if name.startswith("pages/")}
        if (
            len(page_paths) != len(set(page_paths))
            or set(page_paths) != expected_page_paths
            or any(not isinstance(name, str) or not PAGE_PATH_RE.fullmatch(name) for name in page_paths)
        ):
            raise BankSyncError("bundle_page_invalid", "bank inbox page inventory differs")
        if (
            type(manifest.get("account_count")) is not int
            or not 1 <= manifest["account_count"] <= 10_000
            or type(manifest.get("transaction_count")) is not int
            or not 0 <= manifest["transaction_count"] <= 1_000_000
            or not SHA256_RE.fullmatch(manifest.get("result_content_sha256", ""))
        ):
            raise BankSyncError("bundle_manifest_invalid", "bank inbox result controls are invalid")
        if expected_content_sha256 is not None and manifest.get("result_content_sha256") != expected_content_sha256:
            raise BankSyncError("bundle_content_mismatch", "bank inbox normalized content binding differs")
        for expected_index, page in enumerate(pages, start=1):
            if (
                not isinstance(page, dict)
                or set(page)
                != {
                    "compressed_sha256",
                    "operation",
                    "page_index",
                    "path",
                    "raw_bytes",
                    "raw_sha256",
                    "request_sha256",
                }
                or page.get("path") not in checksums
                or page.get("compressed_sha256") != checksums.get(page.get("path"))
                or page.get("path") != f"pages/{expected_index:06d}.json.gz"
                or page.get("operation") not in {"accounts", "transactions"}
                or type(page.get("page_index")) is not int
                or not 1 <= page["page_index"] <= 1_000
                or type(page.get("raw_bytes")) is not int
                or not 0 <= page["raw_bytes"] <= MAX_PAGE_BYTES
                or not SHA256_RE.fullmatch(page.get("raw_sha256", ""))
                or not SHA256_RE.fullmatch(page.get("request_sha256", ""))
            ):
                raise BankSyncError("bundle_page_invalid", "bank inbox page metadata is invalid")
            compressed = (bundle / page["path"]).read_bytes()
            raw = _gunzip_bounded(compressed)
            if (
                len(raw) > MAX_PAGE_BYTES
                or len(raw) != page.get("raw_bytes")
                or hashlib.sha256(raw).hexdigest() != page.get("raw_sha256")
            ):
                raise BankSyncError("bundle_page_invalid", "bank inbox raw page identity differs")
        return BankInboxReceipt(
            bundle_id=bundle.name,
            path=bundle,
            manifest_sha256=hashlib.sha256(manifest_payload).hexdigest(),
            content_sha256=manifest["result_content_sha256"],
            page_count=manifest["page_count"],
            account_count=manifest["account_count"],
            transaction_count=manifest["transaction_count"],
        )
