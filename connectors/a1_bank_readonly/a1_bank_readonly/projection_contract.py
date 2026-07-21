"""Signed normalized bank projection bundle shared by the connector and Odoo addon."""

from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import stat
import struct
import zipfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SCHEMA_VERSION = 1
CONNECTOR_VERSION = "0.3.0"
KIND = "a1_bank_normalized_projection"
SIGNATURE_DOMAIN = b"A1-BANK-NORMALIZED-PROJECTION-V1\x00"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[^\x00-\x1f\x7f]{1,128}\Z")
ISO_CURRENCY_RE = re.compile(r"[A-Z]{3}\Z")
MAX_BUNDLE_BYTES = 64 * 1024 * 1024
MAX_DATA_BYTES = 128 * 1024 * 1024
MAX_LINE_BYTES = 64 * 1024
MAX_ACCOUNT_ROWS = 10_000
MAX_TRANSACTION_ROWS = 50_000
FILES = {
    "accounts.ndjson.gz",
    "checksums.sha256",
    "manifest.json",
    "public_key.pem",
    "signature.ed25519",
    "transactions.ndjson.gz",
}
RUN_KEYS = {
    "attempt_count",
    "completed_at",
    "contract_sha256",
    "cursor_after",
    "cursor_before",
    "from_date",
    "profile_binding_sha256",
    "raw_bundle_id",
    "raw_content_sha256",
    "raw_manifest_sha256",
    "reconciliation_sha256",
    "run_id",
    "run_status",
    "to_date",
}
FILE_KEYS = {
    "compressed_bytes",
    "compressed_sha256",
    "path",
    "raw_bytes",
    "raw_sha256",
    "row_count",
}
MANIFEST_KEYS = RUN_KEYS | {
    "account_file",
    "account_version_count",
    "connector",
    "connector_version",
    "credit_total",
    "currencies",
    "debit_total",
    "kind",
    "native_odoo_accounting_target",
    "production_enabled",
    "schema_version",
    "signing_public_key_sha256",
    "source_account_count",
    "source_transaction_count",
    "source_write_capability",
    "transaction_file",
    "transaction_version_count",
}
ACCOUNT_PAYLOAD_KEYS = {
    "account_reference_masked",
    "as_of",
    "available_balance",
    "closing_balance",
    "currency",
    "opening_balance",
    "source_account_id",
}
TRANSACTION_PAYLOAD_KEYS = {
    "booking_date",
    "counterparty",
    "credit",
    "currency",
    "debit",
    "document_reference",
    "purpose",
    "source_account_id",
    "source_transaction_id",
    "updated_at",
    "value_date",
}
ACCOUNT_RECORD_KEYS = {"content_hash", "observed_at", "payload"}
TRANSACTION_RECORD_KEYS = {"content_hash", "observed_at", "payload", "updated_at"}


class ProjectionContractError(ValueError):
    """A stable fail-closed projection validation error."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class VerifiedProjectionBundle:
    manifest: dict[str, Any]
    accounts: tuple[dict[str, Any], ...]
    transactions: tuple[dict[str, Any], ...]
    bundle_sha256: str
    public_key_sha256: str


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _require(condition: bool, code: str, message: str) -> None:
    if not condition:
        raise ProjectionContractError(code, message)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ProjectionContractError("projection_json_duplicate_key", "projection JSON has a duplicate key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ProjectionContractError("projection_json_non_finite", f"projection JSON contains {value}")


def _decode_json(payload: bytes, *, code: str) -> Any:
    try:
        return json.loads(payload, object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except ProjectionContractError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ProjectionContractError(code, "projection JSON is invalid") from exc


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _text(value: Any, *, field: str, maximum: int = 4096, required: bool = False) -> str:
    _require(isinstance(value, str), "projection_field_invalid", f"{field} must be text")
    _require(
        (not required or bool(value))
        and len(value) <= maximum
        and not any(ord(character) < 32 for character in value),
        "projection_field_invalid",
        f"{field} is invalid",
    )
    return value


def _identity(value: Any, *, field: str) -> str:
    text = _text(value, field=field, maximum=128, required=True)
    _require(bool(SAFE_ID_RE.fullmatch(text)), "projection_identity_invalid", f"{field} is invalid")
    return text


def _hash(value: Any, *, field: str) -> str:
    _require(isinstance(value, str) and bool(SHA256_RE.fullmatch(value)), "projection_hash_invalid", f"{field} is invalid")
    return value


def _decimal(value: Any, *, field: str, nonnegative: bool = False) -> Decimal:
    _require(not isinstance(value, bool) and isinstance(value, str), "projection_amount_invalid", f"{field} is invalid")
    try:
        result = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ProjectionContractError("projection_amount_invalid", f"{field} is invalid") from exc
    _require(
        result.is_finite()
        and abs(result) <= Decimal("1000000000000000000")
        and (not nonnegative or result >= 0)
        and value == format(result, "f"),
        "projection_amount_invalid",
        f"{field} is invalid",
    )
    return result


def _date(value: Any, *, field: str, optional: bool = False) -> str:
    if optional and value == "":
        return ""
    text = _text(value, field=field, maximum=10, required=True)
    try:
        parsed = dt.date.fromisoformat(text)
    except ValueError as exc:
        raise ProjectionContractError("projection_date_invalid", f"{field} is invalid") from exc
    _require(parsed.isoformat() == text, "projection_date_invalid", f"{field} is not canonical")
    return text


def _timestamp(value: Any, *, field: str) -> str:
    text = _text(value, field=field, maximum=40, required=True)
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProjectionContractError("projection_timestamp_invalid", f"{field} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, "projection_timestamp_invalid", f"{field} lacks timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    _require(normalized == text, "projection_timestamp_invalid", f"{field} is not canonical UTC")
    return text


def _currency(value: Any) -> str:
    _require(isinstance(value, str) and bool(ISO_CURRENCY_RE.fullmatch(value)), "projection_currency_invalid", "currency is invalid")
    return value


def _validate_run(run: dict[str, Any]) -> None:
    _require(isinstance(run, dict) and set(run) == RUN_KEYS, "projection_run_invalid", "projection run metadata differs")
    _hash(run["profile_binding_sha256"], field="profile_binding_sha256")
    _hash(run["contract_sha256"], field="contract_sha256")
    _hash(run["raw_manifest_sha256"], field="raw_manifest_sha256")
    _hash(run["raw_content_sha256"], field="raw_content_sha256")
    _hash(run["reconciliation_sha256"], field="reconciliation_sha256")
    _identity(run["run_id"], field="run_id")
    _identity(run["raw_bundle_id"], field="raw_bundle_id")
    _date(run["from_date"], field="from_date")
    _date(run["to_date"], field="to_date")
    if run["cursor_before"] is not None:
        _date(run["cursor_before"], field="cursor_before")
    _date(run["cursor_after"], field="cursor_after")
    _timestamp(run["completed_at"], field="completed_at")
    _require(run["from_date"] <= run["to_date"] <= run["cursor_after"], "projection_run_invalid", "projection date range is invalid")
    _require(run["run_status"] == "complete", "projection_run_invalid", "only a completed run may be projected")
    _require(type(run["attempt_count"]) is int and 1 <= run["attempt_count"] <= 10, "projection_run_invalid", "attempt count is invalid")


def _validate_account(record: Any) -> tuple[str, str]:
    _require(isinstance(record, dict) and set(record) == ACCOUNT_RECORD_KEYS, "projection_account_invalid", "account record shape differs")
    payload = record["payload"]
    _require(isinstance(payload, dict) and set(payload) == ACCOUNT_PAYLOAD_KEYS, "projection_account_invalid", "account payload shape differs")
    identity = _identity(payload["source_account_id"], field="source_account_id")
    _text(payload["account_reference_masked"], field="account_reference_masked", maximum=16, required=True)
    _currency(payload["currency"])
    _date(payload["as_of"], field="as_of")
    _decimal(payload["opening_balance"], field="opening_balance")
    _decimal(payload["closing_balance"], field="closing_balance")
    _decimal(payload["available_balance"], field="available_balance")
    _timestamp(record["observed_at"], field="observed_at")
    content_hash = _hash(record["content_hash"], field="account.content_hash")
    _require(content_hash == _sha256(canonical_json(payload).encode("utf-8")), "projection_content_hash_mismatch", "account content hash differs")
    return identity, payload["currency"]


def _validate_transaction(record: Any) -> tuple[str, str, str, Decimal, Decimal]:
    _require(isinstance(record, dict) and set(record) == TRANSACTION_RECORD_KEYS, "projection_transaction_invalid", "transaction record shape differs")
    payload = record["payload"]
    _require(isinstance(payload, dict) and set(payload) == TRANSACTION_PAYLOAD_KEYS, "projection_transaction_invalid", "transaction payload shape differs")
    identity = _identity(payload["source_transaction_id"], field="source_transaction_id")
    account_id = _identity(payload["source_account_id"], field="source_account_id")
    _date(payload["booking_date"], field="booking_date")
    _date(payload["value_date"], field="value_date", optional=True)
    updated_at = _timestamp(payload["updated_at"], field="payload.updated_at")
    _require(updated_at == _timestamp(record["updated_at"], field="updated_at"), "projection_transaction_invalid", "transaction update timestamp differs")
    _timestamp(record["observed_at"], field="observed_at")
    currency = _currency(payload["currency"])
    debit = _decimal(payload["debit"], field="debit", nonnegative=True)
    credit = _decimal(payload["credit"], field="credit", nonnegative=True)
    _require((debit > 0) != (credit > 0), "projection_direction_ambiguous", "transaction must have one positive debit or credit")
    _text(payload["counterparty"], field="counterparty")
    _text(payload["purpose"], field="purpose")
    _text(payload["document_reference"], field="document_reference", maximum=256)
    content_hash = _hash(record["content_hash"], field="transaction.content_hash")
    _require(content_hash == _sha256(canonical_json(payload).encode("utf-8")), "projection_content_hash_mismatch", "transaction content hash differs")
    return identity, account_id, currency, debit, credit


def _ndjson(records: list[dict[str, Any]]) -> bytes:
    return b"".join((canonical_json(record) + "\n").encode("utf-8") for record in records)


def _gzip(payload: bytes) -> bytes:
    return gzip.compress(payload, compresslevel=9, mtime=0)


def _file_record(path: str, compressed: bytes, raw: bytes, row_count: int) -> dict[str, Any]:
    return {
        "compressed_bytes": len(compressed),
        "compressed_sha256": _sha256(compressed),
        "path": path,
        "raw_bytes": len(raw),
        "raw_sha256": _sha256(raw),
        "row_count": row_count,
    }


def _zip_info(name: str, *, compressed: bool) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o600) << 16
    info.compress_type = zipfile.ZIP_DEFLATED if compressed else zipfile.ZIP_STORED
    return info


def build_projection_bundle(
    *,
    run: dict[str, Any],
    accounts: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    private_key_pem: bytes,
) -> bytes:
    """Build and self-verify one deterministic signed projection ZIP."""

    _validate_run(run)
    _require(1 <= len(accounts) <= MAX_ACCOUNT_ROWS, "projection_row_limit", "account projection row limit exceeded")
    _require(len(transactions) <= MAX_TRANSACTION_ROWS, "projection_row_limit", "transaction projection row limit exceeded")
    account_ids: set[str] = set()
    transaction_ids: set[str] = set()
    currencies: set[str] = set()
    debit_total = Decimal("0")
    credit_total = Decimal("0")
    for record in accounts:
        identity, currency = _validate_account(record)
        _require(identity not in account_ids, "projection_identity_duplicate", "account identity is duplicated")
        account_ids.add(identity)
        currencies.add(currency)
    for record in transactions:
        identity, account_id, currency, debit, credit = _validate_transaction(record)
        _require(identity not in transaction_ids, "projection_identity_duplicate", "transaction identity is duplicated")
        _require(account_id in account_ids, "projection_account_link_missing", "transaction account is absent from the projection")
        transaction_ids.add(identity)
        currencies.add(currency)
        debit_total += debit
        credit_total += credit
    try:
        private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    except (TypeError, ValueError) as exc:
        raise ProjectionContractError("projection_key_invalid", "projection private key is invalid") from exc
    _require(isinstance(private_key, Ed25519PrivateKey), "projection_key_invalid", "projection private key must be Ed25519")
    public_key_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    account_raw = _ndjson(accounts)
    transaction_raw = _ndjson(transactions)
    _require(len(account_raw) <= MAX_DATA_BYTES and len(transaction_raw) <= MAX_DATA_BYTES, "projection_data_oversized", "projection data is oversized")
    account_gzip = _gzip(account_raw)
    transaction_gzip = _gzip(transaction_raw)
    manifest = {
        **run,
        "account_file": _file_record("accounts.ndjson.gz", account_gzip, account_raw, len(accounts)),
        "account_version_count": len(accounts),
        "connector": "a1_bank_readonly",
        "connector_version": CONNECTOR_VERSION,
        "credit_total": format(credit_total, "f"),
        "currencies": sorted(currencies),
        "debit_total": format(debit_total, "f"),
        "kind": KIND,
        "native_odoo_accounting_target": False,
        "production_enabled": False,
        "schema_version": SCHEMA_VERSION,
        "signing_public_key_sha256": _sha256(public_key_pem),
        "source_account_count": len(account_ids),
        "source_transaction_count": len(transaction_ids),
        "source_write_capability": False,
        "transaction_file": _file_record(
            "transactions.ndjson.gz", transaction_gzip, transaction_raw, len(transactions)
        ),
        "transaction_version_count": len(transactions),
    }
    manifest_payload = (canonical_json(manifest) + "\n").encode("utf-8")
    signature_payload = base64.b64encode(private_key.sign(SIGNATURE_DOMAIN + manifest_payload)) + b"\n"
    payloads = {
        "accounts.ndjson.gz": account_gzip,
        "manifest.json": manifest_payload,
        "public_key.pem": public_key_pem,
        "signature.ed25519": signature_payload,
        "transactions.ndjson.gz": transaction_gzip,
    }
    checksum_payload = "".join(
        f"{_sha256(payload)}  {name}\n" for name, payload in sorted(payloads.items())
    ).encode("ascii")
    payloads["checksums.sha256"] = checksum_payload
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", allowZip64=False) as archive:
        for name, payload in sorted(payloads.items()):
            archive.writestr(_zip_info(name, compressed=not name.endswith(".gz")), payload, compresslevel=9)
    bundle = output.getvalue()
    _require(len(bundle) <= MAX_BUNDLE_BYTES, "projection_bundle_oversized", "projection bundle is oversized")
    verify_projection_bundle(bundle, expected_public_key_pem=public_key_pem)
    return bundle


def _bounded_gunzip(payload: bytes, *, expected: dict[str, Any]) -> bytes:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(payload), mode="rb") as stream:
            raw = stream.read(MAX_DATA_BYTES + 1)
    except OSError as exc:
        raise ProjectionContractError("projection_data_invalid", "projection data is not valid gzip") from exc
    _require(
        len(raw) <= MAX_DATA_BYTES
        and len(raw) == expected["raw_bytes"]
        and _sha256(raw) == expected["raw_sha256"],
        "projection_data_invalid",
        "projection data controls differ",
    )
    _require(_gzip(raw) == payload, "projection_data_noncanonical", "projection gzip framing is not canonical")
    return raw


def _parse_ndjson(payload: bytes, *, kind: str, expected_rows: int) -> list[dict[str, Any]]:
    lines = payload.splitlines(keepends=True)
    _require(len(lines) == expected_rows, "projection_row_count_mismatch", f"{kind} row count differs")
    records: list[dict[str, Any]] = []
    for line in lines:
        _require(line.endswith(b"\n") and len(line) <= MAX_LINE_BYTES, "projection_record_invalid", f"{kind} record framing is invalid")
        value = _decode_json(line[:-1], code="projection_record_invalid")
        _require(line == (canonical_json(value) + "\n").encode("utf-8"), "projection_record_noncanonical", f"{kind} record is not canonical")
        _require(isinstance(value, dict), "projection_record_invalid", f"{kind} record is not an object")
        records.append(value)
    return records


def verify_projection_bundle(
    payload: bytes,
    *,
    expected_public_key_pem: bytes,
    expected_profile_binding_sha256: str | None = None,
    expected_contract_sha256: str | None = None,
) -> VerifiedProjectionBundle:
    """Verify inventory, hashes, signature, semantic controls, and normalized rows."""

    _require(isinstance(payload, bytes) and 0 < len(payload) <= MAX_BUNDLE_BYTES, "projection_bundle_oversized", "projection bundle size is invalid")
    _require(isinstance(expected_public_key_pem, bytes) and 0 < len(expected_public_key_pem) <= 16_384, "projection_key_invalid", "expected projection key is invalid")
    eocd_offset = len(payload) - 22
    _require(
        eocd_offset >= 0 and payload[eocd_offset : eocd_offset + 4] == b"PK\x05\x06",
        "projection_archive_noncanonical",
        "projection archive has a noncanonical end record",
    )
    try:
        (
            _signature,
            disk_number,
            directory_disk,
            disk_entries,
            total_entries,
            directory_size,
            directory_offset,
            comment_length,
        ) = struct.unpack_from("<4s4H2LH", payload, eocd_offset)
    except struct.error as exc:
        raise ProjectionContractError(
            "projection_archive_noncanonical",
            "projection archive end record is invalid",
        ) from exc
    _require(
        disk_number == directory_disk == 0
        and disk_entries == total_entries == len(FILES)
        and comment_length == 0
        and directory_offset + directory_size == eocd_offset,
        "projection_archive_noncanonical",
        "projection archive directory is noncanonical",
    )
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ProjectionContractError("projection_archive_invalid", "projection bundle is not a ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        _require(
            names == sorted(FILES) and len(names) == len(set(names)),
            "projection_inventory_invalid",
            "projection file inventory or order differs",
        )
        _require(archive.comment == b"", "projection_archive_noncanonical", "projection archive comment is forbidden")
        _require(
            sum(info.file_size for info in infos) <= 2 * MAX_DATA_BYTES + 1024 * 1024,
            "projection_archive_unsafe",
            "projection archive expands beyond its limit",
        )
        members: dict[str, bytes] = {}
        next_offset = 0
        for info in infos:
            mode = info.external_attr >> 16
            expected_compression = zipfile.ZIP_STORED if info.filename.endswith(".gz") else zipfile.ZIP_DEFLATED
            _require(
                not info.is_dir()
                and stat.S_ISREG(mode)
                and stat.S_IMODE(mode) == 0o600
                and info.external_attr == (stat.S_IFREG | 0o600) << 16
                and info.compress_type == expected_compression
                and info.date_time == (1980, 1, 1, 0, 0, 0)
                and info.create_system == 3
                and info.flag_bits == 0
                and info.extra == b""
                and info.comment == b""
                and info.header_offset == next_offset
                and info.file_size <= MAX_DATA_BYTES,
                "projection_archive_unsafe",
                "projection archive member is unsafe",
            )
            next_offset = info.header_offset + 30 + len(info.filename.encode("ascii")) + info.compress_size
            try:
                members[info.filename] = archive.read(info)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise ProjectionContractError("projection_archive_invalid", "projection archive member cannot be read") from exc
        _require(
            next_offset == directory_offset,
            "projection_archive_noncanonical",
            "projection archive local records are noncanonical",
        )
    try:
        checksum_lines = members["checksums.sha256"].decode("ascii").splitlines()
    except UnicodeError as exc:
        raise ProjectionContractError("projection_checksums_invalid", "projection checksums are invalid") from exc
    checksums: dict[str, str] = {}
    for line in checksum_lines:
        parts = line.split("  ", 1)
        _require(len(parts) == 2 and bool(SHA256_RE.fullmatch(parts[0])) and parts[1] not in checksums, "projection_checksums_invalid", "projection checksums are invalid")
        checksums[parts[1]] = parts[0]
    _require(set(checksums) == FILES - {"checksums.sha256"}, "projection_checksums_invalid", "projection checksum inventory differs")
    for name, expected in checksums.items():
        _require(_sha256(members[name]) == expected, "projection_checksum_mismatch", f"projection checksum differs for {name}")
    expected_checksums = "".join(
        f"{_sha256(members[name])}  {name}\n" for name in sorted(FILES - {"checksums.sha256"})
    ).encode("ascii")
    _require(
        members["checksums.sha256"] == expected_checksums,
        "projection_checksums_noncanonical",
        "projection checksums are not canonical",
    )
    manifest_payload = members["manifest.json"]
    manifest = _decode_json(manifest_payload, code="projection_manifest_invalid")
    _require(
        isinstance(manifest, dict)
        and set(manifest) == MANIFEST_KEYS
        and manifest_payload == (canonical_json(manifest) + "\n").encode("utf-8"),
        "projection_manifest_invalid",
        "projection manifest shape or canonical form differs",
    )
    try:
        expected_public = serialization.load_pem_public_key(expected_public_key_pem)
        included_public = serialization.load_pem_public_key(members["public_key.pem"])
        signature = base64.b64decode(members["signature.ed25519"][:-1], validate=True)
    except (TypeError, ValueError) as exc:
        raise ProjectionContractError("projection_signature_invalid", "projection signature material is invalid") from exc
    _require(
        isinstance(expected_public, Ed25519PublicKey)
        and isinstance(included_public, Ed25519PublicKey)
        and len(signature) == 64
        and members["signature.ed25519"] == base64.b64encode(signature) + b"\n"
        and members["public_key.pem"] == expected_public_key_pem
        and manifest["signing_public_key_sha256"] == _sha256(expected_public_key_pem),
        "projection_key_mismatch",
        "projection signing key differs from the approved key",
    )
    try:
        included_public.verify(signature, SIGNATURE_DOMAIN + manifest_payload)
    except InvalidSignature as exc:
        raise ProjectionContractError("projection_signature_invalid", "projection signature is invalid") from exc
    run = {key: manifest[key] for key in RUN_KEYS}
    _validate_run(run)
    _require(
        manifest["schema_version"] == SCHEMA_VERSION
        and manifest["kind"] == KIND
        and manifest["connector"] == "a1_bank_readonly"
        and manifest["connector_version"] == CONNECTOR_VERSION
        and manifest["production_enabled"] is False
        and manifest["source_write_capability"] is False
        and manifest["native_odoo_accounting_target"] is False,
        "projection_safety_boundary_invalid",
        "projection safety boundary differs",
    )
    if expected_profile_binding_sha256 is not None:
        _require(manifest["profile_binding_sha256"] == expected_profile_binding_sha256, "projection_profile_mismatch", "projection profile binding differs")
    if expected_contract_sha256 is not None:
        _require(manifest["contract_sha256"] == expected_contract_sha256, "projection_contract_mismatch", "projection contract binding differs")
    for field_name, path, maximum in (
        ("account_file", "accounts.ndjson.gz", MAX_ACCOUNT_ROWS),
        ("transaction_file", "transactions.ndjson.gz", MAX_TRANSACTION_ROWS),
    ):
        record = manifest[field_name]
        _require(
            isinstance(record, dict)
            and set(record) == FILE_KEYS
            and record["path"] == path
            and type(record["row_count"]) is int
            and 0 <= record["row_count"] <= maximum
            and type(record["compressed_bytes"]) is int
            and record["compressed_bytes"] == len(members[path])
            and type(record["raw_bytes"]) is int
            and 0 <= record["raw_bytes"] <= MAX_DATA_BYTES
            and isinstance(record["compressed_sha256"], str)
            and record["compressed_sha256"] == _sha256(members[path])
            and isinstance(record["raw_sha256"], str)
            and bool(SHA256_RE.fullmatch(record["raw_sha256"])),
            "projection_file_control_invalid",
            f"projection {field_name} controls differ",
        )
    account_raw = _bounded_gunzip(members["accounts.ndjson.gz"], expected=manifest["account_file"])
    transaction_raw = _bounded_gunzip(members["transactions.ndjson.gz"], expected=manifest["transaction_file"])
    accounts = _parse_ndjson(account_raw, kind="account", expected_rows=manifest["account_file"]["row_count"])
    transactions = _parse_ndjson(
        transaction_raw,
        kind="transaction",
        expected_rows=manifest["transaction_file"]["row_count"],
    )
    _require(1 <= len(accounts) <= MAX_ACCOUNT_ROWS, "projection_row_limit", "projection account rows are invalid")
    account_ids: set[str] = set()
    transaction_ids: set[str] = set()
    currencies: set[str] = set()
    debit_total = Decimal("0")
    credit_total = Decimal("0")
    for record in accounts:
        identity, currency = _validate_account(record)
        _require(identity not in account_ids, "projection_identity_duplicate", "account identity is duplicated")
        account_ids.add(identity)
        currencies.add(currency)
    for record in transactions:
        identity, account_id, currency, debit, credit = _validate_transaction(record)
        _require(identity not in transaction_ids, "projection_identity_duplicate", "transaction identity is duplicated")
        _require(account_id in account_ids, "projection_account_link_missing", "transaction account is absent from the projection")
        transaction_ids.add(identity)
        currencies.add(currency)
        debit_total += debit
        credit_total += credit
    _require(
        type(manifest["account_version_count"]) is int
        and manifest["account_version_count"] == len(accounts)
        and type(manifest["source_account_count"]) is int
        and manifest["source_account_count"] == len(account_ids)
        and type(manifest["transaction_version_count"]) is int
        and manifest["transaction_version_count"] == len(transactions)
        and type(manifest["source_transaction_count"]) is int
        and manifest["source_transaction_count"] == len(transaction_ids)
        and isinstance(manifest["debit_total"], str)
        and manifest["debit_total"] == format(debit_total, "f")
        and isinstance(manifest["credit_total"], str)
        and manifest["credit_total"] == format(credit_total, "f")
        and isinstance(manifest["currencies"], list)
        and manifest["currencies"] == sorted(currencies),
        "projection_reconciliation_failed",
        "projection row or amount controls do not reconcile",
    )
    return VerifiedProjectionBundle(
        manifest=manifest,
        accounts=tuple(accounts),
        transactions=tuple(transactions),
        bundle_sha256=_sha256(payload),
        public_key_sha256=_sha256(expected_public_key_pem),
    )
