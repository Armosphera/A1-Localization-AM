#!/usr/bin/env python3
"""Generate researched recommended operator answers for Odoo Armenia.

The bundle answers Sam's current owner/operator questions with conservative
development defaults. It is import-compatible with the no-body Odoo bundle
preview wizard, but it does not approve production use, create profiles, import
source rows, crawl/index RAG sources, call AI models, call taxservice.am, or
post journals.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_operator_evidence_bundle_template import ITEM_XML, build_template, load_items


SCHEMA = "odoo_armenia_operator_evidence_bundle_recommended.v1"
SOURCE_TEMPLATE = "docs/odoo-armenia-operator-evidence-bundle-template-latest.json"

RECOMMENDED_ANSWERS = {
    "CPA signoff for the Armenian numbered chart": {
        "answers": {
            "accountant_name": "external_cpa_accountant_reviewer_pending",
            "accountant_role": "armenian_cpa_or_chief_accountant",
            "approval_date": "pending_accountant_signoff",
            "approval_phrase": "I do not approve production chart use yet; continue development review only",
            "approval_status": "development_review_only_not_production_approved",
            "approved_chart_version": "draft_am_chart_from_current_l10n_am_template",
            "exceptions_or_required_changes": "Armenian labels and CPA source signoff remain pending before production chart replacement.",
            "source_references": "docs/odoo-armenia-chart-replacement-review-package-latest.json; custom-addons/l10n_am/data/template",
        },
        "evidence": "Chart replacement review package passes development integrity for 92 draft account templates, 24 groups, 4 taxes, 2 fiscal positions, required account/tax coverage, and zero duplicate/non-numeric/non-4-digit codes; production remains blocked at accountant approval.",
        "owner_notes": "Use the numbered Armenia chart as the development baseline only. Do not mark it production-approved until a named Armenian accountant/CPA approves the chart source and required Armenian labels/source references.",
    },
    "CPA/SRC review of tax rates and report mappings": {
        "answers": {
            "approval_status": "not_approved_development_metadata_only",
            "approved_mapping_rows": "0 approved; 11 seeded rows require CPA/SRC review",
            "employee_withholding_rate_confirmed": "not_confirmed_pending_cpa_src_review",
            "exceptions_or_required_changes": "Native Odoo account.report implementation and official filing remain deferred until CPA/SRC review.",
            "profit_tax_rate_confirmed": "not_confirmed_pending_cpa_src_review",
            "reviewer_name": "cpa_src_reviewer_pending",
            "src_reference_urls": "docs/odoo-armenia-tax-einvoice-review-package-latest.json; petekamutner.am and taxservice.am references require CPA/SRC review",
            "vat_rate_confirmed": "not_confirmed_pending_cpa_src_review",
        },
        "evidence": "Tax/e-invoice review package passes metadata checks: 11 active draft mapping rows cover VAT, profit tax, and employee withholding; all 11 remain needs_cpa_review, metadata_only, and blocks_production.",
        "owner_notes": "Keep tax return/report work audit-only. Do not file returns, implement native production account reports, or certify rates until CPA/SRC evidence is supplied.",
    },
    "SRC e-invoice schema/provider validation": {
        "answers": {
            "approval_status": "blocked_pending_src_provider_review",
            "exceptions_or_required_changes": "Exact SRC schema/provider contract, signing flow, and validation sample must be reviewed before any submission path is enabled.",
            "pki_signing_requirement": "external_signature_process_pending; Odoo local generator must not store private keys",
            "provider_contract_status": "not_selected_not_signed",
            "provider_name": "none_selected",
            "schema_source_url": "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl; https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf; pending SRC confirmation",
            "src_schema_version": "pending_current_src_schema_confirmation; local draft generator uses UBL 2.1 style XML",
            "validation_sample_reference": "private_validation_sample_pending",
        },
        "evidence": "Tax/e-invoice review package and sync checker show local-only e-invoice generator models, zero SRC/PKI/provider attempts, and blocked submission safety fields.",
        "owner_notes": "Use local XML generation for development only. Keep signing, provider upload, SRC calls, and taxservice.am runtime integration disabled until SRC/provider evidence is explicit.",
    },
    "First external source owner answers and approval": {
        "answers": {
            "account_code_sample": "1110",
            "approval_phrase": "I approve this external source intake",
            "chart_alignment_status": "needs_mapping",
            "csv_delimiter": ",",
            "currency_source": "single_company_currency",
            "delivery_method": "manual_upload",
            "export_cadence": "daily",
            "export_language": "hy",
            "file_format": "csv",
            "freshness_tolerance_days": "1",
            "general_ledger_headers": "Date, Document, Journal, Partner, Account Code, Account Name, Description, Debit, Credit, Currency",
            "header_row_status": "yes",
            "import_scope": "both",
            "operator_role": "chief_accountant_or_finance_operator",
            "sample_export_file": "armosphera-llc-tb-and-gl-private-reference; checksum pending_private_tb_gl_file_checksum",
            "sample_file_status": "armosphera_llc_tb_gl_private_reference_pending_files_not_in_git",
            "software_name": "Armosphera LLC TB/GL export (source software pending)",
            "software_version": "version_pending_operator_export_metadata",
            "source_family": "armenian_software",
            "trial_balance_headers": "Account Code, Account Name, Opening Debit, Opening Credit, Period Debit, Period Credit, Closing Debit, Closing Credit",
        },
        "evidence": "Recommended first-source packet validates ready_for_review with 20/20 answers and 13/13 source-intake answers for Armosphera LLC's TB/GL dataset; private source files and checksums remain pending outside git.",
        "owner_notes": "This fills the first-source intake questionnaire for Armosphera LLC TB/GL and supports owner-review intake only. It does not approve profile creation, mappings, source-row imports, report publication, or journal posting.",
    },
    "Real daily TB/GL export sample for source-of-record lane": {
        "answers": {
            "export_generated_at": "pending_private_daily_export_from_operator",
            "general_ledger_file_reference": "private_general_ledger_export_pending",
            "known_balance_difference": "not_calculated_until_real_export; must be zero or explained before reporting readiness",
            "operator_notes": "Metadata answer only. A real daily TB/GL export is still required before freshness, reporting readiness, statements, ratios, and trends can use source data.",
            "sample_period_end": "pending_real_export_period_end",
            "sample_period_start": "pending_real_export_period_start",
            "source_checksum": "private_checksum_pending",
            "source_profile": "Armosphera LLC TB/GL export (source software pending); source intake/profile pending private file evidence and owner approval",
            "trial_balance_file_reference": "private_trial_balance_export_pending",
        },
        "evidence": "Sam selected Armosphera LLC's trial balance and general ledger as the first real source-of-record dataset. No real TB/GL file was found in the workspace or vault, so this remains private-file evidence pending.",
        "owner_notes": "Do not use synthetic sample data as real source-of-record data. The Armosphera LLC TB/GL exports and checksums are the next private evidence items before import/reporting readiness.",
    },
    "AI RAG source legal/robots/storage approval": {
        "answers": {
            "accountant_am_approval": "metadata_only_approved",
            "arlis_am_approval": "metadata_only_approved",
            "crawl_policy_status": "disabled_until_owner_legal_robots_approval",
            "datalex_am_approval": "metadata_only_approved",
            "exceptions_or_required_changes": "Robots, copyright, storage, crawl, and index policies must be approved before real ingestion.",
            "index_policy_status": "disabled_until_owner_legal_approval",
            "petekamutner_am_approval": "metadata_only_approved",
            "reviewer_name": "owner_legal_reviewer_pending",
            "robots_policy_status": "pending_review",
            "storage_policy_status": "metadata_only_until_private_policy_approved",
        },
        "evidence": "Sam approved the recommended RAG source candidates for metadata-only use. RAG source approval review package still keeps crawl/index/model-call enablement at zero.",
        "owner_notes": "Keep RAG activation blocked. Official-source order is metadata-approved, but no real crawl, indexing, snippet creation, source-content storage, or model calls should run yet.",
    },
    "Odoo Enterprise AI access decision": {
        "answers": {
            "approval_status": "development_review_only_provider_activation_blocked",
            "credentials_storage_policy": "do_not_store_credentials_in_odoo; external_secret_store_required_if_later_approved",
            "enterprise_ai_access": "not_available_owner_selected_community_rag_primary",
            "fallback_embedding_model": "Metric-AI/armenian-text-embeddings-2-base",
            "fallback_generation_model": "Tweeties/tweety-7b-armenian-v24a",
            "odoo_online_database": "not_configured",
            "primary_copilot_path": "community_rag_primary",
            "proxy_contract_status": "not_applicable_community_rag_primary",
        },
        "evidence": "Sam selected Community RAG as the path. AI copilot path review package has ATE-2 embedding, Tweeties Armenian generation, and required RAG source domains seeded, but activation-ready choices remain zero.",
        "owner_notes": "Use Community RAG as the planning default. Keep all providers/model calls blocked until source/legal/provider activation policy is explicit.",
    },
    "OCA/localization submission preparation": {
        "answers": {
            "approval_status": "development_packaging_review_only_not_published",
            "contribution_policy": "pending_owner_policy; accept changes only after review and tests",
            "deferred_modules": "payroll; live taxservice.am submission; production filings; live bank APIs; production AI activation",
            "license_policy": "pending_owner_legal_confirmation; do not import external code without license review",
            "maintainer_names": "Samvel Stepanyan / Armosphera pending final maintainer list",
            "module_split_policy": "separate installable l10n_am add-ons next to upstream Odoo; no Odoo core patching",
            "repository_url": "local workspace now; future public/OCA repository pending owner decision",
            "submission_target": "local_private_development_first; OCA_style_l10n_armenia_submission_later",
        },
        "evidence": "Module/product/reference catalogs pass with upstream Odoo 19.0 synchronized, 9 custom Armenia modules installed, separate add-ons mounted, and GitHub product research recorded as metadata-only.",
        "owner_notes": "Prepare for OCA-style hygiene, but do not publish, submit upstream, tag release, or certify production readiness until license, maintainer, and contribution policies are approved.",
    },
}


RESEARCH_SOURCES = [
    "docs/odoo-armenia-sync-check-latest.json",
    "docs/odoo-armenia-chart-replacement-review-package-latest.json",
    "docs/odoo-armenia-tax-einvoice-review-package-latest.json",
    "docs/odoo-armenia-ai-copilot-path-review-package-latest.json",
    "docs/odoo-armenia-rag-source-approval-review-package-latest.json",
    "docs/odoo-armenia-first-source-recommended-answer-packet-latest.json",
    "docs/odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json",
    "docs/odoo-armenia-github-product-research-catalog-latest.json",
]


def _fill_template_item(item: dict) -> dict:
    item = json.loads(json.dumps(item))
    template = item["answer_template"]
    recommended = RECOMMENDED_ANSWERS.get(item["name"], {})
    answers = template.get("answers") or {}
    for key in answers:
        answers[key] = str((recommended.get("answers") or {}).get(key, "")).strip()
    template["answers"] = answers
    template["evidence"] = recommended.get("evidence", "")
    template["owner_notes"] = recommended.get("owner_notes", "")
    return item


def build_recommended_bundle(root: Path) -> dict:
    items = load_items(root / ITEM_XML)
    template = build_template(items)
    filled_items = [_fill_template_item(item) for item in template["items"]]
    answered = 0
    evidence_count = 0
    owner_notes_count = 0
    for item in filled_items:
        answer_template = item["answer_template"]
        answered += sum(1 for value in answer_template["answers"].values() if str(value or "").strip())
        evidence_count += 1 if str(answer_template.get("evidence") or "").strip() else 0
        owner_notes_count += 1 if str(answer_template.get("owner_notes") or "").strip() else 0
    return {
        **template,
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_template_path": SOURCE_TEMPLATE,
        "source_kind": "operator_supplied",
        "recommendation_status": "operator_answers_ready_for_no_body_review_only",
        "filled_answer_count": answered,
        "answer_body_filled": True,
        "evidence_present_count": evidence_count,
        "owner_notes_present_count": owner_notes_count,
        "items": filled_items,
        "research_sources": RESEARCH_SOURCES,
        "safety": {
            "contains_recommended_answer_values": True,
            "operator_supplied_by_user_delegation": True,
            "stores_filled_answer_bodies_in_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mappings": False,
            "approves_rag_sources": False,
            "approves_ai_provider": False,
            "approves_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_source_rows": False,
            "publishes_reports": False,
            "calls_external_services": False,
            "connects_to_taxservice": False,
            "starts_mcp_server": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "runs_model_calls": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "production_ready": False,
        },
    }


def render_markdown(bundle: dict) -> str:
    lines = [
        "# Odoo Armenia Recommended Operator Evidence Bundle",
        "",
        f"Generated: `{bundle['generated_at']}`",
        f"Schema: `{bundle['schema']}`",
        f"Recommendation status: `{bundle['recommendation_status']}`",
        f"Source kind: `{bundle['source_kind']}`",
        f"Items: `{bundle['item_count']}`; answered keys: `{bundle['filled_answer_count']}` / `{bundle['answer_key_count_total']}`.",
        f"Evidence rows: `{bundle['evidence_present_count']}` / `{bundle['item_count']}`.",
        "",
        "## Items",
        "",
    ]
    for item in bundle["items"]:
        template = item["answer_template"]
        lines.extend([
            f"### {item['name']}",
            "",
            f"Blocking gate: `{item['blocking_gate']}`",
            f"Evidence: {template['evidence']}",
            "",
            "| Key | Recommended Answer |",
            "| --- | --- |",
        ])
        for key, value in template["answers"].items():
            lines.append(f"| `{key}` | {str(value).replace('|', '/')} |")
        lines.extend(["", f"Owner notes: {template['owner_notes']}", ""])
    lines.extend([
        "## Safety",
        "",
        "- Contains recommended answer values for no-body Odoo preview intake.",
        "- Does not store filled answer bodies in Odoo.",
        "- Does not approve production chart, tax mappings, RAG sources, AI provider activation, source-intake/profile creation, HayHashvapah runtime, taxservice.am, filings, or journals.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-operator-evidence-bundle-recommended-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-operator-evidence-bundle-recommended-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    bundle = build_recommended_bundle(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(bundle, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(bundle)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
