#!/usr/bin/env python3
"""Generate a blank public receipt template for private Odoo Armenia reviews.

The template is derived from the private-review receipt contract. It gives the
operator one safe JSON shape for future aggregate receipt values, but all
receipt values are intentionally blank. It does not read private folders, store
private paths, store filled receipt values, import files, approve anything, or
clear gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_private_review_receipt_contract import SCHEMA_VERSION as CONTRACT_SCHEMA_VERSION


SCHEMA_VERSION = "odoo_armenia_private_review_receipt_template.v1"
DEFAULT_CONTRACT_JSON = Path("docs/odoo-armenia-private-review-receipt-contract-latest.json")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _blank_receipt_values(contract: dict) -> dict:
    return {
        field.get("key", ""): ""
        for field in contract.get("allowed_public_receipt_fields") or []
        if field.get("key")
    }


def build_template(contract: dict) -> dict:
    receipts = []
    blocked_gates = set()
    for contract_row in contract.get("contracts") or []:
        bundle_id = str(contract_row.get("bundle_id") or "")
        gates = list(contract_row.get("blocked_gates") or [])
        blocked_gates.update(gates)
        allowed_keys = [
            field.get("key", "")
            for field in contract_row.get("allowed_public_receipt_fields") or []
            if field.get("key")
        ]
        receipts.append({
            "bundle_id": bundle_id,
            "bundle_name": contract_row.get("bundle_name", ""),
            "public_receipt_schema_id": contract_row.get("public_receipt_schema_id", ""),
            "private_evidence_location_template": contract_row.get("private_evidence_location_template", ""),
            "private_receipt_output_template": contract_row.get("private_receipt_output_template", ""),
            "safe_public_output": contract_row.get("safe_public_output", ""),
            "blocked_gates": gates,
            "required_evidence_slot_count": int(contract_row.get("required_evidence_slot_count") or 0),
            "allowed_public_receipt_field_keys": allowed_keys,
            "public_receipt_values": _blank_receipt_values(contract_row),
            "forbidden_public_receipt_fields": list(contract_row.get("forbidden_public_receipt_fields") or []),
            "expected_public_outputs": list(contract_row.get("expected_public_outputs") or []),
            "receipt_status": "blank_waiting_for_private_review",
            "receipt_ready": False,
            "can_clear_gate_from_template": False,
        })

    allowed_field_count = sum(len(row["allowed_public_receipt_field_keys"]) for row in receipts)
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "source_contract_generated_at": contract.get("generated_at", ""),
        "source_contract_schema": contract.get("schema", ""),
        "source_contract_status": contract.get("contract_status", ""),
        "source_placement_status": contract.get("source_placement_status", ""),
        "template_status": "blank_template_waiting_for_private_receipts",
        "summary": {
            "receipt_count": len(receipts),
            "bundle_count": len(receipts),
            "blocked_gate_count": len(blocked_gates),
            "required_evidence_slot_count": sum(row["required_evidence_slot_count"] for row in receipts),
            "allowed_public_receipt_field_count": allowed_field_count,
            "blank_public_receipt_value_count": allowed_field_count,
            "filled_public_receipt_value_count": 0,
            "forbidden_public_receipt_field_count": len(contract.get("forbidden_public_receipt_fields") or []),
            "receipt_ready_count": 0,
            "can_clear_gate_from_template_count": 0,
            "production_ready": False,
        },
        "blocked_gates": sorted(blocked_gates),
        "receipts": receipts,
        "operator_instructions": [
            "Copy this template into the relevant private review flow only when aggregate receipt values exist.",
            "Fill only the keys listed under public_receipt_values; do not add private file names, paths, hashes, source rows, headers, amounts, partner names, credentials, certificates, keys, or approval bodies.",
            "Run the receipt validator before copying any aggregate receipt values into public Odoo/sync evidence.",
            "Keep the full private review evidence and any sensitive receipt context outside public git.",
        ],
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "metadata_only": True,
            "blank_template": True,
            "public_template_only": True,
            "uses_private_location_templates_only": True,
            "creates_directories": False,
            "creates_files": False,
            "reads_private_files": False,
            "lists_private_file_names": False,
            "stores_filled_receipt_values": False,
            "stores_filled_evidence": False,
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


def comparable(template: dict) -> dict:
    result = dict(template or {})
    result.pop("generated_at", None)
    result.pop("source_contract_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(template: dict) -> str:
    summary = template["summary"]
    lines = [
        "# Odoo Armenia Private Review Receipt Template",
        "",
        f"Generated: `{template['generated_at']}`",
        f"Schema: `{template['schema']}`",
        f"Source contract schema: `{template['source_contract_schema']}`",
        f"Source contract status: `{template['source_contract_status']}`",
        f"Template status: `{template['template_status']}`",
        f"Receipts: `{summary['receipt_count']}`",
        f"Blocked gates represented: `{summary['blocked_gate_count']}`",
        f"Allowed public receipt fields: `{summary['allowed_public_receipt_field_count']}`",
        f"Filled public receipt values: `{summary['filled_public_receipt_value_count']}`",
        f"Receipt-ready bundles: `{summary['receipt_ready_count']}`",
        f"Can clear gates from template: `{summary['can_clear_gate_from_template_count']}`",
        "",
        "## Receipt Templates",
        "",
        "| Bundle | Receipt Schema | Allowed Fields | Filled Values | Gates | Receipt Ready |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for receipt in template["receipts"]:
        filled_count = sum(1 for value in receipt["public_receipt_values"].values() if str(value).strip())
        lines.append(
            f"| {md_escape(receipt['bundle_name'])} | "
            f"`{md_escape(receipt['public_receipt_schema_id'])}` | "
            f"`{len(receipt['allowed_public_receipt_field_keys'])}` | "
            f"`{filled_count}` | "
            f"`{len(receipt['blocked_gates'])}` | "
            f"`{str(receipt['receipt_ready']).lower()}` |"
        )
    lines.extend([
        "",
        "## Allowed Field Keys",
        "",
    ])
    for receipt in template["receipts"]:
        lines.extend([
            f"### {receipt['bundle_name']}",
            "",
            f"- Private location template: `{receipt['private_evidence_location_template']}`",
            f"- Safe public output: `{receipt['safe_public_output']}`",
            "- Field keys:",
        ])
        for key in receipt["allowed_public_receipt_field_keys"]:
            lines.append(f"  - `{key}`")
        lines.append("")
    lines.extend([
        "## Safety",
        "",
        "- Blank public template only.",
        "- Stores no filled receipt values, private file paths, private file names, private hashes, source headers, source rows, amounts, partner names, credentials, certificates, private keys, or approval bodies.",
        "- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract-json", type=Path, default=DEFAULT_CONTRACT_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    contract = read_json(args.contract_json)
    if contract.get("schema") != CONTRACT_SCHEMA_VERSION:
        raise SystemExit(f"Unsupported contract schema: {contract.get('schema')}")
    template = build_template(contract)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(template)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
