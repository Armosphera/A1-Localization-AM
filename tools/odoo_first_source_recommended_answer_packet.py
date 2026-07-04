#!/usr/bin/env python3
"""Generate researched recommended first-source answers for Odoo Armenia.

The answers are intentionally conservative. They pick Armosphera LLC's trial
balance and general ledger as the first external source-of-record lane, prefer
daily manual CSV exports, and keep the result at source-intake/owner-review
only. This tool does not connect to Odoo, read source rows, create profiles,
create mappings, import files, or post journals.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_first_source_answer_packet import SOURCE_QUESTION_XML, load_source_questions
from odoo_first_source_intake_projection import SOURCE_ANSWER_SCHEMA_VERSION


SCHEMA = "odoo_armenia_first_source_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-first-source-answer-packet-latest.json"
SELECTED_SOURCE_FAMILY = "armenian_software"
SELECTED_IMPORT_MODE = "both"
SELECTED_SOFTWARE_NAME = "Armosphera LLC TB/GL export (source software pending)"
SELECTED_DATASET_OWNER = "Armosphera LLC"
SELECTED_DATASET_DESCRIPTION = "Armosphera LLC trial balance and general ledger"

RECOMMENDED_ANSWERS = {
    "source_family": SELECTED_SOURCE_FAMILY,
    "software_name": SELECTED_SOFTWARE_NAME,
    "software_version": "version_pending_operator_export_metadata",
    "operator_role": "chief_accountant_or_finance_operator",
    "import_scope": SELECTED_IMPORT_MODE,
    "export_cadence": "daily",
    "freshness_tolerance_days": 1,
    "delivery_method": "manual_upload",
    "file_format": "csv",
    "csv_delimiter": ",",
    "export_language": "hy",
    "sample_export_file": {
        "provided": True,
        "file_name": "armosphera-llc-tb-and-gl-private-reference",
        "checksum": "pending_private_tb_gl_file_checksum",
    },
    "header_row_status": "yes",
    "account_code_sample": "1110",
    "currency_source": "single_company_currency",
    "chart_alignment_status": "needs_mapping",
    "trial_balance_headers": (
        "Account Code, Account Name, Opening Debit, Opening Credit, "
        "Period Debit, Period Credit, Closing Debit, Closing Credit"
    ),
    "general_ledger_headers": (
        "Date, Document, Journal, Partner, Account Code, Account Name, "
        "Description, Debit, Credit, Currency"
    ),
    "sample_file_status": "armosphera_llc_tb_gl_private_reference_pending_files_not_in_git",
    "approval_phrase": "I approve this external source intake",
}

OPTIONAL_SOURCE_ANSWERS = {
    "armenian_software_export_menu": "Accounting reports > Trial balance and general ledger export",
}

RESEARCH_SOURCES = [
    {
        "id": "odoo_external_first_source_review_package",
        "title": "Odoo Armenia external first-source import review package",
        "path": "docs/odoo-armenia-external-first-source-import-review-package-latest.json",
        "finding": "All four source families are prepared for TB and GL metadata-only intake, with Armenian accounting software as the recommended default.",
    },
    {
        "id": "odoo_source_question_catalog",
        "title": "Odoo Armenia source-intake questions",
        "path": "custom-addons/l10n_am_external_finance/data/source_intake_questions.xml",
        "finding": "The installed source-intake contract requires 13 profile answers and supports family-specific operator guidance.",
    },
    {
        "id": "odoo_source_answer_templates",
        "title": "Odoo Armenia source-answer templates",
        "path": "custom-addons/l10n_am_external_finance/data/source_answer_templates.xml",
        "finding": "Armenian software, 1C, UAE, and generic CSV/Excel templates are available for both trial balance and general ledger.",
    },
    {
        "id": "github_product_research_catalog",
        "title": "SamStep74/Armosphera product-research catalog",
        "path": "docs/odoo-armenia-github-product-research-catalog-latest.json",
        "finding": "A1 Suite and localization research support external TB/GL reporting cases after chart/VAT/e-invoice parity.",
    },
    {
        "id": "owner_answer_armosphera_llc_tb_gl",
        "title": "Owner answer: first current TB/GL dataset",
        "path": "conversation://2026-07-04-owner-answers",
        "finding": "Sam selected Armosphera LLC's trial balance and general ledger as the first real external-finance dataset.",
    },
]

OWNER_NOTES = (
    "Use these as Sam's recommended first-source answers for the development pilot. "
    "The selected first current dataset is Armosphera LLC's trial balance and "
    "general ledger. The underlying source software/version and actual private "
    "file checksums still need operator export metadata; no source rows are "
    "stored in git. Creating a source-intake packet from these answers is allowed "
    "for owner review, but this does not approve profile creation, mappings, "
    "imports, report publication, Odoo journal posting, or production use."
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _question_for_key(source_questions: dict[str, dict], key: str) -> dict:
    return source_questions.get(key) or {
        "key": key,
        "question": "",
        "guidance": "",
        "example_answer": "",
        "target_field": "",
        "answer_kind": "text",
        "source_family": "all",
        "import_mode": "both",
        "required_for_profile": False,
        "blocks_profile_creation": False,
    }


def _source_answer_rows(source_questions: dict[str, dict]) -> list[dict]:
    import_modes = {"", "both", "trial_balance", "general_ledger"}
    rows = []
    for question in sorted(source_questions.values(), key=lambda row: (int(row.get("sequence") or 0), row.get("key") or "")):
        source_family = question.get("source_family") or "all"
        import_mode = question.get("import_mode") or "both"
        if source_family not in ("all", SELECTED_SOURCE_FAMILY):
            continue
        if import_mode not in import_modes:
            continue
        key = question["key"]
        answer = RECOMMENDED_ANSWERS.get(key, OPTIONAL_SOURCE_ANSWERS.get(key))
        rows.append({
            "question_key": key,
            "source_family": source_family,
            "import_mode": import_mode,
            "target_field": question.get("target_field", ""),
            "answer_kind": question.get("answer_kind", "text"),
            "required_for_profile": bool(question.get("required_for_profile")),
            "blocks_profile_creation": bool(question.get("blocks_profile_creation")),
            "question": question.get("question", ""),
            "guidance": question.get("guidance", ""),
            "example_answer": question.get("example_answer", ""),
            "answer": answer,
        })
    return rows


def build_recommended_packet(root: Path) -> dict:
    source_packet = read_json(root / SOURCE_PACKET)
    source_questions = load_source_questions(root / SOURCE_QUESTION_XML)
    answer_template = dict(source_packet["answer_template"])
    answers = dict(answer_template["answers"])
    answers.update(RECOMMENDED_ANSWERS)
    answer_template["answers"] = answers
    answer_template["evidence"] = (
        "Recommended from the Odoo external first-source review package and source-intake "
        "schema plus Sam's 2026-07-04 owner answer. First current dataset: Armosphera LLC "
        "trial balance and general ledger; source family: armenian_software; import scope: "
        "both; delivery: manual_upload; file format: csv; sample evidence: private metadata "
        "reference only."
    )
    answer_template["owner_notes"] = OWNER_NOTES
    source_answer_import_payload = {
        "schema": SOURCE_ANSWER_SCHEMA_VERSION,
        "source_family": SELECTED_SOURCE_FAMILY,
        "source_family_label": "Armenian accounting software",
        "selected_dataset_owner": SELECTED_DATASET_OWNER,
        "selected_dataset_description": SELECTED_DATASET_DESCRIPTION,
        "import_mode": SELECTED_IMPORT_MODE,
        "import_mode_label": "Trial balance and general ledger",
        "safety": {
            "status": "recommended_answers_only",
            "message": OWNER_NOTES,
            "creates_source_profile": False,
            "imports_source_rows": False,
            "creates_mappings": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "posts_journals": False,
            "owner_approval": False,
        },
        "counts": {
            "questions": len(_source_answer_rows(source_questions)),
            "required_questions": sum(1 for row in _source_answer_rows(source_questions) if row["required_for_profile"]),
            "blocking_questions": sum(1 for row in _source_answer_rows(source_questions) if row["blocks_profile_creation"]),
            "family_guidance_questions": sum(1 for row in _source_answer_rows(source_questions) if row["source_family"] != "all"),
        },
        "answers": _source_answer_rows(source_questions),
    }
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_packet_path": SOURCE_PACKET,
        "source_packet_generated_at": source_packet.get("generated_at", ""),
        "recommendation_status": "source_intake_owner_review_only",
        "selected_source_family": SELECTED_SOURCE_FAMILY,
        "selected_import_mode": SELECTED_IMPORT_MODE,
        "selected_software_name": SELECTED_SOFTWARE_NAME,
        "selected_dataset_owner": SELECTED_DATASET_OWNER,
        "selected_dataset_description": SELECTED_DATASET_DESCRIPTION,
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if str(value or "").strip()),
        "source_intake_answer_count": len(source_answer_import_payload["answers"]),
        "source_intake_required_answer_count": source_answer_import_payload["counts"]["required_questions"],
        "source_intake_payload_ready": True,
        "answer_template": answer_template,
        "source_answer_import_payload": source_answer_import_payload,
        "research_sources": RESEARCH_SOURCES,
        "owner_notes": OWNER_NOTES,
        "safety": {
            "contains_recommended_answer_values": True,
            "contains_source_rows": False,
            "contains_customer_amounts": False,
            "stores_credentials": False,
            "creates_odoo_records": False,
            "creates_source_intake": False,
            "approves_source_intake": False,
            "creates_source_profile": False,
            "creates_mappings": False,
            "imports_files": False,
            "imports_source_rows": False,
            "confirms_batches": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia First Source Recommended Answers",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Recommendation status: `{packet['recommendation_status']}`",
        f"Selected source family: `{packet['selected_source_family']}`",
        f"Selected import mode: `{packet['selected_import_mode']}`",
        f"Selected software/source label: `{packet['selected_software_name']}`",
        f"Selected dataset owner: `{packet['selected_dataset_owner']}`",
        f"Selected dataset: `{packet['selected_dataset_description']}`",
        f"Filled answer keys: `{packet['filled_answer_count']}` / `{packet['answer_key_count']}`",
        "",
        "## Recommended Answers",
        "",
        "| Key | Recommended Answer |",
        "| --- | --- |",
    ]
    for key, value in answers.items():
        rendered = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
        lines.append(f"| `{key}` | {rendered.replace('|', '/')} |")
    lines.extend([
        "",
        "## Odoo Source-Answer Payload",
        "",
        f"- Schema: `{packet['source_answer_import_payload']['schema']}`",
        f"- Questions: `{packet['source_answer_import_payload']['counts']['questions']}`",
        f"- Required questions: `{packet['source_answer_import_payload']['counts']['required_questions']}`",
        f"- Blocking questions: `{packet['source_answer_import_payload']['counts']['blocking_questions']}`",
        "- Payload is suitable for the source-answer import wizard to create a source-intake packet for owner review only.",
        "",
        "## Research Sources",
        "",
    ])
    for source in packet["research_sources"]:
        lines.append(f"- `{source['id']}`: {source['finding']} ({source['path']})")
    lines.extend([
        "",
        "## Owner Notes",
        "",
        packet["owner_notes"],
        "",
        "## Safety",
        "",
        "- Contains only recommended answer values and private sample-file metadata.",
        "- Does not contain source rows or customer amounts.",
        "- Does not approve source intake, create profiles, create mappings, import files, import rows, publish reports, post journals, call external services, or run AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-first-source-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-first-source-recommended-answer-packet-latest.md"))
    args = parser.parse_args()

    root = args.root.resolve()
    packet = build_recommended_packet(root)
    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(packet, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = render_markdown(packet)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
