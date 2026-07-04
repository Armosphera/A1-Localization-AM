#!/usr/bin/env python3
"""Generate researched recommended RAG source-policy answers.

The answers record a conservative source-policy posture for Armenian
accounting/tax RAG. Sam approved the recommended source candidates for
metadata-only use on 2026-07-04, but real crawl, source storage, indexing,
snippets, and model calls remain blocked until legal/robots approval is
explicit.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_rag_source_policy_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-rag-source-policy-answer-packet-latest.json"

RECOMMENDED_ANSWERS = {
    "reviewer_name": "Sam-delegated development research review; legal approval still required",
    "arlis_am_approval": "metadata_only_approved",
    "petekamutner_am_approval": "metadata_only_approved",
    "datalex_am_approval": "metadata_only_approved",
    "accountant_am_approval": "metadata_only_approved",
    "robots_policy_status": "pending_review",
    "storage_policy_status": "metadata_only",
    "crawl_policy_status": "disabled",
    "index_policy_status": "blocked",
    "exceptions_or_required_changes": (
        "Legal/robots/copyright review must approve exact source use, storage, "
        "crawl/index limits, retention, and citation policy before real ingestion."
    ),
}

RESEARCH_SOURCES = [
    {
        "id": "arlis_am",
        "title": "ARLIS Armenian Legal Information System",
        "url": "https://arlis.am/",
        "finding": "ARLIS is the primary Armenian legal acts source candidate; use is still metadata-only pending legal/robots/copyright approval.",
    },
    {
        "id": "petekamutner_am",
        "title": "State Revenue Committee / petekamutner.am",
        "url": "https://www.petekamutner.am/",
        "finding": "The Armenian tax authority source is a primary candidate for tax guidance and forms; real ingestion remains blocked pending source policy approval.",
    },
    {
        "id": "datalex_am",
        "title": "DataLex judicial information system",
        "url": "https://datalex.am/",
        "finding": "DataLex exposes Armenian judicial/case-law search surfaces useful for legal context; real ingestion remains blocked pending source policy approval.",
    },
    {
        "id": "accountant_am",
        "title": "accountant.am",
        "url": "https://accountant.am/",
        "finding": "Accountant.am is useful as a professional/accounting interpretation source candidate, but it should rank below official sources and requires explicit usage approval.",
    },
    {
        "id": "odoo_rag_source_approval_review_package",
        "title": "Odoo Armenia RAG source approval review package",
        "path": "docs/odoo-armenia-rag-source-approval-review-package-latest.json",
        "finding": "Local review evidence tracks four source packets with metadata-only owner approval recorded; legal, robots, storage, crawl, and index policy remain blocked.",
    },
    {
        "id": "odoo_rag_ingestion_checklist",
        "title": "Odoo Armenia RAG ingestion checklist",
        "path": "docs/odoo-armenia-sync-check-latest.json",
        "finding": "The sync checker proves the ingestion checklist is metadata-only and no crawl/index/model-call attempts are enabled.",
    },
    {
        "id": "odoo_ai_copilot_review_package",
        "title": "Odoo Armenia AI copilot path review package",
        "path": "docs/odoo-armenia-ai-copilot-path-review-package-latest.json",
        "finding": "Community RAG is the selected path, but it can activate only after source policy and model/provider policy gates are closed.",
    },
    {
        "id": "owner_answer_metadata_only_sources",
        "title": "Owner answer: metadata-only source use",
        "path": "conversation://2026-07-04-owner-answers",
        "finding": "Sam approved all recommended source candidates for metadata-only use; crawling/indexing remains blocked pending legal/robots review.",
    },
]

OWNER_NOTES = (
    "Use these as Sam's recommended RAG source-policy answers for development "
    "planning. Sam approved the four requested sources for metadata-only use. "
    "Official sources should be ranked first, accountant.am should be treated "
    "as secondary professional context, and no source content may be crawled, "
    "stored, indexed, embedded, summarized, or used in model calls until "
    "legal/robots/storage approval is explicit."
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def research_evidence() -> str:
    parts = []
    for source in RESEARCH_SOURCES:
        ref = source.get("url") or source.get("path")
        parts.append(f"{source['id']}: {source['finding']} ({ref})")
    return "; ".join(parts)


def build_recommended_packet(root: Path) -> dict:
    source_packet = read_json(root / SOURCE_PACKET)
    answer_template = dict(source_packet["answer_template"])
    answers = dict(answer_template["answers"])
    answers.update(RECOMMENDED_ANSWERS)
    answer_template["answers"] = answers
    answer_template["evidence"] = research_evidence()
    answer_template["owner_notes"] = OWNER_NOTES
    return {
        "schema": SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_packet_path": SOURCE_PACKET,
        "source_packet_generated_at": source_packet.get("generated_at", ""),
        "decision_id": source_packet.get("decision_id", ""),
        "title": source_packet.get("title", ""),
        "recommendation_status": "source_policy_review_only_no_crawl_no_index",
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if str(value or "").strip()),
        "evidence": answer_template["evidence"],
        "owner_notes": OWNER_NOTES,
        "research_sources": RESEARCH_SOURCES,
        "answer_template": answer_template,
        "safety": {
            "contains_recommended_answer_values": True,
            "source_policy_review_only": True,
            "stores_filled_answer_bodies_in_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_sources": False,
            "applies_source_policy": False,
            "updates_ai_sources": False,
            "stores_source_content": False,
            "creates_rag_snippets": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "stores_credentials": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "posts_journals": False,
            "files_submissions": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia RAG Source Policy Recommended Answers",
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
        lines.append(f"| `{key}` | {str(value).replace('|', '/')} |")
    lines.extend([
        "",
        "## Research Sources",
        "",
        "| Source | Finding |",
        "| --- | --- |",
    ])
    for source in packet["research_sources"]:
        ref = source.get("url") or source.get("path")
        label = source["title"]
        if source.get("url"):
            label = f"[{label}]({source['url']})"
        else:
            label = f"`{label}`"
        lines.append(f"| {label} | {source['finding']} |")
    lines.extend([
        "",
        "## Owner Notes",
        "",
        packet["owner_notes"],
        "",
        "## Safety",
        "",
        "- Source-policy review only.",
        "- Does not approve sources or apply source-policy changes.",
        "- Does not crawl, index, store source content, create snippets, or store credentials.",
        "- Does not call external services or AI models.",
        "- Does not post journals, file submissions, or mark production ready.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.md"))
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
