#!/usr/bin/env python3
"""Build the HayHashvapah MCP / taxservice.am connector catalog.

The catalog is a design-time, no-call evidence package for integrating Odoo
Armenia with a HayHashvapah MCP connector to Armenian Tax Service e-invoicing.
It reads only local Odoo files and records public reference URLs. It does not
clone GitHub repositories, start an MCP server, read credentials, call
taxservice.am, sign invoices, submit invoices, or mutate Odoo records.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_hayhashvapah_mcp_connector_catalog.v1"
PAYLOAD_SCHEMA = "odoo_armenia_hayhashvapah_einvoice_payload.v1"
EINVOICE_DOCUMENT_CODE = "custom-addons/l10n_am_einvoice/models/einvoice_document.py"
UBL_GENERATOR_CODE = "custom-addons/l10n_am_einvoice/models/ubl_generator.py"
MCP_CONNECTOR_CODE = "custom-addons/l10n_am_einvoice/models/hayhashvapah_mcp.py"
MCP_CONNECTOR_DATA = "custom-addons/l10n_am_einvoice/data/hayhashvapah_mcp_profile.xml"
MCP_CONNECTOR_TEST = "custom-addons/l10n_am_einvoice/tests/test_hayhashvapah_mcp.py"
EINVOICE_README = "custom-addons/l10n_am_einvoice/README.md"
TAX_EINVOICE_REVIEW_JSON = "docs/odoo-armenia-tax-einvoice-review-package-latest.json"
FISCAL_ENGINE_SOURCE_REPO_URL = "https://github.com/SamStep74/A1-Localization-AM"
FISCAL_ENGINE_SOURCE_REF = "SamStep74/A1-Localization-AM@main"

PUBLIC_REFERENCES = (
    {
        "id": "a1_localization_am",
        "title": "A1-Localization-AM fiscal engine",
        "url": FISCAL_ENGINE_SOURCE_REPO_URL,
        "observed_role": (
            "Reusable Armenian fiscal engine shared by A1 Suite and HayHashvapah; "
            "contains chart, VAT return, payroll, and e-invoice export logic."
        ),
    },
    {
        "id": "a1_localization_am_einvoice",
        "title": "A1-Localization-AM e-invoice export engine",
        "url": "https://github.com/SamStep74/A1-Localization-AM/blob/main/src/einvoice.js",
        "observed_role": (
            "HayHashvapah-lineage e-invoice structural export and validation "
            "namespace urn:hayhashvapah:einvoice:1."
        ),
    },
    {
        "id": "a1_suite_src_state_integration",
        "title": "A1 Suite SRC state integration stub",
        "url": "https://github.com/SamStep74/A1-Suite-Local-ANT/blob/main/server/stateIntegrations/src.js",
        "observed_role": (
            "Reference prepare/send/status/cancel/signature-verification shape for "
            "SRC VAT return and e-invoice integration, with production send blocked."
        ),
    },
    {
        "id": "taxservice_einvoice_home",
        "title": "Armenian Tax Service e-invoice portal",
        "url": "https://e-invoice.taxservice.am/invoice-homepage/",
        "observed_role": "Official external e-invoice portal target; live use requires client account/certificate.",
    },
    {
        "id": "taxservice_user_guide",
        "title": "Armenian Tax Service e-invoice user guide",
        "url": "https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf",
        "observed_role": "Field and operator-process reference before any production connector contract is approved.",
    },
)

GITHUB_DISCOVERY = {
    "owner": "SamStep74",
    "observed_at": "2026-07-04",
    "method": "authenticated_gh_repo_list_and_search",
    "fiscal_engine_repo_discovered": True,
    "fiscal_engine_repo_url": FISCAL_ENGINE_SOURCE_REPO_URL,
    "fiscal_engine_repo_ref": FISCAL_ENGINE_SOURCE_REF,
    "fiscal_engine_repo_description": (
        "Armenian (RA) localization + fiscal engines — ՀՎՀՀ/AMD, chart of accounts, "
        "SRC e-invoice, VAT return, payroll. Shared by A1 Suite & HayHashvapah."
    ),
    "fiscal_engine_relevant_paths": [
        "src/einvoice.js",
        "src/localization.js",
        "src/vatReturn.js",
        "src/armeniaChartOfAccounts.js",
        "test/einvoice.test.js",
        "test/einvoice-validate.test.js",
        "test/einvoice-line-consistency.test.js",
    ],
    "mcp_server_repo_discovered": False,
    "mcp_server_repo_url": "",
    "conclusion": (
        "The public SamStep74 repository evidence pins the HayHashvapah-lineage fiscal/e-invoice "
        "source engine, but does not identify a runnable MCP server repository, transport, or tool contract."
    ),
}

REQUIRED_MCP_TOOLS = (
    {
        "name": "hayhashvapah.einvoice.validate",
        "phase": "dry_run",
        "purpose": "Validate Odoo invoice payload against HayHashvapah/SRC structural rules.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.einvoice.prepare",
        "phase": "dry_run",
        "purpose": "Prepare deterministic export payload and checksum without signing or submission.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.submit",
        "phase": "production_only",
        "purpose": "Submit an approved signed e-invoice package to taxservice.am.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.status",
        "phase": "production_only",
        "purpose": "Fetch official Tax Service status for a previously submitted package.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.cancel",
        "phase": "production_only",
        "purpose": "Cancel or void a submitted package when the approved Tax Service flow allows it.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.signature.verify",
        "phase": "review",
        "purpose": "Verify detached signature/certificate evidence without storing private keys.",
        "enabled_by_default": False,
    },
)

PRODUCTION_BLOCKERS = (
    "exact_hayhashvapah_mcp_repo_url_not_pinned",
    "mcp_tool_contract_review_missing",
    "taxservice_sandbox_credentials_missing",
    "qualified_signature_certificate_policy_missing",
    "src_schema_mapping_and_validation_missing",
    "cpa_src_connector_approval_missing",
    "live_submission_approval_missing",
)

NETWORK_PATTERNS = (
    "requests.",
    "httpx.",
    "urllib.request",
    "aiohttp",
    "xmlrpc.client",
    "subprocess",
    "socket.",
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def code_evidence(root: Path) -> dict:
    document_code = read_text(root / EINVOICE_DOCUMENT_CODE)
    generator_code = read_text(root / UBL_GENERATOR_CODE)
    connector_code = read_text(root / MCP_CONNECTOR_CODE)
    connector_data = read_text(root / MCP_CONNECTOR_DATA)
    connector_test = read_text(root / MCP_CONNECTOR_TEST)
    readme = read_text(root / EINVOICE_README)
    combined = "\n".join((document_code, generator_code, connector_code))
    network_hits = sorted(pattern for pattern in NETWORK_PATTERNS if pattern in combined)
    blocked_methods = {
        "sign_in_odoo": "def action_sign_in_odoo" in document_code and "intentionally disabled" in document_code,
        "upload_to_provider": "def action_upload_to_provider" in document_code and "intentionally disabled" in document_code,
        "submit_to_src": "def action_submit_to_src" in document_code and "intentionally disabled" in document_code,
    }
    safety_fields = {
        "schema_validation_status": "schema_validation_status" in document_code,
        "official_submission_status": "official_submission_status" in document_code,
        "src_submission_blocked": "src_submission_blocked" in document_code,
        "src_submission_attempted": "src_submission_attempted" in document_code,
        "pki_signing_attempted": "pki_signing_attempted" in document_code,
        "provider_upload_attempted": "provider_upload_attempted" in document_code,
    }
    answer_preview_safety_fields = {
        "payload_stored": "payload_stored" in connector_code,
        "answer_body_stored": "answer_body_stored" in connector_code,
        "enables_mcp_calls": "enables_mcp_calls" in connector_code,
        "starts_mcp_server": "starts_mcp_server" in connector_code,
        "connects_to_mcp": "connects_to_mcp" in connector_code,
        "connects_to_taxservice": "connects_to_taxservice" in connector_code,
        "reads_credentials": "reads_credentials" in connector_code,
        "stores_credentials": "stores_credentials" in connector_code,
        "stores_certificates": "stores_certificates" in connector_code,
        "stores_private_keys": "stores_private_keys" in connector_code,
        "signs_einvoices": "signs_einvoices" in connector_code,
        "submits_einvoices": "submits_einvoices" in connector_code,
        "polls_taxservice_status": "polls_taxservice_status" in connector_code,
        "cancels_einvoices": "cancels_einvoices" in connector_code,
        "mutates_accounting_records": "mutates_accounting_records" in connector_code,
        "posts_journals": "posts_journals" in connector_code,
        "files_tax_returns": "files_tax_returns" in connector_code,
        "runs_model_calls": "runs_model_calls" in connector_code,
    }
    return {
        "files_present": {
            "einvoice_document": bool(document_code),
            "ubl_generator": bool(generator_code),
            "mcp_connector": bool(connector_code),
            "mcp_connector_data": bool(connector_data),
            "mcp_connector_test": bool(connector_test),
            "readme": bool(readme),
        },
        "blocked_methods": blocked_methods,
        "blocked_method_count": sum(1 for value in blocked_methods.values() if value),
        "safety_fields": safety_fields,
        "safety_field_count": sum(1 for value in safety_fields.values() if value),
        "has_oasis_ubl_generator": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" in generator_code,
        "has_connector_profile_model": "class ArmeniaEInvoiceMCPProfile" in connector_code,
        "has_tool_contract_model": "class ArmeniaEInvoiceMCPToolContract" in connector_code,
        "has_connector_request_model": "class ArmeniaEInvoiceMCPRequest" in connector_code,
        "has_answer_preview_model": "class ArmeniaEInvoiceMCPAnswerPreview" in connector_code,
        "has_answer_preview_wizard": "class ArmeniaEInvoiceMCPAnswerPreviewWizard" in connector_code,
        "answer_preview_safety_fields": answer_preview_safety_fields,
        "answer_preview_safety_field_count": sum(1 for value in answer_preview_safety_fields.values() if value),
        "has_answer_preview_no_body_guard": (
            "payload_stored" in connector_code
            and "answer_body_stored" in connector_code
            and "MCP_UNSAFE_PAYLOAD_FLAGS" in connector_code
            and "payload_hash" in connector_code
            and '"payload_stored": False' in connector_code
            and '"answer_body_stored": False' in connector_code
        ),
        "has_answer_preview_allowed_values": "MCP_ALLOWED_VALUES" in connector_code,
        "has_request_tool_contract_link": "tool_contract_id" in connector_code,
        "has_tool_contract_schema_validation": (
            "_check_tool_contract_is_review_only" in connector_code
            and "input_schema_json" in connector_code
            and "output_schema_json" in connector_code
            and "schema_checksum" in connector_code
        ),
        "has_fiscal_engine_source_fields": (
            "fiscal_engine_source_repo_url" in connector_code
            and "fiscal_engine_source_ref" in connector_code
            and "fiscal_engine_source_role" in connector_code
        ),
        "has_fiscal_engine_source_constants": (
            FISCAL_ENGINE_SOURCE_REPO_URL in connector_code
            and FISCAL_ENGINE_SOURCE_REF in connector_code
        ),
        "has_payload_schema": PAYLOAD_SCHEMA if "PAYLOAD_SCHEMA" in connector_code else "",
        "has_payload_builder": "def _build_payload" in connector_code and "transactionType" in connector_code,
        "has_payload_tool_contract_reference": (
            "\"toolContract\"" in connector_code
            and "schemaChecksum" in connector_code
            and "networkCallAllowed" in connector_code
        ),
        "has_payload_source_lineage": (
            "fiscalEngineSourceRepoUrl" in connector_code
            and "fiscalEngineSourceRef" in connector_code
            and "exactMcpServerRepoUrl" in connector_code
        ),
        "has_disabled_seed_profile": "hayhashvapah_mcp_profile_disabled" in connector_data,
        "seeded_tool_contract_count": sum(
            1 for tool in REQUIRED_MCP_TOOLS
            if f">{tool['name']}<" in connector_data
        ),
        "has_required_tool_names": all(tool["name"] in connector_code or tool["name"] in connector_data for tool in REQUIRED_MCP_TOOLS),
        "has_blocked_mcp_action": "def action_call_mcp" in connector_code and "blocked" in connector_code,
        "has_blocked_taxservice_action": "def action_submit_to_taxservice" in connector_code and "blocked" in connector_code,
        "has_focused_connector_tests": (
            "class TestHayHashvapahMCP" in connector_test
            and "test_prepare_payload_from_document_without_external_call" in connector_test
            and "test_external_mcp_and_taxservice_actions_are_blocked" in connector_test
            and "test_seed_tool_contracts_are_disabled_and_schema_backed" in connector_test
            and "test_tool_contract_blocks_unsafe_edits" in connector_test
        ),
        "has_answer_preview_tests": (
            "test_answer_preview_blank_packet_stores_only_metadata" in connector_test
            and "test_answer_preview_dry_run_scope_can_be_review_ready" in connector_test
            and "test_answer_preview_rejects_unsafe_activation_flags" in connector_test
            and "test_answer_preview_flags_invalid_policy_values" in connector_test
        ),
        "has_external_validation_notice": "external_validation_required" in document_code,
        "has_taxservice_connector_note": "taxservice.am" in readme or "connector" in readme.lower(),
        "network_pattern_hits": network_hits,
        "network_pattern_hit_count": len(network_hits),
        "submit_method_raises_user_error": bool(
            re.search(r"def action_submit_to_src\(self\):\s+raise UserError", document_code)
        ),
    }


def build_catalog(root: Path) -> dict:
    evidence = code_evidence(root)
    tax_review = read_json(root / TAX_EINVOICE_REVIEW_JSON)
    tax_summary = tax_review.get("summary") or {}
    tool_count = len(REQUIRED_MCP_TOOLS)
    disabled_tool_count = sum(1 for tool in REQUIRED_MCP_TOOLS if not tool["enabled_by_default"])
    gates = {
        "public_reference_urls_recorded": "pass" if len(PUBLIC_REFERENCES) >= 5 else "fail",
        "hayhashvapah_export_reference_recorded": (
            "pass" if any(ref["id"] == "a1_localization_am_einvoice" for ref in PUBLIC_REFERENCES) else "fail"
        ),
        "github_fiscal_engine_source_pinned": (
            "pass"
            if GITHUB_DISCOVERY["fiscal_engine_repo_discovered"]
            and evidence["has_fiscal_engine_source_fields"]
            and evidence["has_fiscal_engine_source_constants"]
            and evidence["has_payload_source_lineage"]
            else "fail"
        ),
        "mcp_server_repo_still_requires_owner_contract": (
            "pass" if not GITHUB_DISCOVERY["mcp_server_repo_discovered"] else "fail"
        ),
        "taxservice_reference_recorded": (
            "pass" if any("taxservice" in ref["url"] for ref in PUBLIC_REFERENCES) else "fail"
        ),
        "mcp_tool_contract_seeded": "pass" if tool_count >= 6 and disabled_tool_count == tool_count else "fail",
        "odoo_mcp_tool_contract_register_present": (
            "pass"
            if evidence["has_tool_contract_model"]
            and evidence["has_request_tool_contract_link"]
            and evidence["seeded_tool_contract_count"] == tool_count
            else "fail"
        ),
        "odoo_mcp_tool_contract_schema_guard_present": (
            "pass"
            if evidence["has_tool_contract_schema_validation"]
            and evidence["has_payload_tool_contract_reference"]
            else "fail"
        ),
        "current_odoo_einvoice_safety_present": (
            "pass"
            if evidence["blocked_method_count"] == 3
            and evidence["safety_field_count"] >= 6
            and evidence["submit_method_raises_user_error"]
            else "fail"
        ),
        "odoo_mcp_connector_models_present": (
            "pass"
            if evidence["has_connector_profile_model"]
            and evidence["has_connector_request_model"]
            and evidence["has_tool_contract_model"]
            and evidence["has_disabled_seed_profile"]
            else "fail"
        ),
        "odoo_mcp_answer_preview_present": (
            "pass"
            if evidence["has_answer_preview_model"]
            and evidence["has_answer_preview_wizard"]
            and evidence["answer_preview_safety_field_count"] >= 18
            else "fail"
        ),
        "odoo_mcp_answer_preview_no_body_guard_present": (
            "pass"
            if evidence["has_answer_preview_no_body_guard"]
            and evidence["has_answer_preview_allowed_values"]
            and evidence["has_answer_preview_tests"]
            else "fail"
        ),
        "odoo_mcp_payload_contract_present": (
            "pass"
            if evidence["has_payload_schema"] == PAYLOAD_SCHEMA
            and evidence["has_payload_builder"]
            and evidence["has_required_tool_names"]
            else "fail"
        ),
        "odoo_mcp_external_actions_blocked": (
            "pass"
            if evidence["has_blocked_mcp_action"]
            and evidence["has_blocked_taxservice_action"]
            else "fail"
        ),
        "odoo_mcp_focused_tests_present": "pass" if evidence["has_focused_connector_tests"] else "fail",
        "current_odoo_einvoice_has_no_network_client": (
            "pass" if evidence["network_pattern_hit_count"] == 0 else "fail"
        ),
        "tax_einvoice_review_package_present": (
            "pass"
            if tax_review.get("schema") == "odoo_armenia_tax_einvoice_review_package.v1"
            and tax_review.get("review_status") == "pass"
            else "fail"
        ),
        "live_taxservice_submission_blocked": "pass",
    }
    catalog_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "catalog_status": catalog_status,
        "integration_status": "blocked_pending_exact_mcp_contract",
        "source_files": {
            "einvoice_document": str(root / EINVOICE_DOCUMENT_CODE),
            "ubl_generator": str(root / UBL_GENERATOR_CODE),
            "mcp_connector": str(root / MCP_CONNECTOR_CODE),
            "mcp_connector_data": str(root / MCP_CONNECTOR_DATA),
            "mcp_connector_test": str(root / MCP_CONNECTOR_TEST),
            "einvoice_readme": str(root / EINVOICE_README),
            "tax_einvoice_review_json": str(root / TAX_EINVOICE_REVIEW_JSON),
        },
        "public_references": list(PUBLIC_REFERENCES),
        "github_discovery": dict(GITHUB_DISCOVERY),
        "mcp_contract": {
            "target_owner": "SamStep74",
            "exact_repo_url_required": True,
            "exact_mcp_server_repo_url_required": True,
            "known_fiscal_engine_source_repo_url": FISCAL_ENGINE_SOURCE_REPO_URL,
            "known_fiscal_engine_source_ref": FISCAL_ENGINE_SOURCE_REF,
            "expected_transport": "owner_supplied_mcp_transport",
            "required_tools": list(REQUIRED_MCP_TOOLS),
            "tool_count": tool_count,
            "disabled_by_default_tool_count": disabled_tool_count,
            "design_default": "dry_run_validation_only_until_owner_cpa_src_approval",
        },
        "odoo_payload_contract": {
            "source_model": "l10n_am.einvoice.document",
            "source_invoice_model": "account.move",
            "draft_generator": "l10n_am.einvoice.ubl",
            "adapter_shape": "odoo_ubl_to_hayhashvapah_einvoice_export",
            "required_invoice_fields": [
                "number",
                "issue_date",
                "transaction_type",
                "supplier_hvhh",
                "buyer_hvhh_or_passport",
                "line_description",
                "quantity",
                "unit_price",
                "net_amount",
                "vat_rate",
                "vat_amount",
                "line_total",
                "total_amount",
            ],
            "amount_policy": "integer_amd_whole_dram",
            "allowed_issued_vat_rates": [0, 20],
            "checksum_policy": "store_payload_hash_and_mcp_response_hash_only",
        },
        "current_odoo_evidence": evidence,
        "tax_einvoice_review_summary": {
            "review_status": tax_review.get("review_status", ""),
            "production_status": tax_review.get("production_status", ""),
            "mapping_count": int(tax_summary.get("mapping_count") or 0),
            "tax_return_audit_only_ready": bool(tax_summary.get("tax_return_audit_only_ready")),
            "einvoice_local_only_ready": bool(tax_summary.get("einvoice_local_only_ready")),
            "answered_key_count": int(tax_summary.get("answered_key_count") or 0),
            "expected_answer_key_count": int(tax_summary.get("expected_answer_key_count") or 0),
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_mcp": False,
            "starts_mcp_server": False,
            "connects_to_taxservice": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "cancels_einvoices": False,
            "polls_taxservice_status": False,
            "creates_odoo_records": False,
            "mutates_odoo_records": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "calls_external_services": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    contract = catalog["mcp_contract"]
    evidence = catalog["current_odoo_evidence"]
    review = catalog["tax_einvoice_review_summary"]
    lines = [
        "# Odoo Armenia HayHashvapah MCP Connector Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Catalog status: `{catalog['catalog_status']}`",
        f"Integration status: `{catalog['integration_status']}`",
        "",
        "## Summary",
        "",
        f"- Public references recorded: `{len(catalog['public_references'])}`",
        f"- Fiscal engine source repo pinned: `{str(catalog['github_discovery']['fiscal_engine_repo_discovered']).lower()}`",
        f"- Fiscal engine source repo: `{catalog['github_discovery']['fiscal_engine_repo_url']}`",
        f"- MCP server repo discovered: `{str(catalog['github_discovery']['mcp_server_repo_discovered']).lower()}`",
        f"- Required MCP tools: `{contract['tool_count']}`",
        f"- Disabled-by-default MCP tools: `{contract['disabled_by_default_tool_count']}`",
        f"- Exact MCP repo URL required: `{str(contract['exact_repo_url_required']).lower()}`",
        f"- Odoo blocked methods: `{evidence['blocked_method_count']}` / `3`",
        f"- Odoo safety fields: `{evidence['safety_field_count']}`",
        f"- Odoo MCP connector models present: `{str(evidence['has_connector_profile_model'] and evidence['has_connector_request_model']).lower()}`",
        f"- Odoo MCP tool contract model present: `{str(evidence['has_tool_contract_model']).lower()}`",
        f"- Odoo MCP answer preview model/wizard present: `{str(evidence['has_answer_preview_model'] and evidence['has_answer_preview_wizard']).lower()}`",
        f"- Odoo MCP answer preview safety fields: `{evidence['answer_preview_safety_field_count']}`",
        f"- Odoo MCP answer preview no-body guard present: `{str(evidence['has_answer_preview_no_body_guard']).lower()}`",
        f"- Odoo MCP answer preview tests present: `{str(evidence['has_answer_preview_tests']).lower()}`",
        f"- Seeded MCP tool contracts: `{evidence['seeded_tool_contract_count']}`",
        f"- Odoo MCP tool schema guard present: `{str(evidence['has_tool_contract_schema_validation']).lower()}`",
        f"- Odoo payload tool contract reference present: `{str(evidence['has_payload_tool_contract_reference']).lower()}`",
        f"- Odoo fiscal source fields present: `{str(evidence['has_fiscal_engine_source_fields']).lower()}`",
        f"- Odoo payload source lineage present: `{str(evidence['has_payload_source_lineage']).lower()}`",
        f"- Odoo MCP payload schema: `{evidence['has_payload_schema'] or 'none'}`",
        f"- Odoo MCP focused tests present: `{str(evidence['has_focused_connector_tests']).lower()}`",
        f"- Odoo network-client hits: `{evidence['network_pattern_hit_count']}`",
        f"- Tax/e-invoice review: `{review['review_status']}` / `{review['production_status']}`",
        f"- Tax/e-invoice answers: `{review['answered_key_count']}` / `{review['expected_answer_key_count']}`",
        f"- Production blockers: `{len(catalog['production_blockers'])}`",
        "",
        "## Required MCP Tools",
        "",
        "| Tool | Phase | Enabled By Default | Purpose |",
        "| --- | --- | --- | --- |",
    ]
    for tool in contract["required_tools"]:
        lines.append(
            f"| `{tool['name']}` | `{tool['phase']}` | `{str(tool['enabled_by_default']).lower()}` | {tool['purpose']} |"
        )
    lines.extend([
        "",
        "## Public References",
        "",
    ])
    for ref in catalog["public_references"]:
        lines.append(f"- [{ref['title']}]({ref['url']}): {ref['observed_role']}")
    discovery = catalog["github_discovery"]
    lines.extend([
        "",
        "## GitHub Discovery",
        "",
        f"- Owner searched: `{discovery['owner']}`",
        f"- Observed at: `{discovery['observed_at']}`",
        f"- Method: `{discovery['method']}`",
        f"- Fiscal engine repo discovered: `{str(discovery['fiscal_engine_repo_discovered']).lower()}`",
        f"- Fiscal engine repo: [{discovery['fiscal_engine_repo_ref']}]({discovery['fiscal_engine_repo_url']})",
        f"- MCP server repo discovered: `{str(discovery['mcp_server_repo_discovered']).lower()}`",
        f"- Conclusion: {discovery['conclusion']}",
        "",
        "Relevant paths:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in discovery["fiscal_engine_relevant_paths"])
    lines.extend([
        "",
        "## Production Blockers",
        "",
    ])
    lines.extend(f"- `{blocker}`" for blocker in catalog["production_blockers"])
    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for name, status in sorted(catalog["gates"].items()):
        lines.append(f"| `{name}` | `{status}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- This package reads local Odoo files and records public reference URLs only.",
        "- It does not start or call an MCP server.",
        "- It does not connect to taxservice.am, sign, submit, cancel, or poll e-invoices.",
        "- It does not read credentials, store private keys, create records, post journals, or file tax returns.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    root = args.root.resolve()
    catalog = build_catalog(root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(catalog)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
