#!/usr/bin/env python3
"""Generate researched recommended tax/e-invoice answers for Odoo Armenia.

This fills the CPA/SRC question packet for development planning. It keeps tax
mapping approval, native account-report implementation, Tax Service filing,
e-invoice signing/submission, and production use blocked until real CPA/legal
and SRC/provider approval exists.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_tax_einvoice_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-tax-einvoice-answer-packet-latest.json"

RESEARCH_SOURCES = [
    {
        "id": "arlis_tax_code",
        "title": "Tax Code of the Republic of Armenia",
        "url": "https://www.arlis.am/en/acts/205620",
        "finding": "Official Armenian tax code source for tax relations, taxes, fees, tax rates, calculation, payment, and liabilities.",
    },
    {
        "id": "taxservice_einvoice_portal",
        "title": "Armenian Tax Service e-invoice portal",
        "url": "https://e-invoice.taxservice.am/",
        "finding": "Official e-invoice portal for issuing tax invoices and related electronic books.",
    },
    {
        "id": "taxservice_invoice_wsdl",
        "title": "Armenian Tax Service invoiceService WSDL",
        "url": "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl",
        "finding": "Public SOAP WSDL/schema reference for Armenian Tax Service invoice service review.",
    },
    {
        "id": "odoo_fiscal_localizations_19",
        "title": "Odoo 19 fiscal localizations",
        "url": "https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html",
        "finding": "Odoo fiscal localizations are country-specific add-ons related mainly to Accounting and adjacent apps.",
    },
    {
        "id": "local_tax_einvoice_review_package",
        "title": "Local tax/e-invoice review package",
        "url": "docs/odoo-armenia-tax-einvoice-review-package-latest.md",
        "finding": "Local review package has 11 metadata-only mapping rows; all remain CPA/SRC review-gated.",
    },
    {
        "id": "local_hayhashvapah_catalog",
        "title": "Local HayHashvapah MCP connector catalog",
        "url": "docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md",
        "finding": "Odoo-side HayHashvapah MCP tool contracts are seeded disabled; private HayHashvapah MAX API app is discovered, but exact MCP/API adapter contract and Tax Service credentials remain blocked.",
    },
    {
        "id": "private_hayhashvapah_max_app",
        "title": "Armosphera/A1-SMB-HH-HY-MAX",
        "url": "https://github.com/Armosphera/A1-SMB-HH-HY-MAX",
        "finding": "Authenticated private HayHashvapah MAX API source was found at ref 4f1dac9bf4763b267e07ef5a222fdff95a307d6e; no explicit MCP server entrypoint was found.",
    },
    {
        "id": "samstep74_a1_localization_am",
        "title": "SamStep74/A1-Localization-AM",
        "url": "https://github.com/SamStep74/A1-Localization-AM",
        "finding": "Public SamStep74 Armenian fiscal/e-invoice source lineage for comparison and test coverage, not a production approval source.",
    },
]

RECOMMENDED_ANSWERS = {
    "reviewer_name": "Sam-delegated development research review; CPA/legal/SRC approval still required",
    "vat_rate_confirmed": (
        "not_officially_confirmed; current VAT rows are selected for CPA review only and remain "
        "metadata-only pending ARLIS/SRC review"
    ),
    "profit_tax_rate_confirmed": (
        "not_officially_confirmed; current profit-tax rows are selected for CPA review only and "
        "remain metadata-only pending ARLIS/SRC review"
    ),
    "employee_withholding_rate_confirmed": (
        "not_officially_confirmed; employee withholding row is selected for CPA review only and "
        "remains metadata-only pending ARLIS/SRC review"
    ),
    "src_reference_urls": [
        "https://www.arlis.am/en/acts/205620",
        "https://e-invoice.taxservice.am/",
        "https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl",
        "docs/odoo-armenia-tax-einvoice-review-package-latest.md",
        "docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md",
    ],
    "approved_mapping_rows": "none approved; all 11 current metadata rows remain needs_cpa_review",
    "src_schema_version": (
        "blocked_pending_hayhashvapah_api_adapter_or_exact_mcp_and_taxservice_contract; "
        "private HayHashvapah MAX API app discovered, public WSDL/user-guide references "
        "are recorded for review only"
    ),
    "provider_contract_status": "blocked_pending_api_adapter_or_exact_mcp_contract_and_taxservice_credentials",
    "approval_status": "development_review_only_cpa_src_approval_required",
}

OWNER_NOTES = (
    "Use these as Sam's researched recommended tax/e-invoice answers for development planning. "
    "They intentionally do not approve tax mapping rows, account-report implementation, Tax "
    "Service filing, e-invoice signing/submission, provider credentials, or production use. "
    "The safe next action is CPA/legal/SRC contract review only."
)


def research_evidence() -> str:
    return "; ".join(
        f"{source['id']}: {source['finding']} ({source['url']})"
        for source in RESEARCH_SOURCES
    )


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def build_recommended_packet(root: Path) -> dict:
    source_packet = read_json(root / SOURCE_PACKET)
    answer_template = dict(source_packet["answer_template"])
    answers = dict(answer_template["answers"])
    answers.update(RECOMMENDED_ANSWERS)
    answer_template["answers"] = answers
    evidence = research_evidence()
    answer_template["evidence"] = evidence
    answer_template["owner_notes"] = OWNER_NOTES
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_packet_path": SOURCE_PACKET,
        "source_packet_generated_at": source_packet.get("generated_at", ""),
        "decision_id": source_packet.get("decision_id", ""),
        "title": source_packet.get("title", ""),
        "recommendation_status": "development_review_only_cpa_src_approval_blocked",
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if value),
        "evidence": evidence,
        "owner_notes": OWNER_NOTES,
        "research_sources": RESEARCH_SOURCES,
        "answer_template": answer_template,
        "safety": {
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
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
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia Tax/E-Invoice Recommended Answers",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Recommendation status: `{packet['recommendation_status']}`",
        f"Filled answer keys: `{packet['filled_answer_count']}` / `{packet['answer_key_count']}`",
        "",
        "## Recommended Answers",
        "",
        "| Key | Recommended Answer |",
        "| --- | --- |",
    ]
    for key, value in answers.items():
        rendered = ", ".join(value) if isinstance(value, list) else str(value)
        lines.append(f"| `{key}` | {rendered.replace('|', '/')} |")
    lines.extend([
        "",
        "## Research Sources",
        "",
        "| Source | Finding |",
        "| --- | --- |",
    ])
    for source in packet["research_sources"]:
        lines.append(f"| [{source['title']}]({source['url']}) | {source['finding']} |")
    lines.extend([
        "",
        "## Owner Notes",
        "",
        packet["owner_notes"],
        "",
        "## Safety",
        "",
        "- Development review only.",
        "- Does not approve tax mappings, account reports, filings, or e-invoice submission.",
        "- Does not connect to Tax Service, sign invoices, store credentials, or post journals.",
        "- Does not clear CPA/SRC approval gates.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-tax-einvoice-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-tax-einvoice-recommended-answer-packet-latest.md"))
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
