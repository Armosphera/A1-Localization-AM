#!/usr/bin/env python3
"""Promote a reviewed, hash-bound ARLIS COA workbook into the Odoo reference seed."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import stat
import tempfile
from pathlib import Path

if __package__:
    from .review_arlis_coa import read_rows, sha256_file, validate_rows
else:
    from review_arlis_coa import read_rows, sha256_file, validate_rows

GATE = "ARLIS_39N_COA_H3"
DECISION = "APPROVE"
DECLARATION = (
    "I approve the exact reviewed ARLIS N 39-Ն chart-of-accounts workbook as the A1 Suite reference and mapping "
    "seed. I reviewed every source anomaly and understand that this does not authorize native Odoo accounting."
)
SOURCE_VERSION_EXTERNAL_ID = "a1_coa_version_arlis_39n_2026"
SIGNATURE_SCHEMA_VERSION = 2
REVIEW_SCOPE = "all_arlis_39n_rows_source_anomalies_balances_sections_and_hierarchy"
IMMUTABLE_SOURCE_FIELDS = (
    "source_act_number",
    "source_url",
    "version_code",
    "valid_from",
    "source_document_sha256",
    "source_locator",
    "source_row_sha256",
    "source_account_code_raw",
    "source_name_raw",
    "candidate_row_id",
    "extraction_issues",
)
SIGNATURE_KEYS = {
    "schema_version",
    "gate",
    "decision",
    "reviewed_workbook_sha256",
    "validator_receipt_sha256",
    "candidate_manifest_sha256",
    "candidate_csv_sha256",
    "source_document_sha256",
    "reviewed_row_count",
    "review_date",
    "approval_authority",
    "reviewer_identity",
    "reviewer_qualification",
    "review_scope",
    "provenance",
    "ai_generated_accounting_approval",
    "declaration",
}
OUTPUT_FIELDNAMES = [
    "id",
    "version_id:id",
    "class_code",
    "account_code",
    "account_name_hy",
    "account_name_ru",
    "account_name_en",
    "parent_code",
    "level",
    "normal_balance",
    "account_type",
    "statement_section",
]
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _load_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    _require(isinstance(payload, dict), f"{path.name} must contain a JSON object")
    return payload


def _load_private_signature(path: Path) -> dict[str, object]:
    candidate = path.expanduser().absolute()
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ValueError("H3 signature cannot be opened") from exc
    try:
        before = os.fstat(descriptor)
        _require(
            stat.S_ISREG(before.st_mode)
            and before.st_uid == os.getuid()
            and stat.S_IMODE(before.st_mode) == 0o600
            and 0 < before.st_size <= 1024 * 1024,
            "H3 signature must be an owner-only mode 0600 regular file",
        )
        payload = os.read(descriptor, before.st_size + 1)
        after = os.fstat(descriptor)
        _require(
            len(payload) == before.st_size
            and (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            == (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns),
            "H3 signature changed while being read",
        )
    finally:
        os.close(descriptor)

    def no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            _require(key not in value, f"H3 signature contains duplicate key {key!r}")
            value[key] = item
        return value

    try:
        result = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("H3 signature is not valid JSON") from exc
    _require(isinstance(result, dict), "H3 signature must contain a JSON object")
    return result


def _external_id(code: str, kind: str) -> str:
    if kind == "class":
        return f"a1_coa_class_{code}"
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", code).strip("_").lower()
    prefix = "a1_coa_group_range" if kind == "group_range" else "a1_coa_account"
    return f"{prefix}_{normalized}"


def _seed_payload(rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=OUTPUT_FIELDNAMES, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        kind = row["account_kind"]
        writer.writerow(
            {
                "id": _external_id(row["account_code"], kind),
                "version_id:id": SOURCE_VERSION_EXTERNAL_ID,
                "class_code": row["class_code"],
                "account_code": row["account_code"],
                "account_name_hy": row["account_name_hy"],
                "account_name_ru": row.get("account_name_ru", ""),
                "account_name_en": row.get("account_name_en", ""),
                "parent_code": row["parent_code"],
                "level": row["level"],
                "normal_balance": row["normal_balance"],
                "account_type": kind,
                "statement_section": row["statement_section"],
            }
        )
    return stream.getvalue().encode()


def _write_seed(payload: bytes, output: Path) -> None:
    output = output.expanduser().absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    _require(not output.is_symlink(), "promotion output cannot be symbolic")
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fchmod(handle.fileno(), 0o644)
            os.fsync(handle.fileno())
        os.replace(temp_name, output)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise


def _preflight_private_output(path: Path) -> Path:
    candidate = path.expanduser().absolute()
    candidate.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent = candidate.parent.lstat()
    _require(
        stat.S_ISDIR(parent.st_mode)
        and not stat.S_ISLNK(parent.st_mode)
        and parent.st_uid == os.getuid()
        and not stat.S_IMODE(parent.st_mode) & 0o022,
        "promotion receipt parent is unsafe",
    )
    _require(not candidate.exists() and not candidate.is_symlink(), "promotion receipt output already exists")
    return candidate


def _write_private_receipt(path: Path, payload: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(path, 0o600)
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _verify_candidate_binding(
    reviewed_rows: list[dict[str, str]], candidate_rows: list[dict[str, str]]
) -> None:
    reviewed_ids = [row["candidate_row_id"] for row in reviewed_rows]
    candidate_ids = [row["candidate_row_id"] for row in candidate_rows]
    _require(len(set(candidate_ids)) == len(candidate_ids), "candidate CSV contains duplicate candidate IDs")
    _require(reviewed_ids == candidate_ids, "reviewed workbook candidate identity or order differs from source candidate")
    for reviewed, candidate in zip(reviewed_rows, candidate_rows, strict=True):
        for field in IMMUTABLE_SOURCE_FIELDS:
            _require(
                reviewed.get(field) == candidate.get(field),
                f"reviewed workbook rewrites immutable source field {field!r} for {candidate['candidate_row_id']}",
            )


def promote(
    *,
    reviewed_csv: Path,
    review_report_path: Path,
    candidate_manifest_path: Path,
    candidate_csv_path: Path,
    signature_path: Path,
    output_path: Path,
    receipt_path: Path,
) -> dict[str, object]:
    rows = read_rows(reviewed_csv, require_provenance=True)
    candidate_rows = read_rows(candidate_csv_path, require_provenance=True)
    _verify_candidate_binding(rows, candidate_rows)
    validation = validate_rows(
        rows,
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )
    _require(validation["status"] == "valid", f"reviewed workbook is not promotable: {validation['error_counts']}")

    reviewed_sha256 = sha256_file(reviewed_csv)
    review_report = _load_json(review_report_path)
    _require(review_report.get("status") == "valid", "validator receipt is not valid")
    _require(review_report.get("input_sha256") == reviewed_sha256, "validator receipt is not bound to reviewed workbook")
    _require(review_report.get("row_count") == len(rows), "validator receipt row count differs from reviewed workbook")
    _require(review_report.get("error_counts") == {}, "validator receipt contains errors")

    candidate_manifest = _load_json(candidate_manifest_path)
    source_document_sha256 = validation["source_document_sha256"]
    _require(
        candidate_manifest.get("input_sha256") == source_document_sha256,
        "candidate manifest source hash differs from reviewed workbook",
    )
    _require(candidate_manifest.get("source_act_number") == "N 39-Ն", "candidate manifest act number is invalid")
    _require(candidate_manifest.get("version_code") == "ARLIS-39N-2026", "candidate manifest version is invalid")
    _require(
        candidate_manifest.get("candidate_csv_sha256") == sha256_file(candidate_csv_path),
        "candidate manifest does not bind the source candidate CSV",
    )
    _require(
        candidate_manifest.get("candidate_row_count") == len(rows) == len(candidate_rows),
        "candidate manifest row count differs from reviewed workbook",
    )

    signature = _load_private_signature(signature_path)
    _require(set(signature) == SIGNATURE_KEYS, "H3 signature fields drifted")
    bindings = {
        "schema_version": SIGNATURE_SCHEMA_VERSION,
        "gate": GATE,
        "decision": DECISION,
        "reviewed_workbook_sha256": reviewed_sha256,
        "validator_receipt_sha256": sha256_file(review_report_path),
        "candidate_manifest_sha256": sha256_file(candidate_manifest_path),
        "candidate_csv_sha256": sha256_file(candidate_csv_path),
        "source_document_sha256": source_document_sha256,
        "reviewed_row_count": len(rows),
        "review_scope": REVIEW_SCOPE,
        "ai_generated_accounting_approval": False,
        "declaration": DECLARATION,
    }
    for field, expected in bindings.items():
        _require(signature.get(field) == expected, f"signature field {field!r} is missing or differs")
    _require(bool(str(signature.get("review_date", "")).strip()), "signature review_date is required")
    _require(bool(str(signature.get("approval_authority", "")).strip()), "signature approval_authority is required")
    _require(bool(str(signature.get("reviewer_identity", "")).strip()), "signature reviewer_identity is required")
    _require(bool(str(signature.get("reviewer_qualification", "")).strip()), "signature reviewer_qualification is required")
    _require(bool(str(signature.get("provenance", "")).strip()), "signature provenance is required")
    for field in (
        "reviewed_workbook_sha256",
        "validator_receipt_sha256",
        "candidate_manifest_sha256",
        "candidate_csv_sha256",
        "source_document_sha256",
    ):
        _require(bool(SHA256_RE.fullmatch(str(signature[field]))), f"signature field {field!r} is not a SHA-256")

    seed_payload = _seed_payload(rows)
    seed_sha256 = hashlib.sha256(seed_payload).hexdigest()
    private_receipt = _preflight_private_output(receipt_path)
    receipt = {
        "schema_version": 1,
        "status": "promoted_reference_seed",
        "gate": GATE,
        "source_document_sha256": source_document_sha256,
        "candidate_manifest_sha256": sha256_file(candidate_manifest_path),
        "candidate_csv_sha256": sha256_file(candidate_csv_path),
        "reviewed_workbook_sha256": reviewed_sha256,
        "validator_receipt_sha256": sha256_file(review_report_path),
        "signature_sha256": sha256_file(signature_path),
        "output_file": output_path.name,
        "output_sha256": seed_sha256,
        "row_count": len(rows),
        "native_odoo_accounting_authorized": False,
    }
    receipt_payload = (json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
    _write_private_receipt(private_receipt, receipt_payload)
    try:
        _write_seed(seed_payload, output_path)
    except Exception:
        private_receipt.unlink(missing_ok=True)
        raise
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Promote a signed ARLIS COA review into the Odoo reference seed.")
    parser.add_argument("--reviewed-csv", required=True)
    parser.add_argument("--review-report", required=True)
    parser.add_argument("--candidate-manifest", required=True)
    parser.add_argument("--candidate-csv", required=True)
    parser.add_argument("--signature", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--receipt")
    args = parser.parse_args(argv)
    output_path = Path(args.output)
    receipt_path = Path(args.receipt) if args.receipt else output_path.with_suffix(".promotion-receipt.json")
    receipt = promote(
        reviewed_csv=Path(args.reviewed_csv),
        review_report_path=Path(args.review_report),
        candidate_manifest_path=Path(args.candidate_manifest),
        candidate_csv_path=Path(args.candidate_csv),
        signature_path=Path(args.signature),
        output_path=output_path,
        receipt_path=receipt_path,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
