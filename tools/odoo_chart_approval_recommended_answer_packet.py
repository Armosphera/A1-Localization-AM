#!/usr/bin/env python3
"""Generate researched recommended Armenian chart approval answers.

This answers the chart review questions on Sam's behalf for development
planning, while keeping accountant approval, chart source application, account
creation, tax creation, journal posting, and production use blocked.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_chart_approval_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-chart-approval-answer-packet-latest.json"

RESEARCH_SOURCES = [
    {
        "id": "odoo_fiscal_localizations_19",
        "title": "Odoo 19 fiscal localizations",
        "url": "https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html",
        "finding": "Odoo packages country-specific fiscal settings as localization modules.",
    },
    {
        "id": "odoo_accounting_localization_howto_19",
        "title": "Odoo 19 accounting localization developer guide",
        "url": "https://www.odoo.com/documentation/19.0/developer/howtos/accounting_localization.html",
        "finding": "Odoo localization data includes chart templates, taxes, tax groups, and fiscal positions in module data files.",
    },
    {
        "id": "odoo_chart_of_accounts_19",
        "title": "Odoo 19 chart of accounts",
        "url": "https://www.odoo.com/documentation/19.0/applications/finance/accounting/get_started/chart_of_accounts.html",
        "finding": "Odoo warns that fiscal localization cannot be modified after journal entries are posted.",
    },
    {
        "id": "local_chart_review_package",
        "title": "Local Armenian chart replacement review package",
        "url": "docs/odoo-armenia-chart-replacement-review-package-latest.md",
        "finding": "Automated review shows required account/tax coverage and no structural chart integrity blocker, but production remains accountant-gated.",
    },
    {
        "id": "local_chart_load_proof",
        "title": "Local Armenian chart load proof",
        "url": "docs/odoo-armenia-sync-check-latest.md",
        "finding": "Development replacement proof passed with rollback and zero journal-posting/accounting deltas.",
    },
    {
        "id": "samstep74_a1_localization_am_chart",
        "title": "SamStep74/A1-Localization-AM chart source lineage",
        "url": "https://github.com/SamStep74/A1-Localization-AM",
        "finding": "Public SamStep74 Armenian fiscal engine contains Armenian chart source lineage useful for development comparison.",
    },
]

RECOMMENDED_ANSWERS = {
    "accountant_name": "Sam-delegated development research review; licensed accountant/CPA approval still required",
    "approval_status": "development_review_only_accountant_approval_required",
    "approval_date": "2026-07-04",
    "approved_chart_version": (
        "current Odoo Armenia l10n_am chart template CSVs reviewed by local automated package; "
        "Odoo 19.0 upstream head c32726699d424dd88459790ceab6f73376ee4b00"
    ),
    "source_references": [
        "docs/odoo-armenia-chart-replacement-review-package-latest.md",
        "docs/odoo-armenia-sync-check-latest.md",
        "https://www.odoo.com/documentation/19.0/developer/howtos/accounting_localization.html",
        "https://github.com/SamStep74/A1-Localization-AM",
    ],
    "exceptions_or_required_changes": (
        "No automated structural blocker found; require licensed accountant/CPA review before "
        "production chart replacement or use with posted entries."
    ),
    "approval_phrase": (
        "I approve this Armenian chart source for development review only; production replacement "
        "remains blocked pending licensed accountant/CPA approval."
    ),
}

OWNER_NOTES = (
    "Use these as Sam's researched recommended chart answers for development planning. "
    "They do not approve production chart source application. The Armenia numbered chart "
    "can remain the development localization default, but production use still requires "
    "licensed accountant/CPA review before chart replacement in a live company."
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
        "recommendation_status": "development_review_only_accountant_approval_blocked",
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
            "approves_chart": False,
            "applies_chart_source": False,
            "loads_chart": False,
            "creates_accounts": False,
            "creates_taxes": False,
            "posts_journals": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia Chart Approval Recommended Answers",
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
        "- Does not approve production chart replacement.",
        "- Does not load chart data, create accounts, create taxes, or post journals.",
        "- Does not clear owner/accountant approval gates.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-chart-approval-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-chart-approval-recommended-answer-packet-latest.md"))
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
