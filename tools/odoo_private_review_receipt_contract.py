#!/usr/bin/env python3
"""Build the public receipt contract for private Odoo Armenia reviews.

The contract defines what the accountant, CPA/SRC, and Armosphera private
review receipts may publish back into public sync evidence. It is schema and
metadata only: it does not read private folders, validate private files, store
private paths, store evidence bodies, import data, approve anything, or clear
gates.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_private_review_receipt_contract.v1"
DEFAULT_PLACEMENT_JSON = Path("docs/odoo-armenia-private-evidence-placement-packet-latest.json")

COMMON_ALLOWED_PUBLIC_RECEIPT_FIELDS = (
    {
        "key": "receipt_schema",
        "label": "Receipt schema id",
        "reason": "Lets the public validator identify the private receipt contract without exposing private evidence.",
    },
    {
        "key": "bundle_id",
        "label": "Evidence bundle id",
        "reason": "Links the receipt to the public blocked-gate bundle.",
    },
    {
        "key": "receipt_status",
        "label": "Aggregate private review status",
        "reason": "Reports pending, reviewed, rejected, or ready states without evidence bodies.",
    },
    {
        "key": "private_review_completed",
        "label": "Private review completion flag",
        "reason": "Shows whether a reviewer completed the private checklist.",
    },
    {
        "key": "reviewed_evidence_slot_count",
        "label": "Reviewed evidence slot count",
        "reason": "Counts reviewed slots without listing files, rows, or approvals.",
    },
    {
        "key": "missing_evidence_slot_count",
        "label": "Missing evidence slot count",
        "reason": "Keeps remaining gaps visible without storing private details.",
    },
    {
        "key": "approval_phrase_matched",
        "label": "Approval phrase matched flag",
        "reason": "Confirms the required private approval phrase matched without storing a signature.",
    },
    {
        "key": "reviewer_role_code",
        "label": "Reviewer role code",
        "reason": "Allows accountant, CPA/SRC, or operator role classification without storing names.",
    },
    {
        "key": "review_date_present",
        "label": "Review date present flag",
        "reason": "Confirms dated review evidence exists without publishing the date if it is private.",
    },
    {
        "key": "public_output_references",
        "label": "Safe public output references",
        "reason": "Points to regenerated public aggregate artifacts only.",
    },
    {
        "key": "odoo_review_surface_references",
        "label": "Odoo review surface references",
        "reason": "Links the review to Odoo menus or review records without private payloads.",
    },
    {
        "key": "safety_flags_confirmed",
        "label": "No-private-data safety confirmation",
        "reason": "Confirms the receipt avoided forbidden fields.",
    },
)

BUNDLE_ALLOWED_PUBLIC_RECEIPT_FIELDS = {
    "accountant_chart_approval_bundle": (
        {
            "key": "accountant_approval_recorded",
            "label": "Accountant approval recorded privately",
            "reason": "Confirms approval evidence exists outside public git.",
        },
        {
            "key": "chart_source_reviewed",
            "label": "Chart source reviewed",
            "reason": "Confirms the chart source was reviewed without publishing the source file.",
        },
        {
            "key": "source_checksum_recorded_privately",
            "label": "Source checksum recorded privately",
            "reason": "Confirms integrity evidence exists without exposing a private hash publicly.",
        },
        {
            "key": "non_production_chart_load_proof_passed",
            "label": "Non-production chart-load proof passed",
            "reason": "Links approval to a safe proof before any production replacement.",
        },
        {
            "key": "account_template_count",
            "label": "Reviewed account-template count",
            "reason": "Publishes aggregate chart coverage only.",
        },
        {
            "key": "tax_template_count",
            "label": "Reviewed tax-template count",
            "reason": "Publishes aggregate tax coverage only.",
        },
        {
            "key": "missing_required_code_count",
            "label": "Missing required chart code count",
            "reason": "Keeps chart gaps visible without publishing private source rows.",
        },
        {
            "key": "rollback_confirmed",
            "label": "Rollback confirmed",
            "reason": "Confirms the non-production proof did not leave accounting mutations behind.",
        },
    ),
    "cpa_src_tax_and_e_invoice_approval_bundle": (
        {
            "key": "cpa_src_review_recorded",
            "label": "CPA/SRC review recorded privately",
            "reason": "Confirms regulated review evidence exists outside public git.",
        },
        {
            "key": "tax_mapping_review_status",
            "label": "Tax mapping review status",
            "reason": "Publishes only the aggregate mapping review outcome.",
        },
        {
            "key": "required_mapping_count",
            "label": "Required tax mapping count",
            "reason": "Keeps review coverage measurable.",
        },
        {
            "key": "approved_mapping_count",
            "label": "Approved tax mapping count",
            "reason": "Reports approval coverage without storing approval bodies.",
        },
        {
            "key": "einvoice_schema_scope_reviewed",
            "label": "E-invoice schema scope reviewed",
            "reason": "Confirms schema scope review without publishing private contracts.",
        },
        {
            "key": "taxservice_scope_reviewed",
            "label": "Tax Service scope reviewed",
            "reason": "Confirms sandbox/live scope review without enabling calls.",
        },
        {
            "key": "credential_custody_reviewed",
            "label": "Credential custody reviewed",
            "reason": "Confirms custody policy review without storing credentials.",
        },
        {
            "key": "certificate_custody_reviewed",
            "label": "Certificate custody reviewed",
            "reason": "Confirms certificate policy review without storing certificates or keys.",
        },
        {
            "key": "hayhashvapah_contract_review_status",
            "label": "HayHashvapah contract review status",
            "reason": "Reports reviewed, blocked, or approved contract state without source bodies.",
        },
    ),
    "armosphera_current_tb_gl_bundle": (
        {
            "key": "trial_balance_present",
            "label": "Trial balance export present privately",
            "reason": "Confirms the TB file exists without publishing its path or name.",
        },
        {
            "key": "general_ledger_present",
            "label": "General ledger export present privately",
            "reason": "Confirms the GL file exists without publishing its path or name.",
        },
        {
            "key": "closed_period_present",
            "label": "Closed period present flag",
            "reason": "Confirms the private receipt ties both files to a closed period.",
        },
        {
            "key": "tb_header_ready",
            "label": "Trial balance header ready",
            "reason": "Publishes parser readiness without storing headers.",
        },
        {
            "key": "gl_header_ready",
            "label": "General ledger header ready",
            "reason": "Publishes parser readiness without storing headers.",
        },
        {
            "key": "tb_reviewed_row_count",
            "label": "Reviewed TB row count",
            "reason": "Publishes aggregate row count only, with no row values.",
        },
        {
            "key": "gl_reviewed_row_count",
            "label": "Reviewed GL row count",
            "reason": "Publishes aggregate row count only, with no row values.",
        },
        {
            "key": "private_preflight_status",
            "label": "Private preflight status",
            "reason": "Shows whether private preflight passed without exposing source data.",
        },
        {
            "key": "odoo_pair_preflight_status",
            "label": "Odoo pair-preflight status",
            "reason": "Shows whether Odoo aggregate review accepted the pair.",
        },
        {
            "key": "draft_import_review_batch_count",
            "label": "Draft import review batch count",
            "reason": "Reports aggregate draft review batches without publishing lines or amounts.",
        },
    ),
}

FORBIDDEN_PUBLIC_RECEIPT_FIELDS = (
    "private file paths",
    "private file names",
    "private hashes or checksums",
    "signed approval bodies",
    "reviewer personal names",
    "licence document bodies",
    "private contract bodies",
    "source row values",
    "source headers",
    "sample row values",
    "amount totals",
    "partner names",
    "taxpayer identifiers from private exports",
    "bank account numbers",
    "credentials",
    "certificates",
    "private keys",
    "API tokens",
    "Tax Service session data",
    "AI prompts or completions containing private evidence",
)

RECEIPT_LIFECYCLE = (
    "Collect the evidence only inside the private drop zone for the bundle.",
    "Run the private review or preflight flow outside public git.",
    "Create a private receipt using this contract and keep the full receipt private if it contains sensitive context.",
    "Publish only the allowed aggregate fields into public Odoo/sync evidence.",
    "Regenerate the public blocker, goal, objective, and cutover packets after the normal Odoo gates change.",
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _allowed_fields(bundle_id: str) -> list[dict]:
    return list(COMMON_ALLOWED_PUBLIC_RECEIPT_FIELDS) + list(BUNDLE_ALLOWED_PUBLIC_RECEIPT_FIELDS.get(bundle_id, ()))


def build_contract(placement_packet: dict) -> dict:
    contracts = []
    blocked_gates = set()
    for placement in placement_packet.get("placements") or []:
        bundle_id = str(placement.get("bundle_id") or "")
        gates = list(placement.get("blocked_gates") or [])
        blocked_gates.update(gates)
        required_items = [
            {
                "key": item.get("key", ""),
                "label": item.get("label", ""),
            }
            for item in placement.get("required_evidence_items") or []
        ]
        contracts.append({
            "bundle_id": bundle_id,
            "bundle_name": placement.get("bundle_name", ""),
            "phase": placement.get("phase", ""),
            "public_receipt_schema_id": f"odoo_armenia_private_review_receipt.{bundle_id}.v1",
            "private_evidence_location_template": placement.get("private_evidence_location_template", ""),
            "private_receipt_output_template": (
                f"{placement.get('private_evidence_location_template', '').rstrip('/')}/private-review-receipt.json"
            ),
            "safe_public_output": placement.get("safe_public_output", ""),
            "blocked_gates": gates,
            "required_evidence_items": required_items,
            "required_evidence_slot_count": int(placement.get("evidence_slot_count") or len(required_items)),
            "approval_phrase_required": bool(placement.get("approval_phrase_required")),
            "regulated_approval_required": bool(placement.get("regulated_approval_required")),
            "private_data_required": bool(placement.get("private_data_required")),
            "allowed_public_receipt_fields": _allowed_fields(bundle_id),
            "forbidden_public_receipt_fields": list(FORBIDDEN_PUBLIC_RECEIPT_FIELDS),
            "public_refresh_commands": list(placement.get("public_refresh_commands") or []),
            "odoo_surfaces": list(placement.get("odoo_surfaces") or []),
            "expected_public_outputs": list(placement.get("expected_public_outputs") or []),
            "receipt_lifecycle": list(RECEIPT_LIFECYCLE),
            "receipt_ready_now": False,
            "can_clear_gate_from_contract": False,
        })

    source_status = placement_packet.get("placement_status", "")
    contract_status = "ready_for_private_receipt_authoring"
    if source_status not in {"ready_for_private_evidence_collection", "private_review_ready_bundles_present"}:
        contract_status = "placement_not_ready"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": _now(),
        "source_placement_generated_at": placement_packet.get("generated_at", ""),
        "source_placement_status": source_status,
        "contract_status": contract_status,
        "summary": {
            "contract_count": len(contracts),
            "bundle_count": len(contracts),
            "blocked_gate_count": len(blocked_gates),
            "required_evidence_slot_count": sum(contract["required_evidence_slot_count"] for contract in contracts),
            "approval_phrase_required_count": sum(1 for contract in contracts if contract["approval_phrase_required"]),
            "regulated_bundle_count": sum(1 for contract in contracts if contract["regulated_approval_required"]),
            "private_data_bundle_count": sum(1 for contract in contracts if contract["private_data_required"]),
            "allowed_public_receipt_field_count": sum(len(contract["allowed_public_receipt_fields"]) for contract in contracts),
            "forbidden_public_receipt_field_count": len(FORBIDDEN_PUBLIC_RECEIPT_FIELDS),
            "receipt_lifecycle_step_count": len(RECEIPT_LIFECYCLE),
            "public_refresh_command_count": sum(len(contract["public_refresh_commands"]) for contract in contracts),
            "odoo_surface_count": sum(len(contract["odoo_surfaces"]) for contract in contracts),
            "expected_public_output_count": sum(len(contract["expected_public_outputs"]) for contract in contracts),
            "receipt_ready_count": 0,
            "can_clear_gate_from_contract_count": 0,
            "production_ready": False,
        },
        "blocked_gates": sorted(blocked_gates),
        "contracts": contracts,
        "forbidden_public_receipt_fields": list(FORBIDDEN_PUBLIC_RECEIPT_FIELDS),
        "receipt_lifecycle": list(RECEIPT_LIFECYCLE),
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "metadata_only": True,
            "public_contract_only": True,
            "receipt_schema_only": True,
            "uses_private_location_templates_only": True,
            "creates_directories": False,
            "creates_files": False,
            "reads_private_files": False,
            "lists_private_file_names": False,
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


def comparable(contract: dict) -> dict:
    result = dict(contract or {})
    result.pop("generated_at", None)
    result.pop("source_placement_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(contract: dict) -> str:
    summary = contract["summary"]
    lines = [
        "# Odoo Armenia Private Review Receipt Contract",
        "",
        f"Generated: `{contract['generated_at']}`",
        f"Schema: `{contract['schema']}`",
        f"Source placement status: `{contract['source_placement_status']}`",
        f"Contract status: `{contract['contract_status']}`",
        f"Contracts: `{summary['contract_count']}`",
        f"Blocked gates represented: `{summary['blocked_gate_count']}`",
        f"Required evidence slots: `{summary['required_evidence_slot_count']}`",
        f"Allowed public receipt fields: `{summary['allowed_public_receipt_field_count']}`",
        f"Forbidden public receipt fields: `{summary['forbidden_public_receipt_field_count']}`",
        f"Receipt lifecycle steps: `{summary['receipt_lifecycle_step_count']}`",
        f"Can clear gates from contract: `{summary['can_clear_gate_from_contract_count']}`",
        "",
        "## Contract Matrix",
        "",
        "| Bundle | Receipt Schema | Required Slots | Allowed Public Fields | Gates | Receipt Ready Now |",
        "| --- | --- | ---: | ---: | ---: | --- |",
    ]
    for row in contract["contracts"]:
        lines.append(
            f"| {md_escape(row['bundle_name'])} | "
            f"`{md_escape(row['public_receipt_schema_id'])}` | "
            f"`{row['required_evidence_slot_count']}` | "
            f"`{len(row['allowed_public_receipt_fields'])}` | "
            f"`{len(row['blocked_gates'])}` | "
            f"`{str(row['receipt_ready_now']).lower()}` |"
        )
    lines.extend([
        "",
        "## Bundle Receipt Fields",
        "",
    ])
    for row in contract["contracts"]:
        lines.extend([
            f"### {row['bundle_name']}",
            "",
            f"- Private location template: `{row['private_evidence_location_template']}`",
            f"- Private receipt output template: `{row['private_receipt_output_template']}`",
            f"- Safe public output: `{row['safe_public_output']}`",
            "- Allowed public receipt fields:",
        ])
        for field in row["allowed_public_receipt_fields"]:
            lines.append(f"  - `{field['key']}`: {field['label']}")
        lines.append("- Required evidence item keys:")
        for item in row["required_evidence_items"]:
            lines.append(f"  - `{item['key']}`: {item['label']}")
        lines.append("")
    lines.extend([
        "## Forbidden Public Receipt Fields",
        "",
    ])
    for field in contract["forbidden_public_receipt_fields"]:
        lines.append(f"- {field}")
    lines.extend([
        "",
        "## Receipt Lifecycle",
        "",
    ])
    for step in contract["receipt_lifecycle"]:
        lines.append(f"- {step}")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Public contract only; this is not a private evidence validator.",
        "- Does not read private folders, list private file names, store filled evidence, store private paths or hashes, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--placement-json", type=Path, default=DEFAULT_PLACEMENT_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    contract = build_contract(read_json(args.placement_json))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(contract)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
