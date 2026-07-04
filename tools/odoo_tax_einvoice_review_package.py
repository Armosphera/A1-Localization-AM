#!/usr/bin/env python3
"""Build a no-filing tax/e-invoice review package for Odoo Armenia.

The package consolidates the CPA/SRC review posture for the Armenia tax return
mapping candidates, audit-only tax returns, and local e-invoice generator. It
reads local XML plus generated sync/answer metadata. It does not approve tax
mappings, implement account reports, unblock returns, sign/upload/submit
e-invoices, call external services, post journals, or mutate Odoo records.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_tax_einvoice_review_package.v1"
TAX_MAPPING_XML = "custom-addons/l10n_am/data/tax_report_mappings.xml"
SYNC_CHECK_JSON = "docs/odoo-armenia-sync-check-latest.json"
TAX_EINVOICE_PACKET_JSON = "docs/odoo-armenia-tax-einvoice-answer-packet-latest.json"
TAX_EINVOICE_VALIDATION_JSON = "docs/odoo-armenia-tax-einvoice-answer-validation-latest.json"

PRODUCTION_BLOCKERS = (
    "cpa_tax_mapping_approval_missing",
    "current_tax_law_reference_review_missing",
    "native_account_report_implementation_missing",
    "src_einvoice_schema_review_missing",
    "einvoice_provider_contract_missing",
    "official_filing_and_submission_approval_missing",
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local evidence files.
        return {"exists": True, "error": str(exc), "data": {}}


def xml_text(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return (field.text or "").strip() if field is not None and field.text else ""


def xml_bool(record: ET.Element, name: str, default: bool = False) -> bool:
    field = record.find(f"./field[@name='{name}']")
    if field is None:
        return default
    value = (field.text or field.attrib.get("eval") or "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes"}


def load_mapping_rows(root: Path) -> list[dict]:
    tree = ET.parse(root / TAX_MAPPING_XML)
    rows = []
    for record in tree.findall(".//record[@model='l10n_am.tax.report.mapping']"):
        rows.append({
            "xml_id": record.attrib.get("id", ""),
            "sequence": int(xml_text(record, "sequence") or 0),
            "report_kind": xml_text(record, "report_kind"),
            "report_code": xml_text(record, "report_code"),
            "box_code": xml_text(record, "box_code"),
            "box_name": xml_text(record, "box_name"),
            "metric_kind": xml_text(record, "metric_kind"),
            "mapping_basis": xml_text(record, "mapping_basis"),
            "mapped_tax_template_ids": xml_text(record, "mapped_tax_template_ids"),
            "mapped_account_codes": xml_text(record, "mapped_account_codes"),
            "legal_source_domain": xml_text(record, "legal_source_domain"),
            "legal_source_reference": xml_text(record, "legal_source_reference"),
            "review_status": xml_text(record, "review_status") or "needs_cpa_review",
            "implementation_state": xml_text(record, "implementation_state") or "metadata_only",
            "required_for_certification": xml_bool(record, "required_for_certification", True),
            "blocks_production": xml_bool(record, "blocks_production", True),
            "ready_for_cpa_review": True,
            "approved_for_production": False,
        })
    return sorted(rows, key=lambda row: (row["report_kind"], row["sequence"], row["box_code"]))


def runtime(sync_check: dict, key: str) -> dict:
    return (sync_check.get("runtime") or {}).get(key) or {}


def build_package(root: Path, sync_check: dict | None = None) -> dict:
    rows = load_mapping_rows(root)
    sync_loaded = {"exists": True, "error": "", "data": sync_check} if sync_check is not None else read_json(root / SYNC_CHECK_JSON)
    sync = sync_loaded.get("data") or {}
    packet_loaded = read_json(root / TAX_EINVOICE_PACKET_JSON)
    validation_loaded = read_json(root / TAX_EINVOICE_VALIDATION_JSON)
    packet = packet_loaded.get("data") or {}
    validation = validation_loaded.get("data") or {}
    tax_runtime = runtime(sync, "tax_report_mappings")
    tax_return_runtime = runtime(sync, "tax_return_module")
    einvoice_runtime = runtime(sync, "einvoice_module")
    report_kind_counts = Counter(row["report_kind"] for row in rows)
    legal_source_counts = Counter(row["legal_source_domain"] for row in rows)
    mapping_basis_counts = Counter(row["mapping_basis"] for row in rows)
    metadata_only_rows = [row for row in rows if row["implementation_state"] == "metadata_only"]
    needs_review_rows = [
        row for row in rows
        if row["review_status"] == "needs_cpa_review" and row["blocks_production"]
    ]
    approved_rows = [row for row in rows if row["review_status"] == "approved"]
    account_report_rows = [row for row in rows if row["implementation_state"] == "account_report_implemented"]
    with_tax_template_ids = [row for row in rows if row["mapped_tax_template_ids"]]
    with_account_codes = [row for row in rows if row["mapped_account_codes"]]

    tax_return_audit_only = (
        int(tax_return_runtime.get("return_models") or 0) >= 1
        and int(tax_return_runtime.get("return_line_models") or 0) >= 1
        and int(tax_return_runtime.get("safety_fields") or 0) >= 3
        and int(tax_return_runtime.get("filed_state_options") or 0) == 0
        and int(tax_return_runtime.get("unblocked_return_rows") or 0) == 0
        and int(tax_return_runtime.get("filing_attempted_rows") or 0) == 0
    )
    einvoice_local_only = (
        int(einvoice_runtime.get("document_models") or 0) >= 1
        and int(einvoice_runtime.get("document_line_models") or 0) >= 1
        and int(einvoice_runtime.get("ubl_generator_models") or 0) >= 1
        and int(einvoice_runtime.get("safety_fields") or 0) >= 6
        and int(einvoice_runtime.get("unblocked_document_rows") or 0) == 0
        and int(einvoice_runtime.get("src_submission_attempted_rows") or 0) == 0
        and int(einvoice_runtime.get("pki_signing_attempted_rows") or 0) == 0
        and int(einvoice_runtime.get("provider_upload_attempted_rows") or 0) == 0
    )
    gates = {
        "mapping_seed_file_present": "pass" if (root / TAX_MAPPING_XML).exists() else "fail",
        "mapping_rows_present": "pass" if len(rows) >= 11 else "fail",
        "mapping_report_kind_coverage": (
            "pass"
            if report_kind_counts.get("vat", 0) >= 6
            and report_kind_counts.get("profit_tax", 0) >= 4
            and report_kind_counts.get("employee_income_tax", 0) >= 1
            else "fail"
        ),
        "mapping_metadata_only": "pass" if len(metadata_only_rows) == len(rows) else "fail",
        "mapping_requires_cpa_review": "pass" if len(needs_review_rows) == len(rows) else "fail",
        "no_approved_tax_mappings": "pass" if not approved_rows else "fail",
        "no_account_report_implementation": "pass" if not account_report_rows else "fail",
        "mapping_references_present": (
            "pass" if len(with_tax_template_ids) >= 6 and len(with_account_codes) >= 10 else "fail"
        ),
        "tax_return_audit_only": "pass" if tax_return_audit_only else "fail",
        "einvoice_local_only": "pass" if einvoice_local_only else "fail",
        "answer_packet_present": (
            "pass"
            if packet_loaded["exists"] and not packet_loaded["error"]
            and int(packet.get("answer_key_count") or 0) == 9
            else "fail"
        ),
        "answer_validation_missing_answers": (
            "pass"
            if validation_loaded["exists"] and not validation_loaded["error"]
            and validation.get("validation_status") == "missing_answers"
            and int(validation.get("answered_key_count") or 0) == 0
            and int(validation.get("tax_mapping_answered_key_count") or 0) == 0
            and int(validation.get("src_review_answered_key_count") or 0) == 0
            else "fail"
        ),
        "submission_stays_blocked": (
            "pass"
            if tax_return_audit_only
            and einvoice_local_only
            and not bool(validation.get("ready_for_production_use"))
            else "fail"
        ),
    }
    review_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": "blocked_pending_cpa_src_review",
        "source_files": {
            "tax_mapping_xml": str(root / TAX_MAPPING_XML),
            "sync_check_json": str(root / SYNC_CHECK_JSON),
            "tax_einvoice_packet_json": str(root / TAX_EINVOICE_PACKET_JSON),
            "tax_einvoice_validation_json": str(root / TAX_EINVOICE_VALIDATION_JSON),
        },
        "summary": {
            "mapping_count": len(rows),
            "active_mapping_count": int(tax_runtime.get("active") or len(rows)),
            "vat_mapping_count": report_kind_counts.get("vat", 0),
            "profit_tax_mapping_count": report_kind_counts.get("profit_tax", 0),
            "employee_income_tax_mapping_count": report_kind_counts.get("employee_income_tax", 0),
            "metadata_only_mapping_count": len(metadata_only_rows),
            "needs_cpa_review_count": len(needs_review_rows),
            "approved_mapping_count": len(approved_rows),
            "account_report_implemented_count": len(account_report_rows),
            "mapping_with_tax_template_id_count": len(with_tax_template_ids),
            "mapping_with_account_code_count": len(with_account_codes),
            "legal_source_domain_counts": dict(sorted(legal_source_counts.items())),
            "mapping_basis_counts": dict(sorted(mapping_basis_counts.items())),
            "tax_return_audit_only_ready": bool(tax_return_audit_only),
            "tax_return_model_count": int(tax_return_runtime.get("return_models") or 0),
            "tax_return_line_model_count": int(tax_return_runtime.get("return_line_models") or 0),
            "tax_return_safety_field_count": int(tax_return_runtime.get("safety_fields") or 0),
            "tax_return_filed_state_option_count": int(tax_return_runtime.get("filed_state_options") or 0),
            "tax_return_unblocked_row_count": int(tax_return_runtime.get("unblocked_return_rows") or 0),
            "tax_return_filing_attempted_count": int(tax_return_runtime.get("filing_attempted_rows") or 0),
            "tax_return_report_action_count": int(tax_return_runtime.get("report_actions") or 0),
            "tax_return_report_template_count": int(tax_return_runtime.get("report_templates") or 0),
            "einvoice_local_only_ready": bool(einvoice_local_only),
            "einvoice_document_model_count": int(einvoice_runtime.get("document_models") or 0),
            "einvoice_line_model_count": int(einvoice_runtime.get("document_line_models") or 0),
            "einvoice_ubl_model_count": int(einvoice_runtime.get("ubl_generator_models") or 0),
            "einvoice_safety_field_count": int(einvoice_runtime.get("safety_fields") or 0),
            "einvoice_unblocked_document_count": int(einvoice_runtime.get("unblocked_document_rows") or 0),
            "einvoice_src_attempted_count": int(einvoice_runtime.get("src_submission_attempted_rows") or 0),
            "einvoice_pki_attempted_count": int(einvoice_runtime.get("pki_signing_attempted_rows") or 0),
            "einvoice_provider_upload_attempted_count": int(einvoice_runtime.get("provider_upload_attempted_rows") or 0),
            "answer_key_count": int(packet.get("answer_key_count") or 0),
            "validation_status": validation.get("validation_status", ""),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
            "tax_mapping_answered_key_count": int(validation.get("tax_mapping_answered_key_count") or 0),
            "tax_mapping_required_key_count": int(validation.get("tax_mapping_required_key_count") or 0),
            "src_review_answered_key_count": int(validation.get("src_review_answered_key_count") or 0),
            "src_review_required_key_count": int(validation.get("src_review_required_key_count") or 0),
            "ready_for_cpa_src_review": bool(validation.get("ready_for_cpa_src_review")),
            "ready_for_tax_mapping_approval_review": bool(
                validation.get("ready_for_tax_mapping_approval_review")
            ),
            "ready_for_src_einvoice_review": bool(validation.get("ready_for_src_einvoice_review")),
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
        },
        "tax_mapping_rows": rows,
        "review_scope": {
            "recommended_default": "keep_tax_and_einvoice_audit_only_until_cpa_src_review",
            "next_answer_packet": TAX_EINVOICE_PACKET_JSON,
            "next_actions": [
                "confirm CPA/legal reviewer",
                "approve or revise the 11 tax mapping rows",
                "confirm current legal/SRC source references",
                "decide whether and when native Odoo account.report records may be implemented",
                "review SRC e-invoice schema/provider contract before any signing or submission",
            ],
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_odoo": False,
            "database_mutation": False,
            "creates_odoo_records": False,
            "approves_tax_mappings": False,
            "implements_account_reports": False,
            "unblocks_tax_returns": False,
            "files_tax_returns": False,
            "generates_official_einvoice": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
            "stores_credentials": False,
            "stores_filled_answer_bodies": False,
            "mutates_accounting_records": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    lines = [
        "# Odoo Armenia Tax/E-Invoice Review Package",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Mapping rows: `{summary['mapping_count']}`",
        f"- VAT / profit tax / employee withholding rows: `{summary['vat_mapping_count']}` / `{summary['profit_tax_mapping_count']}` / `{summary['employee_income_tax_mapping_count']}`",
        f"- Metadata-only mappings: `{summary['metadata_only_mapping_count']}` / `{summary['mapping_count']}`",
        f"- Needs CPA review: `{summary['needs_cpa_review_count']}` / `{summary['mapping_count']}`",
        f"- Approved mappings: `{summary['approved_mapping_count']}`",
        f"- Native account reports implemented: `{summary['account_report_implemented_count']}`",
        f"- Tax return audit-only ready: `{str(summary['tax_return_audit_only_ready']).lower()}`",
        f"- E-invoice local-only ready: `{str(summary['einvoice_local_only_ready']).lower()}`",
        f"- Tax/e-invoice answers: `{summary['answered_key_count']}` / `{summary['expected_answer_key_count']}`",
        f"- Tax mapping answers: `{summary['tax_mapping_answered_key_count']}` / `{summary['tax_mapping_required_key_count']}`",
        f"- SRC review answers: `{summary['src_review_answered_key_count']}` / `{summary['src_review_required_key_count']}`",
        "",
        "## Mapping Rows",
        "",
        "| XML ID | Report | Box | Basis | Legal Source | Status | Implementation |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in package["tax_mapping_rows"]:
        lines.append(
            f"| `{row['xml_id']}` | `{row['report_kind']}` | `{row['box_code']}` | "
            f"`{row['mapping_basis']}` | `{row['legal_source_domain']}` | "
            f"`{row['review_status']}` | `{row['implementation_state']}` |"
        )
    lines.extend([
        "",
        "## Production Blockers",
        "",
    ])
    lines.extend(f"- `{blocker}`" for blocker in package["production_blockers"])
    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for name, status in sorted(package["gates"].items()):
        lines.append(f"| `{name}` | `{status}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only local seed files plus generated metadata evidence.",
        "- Does not connect to Odoo or mutate the database.",
        "- Does not approve mappings, implement account reports, unblock tax returns, or file returns.",
        "- Does not sign, upload, or submit e-invoices.",
        "- Does not call external services or AI models, store credentials, post journals, or mutate accounting records.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--sync-check", type=Path, default=Path(SYNC_CHECK_JSON))
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    sync_path = args.sync_check if args.sync_check.is_absolute() else root / args.sync_check
    sync_loaded = read_json(sync_path)
    package = build_package(root, sync_loaded.get("data") if sync_loaded["exists"] and not sync_loaded["error"] else None)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(package)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
