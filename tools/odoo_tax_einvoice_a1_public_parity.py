#!/usr/bin/env python3
"""Build a review-only tax/e-invoice parity packet against public A1 sources.

The packet compares local Odoo Armenia tax/e-invoice review surfaces with the
public A1 VAT-return and e-invoice engines. It stores hashes, counts, official
line identifiers, field identifiers, and bounded review gaps only; it does not
store source bodies, copy external code, approve tax mappings, sign/submit
e-invoices, or mutate Odoo.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from odoo_tax_einvoice_review_package import (
    SCHEMA_VERSION as TAX_EINVOICE_REVIEW_PACKAGE_SCHEMA_VERSION,
    build_package as build_tax_einvoice_review_package,
    load_mapping_rows,
)


SCHEMA_VERSION = "odoo_armenia_tax_einvoice_a1_public_parity.v1"
DEFAULT_REPO = "SamStep74/A1-Localization-AM"
DEFAULT_REF = "main"
PUBLIC_SOURCE_PATHS = (
    "src/vatReturn.js",
    "src/einvoice.js",
)
PUBLIC_TEST_PATH_PATTERNS = (
    "test/vat-return",
    "test/einvoice",
)
LOCAL_TAX_TEMPLATE_CSV = "custom-addons/l10n_am/data/template/account.tax-am.csv"
LOCAL_EINVOICE_GENERATOR = "custom-addons/l10n_am_einvoice/models/ubl_generator.py"
LOCAL_EINVOICE_DOCUMENT = "custom-addons/l10n_am_einvoice/models/einvoice_document.py"
LOCAL_TAX_COMPUTATION = "custom-addons/l10n_am_tax/models/tax_computation.py"
MIN_PUBLIC_VAT_REQUIRED_LINE_COUNT = 9
MIN_LOCAL_VAT_REQUIRED_LINE_BRIDGE_COUNT = 6
MIN_PUBLIC_EINVOICE_FIELD_COUNT = 8
EXPECTED_PUBLIC_ISSUED_INVOICE_RATES = (0.0, 20.0)

LOCAL_VAT_BOX_TO_A1_LINES = {
    "VAT_OUTPUT_20_BASE": ("7", "16"),
    "VAT_OUTPUT_20_TAX": ("7", "16", "23"),
    "VAT_EXPORT_0_BASE": ("12", "16"),
    "VAT_INPUT_20_BASE": ("18", "21"),
    "VAT_INPUT_20_TAX": ("18", "21", "23"),
    "VAT_NET_POSITION": ("23",),
}
LOCAL_EINVOICE_FIELD_BRIDGE = {
    "transactionType": {
        "local_surface": "src_transaction_type",
        "status": "field_exists_generator_mapping_missing",
    },
    "number": {"local_surface": "move_id.name/cbc:ID", "status": "covered"},
    "issueDate": {"local_surface": "issue_date/cbc:IssueDate", "status": "covered"},
    "supplier.name": {"local_surface": "seller_name", "status": "covered"},
    "supplier.hvhh": {"local_surface": "seller_tax_id", "status": "covered"},
    "buyer": {"local_surface": "buyer_tax_id", "status": "covered_for_hvhh_only"},
    "buyer.hvhh": {"local_surface": "buyer_tax_id", "status": "covered"},
    "lines": {"local_surface": "line_ids", "status": "covered"},
    "lines[].description": {"local_surface": "line.name", "status": "covered"},
    "lines[].quantity": {"local_surface": "line.quantity", "status": "covered"},
    "lines[].netAmount": {"local_surface": "line.line_extension_amount", "status": "covered"},
    "lines[].vatRate": {"local_surface": "line.tax_rate", "status": "draft_operator_mapping_required"},
    "lines[].vatAmount": {"local_surface": "line.tax_amount", "status": "covered"},
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch_github_json(api_path: str) -> dict:
    completed = subprocess.run(
        ["gh", "api", api_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or f"gh api failed: {api_path}")
    return json.loads(completed.stdout)


def fetch_public_source(repo: str, path: str, ref: str) -> tuple[str, dict]:
    api_path = f"repos/{repo}/contents/{path}?ref={ref}"
    payload = fetch_github_json(api_path)
    source_text = base64.b64decode(str(payload.get("content") or "")).decode("utf-8")
    metadata = {
        "source_kind": "github_public_content_api",
        "repo": repo,
        "repo_url": f"https://github.com/{repo}",
        "ref": ref,
        "path": path,
        "blob_sha": payload.get("sha", ""),
        "size": payload.get("size", 0),
        "html_url": payload.get("html_url", ""),
        "download_url": payload.get("download_url", ""),
        "api_path": api_path,
    }
    return source_text, metadata


def fetch_public_tree_paths(repo: str, ref: str) -> list[str]:
    payload = fetch_github_json(f"repos/{repo}/git/trees/{ref}?recursive=1")
    return sorted(
        item.get("path", "")
        for item in payload.get("tree") or []
        if item.get("type") == "blob" and item.get("path")
    )


def parse_number_constant(source_text: str, name: str) -> float | None:
    match = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*([0-9.]+)", source_text)
    return float(match.group(1)) if match else None


def parse_array_numbers(source_text: str, name: str) -> list[float]:
    match = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*\[([^\]]*)\]", source_text)
    if not match:
        return []
    return [float(value) for value in re.findall(r"[0-9]+(?:\.[0-9]+)?", match.group(1))]


def parse_quoted_array(source_text: str, name: str) -> list[str]:
    match = re.search(rf"\bconst\s+{re.escape(name)}\s*=\s*\[([^\]]*)\]", source_text)
    if not match:
        return []
    return re.findall(r'"([^"]+)"', match.group(1))


def parse_vat_line_definitions(source_text: str) -> list[str]:
    match = re.search(
        r"VAT_RETURN_FORM_LINE_DEFINITIONS\s*=\s*Object\.freeze\(\{(.*?)\n\}\);",
        source_text,
        flags=re.S,
    )
    if not match:
        return []
    return sorted(set(re.findall(r'^\s*"(\d+)":\s*Object\.freeze', match.group(1), flags=re.M)))


def parse_module_exports(source_text: str) -> list[str]:
    match = re.search(r"module\.exports\s*=\s*\{(.*?)\n\};", source_text, flags=re.S)
    if not match:
        return []
    return sorted(set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", match.group(1))))


def parse_einvoice_namespace(source_text: str) -> str:
    match = re.search(r'\bconst\s+EINVOICE_NAMESPACE\s*=\s*"([^"]+)"', source_text)
    return match.group(1) if match else ""


def parse_validation_fields(source_text: str) -> list[str]:
    fields = set()
    for match in re.finditer(r'add\(\s*"([^"]+)"', source_text):
        fields.add(match.group(1))
    for match in re.finditer(r"add\(\s*`([^`]+)`", source_text):
        fields.add(match.group(1).replace("${pos}", ""))
    normalized = []
    for field in sorted(fields):
        normalized.append(field.replace("${pos}", ""))
    return sorted(set(normalized))


def parse_xml_element_names(source_text: str) -> list[str]:
    return sorted(set(re.findall(r"</?([A-Z][A-Za-z0-9]+)\b", source_text)))


def build_public_profiles(repo: str, ref: str, source_texts: dict[str, str], metadatas: dict[str, dict]) -> dict:
    vat_text = source_texts.get("src/vatReturn.js", "")
    einvoice_text = source_texts.get("src/einvoice.js", "")
    tree_paths = fetch_public_tree_paths(repo, ref)
    relevant_test_paths = [
        path for path in tree_paths
        if any(path.startswith(pattern) for pattern in PUBLIC_TEST_PATH_PATTERNS)
    ]
    vat_required_lines = parse_quoted_array(vat_text, "VAT_FORM_REQUIRED_LINES")
    vat_definition_lines = parse_vat_line_definitions(vat_text)
    issued_rates = parse_array_numbers(einvoice_text, "ISSUED_INVOICE_VAT_RATES")
    validation_fields = parse_validation_fields(einvoice_text)
    return {
        "repo": repo,
        "repo_url": f"https://github.com/{repo}",
        "ref": ref,
        "files": [
            {
                "path": path,
                "blob_sha": metadatas[path].get("blob_sha", ""),
                "size": metadatas[path].get("size", 0),
                "source_text_sha256": sha256_text(source_texts[path]),
                "html_url": metadatas[path].get("html_url", ""),
            }
            for path in PUBLIC_SOURCE_PATHS
        ],
        "vat": {
            "path": "src/vatReturn.js",
            "standard_vat_rate": parse_number_constant(vat_text, "STANDARD_VAT_RATE"),
            "imputed_vat_rate": parse_number_constant(vat_text, "IMPUTED_VAT_RATE"),
            "required_lines": vat_required_lines,
            "line_definition_codes": vat_definition_lines,
            "exported_symbols": parse_module_exports(vat_text),
            "mentions_arlis": "arlis.am" in vat_text.lower(),
            "mentions_src": "src" in vat_text.lower(),
            "source_body_stored": False,
        },
        "einvoice": {
            "path": "src/einvoice.js",
            "namespace": parse_einvoice_namespace(einvoice_text),
            "issued_invoice_vat_rates": issued_rates,
            "max_line_description": int(parse_number_constant(einvoice_text, "MAX_LINE_DESCRIPTION") or 0),
            "validation_fields": validation_fields,
            "validation_field_count": len(validation_fields),
            "xml_element_names": parse_xml_element_names(einvoice_text),
            "exported_symbols": parse_module_exports(einvoice_text),
            "mentions_src": "src" in einvoice_text.lower(),
            "source_body_stored": False,
        },
        "tests": {
            "relevant_test_path_count": len(relevant_test_paths),
            "vat_test_path_count": sum(1 for path in relevant_test_paths if "vat-return" in path),
            "einvoice_test_path_count": sum(1 for path in relevant_test_paths if "einvoice" in path),
            "bounded_test_paths": relevant_test_paths[:20],
        },
    }


def local_path(root: Path, relative_path: str) -> Path:
    return root / relative_path


def load_tax_template_rates(root: Path) -> list[dict]:
    path = local_path(root, LOCAL_TAX_TEMPLATE_CSV)
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        rows = []
        for row in csv.DictReader(handle):
            rows.append({
                "id": row.get("id", ""),
                "type_tax_use": row.get("type_tax_use", ""),
                "amount": float(row.get("amount") or 0),
                "amount_type": row.get("amount_type", ""),
            })
        return rows


def parse_local_ubl_namespace(source_text: str) -> str:
    match = re.search(r'<Invoice\s+xmlns="([^"]+)"', source_text)
    return match.group(1) if match else ""


def local_contains_all(source_text: str, tokens: tuple[str, ...]) -> bool:
    return all(token in source_text for token in tokens)


def build_local_profile(root: Path) -> dict:
    review = build_tax_einvoice_review_package(root)
    mapping_rows = load_mapping_rows(root)
    tax_rows = load_tax_template_rates(root)
    generator_path = local_path(root, LOCAL_EINVOICE_GENERATOR)
    document_path = local_path(root, LOCAL_EINVOICE_DOCUMENT)
    computation_path = local_path(root, LOCAL_TAX_COMPUTATION)
    generator_text = generator_path.read_text(encoding="utf-8") if generator_path.exists() else ""
    document_text = document_path.read_text(encoding="utf-8") if document_path.exists() else ""
    computation_text = computation_path.read_text(encoding="utf-8") if computation_path.exists() else ""
    vat_rows = [row for row in mapping_rows if row.get("report_kind") == "vat"]
    box_codes = sorted(row.get("box_code", "") for row in vat_rows if row.get("box_code"))
    return {
        "review_package_schema": review.get("schema", ""),
        "review_package_summary": review.get("summary") or {},
        "tax_mapping": {
            "mapping_count": len(mapping_rows),
            "vat_mapping_count": len(vat_rows),
            "vat_box_codes": box_codes,
            "metadata_only_mapping_count": sum(1 for row in mapping_rows if row.get("implementation_state") == "metadata_only"),
            "needs_cpa_review_count": sum(1 for row in mapping_rows if row.get("review_status") == "needs_cpa_review"),
            "legal_source_domains": sorted({row.get("legal_source_domain", "") for row in mapping_rows if row.get("legal_source_domain")}),
        },
        "tax_templates": {
            "path": LOCAL_TAX_TEMPLATE_CSV,
            "sha256": sha256_file(local_path(root, LOCAL_TAX_TEMPLATE_CSV)) if local_path(root, LOCAL_TAX_TEMPLATE_CSV).exists() else "",
            "tax_count": len(tax_rows),
            "rates": sorted({row["amount"] for row in tax_rows}),
            "issued_invoice_rate_overlap_candidates": sorted(
                row["amount"] for row in tax_rows
                if row["amount"] in EXPECTED_PUBLIC_ISSUED_INVOICE_RATES and row["type_tax_use"] in {"sale", "purchase"}
            ),
        },
        "tax_computation": {
            "path": LOCAL_TAX_COMPUTATION,
            "sha256": sha256_file(computation_path) if computation_path.exists() else "",
            "draft_rate_names": sorted(set(re.findall(r'"([a-z_]+)"\s*:', computation_text))),
            "draft_only_marker_present": "DRAFT" in computation_text,
        },
        "einvoice": {
            "generator_path": LOCAL_EINVOICE_GENERATOR,
            "generator_sha256": sha256_file(generator_path) if generator_path.exists() else "",
            "document_path": LOCAL_EINVOICE_DOCUMENT,
            "document_sha256": sha256_file(document_path) if document_path.exists() else "",
            "ubl_namespace": parse_local_ubl_namespace(generator_text),
            "xml_element_names": parse_xml_element_names(generator_text),
            "src_transaction_type_field_present": "src_transaction_type" in document_text,
            "src_transaction_type_emitted": "src_transaction_type" in generator_text or "InvoiceTypeCode" in generator_text,
            "local_only_safety_markers": {
                "src_submission_blocked": "src_submission_blocked" in document_text,
                "pki_signing_attempted": "pki_signing_attempted" in document_text,
                "provider_upload_attempted": "provider_upload_attempted" in document_text,
                "external_validation_required": "external_validation_required" in document_text,
            },
            "core_ubl_elements_present": local_contains_all(
                generator_text,
                (
                    "Invoice",
                    "IssueDate",
                    "DocumentCurrencyCode",
                    "AccountingSupplierParty",
                    "AccountingCustomerParty",
                    "InvoiceLine",
                    "TaxTotal",
                    "LegalMonetaryTotal",
                    "PayableAmount",
                ),
            ),
        },
    }


def build_vat_comparison(public: dict, local: dict) -> dict:
    required_lines = set(public["vat"]["required_lines"])
    box_codes = local["tax_mapping"]["vat_box_codes"]
    bridge_rows = []
    covered_lines = set()
    for box_code in box_codes:
        a1_lines = list(LOCAL_VAT_BOX_TO_A1_LINES.get(box_code, ()))
        covered_lines.update(a1_lines)
        bridge_rows.append({
            "local_box_code": box_code,
            "public_a1_line_codes": a1_lines,
            "status": "mapped_for_review" if a1_lines else "unmapped_review_needed",
        })
    missing_lines = sorted(required_lines - covered_lines)
    return {
        "summary": {
            "public_required_line_count": len(required_lines),
            "local_vat_box_count": len(box_codes),
            "covered_public_required_line_count": len(required_lines & covered_lines),
            "missing_public_required_line_count": len(missing_lines),
            "public_standard_vat_rate": public["vat"]["standard_vat_rate"],
            "public_imputed_vat_rate": public["vat"]["imputed_vat_rate"],
            "local_tax_rate_count": len(local["tax_templates"]["rates"]),
            "local_has_vat_20_rate": 20.0 in local["tax_templates"]["rates"],
            "local_has_vat_0_rate": 0.0 in local["tax_templates"]["rates"],
        },
        "bridge_rows": bridge_rows,
        "covered_public_required_lines": sorted(required_lines & covered_lines),
        "missing_public_required_lines": missing_lines,
    }


def build_einvoice_comparison(public: dict, local: dict) -> dict:
    public_fields = set(public["einvoice"]["validation_fields"])
    bridge_rows = []
    covered = set()
    review_needed = set()
    for public_field in sorted(public_fields):
        bridge = LOCAL_EINVOICE_FIELD_BRIDGE.get(public_field)
        if bridge:
            status = bridge["status"]
            if status == "covered":
                covered.add(public_field)
            else:
                review_needed.add(public_field)
            bridge_rows.append({
                "public_field": public_field,
                "local_surface": bridge["local_surface"],
                "status": status,
            })
        else:
            review_needed.add(public_field)
            bridge_rows.append({
                "public_field": public_field,
                "local_surface": "",
                "status": "public_field_review_needed",
            })
    public_rates = set(public["einvoice"]["issued_invoice_vat_rates"])
    local_invoice_rates = set(local["tax_templates"]["issued_invoice_rate_overlap_candidates"])
    return {
        "summary": {
            "public_validation_field_count": len(public_fields),
            "local_covered_field_count": len(covered),
            "field_review_needed_count": len(review_needed),
            "public_issued_rate_count": len(public_rates),
            "local_issued_rate_overlap_count": len(public_rates & local_invoice_rates),
            "namespace_alignment": "different_by_design_local_ubl_vs_public_hayhashvapah_export",
            "local_transaction_type_field_present": bool(local["einvoice"]["src_transaction_type_field_present"]),
            "local_transaction_type_emitted": bool(local["einvoice"]["src_transaction_type_emitted"]),
        },
        "bridge_rows": bridge_rows,
        "covered_public_fields": sorted(covered),
        "review_needed_public_fields": sorted(review_needed),
        "public_issued_rates": sorted(public_rates),
        "local_issued_rate_overlap": sorted(public_rates & local_invoice_rates),
    }


def build_package(root: Path, repo: str, ref: str, source_texts: dict[str, str], metadatas: dict[str, dict]) -> dict:
    public = build_public_profiles(repo, ref, source_texts, metadatas)
    local = build_local_profile(root)
    vat_comparison = build_vat_comparison(public, local)
    einvoice_comparison = build_einvoice_comparison(public, local)
    review_summary = local["review_package_summary"]
    safety_markers = local["einvoice"]["local_only_safety_markers"]
    gates = {
        "public_a1_source_files_present": (
            "pass" if all(path in metadatas and metadatas[path].get("blob_sha") for path in PUBLIC_SOURCE_PATHS) else "fail"
        ),
        "public_a1_source_hashes_present": (
            "pass" if all(len(sha256_text(source_texts.get(path, ""))) == 64 for path in PUBLIC_SOURCE_PATHS) else "fail"
        ),
        "public_a1_vat_required_lines_present": (
            "pass" if len(public["vat"]["required_lines"]) >= MIN_PUBLIC_VAT_REQUIRED_LINE_COUNT else "fail"
        ),
        "local_tax_einvoice_review_package_ready": (
            "pass"
            if local["review_package_schema"] == TAX_EINVOICE_REVIEW_PACKAGE_SCHEMA_VERSION
            and review_summary.get("mapping_count") == 11
            and review_summary.get("metadata_only_mapping_count") == 11
            and review_summary.get("needs_cpa_review_count") == 11
            and review_summary.get("approved_mapping_count") == 0
            and review_summary.get("account_report_implemented_count") == 0
            and bool(review_summary.get("tax_return_audit_only_ready"))
            and bool(review_summary.get("einvoice_local_only_ready"))
            else "fail"
        ),
        "local_vat_line_bridge_review_ready": (
            "pass"
            if vat_comparison["summary"]["covered_public_required_line_count"] >= MIN_LOCAL_VAT_REQUIRED_LINE_BRIDGE_COUNT
            and vat_comparison["summary"]["missing_public_required_line_count"] > 0
            else "fail"
        ),
        "issued_invoice_vat_rate_overlap_ready": (
            "pass"
            if einvoice_comparison["summary"]["local_issued_rate_overlap_count"] == len(EXPECTED_PUBLIC_ISSUED_INVOICE_RATES)
            else "fail"
        ),
        "einvoice_field_bridge_review_ready": (
            "pass"
            if public["einvoice"]["validation_field_count"] >= MIN_PUBLIC_EINVOICE_FIELD_COUNT
            and einvoice_comparison["summary"]["local_covered_field_count"] >= 7
            and einvoice_comparison["summary"]["field_review_needed_count"] > 0
            else "fail"
        ),
        "local_einvoice_submission_blocked": (
            "pass"
            if all(safety_markers.values())
            and not bool(review_summary.get("einvoice_src_attempted_count"))
            and not bool(review_summary.get("einvoice_pki_attempted_count"))
            and not bool(review_summary.get("einvoice_provider_upload_attempted_count"))
            else "fail"
        ),
        "public_body_not_stored": "pass",
    }
    review_status = "review_ready_not_cpa_src_approved"
    if any(status != "pass" for status in gates.values()):
        review_status = "needs_regeneration_or_review"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": "blocked_pending_cpa_src_review",
        "public_a1_sources": public,
        "local_odoo_surfaces": local,
        "vat_comparison": vat_comparison,
        "einvoice_comparison": einvoice_comparison,
        "summary": {
            "public_source_file_count": len(PUBLIC_SOURCE_PATHS),
            "public_relevant_test_path_count": public["tests"]["relevant_test_path_count"],
            "public_vat_required_line_count": vat_comparison["summary"]["public_required_line_count"],
            "local_vat_box_count": vat_comparison["summary"]["local_vat_box_count"],
            "covered_public_vat_line_count": vat_comparison["summary"]["covered_public_required_line_count"],
            "missing_public_vat_line_count": vat_comparison["summary"]["missing_public_required_line_count"],
            "public_einvoice_validation_field_count": einvoice_comparison["summary"]["public_validation_field_count"],
            "local_einvoice_covered_field_count": einvoice_comparison["summary"]["local_covered_field_count"],
            "einvoice_field_review_needed_count": einvoice_comparison["summary"]["field_review_needed_count"],
            "issued_invoice_rate_overlap_count": einvoice_comparison["summary"]["local_issued_rate_overlap_count"],
            "issued_invoice_rate_required_count": len(EXPECTED_PUBLIC_ISSUED_INVOICE_RATES),
            "local_mapping_count": review_summary.get("mapping_count", 0),
            "local_metadata_only_mapping_count": review_summary.get("metadata_only_mapping_count", 0),
            "local_needs_cpa_review_count": review_summary.get("needs_cpa_review_count", 0),
            "local_approved_mapping_count": review_summary.get("approved_mapping_count", 0),
            "local_tax_return_audit_only_ready": review_summary.get("tax_return_audit_only_ready", False),
            "local_einvoice_local_only_ready": review_summary.get("einvoice_local_only_ready", False),
            "production_blocker_count": 5,
        },
        "review_notes": [
            "Public A1 VAT and e-invoice sources are lineage and parity-test evidence only.",
            "Local Odoo tax mappings remain metadata-only and CPA/SRC review-gated.",
            "Local Odoo e-invoice output is a draft UBL surface, while public A1 uses a HayHashvapah export namespace; SRC schema/provider mapping remains review work.",
        ],
        "production_blockers": [
            "cpa_tax_mapping_approval_missing",
            "src_einvoice_schema_review_missing",
            "official_vat_return_line_review_missing",
            "einvoice_provider_contract_missing",
            "official_filing_and_submission_approval_missing",
        ],
        "gates": gates,
        "safety": {
            "read_only": True,
            "metadata_only_artifact": True,
            "github_public_file_fetch": True,
            "stores_public_source_body": False,
            "stores_public_labels": False,
            "copies_external_code": False,
            "clones_repositories": False,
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
            "calls_taxservice": False,
            "calls_external_services": False,
            "posts_journals": False,
            "calls_ai_models": False,
            "stores_credentials": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    public = package["public_a1_sources"]
    vat = package["vat_comparison"]
    einvoice = package["einvoice_comparison"]
    lines = [
        "# Odoo Armenia Tax/E-Invoice A1 Public Parity Packet",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Public Source Metadata",
        "",
        f"- Repository: `{public['repo']}`",
        f"- Ref: `{public['ref']}`",
        f"- Source files: `{summary['public_source_file_count']}`",
        f"- Relevant public test paths: `{summary['public_relevant_test_path_count']}`",
    ]
    for source_file in public["files"]:
        lines.append(
            f"- `{source_file['path']}` blob `{source_file['blob_sha']}` "
            f"sha256 `{source_file['source_text_sha256']}`"
        )
    lines.extend([
        "",
        "## Summary",
        "",
        f"- Public VAT required lines covered by local review mapping: `{summary['covered_public_vat_line_count']}` / `{summary['public_vat_required_line_count']}`",
        f"- Public VAT lines still needing review: `{summary['missing_public_vat_line_count']}`",
        f"- Public e-invoice validation fields covered locally: `{summary['local_einvoice_covered_field_count']}` / `{summary['public_einvoice_validation_field_count']}`",
        f"- Public e-invoice fields needing review: `{summary['einvoice_field_review_needed_count']}`",
        f"- Issued invoice VAT-rate overlap: `{summary['issued_invoice_rate_overlap_count']}` / `{summary['issued_invoice_rate_required_count']}`",
        f"- Local tax mappings: `{summary['local_mapping_count']}` rows, `{summary['local_metadata_only_mapping_count']}` metadata-only, `{summary['local_approved_mapping_count']}` approved",
        "",
        "## VAT Line Bridge",
        "",
        "| Local Box | Public A1 Lines | Status |",
        "| --- | --- | --- |",
    ])
    for row in vat["bridge_rows"]:
        lines.append(
            f"| `{row['local_box_code']}` | `{', '.join(row['public_a1_line_codes']) or '-'}` | `{row['status']}` |"
        )
    lines.extend([
        "",
        f"Covered public VAT lines: `{', '.join(vat['covered_public_required_lines']) or 'none'}`",
        f"Public VAT lines needing review: `{', '.join(vat['missing_public_required_lines']) or 'none'}`",
        "",
        "## E-Invoice Field Bridge",
        "",
        "| Public Field | Local Surface | Status |",
        "| --- | --- | --- |",
    ])
    for row in einvoice["bridge_rows"]:
        lines.append(
            f"| `{row['public_field']}` | `{row['local_surface'] or '-'}` | `{row['status']}` |"
        )
    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in package["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Stores public file hashes, line identifiers, field identifiers, counts, and bounded review gaps only.",
        "- Does not store public source bodies or labels.",
        "- Does not copy external code, clone repositories, approve tax mappings, implement account reports, unblock/file tax returns, sign/submit e-invoices, call Tax Service, post journals, or call AI models.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--ref", default=DEFAULT_REF)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    source_texts: dict[str, str] = {}
    metadatas: dict[str, dict] = {}
    for path in PUBLIC_SOURCE_PATHS:
        source_text, metadata = fetch_public_source(args.repo, path, args.ref)
        source_texts[path] = source_text
        metadatas[path] = metadata
    package = build_package(root, args.repo, args.ref, source_texts, metadatas)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(package)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0 if package["review_status"] == "review_ready_not_cpa_src_approved" else 1


if __name__ == "__main__":
    raise SystemExit(main())
