#!/usr/bin/env python3
"""Prepare an aggregate Armosphera private-review receipt from preflight JSON.

This bridge turns the private Armosphera TB/GL preflight receipt into the
allowed public receipt-template shape for the Armosphera evidence bundle. It is
fail-closed: a passed private preflight alone is not enough to mark the receipt
ready. Ready status requires explicit operator flags for private review
completion, approval phrase match, review-date presence, Odoo pair preflight,
draft import-review batches, and safety confirmation.

The tool does not echo private file paths, file names, hashes, headers, row
values, amounts, partner names, credentials, approvals, or source rows.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from odoo_armosphera_private_export_preflight import (
    DATASET_OWNER,
    PRIVATE_EVIDENCE_LOCATION,
    SCHEMA_VERSION as PRIVATE_PREFLIGHT_SCHEMA_VERSION,
    SOURCE_FAMILY,
)
from odoo_private_review_receipt_template import SCHEMA_VERSION as RECEIPT_TEMPLATE_SCHEMA_VERSION


BRIDGE_SCHEMA_VERSION = "odoo_armenia_armosphera_private_preflight_receipt_bridge.v1"
BUNDLE_ID = "armosphera_current_tb_gl_bundle"
DEFAULT_PREFLIGHT_JSON = Path("docs/odoo-armenia-armosphera-private-export-preflight-latest.json")
DEFAULT_RECEIPT_TEMPLATE_JSON = Path("docs/odoo-armenia-private-review-receipt-template-latest.json")
DEFAULT_JSON_OUT = Path("docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json")
DEFAULT_MARKDOWN_OUT = Path("docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md")
PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE = (
    'python3 tools/odoo_armosphera_private_preflight_receipt_bridge.py --root "$ODOO_ARMENIA_ROOT" '
    '--preflight-json "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" '
    "--odoo-pair-preflight-status odoo_pair_preflight_ready "
    '--draft-import-review-batch-count "$DRAFT_IMPORT_REVIEW_BATCH_COUNT" '
    "--private-review-completed --approval-phrase-matched --review-date-present "
    "--safety-flags-confirmed "
    '--json-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.md"'
)
DEFAULT_PUBLIC_OUTPUT_REFERENCES = (
    "docs/odoo-armenia-armosphera-private-export-preflight-latest.json",
    "docs/odoo-armenia-private-review-receipt-validation-latest.json",
    "docs/odoo-armenia-sync-check-latest.json",
)
DEFAULT_ODOO_SURFACE_REFERENCES = (
    "External Finance > Private Export Receipts",
    "External Finance > Daily TB/GL Pair Readiness > Preflight TB/GL Pair",
    "External Finance > Private Export Receipts > Import TB/GL Pair for Review",
)
SAFE_PAIR_READY_STATUSES = {"odoo_pair_preflight_ready"}
UNSAFE_PREFLIGHT_SAFETY_FLAGS = (
    "stores_full_private_paths",
    "stores_source_rows",
    "renders_source_rows",
    "stores_row_values",
    "stores_numeric_totals",
    "stores_partner_names",
    "creates_odoo_records",
    "creates_source_intake",
    "creates_source_profile",
    "creates_mappings",
    "creates_import_runs",
    "creates_import_batches",
    "creates_import_lines",
    "imports_source_rows",
    "publishes_reports",
    "posts_journals",
    "calls_external_services",
    "calls_ai_models",
    "clears_external_freshness_gate",
    "production_ready",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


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


def _path_is_under(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _public_output_allowed(root: Path, preflight: dict, *output_paths: Path) -> bool:
    supplied_count = int((preflight.get("summary") or {}).get("supplied_file_count") or 0)
    if supplied_count <= 0:
        return True
    private_root = root / "private"
    return all(_path_is_under(output_path, private_root) for output_path in output_paths)


def _receipt_for_bundle(template: dict, bundle_id: str) -> dict:
    for receipt in template.get("receipts") or []:
        if receipt.get("bundle_id") == bundle_id:
            return receipt
    raise ValueError(f"Receipt template does not contain bundle {bundle_id!r}")


def _slot(preflight: dict, import_kind: str) -> dict:
    return ((preflight.get("private_export_slots") or {}).get(import_kind) or {})


def _slot_header_ready(slot: dict) -> bool:
    return bool((slot.get("header_preflight") or {}).get("full_statement_ready"))


def _slot_sample_ready(slot: dict) -> bool:
    sample = slot.get("sample_preflight") or {}
    return bool(sample.get("parse_ready") and sample.get("balance_ready"))


def _slot_data_row_count(slot: dict) -> int:
    return int((slot.get("sample_preflight") or {}).get("data_row_count") or 0)


def _unsafe_preflight_flags(preflight: dict) -> list[str]:
    safety = preflight.get("safety") or {}
    return sorted(flag for flag in UNSAFE_PREFLIGHT_SAFETY_FLAGS if bool(safety.get(flag)))


def _validate_inputs(preflight: dict, template: dict) -> None:
    if preflight.get("schema") != PRIVATE_PREFLIGHT_SCHEMA_VERSION:
        raise ValueError(f"Unsupported private preflight schema: {preflight.get('schema')}")
    if preflight.get("dataset_owner") != DATASET_OWNER:
        raise ValueError("Private preflight dataset owner does not match Armosphera LLC")
    if preflight.get("source_family") != SOURCE_FAMILY:
        raise ValueError("Private preflight source family does not match Armenian software")
    if preflight.get("private_evidence_location") != PRIVATE_EVIDENCE_LOCATION:
        raise ValueError("Private preflight evidence location is unexpected")
    if preflight.get("canonical_export_request_ready") is not True:
        raise ValueError("Canonical export request is not ready in the preflight packet")
    unsafe = _unsafe_preflight_flags(preflight)
    if unsafe:
        raise ValueError(f"Private preflight has unsafe safety flags: {', '.join(unsafe)}")
    if template.get("schema") != RECEIPT_TEMPLATE_SCHEMA_VERSION:
        raise ValueError(f"Unsupported receipt template schema: {template.get('schema')}")
    _receipt_for_bundle(template, BUNDLE_ID)


def _receipt_ready(values: dict) -> bool:
    required = (
        "receipt_schema",
        "bundle_id",
        "receipt_status",
        "private_review_completed",
        "reviewed_evidence_slot_count",
        "approval_phrase_matched",
        "reviewer_role_code",
        "review_date_present",
        "public_output_references",
        "odoo_review_surface_references",
        "safety_flags_confirmed",
        "trial_balance_present",
        "general_ledger_present",
        "closed_period_present",
        "tb_header_ready",
        "gl_header_ready",
        "tb_reviewed_row_count",
        "gl_reviewed_row_count",
        "private_preflight_status",
        "odoo_pair_preflight_status",
        "draft_import_review_batch_count",
    )
    return all(_value_present(values.get(key)) for key in required) and int(
        values.get("missing_evidence_slot_count") or 0
    ) == 0


def _filled_count(value_map: dict) -> int:
    return sum(1 for value in value_map.values() if _value_present(value))


def build_prepared_receipt(
    preflight: dict,
    template: dict,
    *,
    private_review_completed: bool = False,
    approval_phrase_matched: bool = False,
    review_date_present: bool = False,
    reviewer_role_code: str = "operator_private_tb_gl_review",
    odoo_pair_preflight_status: str = "waiting_for_odoo_pair_preflight",
    draft_import_review_batch_count: int = 0,
    safety_flags_confirmed: bool = False,
    public_output_references: list[str] | None = None,
    odoo_review_surface_references: list[str] | None = None,
) -> dict:
    _validate_inputs(preflight, template)
    prepared = copy.deepcopy(template)
    receipt = _receipt_for_bundle(prepared, BUNDLE_ID)
    allowed_keys = set(receipt.get("allowed_public_receipt_field_keys") or [])

    tb_slot = _slot(preflight, "trial_balance")
    gl_slot = _slot(preflight, "general_ledger")
    summary = preflight.get("summary") or {}
    private_preflight_ready = (
        preflight.get("preflight_status") == "private_exports_ready_for_guarded_import_review"
        and bool(summary.get("can_proceed_to_guarded_import_review"))
        and bool(tb_slot.get("supplied"))
        and bool(gl_slot.get("supplied"))
        and _slot_header_ready(tb_slot)
        and _slot_header_ready(gl_slot)
        and _slot_sample_ready(tb_slot)
        and _slot_sample_ready(gl_slot)
    )
    odoo_pair_ready = odoo_pair_preflight_status in SAFE_PAIR_READY_STATUSES
    draft_batches_ready = int(draft_import_review_batch_count or 0) > 0
    closed_period_present = bool(
        (preflight.get("period") or {}).get("period_start")
        and (preflight.get("period") or {}).get("period_end")
    )
    evidence_checks = (
        bool(tb_slot.get("supplied")),
        bool(gl_slot.get("supplied")),
        private_preflight_ready,
        odoo_pair_ready,
        draft_batches_ready and private_review_completed and approval_phrase_matched,
    )
    reviewed_evidence_slot_count = sum(1 for ready in evidence_checks if ready)
    missing_evidence_slot_count = len(evidence_checks) - reviewed_evidence_slot_count

    values = {
        "receipt_schema": receipt.get("public_receipt_schema_id", ""),
        "bundle_id": BUNDLE_ID,
        "receipt_status": "receipt_values_present_but_not_ready",
        "private_review_completed": bool(private_review_completed),
        "reviewed_evidence_slot_count": reviewed_evidence_slot_count,
        "missing_evidence_slot_count": missing_evidence_slot_count,
        "approval_phrase_matched": bool(approval_phrase_matched),
        "reviewer_role_code": reviewer_role_code.strip() or "operator_private_tb_gl_review",
        "review_date_present": bool(review_date_present),
        "public_output_references": list(public_output_references or DEFAULT_PUBLIC_OUTPUT_REFERENCES),
        "odoo_review_surface_references": list(odoo_review_surface_references or DEFAULT_ODOO_SURFACE_REFERENCES),
        "safety_flags_confirmed": bool(safety_flags_confirmed),
        "trial_balance_present": bool(tb_slot.get("supplied")),
        "general_ledger_present": bool(gl_slot.get("supplied")),
        "closed_period_present": closed_period_present,
        "tb_header_ready": _slot_header_ready(tb_slot),
        "gl_header_ready": _slot_header_ready(gl_slot),
        "tb_reviewed_row_count": _slot_data_row_count(tb_slot),
        "gl_reviewed_row_count": _slot_data_row_count(gl_slot),
        "private_preflight_status": preflight.get("preflight_status", ""),
        "odoo_pair_preflight_status": odoo_pair_preflight_status,
        "draft_import_review_batch_count": int(draft_import_review_batch_count or 0),
    }
    unknown = sorted(key for key in values if key not in allowed_keys)
    if unknown:
        raise ValueError(f"Bridge generated unknown receipt fields: {', '.join(unknown)}")
    if _receipt_ready(values):
        values["receipt_status"] = "ready_for_public_sync"
    receipt["public_receipt_values"] = values
    receipt["receipt_status"] = values["receipt_status"]
    receipt["receipt_ready"] = values["receipt_status"] == "ready_for_public_sync"
    receipt["can_clear_gate_from_template"] = False

    filled_total = sum(_filled_count(row.get("public_receipt_values") or {}) for row in prepared.get("receipts") or [])
    receipt_ready_count = sum(1 for row in prepared.get("receipts") or [] if row.get("receipt_ready"))
    expected_total = int((prepared.get("summary") or {}).get("allowed_public_receipt_field_count") or 0)
    prepared["generated_at"] = _now()
    prepared["template_status"] = (
        "armosphera_receipt_ready_for_public_sync_review"
        if receipt["receipt_ready"]
        else "armosphera_receipt_values_prepared_not_ready"
    )
    prepared["summary"].update({
        "blank_public_receipt_value_count": max(expected_total - filled_total, 0),
        "filled_public_receipt_value_count": filled_total,
        "receipt_ready_count": receipt_ready_count,
        "can_clear_gate_from_template_count": 0,
        "production_ready": False,
    })
    prepared["armosphera_preflight_receipt_bridge"] = {
        "bridge_schema": BRIDGE_SCHEMA_VERSION,
        "generated_at": prepared["generated_at"],
        "source_preflight_schema": preflight.get("schema", ""),
        "source_preflight_status": preflight.get("preflight_status", ""),
        "source_preflight_supplied_file_count": int(summary.get("supplied_file_count") or 0),
        "source_preflight_header_ready_count": int(summary.get("header_ready_count") or 0),
        "source_preflight_sample_ready_count": int(summary.get("sample_ready_count") or 0),
        "private_preflight_ready": private_preflight_ready,
        "odoo_pair_preflight_ready": odoo_pair_ready,
        "draft_import_review_batch_count": int(draft_import_review_batch_count or 0),
        "reviewed_evidence_slot_count": reviewed_evidence_slot_count,
        "missing_evidence_slot_count": missing_evidence_slot_count,
        "armosphera_receipt_status": receipt["receipt_status"],
        "armosphera_receipt_ready": bool(receipt["receipt_ready"]),
        "prepared_receipt_value_count": _filled_count(values),
        "command_template": PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE,
        "safety": {
            "aggregate_receipt_values_only": True,
            "does_not_copy_input_names": True,
            "does_not_copy_hashes": True,
            "does_not_copy_headers": True,
            "does_not_copy_rows": True,
            "does_not_copy_amount_values": True,
            "does_not_copy_counterparty_labels": True,
            "creates_odoo_records": False,
            "imports_files": False,
            "posts_journals": False,
            "publishes_reports": False,
            "clears_owner_gates": False,
            "calls_external_services": False,
            "calls_ai_models": False,
            "production_ready": False,
        },
    }
    prepared["safety"].update({
        "blank_template": False,
        "stores_filled_receipt_values": True,
        "creates_files": False,
        "reads_private_files": False,
        "lists_private_file_names": False,
        "stores_private_file_paths": False,
        "stores_private_file_names": False,
        "stores_private_hashes": False,
        "stores_source_headers": False,
        "stores_source_rows": False,
        "stores_amounts_or_totals": False,
        "stores_partner_names": False,
        "imports_files": False,
        "creates_odoo_records": False,
        "clears_owner_gates": False,
        "publishes_reports": False,
        "posts_journals": False,
        "calls_external_services": False,
        "calls_ai_models": False,
    })
    return prepared


def comparable(prepared: dict) -> dict:
    result = copy.deepcopy(prepared or {})
    result.pop("generated_at", None)
    result.pop("source_contract_generated_at", None)
    bridge = result.get("armosphera_preflight_receipt_bridge") or {}
    bridge.pop("generated_at", None)
    return result


def render_markdown(prepared: dict) -> str:
    bridge = prepared.get("armosphera_preflight_receipt_bridge") or {}
    summary = prepared.get("summary") or {}
    receipt = _receipt_for_bundle(prepared, BUNDLE_ID)
    lines = [
        "# Odoo Armenia Armosphera Private Preflight Receipt Bridge",
        "",
        f"Generated: `{prepared.get('generated_at')}`",
        f"Template schema: `{prepared.get('schema')}`",
        f"Bridge schema: `{bridge.get('bridge_schema')}`",
        f"Bridge status: `{prepared.get('template_status')}`",
        f"Source preflight status: `{bridge.get('source_preflight_status')}`",
        f"Armosphera receipt status: `{bridge.get('armosphera_receipt_status')}`",
        f"Armosphera receipt ready: `{str(bridge.get('armosphera_receipt_ready')).lower()}`",
        f"Filled receipt values: `{summary.get('filled_public_receipt_value_count')}` / `{summary.get('allowed_public_receipt_field_count')}`",
        f"Armosphera values prepared: `{bridge.get('prepared_receipt_value_count')}`",
        f"Reviewed evidence slots: `{bridge.get('reviewed_evidence_slot_count')}` / `5`",
        f"Missing evidence slots: `{bridge.get('missing_evidence_slot_count')}`",
        f"Private preflight ready: `{str(bridge.get('private_preflight_ready')).lower()}`",
        f"Odoo pair preflight ready: `{str(bridge.get('odoo_pair_preflight_ready')).lower()}`",
        f"Draft import-review batches: `{bridge.get('draft_import_review_batch_count')}`",
        "",
        "## Armosphera Receipt Row",
        "",
        "| Bundle | Fields | Status | Ready | Clearable |",
        "| --- | ---: | --- | --- | --- |",
        (
            f"| {receipt.get('bundle_name')} | "
            f"`{len(receipt.get('allowed_public_receipt_field_keys') or [])}` | "
            f"`{receipt.get('receipt_status')}` | "
            f"`{str(receipt.get('receipt_ready')).lower()}` | "
            f"`{str(receipt.get('can_clear_gate_from_template')).lower()}` |"
        ),
        "",
        "## Private Command Template",
        "",
        "```bash",
        bridge.get("command_template", PRIVATE_RECEIPT_BRIDGE_COMMAND_TEMPLATE),
        "```",
        "",
        "## Safety",
        "",
        "- Produces allowed aggregate receipt fields only.",
        "- Does not copy private file names, paths, hashes, headers, row values, amount values, partner names, credentials, certificates, keys, or approval bodies.",
        "- Does not import files, create Odoo records, clear owner gates, publish reports, post journals, call Tax Service, call external services, or call AI models.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--preflight-json", type=Path, default=DEFAULT_PREFLIGHT_JSON)
    parser.add_argument("--template-json", type=Path, default=DEFAULT_RECEIPT_TEMPLATE_JSON)
    parser.add_argument("--private-review-completed", action="store_true")
    parser.add_argument("--approval-phrase-matched", action="store_true")
    parser.add_argument("--review-date-present", action="store_true")
    parser.add_argument("--safety-flags-confirmed", action="store_true")
    parser.add_argument("--reviewer-role-code", default="operator_private_tb_gl_review")
    parser.add_argument(
        "--odoo-pair-preflight-status",
        choices=("waiting_for_odoo_pair_preflight", "odoo_pair_preflight_ready", "blocked_odoo_pair_preflight_failed"),
        default="waiting_for_odoo_pair_preflight",
    )
    parser.add_argument("--draft-import-review-batch-count", type=int, default=0)
    parser.add_argument("--public-output-reference", action="append", dest="public_output_references")
    parser.add_argument("--odoo-review-surface-reference", action="append", dest="odoo_review_surface_references")
    parser.add_argument("--allow-public-aggregate-output", action="store_true")
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument("--markdown-out", type=Path, default=DEFAULT_MARKDOWN_OUT)
    args = parser.parse_args()

    root = args.root.resolve()
    preflight = read_json(root / args.preflight_json)
    template = read_json(root / args.template_json)
    if args.draft_import_review_batch_count < 0:
        parser.error("--draft-import-review-batch-count cannot be negative")
    prepared = build_prepared_receipt(
        preflight,
        template,
        private_review_completed=args.private_review_completed,
        approval_phrase_matched=args.approval_phrase_matched,
        review_date_present=args.review_date_present,
        reviewer_role_code=args.reviewer_role_code,
        odoo_pair_preflight_status=args.odoo_pair_preflight_status,
        draft_import_review_batch_count=args.draft_import_review_batch_count,
        safety_flags_confirmed=args.safety_flags_confirmed,
        public_output_references=args.public_output_references,
        odoo_review_surface_references=args.odoo_review_surface_references,
    )
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    if (
        not args.allow_public_aggregate_output
        and not _public_output_allowed(root, preflight, json_out, markdown_out)
    ):
        print(
            "Refusing to write aggregate receipt values from a real private preflight outside private/. "
            "Use --json-out/--markdown-out under private/ or pass --allow-public-aggregate-output after review.",
            file=sys.stderr,
        )
        return 2
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(prepared)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
