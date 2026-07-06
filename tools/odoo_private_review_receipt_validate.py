#!/usr/bin/env python3
"""Validate public private-review receipt metadata without echoing values.

The validator accepts the blank or privately prepared receipt template and
emits metadata only: payload hash, expected/filled/unknown field counts,
unsafe-key findings, readiness flags, and safety flags. It never copies receipt
values, private paths, filenames, hashes, headers, rows, amounts, approval
bodies, credentials, certificates, or keys into its output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from odoo_private_review_receipt_template import SCHEMA_VERSION as TEMPLATE_SCHEMA_VERSION


SCHEMA_VERSION = "odoo_armenia_private_review_receipt_validation.v1"
DEFAULT_TEMPLATE_JSON = Path("docs/odoo-armenia-private-review-receipt-template-latest.json")
ARMOSPHERA_PREFLIGHT_RECEIPT_BRIDGE_JSON = Path("docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json")
ARMOSPHERA_PREFLIGHT_RECEIPT_VALIDATION_JSON = Path("docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json")
ARMOSPHERA_PREFLIGHT_RECEIPT_VALIDATION_MD = Path("docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md")
ARMOSPHERA_PREFLIGHT_RECEIPT_VALIDATION_COMMAND_TEMPLATE = (
    "python3 tools/odoo_private_review_receipt_validate.py "
    '--receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json '
    '--json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json '
    '--markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md'
)

UNSAFE_KEY_PATTERNS = (
    "private_file_path",
    "private_file_paths",
    "private_file_name",
    "private_file_names",
    "private_hash",
    "private_checksum",
    "signed_approval_body",
    "approval_body",
    "reviewer_name",
    "license_document_body",
    "licence_document_body",
    "private_contract_body",
    "source_row",
    "source_rows",
    "source_header",
    "source_headers",
    "sample_row",
    "sample_rows",
    "amount_total",
    "amount_totals",
    "partner_name",
    "partner_names",
    "taxpayer_identifier",
    "taxpayer_identifiers",
    "bank_account",
    "bank_account_number",
    "credential",
    "credentials",
    "certificate",
    "certificates",
    "private_key",
    "private_keys",
    "api_token",
    "api_tokens",
    "taxservice_session",
    "ai_prompt",
    "ai_completion",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()


def _value_present(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _receipt_value_present(key: str, value) -> bool:
    if key == "missing_evidence_slot_count":
        if isinstance(value, bool):
            return False
        if isinstance(value, (int, float)):
            return value >= 0
        if isinstance(value, str):
            return value.strip().isdigit()
    return _value_present(value)


def _safe_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def _scan_unsafe_keys(value, prefix: str = "") -> list[str]:
    findings = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_text = _safe_key(str(key))
            dotted = f"{prefix}.{key_text}" if prefix else key_text
            if any(pattern in key_text for pattern in UNSAFE_KEY_PATTERNS):
                findings.append(dotted)
            findings.extend(_scan_unsafe_keys(child, dotted))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            findings.extend(_scan_unsafe_keys(child, f"{prefix}[{index}]"))
    return findings


def _base(payload_hash: str) -> dict:
    return {
        "schema": SCHEMA_VERSION,
        "validated_at": _now(),
        "payload_hash": payload_hash,
        "payload_path": "",
        "source_template_schema": "",
        "source_template_generated_at": "",
        "source_contract_schema": "",
        "source_contract_status": "",
        "source_placement_status": "",
        "validation_status": "invalid_json",
        "summary": {
            "receipt_count": 0,
            "matched_receipt_count": 0,
            "unknown_receipt_count": 0,
            "blocked_gate_count": 0,
            "expected_public_receipt_field_count": 0,
            "provided_public_receipt_field_count": 0,
            "filled_public_receipt_field_count": 0,
            "missing_public_receipt_field_value_count": 0,
            "unknown_public_receipt_field_count": 0,
            "unsafe_key_count": 0,
            "receipt_ready_count": 0,
            "can_clear_gate_from_validation_count": 0,
            "production_ready": False,
        },
        "unknown_receipt_ids": [],
        "unknown_public_receipt_field_keys": [],
        "unsafe_key_paths": [],
        "receipts": [],
        "safety": {
            "read_only": True,
            "metadata_only": True,
            "payload_hash_only": True,
            "does_not_echo_receipt_values": True,
            "stores_filled_receipt_values": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_private_hashes": False,
            "stores_source_headers": False,
            "stores_source_rows": False,
            "stores_amounts_or_totals": False,
            "stores_partner_names": False,
            "stores_taxpayer_identifiers": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "imports_files": False,
            "connects_to_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "files_tax_returns": False,
            "signs_or_submits_einvoices": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_taxservice": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }


def validate_payload(payload_text: str) -> dict:
    payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
    base = _base(payload_hash)
    try:
        payload = json.loads(payload_text)
    except (TypeError, ValueError):
        return {**base, "unsafe_key_paths": ["valid_json"]}
    if not isinstance(payload, dict):
        return {**base, "unsafe_key_paths": ["json_object"]}

    receipts = payload.get("receipts")
    if not isinstance(receipts, list):
        return {
            **base,
            "source_template_schema": _text(payload.get("schema")),
            "validation_status": "invalid_shape",
            "unsafe_key_paths": ["receipts"],
        }

    unsafe_key_paths = sorted({
        path for path in _scan_unsafe_keys(payload)
        if not path.startswith("safety.")
        and ".public_receipt_values." not in path
    })
    receipt_rows = []
    unknown_receipt_ids = []
    unknown_field_keys = []
    blocked_gates = set()

    for receipt in receipts:
        if not isinstance(receipt, dict):
            unknown_receipt_ids.append("non_object_receipt")
            continue
        bundle_id = _text(receipt.get("bundle_id"))
        if not bundle_id:
            unknown_receipt_ids.append("missing_bundle_id")
            continue
        expected_keys = [
            _text(key)
            for key in receipt.get("allowed_public_receipt_field_keys") or []
            if _text(key)
        ]
        value_map = receipt.get("public_receipt_values")
        if not isinstance(value_map, dict):
            value_map = {}
        provided_keys = [_text(key) for key in value_map if _text(key)]
        expected_set = set(expected_keys)
        unknown_keys = sorted(key for key in provided_keys if key not in expected_set)
        unknown_field_keys.extend(f"{bundle_id}.{key}" for key in unknown_keys)
        filled_keys = [
            key
            for key in expected_keys
            if key in value_map and _receipt_value_present(key, value_map.get(key))
        ]
        missing_keys = [
            key
            for key in expected_keys
            if key not in value_map or not _receipt_value_present(key, value_map.get(key))
        ]
        gates = list(receipt.get("blocked_gates") or [])
        blocked_gates.update(gates)
        receipt_ready = (
            bool(expected_keys)
            and not missing_keys
            and not unknown_keys
            and not unsafe_key_paths
            and _text(receipt.get("receipt_status")) in {"ready_for_public_sync", "reviewed_ready"}
        )
        receipt_rows.append({
            "bundle_id": bundle_id,
            "bundle_name": _text(receipt.get("bundle_name")),
            "public_receipt_schema_id": _text(receipt.get("public_receipt_schema_id")),
            "blocked_gate_count": len(gates),
            "expected_public_receipt_field_count": len(expected_keys),
            "provided_public_receipt_field_count": len(provided_keys),
            "filled_public_receipt_field_count": len(filled_keys),
            "missing_public_receipt_field_value_count": len(missing_keys),
            "unknown_public_receipt_field_count": len(unknown_keys),
            "missing_public_receipt_field_keys": missing_keys,
            "receipt_status": _text(receipt.get("receipt_status")) or "unknown",
            "receipt_ready": receipt_ready,
            "can_clear_gate_from_validation": False,
        })

    expected_count = sum(row["expected_public_receipt_field_count"] for row in receipt_rows)
    provided_count = sum(row["provided_public_receipt_field_count"] for row in receipt_rows)
    filled_count = sum(row["filled_public_receipt_field_count"] for row in receipt_rows)
    missing_count = sum(row["missing_public_receipt_field_value_count"] for row in receipt_rows)
    unknown_field_count = sum(row["unknown_public_receipt_field_count"] for row in receipt_rows)
    ready_count = sum(1 for row in receipt_rows if row["receipt_ready"])

    if payload.get("schema") != TEMPLATE_SCHEMA_VERSION:
        validation_status = "schema_mismatch"
    elif unknown_receipt_ids or unknown_field_keys or unsafe_key_paths:
        validation_status = "unsafe_or_invalid_receipt_shape"
    elif missing_count:
        validation_status = "missing_receipt_values"
    elif ready_count != len(receipt_rows):
        validation_status = "receipt_values_present_but_not_ready"
    else:
        validation_status = "ready_for_public_sync_review"

    return {
        **base,
        "source_template_schema": _text(payload.get("schema")),
        "source_template_generated_at": _text(payload.get("generated_at")),
        "source_contract_schema": _text(payload.get("source_contract_schema")),
        "source_contract_status": _text(payload.get("source_contract_status")),
        "source_placement_status": _text(payload.get("source_placement_status")),
        "validation_status": validation_status,
        "summary": {
            "receipt_count": len(receipt_rows),
            "matched_receipt_count": len(receipt_rows),
            "unknown_receipt_count": len(unknown_receipt_ids),
            "blocked_gate_count": len(blocked_gates),
            "expected_public_receipt_field_count": expected_count,
            "provided_public_receipt_field_count": provided_count,
            "filled_public_receipt_field_count": filled_count,
            "missing_public_receipt_field_value_count": missing_count,
            "unknown_public_receipt_field_count": unknown_field_count,
            "unsafe_key_count": len(unsafe_key_paths),
            "receipt_ready_count": ready_count,
            "can_clear_gate_from_validation_count": 0,
            "production_ready": False,
        },
        "unknown_receipt_ids": unknown_receipt_ids,
        "unknown_public_receipt_field_keys": sorted(unknown_field_keys),
        "unsafe_key_paths": unsafe_key_paths,
        "receipts": receipt_rows,
    }


def comparable(validation: dict) -> dict:
    result = dict(validation or {})
    result.pop("validated_at", None)
    result.pop("payload_path", None)
    return result


def render_markdown(result: dict) -> str:
    summary = result["summary"]
    lines = [
        "# Odoo Armenia Private Review Receipt Validation",
        "",
        f"Validated: `{result['validated_at']}`",
        f"Schema: `{result['schema']}`",
        f"Validation status: `{result['validation_status']}`",
        f"Payload hash: `{result['payload_hash']}`",
        f"Source contract status: `{result['source_contract_status'] or 'unknown'}`",
        f"Receipts: `{summary['matched_receipt_count']}` / `{summary['receipt_count']}`",
        f"Blocked gates represented: `{summary['blocked_gate_count']}`",
        f"Receipt fields filled: `{summary['filled_public_receipt_field_count']}` / `{summary['expected_public_receipt_field_count']}`",
        f"Missing receipt values: `{summary['missing_public_receipt_field_value_count']}`",
        f"Unknown receipt fields: `{summary['unknown_public_receipt_field_count']}`",
        f"Unsafe key paths: `{summary['unsafe_key_count']}`",
        f"Receipt-ready bundles: `{summary['receipt_ready_count']}`",
        f"Can clear gates from this validator: `{summary['can_clear_gate_from_validation_count']}`",
        "",
        "## Receipts",
        "",
        "| Bundle | Fields Filled | Missing Values | Unknown Fields | Receipt Status | Ready |",
        "| --- | ---: | ---: | ---: | --- | --- |",
    ]
    for receipt in result["receipts"]:
        lines.append(
            f"| {receipt['bundle_name']} | "
            f"`{receipt['filled_public_receipt_field_count']}` / "
            f"`{receipt['expected_public_receipt_field_count']}` | "
            f"`{receipt['missing_public_receipt_field_value_count']}` | "
            f"`{receipt['unknown_public_receipt_field_count']}` | "
            f"`{receipt['receipt_status']}` | "
            f"`{str(receipt['receipt_ready']).lower()}` |"
        )
    if result["unknown_public_receipt_field_keys"]:
        lines.extend(["", "## Unknown Public Receipt Field Keys", ""])
        lines.extend(f"- `{key}`" for key in result["unknown_public_receipt_field_keys"])
    if result["unsafe_key_paths"]:
        lines.extend(["", "## Unsafe Key Paths", ""])
        lines.extend(f"- `{key}`" for key in result["unsafe_key_paths"])
    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only validation.",
        "- Does not echo receipt values, private paths, file names, hashes, headers, rows, amounts, partner names, taxpayer identifiers, credentials, certificates, private keys, or approval bodies.",
        "- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-json", type=Path, default=DEFAULT_TEMPLATE_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    payload_text = args.receipt_json.read_text(encoding="utf-8")
    result = validate_payload(payload_text)
    result["payload_path"] = str(args.receipt_json)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(result)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
