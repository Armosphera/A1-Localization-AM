#!/usr/bin/env python3
"""Generate researched recommended AI copilot path answers.

The answers are intentionally conservative. They choose the Community Armenian
RAG path as the development planning default per Sam's 2026-07-04 answer,
without treating that as provider/model activation approval. This tool creates
filesystem evidence only; it does not approve provider policy, store
credentials, activate providers, crawl sources, index content, call models, or
mutate accounting records.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_ai_copilot_path_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json"

RECOMMENDED_ANSWERS = {
    "enterprise_ai_access": "not_available_owner_selected_community_rag_primary",
    "odoo_online_database": "not_configured",
    "proxy_contract_status": "not_applicable_community_rag_primary",
    "credentials_storage_policy": "none",
    "primary_copilot_path": "community_rag_primary",
    "fallback_embedding_model": "Metric-AI/armenian-text-embeddings-2-base",
    "fallback_generation_model": "Tweeties/tweety-7b-armenian-v24a",
    "approval_status": "development_review_only_provider_activation_blocked",
}

RESEARCH_SOURCES = [
    {
        "id": "odoo_ai_agents_19",
        "title": "Odoo 19 AI agents documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai/agents.html",
        "finding": "Odoo 19 describes AI agents built from prompts, topics, sources, and tools; this maps to an Enterprise bridge only after lawful provider and database access are confirmed.",
    },
    {
        "id": "odoo_ai_api_keys_19",
        "title": "Odoo 19 AI API keys documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai/apikeys.html",
        "finding": "Odoo AI app settings can manage provider credentials and providers; this project keeps credentials out of Odoo until owner/provider policy is approved.",
    },
    {
        "id": "ate2_huggingface",
        "title": "Metric-AI/armenian-text-embeddings-2-base",
        "url": "https://huggingface.co/Metric-AI/armenian-text-embeddings-2-base",
        "finding": "ATE-2 base is an Armenian text embedding model suitable as the current Community fallback embedding candidate.",
    },
    {
        "id": "tweeties_armenian_huggingface",
        "title": "Tweeties/tweety-7b-armenian-v24a",
        "url": "https://huggingface.co/Tweeties/tweety-7b-armenian-v24a",
        "finding": "Tweeties Armenian 7B is the current Armenian generation candidate for local fallback planning.",
    },
    {
        "id": "odoo_ai_bridge_fallback_catalog",
        "title": "Odoo Armenia AI bridge/fallback catalog",
        "path": "docs/odoo-armenia-ai-bridge-fallback-catalog-latest.json",
        "finding": "Local evidence proves Enterprise bridge metadata, ATE-2, Tweeties, requested source domains, and blocked safety posture are all tracked.",
    },
    {
        "id": "odoo_ai_copilot_review_package",
        "title": "Odoo Armenia AI copilot path review package",
        "path": "docs/odoo-armenia-ai-copilot-path-review-package-latest.json",
        "finding": "The review package compares Enterprise bridge, Community RAG, and hybrid review while keeping activation-ready choices at zero.",
    },
    {
        "id": "odoo_rag_source_approval_review_package",
        "title": "Odoo Armenia RAG source approval review package",
        "path": "docs/odoo-armenia-rag-source-approval-review-package-latest.json",
        "finding": "The four Armenian source domains have metadata-only owner approval recorded and remain blocked from crawl/index until legal/source-policy approval.",
    },
    {
        "id": "owner_answer_community_rag_primary",
        "title": "Owner answer: Community RAG path",
        "path": "conversation://2026-07-04-owner-answers",
        "finding": "Sam answered that Odoo Community RAG should remain the primary path instead of Odoo Enterprise/Odoo Online AI access.",
    },
]

OWNER_NOTES = (
    "Use these as Sam's recommended AI copilot path answers for development "
    "planning. Sam selected Community Armenian RAG as the primary path. "
    "This does not approve AI "
    "provider activation, source crawling, indexing, snippet creation, model "
    "calls, credentials, accounting mutations, filing, or production use."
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
        "recommendation_status": "community_rag_review_provider_activation_blocked",
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if str(value or "").strip()),
        "evidence": answer_template["evidence"],
        "owner_notes": OWNER_NOTES,
        "research_sources": RESEARCH_SOURCES,
        "answer_template": answer_template,
        "safety": {
            "contains_recommended_answer_values": True,
            "stores_real_credentials": False,
            "stores_credentials": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_ai_provider_policy": False,
            "activates_ai_provider": False,
            "calls_odoo_enterprise_ai": False,
            "calls_open_source_models": False,
            "calls_external_services": False,
            "runs_model_calls": False,
            "approves_rag_sources": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "stores_source_content": False,
            "posts_journals": False,
            "files_submissions": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    answers = packet["answer_template"]["answers"]
    lines = [
        "# Odoo Armenia AI Copilot Path Recommended Answers",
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
        "- Development review only.",
        "- Does not approve or activate AI provider policy.",
        "- Does not store credentials.",
        "- Does not call Odoo AI, open-source models, or external services.",
        "- Does not approve RAG sources, crawl, index, create snippets, or store source content.",
        "- Does not post journals, file submissions, or mark production ready.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path, default=Path("docs/odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.json"))
    parser.add_argument("--markdown-out", type=Path, default=Path("docs/odoo-armenia-ai-copilot-path-recommended-answer-packet-latest.md"))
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
