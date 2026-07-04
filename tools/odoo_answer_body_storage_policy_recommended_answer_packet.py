#!/usr/bin/env python3
"""Generate recommended answer-body storage policy answers.

The recommendation keeps filled owner/operator answer bodies outside Odoo.
It allows review of a metadata-only policy, but does not approve private
encrypted answer-body storage, attachments, access-policy changes, or any
production action.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA = "odoo_armenia_answer_body_storage_policy_recommended_answer_packet.v1"
SOURCE_PACKET = "docs/odoo-armenia-answer-body-storage-policy-answer-packet-latest.json"

RECOMMENDED_ANSWERS = {
    "storage_policy": "metadata_only",
    "allowed_storage_location": "outside_odoo_private_reference",
    "encryption_required": "yes_before_any_private_storage",
    "retention_policy": "metadata_only_no_body_retention_until_policy_approved",
    "operator_access_policy": "owner_approved_operator_roles_only_metadata_in_odoo",
    "approval_status": "approved_metadata_only",
}

RESEARCH_SOURCES = [
    {
        "id": "operator_bundle_preview",
        "title": "Operator bundle preview safety model",
        "path": "docs/odoo-armenia-sync-check-latest.json",
        "finding": "Current previews prove answer-key, hash, status, and evidence counters without retaining filled answer bodies.",
    },
    {
        "id": "answer_body_storage_packet",
        "title": "Blank answer-body storage policy packet",
        "path": SOURCE_PACKET,
        "finding": "The focused packet already recommends metadata-only handling until private encrypted storage is explicitly approved.",
    },
    {
        "id": "operator_decision_board",
        "title": "Owner Decision Board answer-body decision",
        "path": "docs/odoo-armenia-owner-decision-packet-latest.json",
        "finding": "The answer-body storage decision is ready for policy review but must not store answer bodies or clear production gates.",
    },
    {
        "id": "agent_vault_private_references",
        "title": "Private reference handoff pattern",
        "path": "~/.agent_vault/outputs/",
        "finding": "Use private reference artifacts and vault handoffs for sensitive context; keep Odoo records metadata-only until a separate storage policy is approved.",
    },
]

OWNER_NOTES = (
    "Use these as Sam's recommended answer-body storage policy answers for "
    "development review. Odoo should keep no-body previews as the supported "
    "path: hashes, counts, statuses, missing/unknown key names, and private "
    "reference pointers are acceptable, but filled answer bodies stay outside "
    "Odoo. Any future private encrypted storage must receive a separate owner "
    "and security review before implementation."
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def research_evidence() -> str:
    parts = []
    for source in RESEARCH_SOURCES:
        parts.append(f"{source['id']}: {source['finding']} ({source['path']})")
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
        "recommendation_status": "metadata_only_review_no_answer_body_storage",
        "answer_key_count": len(answers),
        "filled_answer_count": sum(1 for value in answers.values() if str(value or "").strip()),
        "evidence": answer_template["evidence"],
        "owner_notes": OWNER_NOTES,
        "research_sources": RESEARCH_SOURCES,
        "answer_template": answer_template,
        "safety": {
            "contains_recommended_answer_values": True,
            "metadata_only_policy_review": True,
            "stores_filled_answer_bodies_in_odoo": False,
            "enables_answer_body_storage": False,
            "approves_private_storage": False,
            "writes_attachments": False,
            "writes_private_storage": False,
            "changes_access_policy": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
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
        "# Odoo Armenia Answer-Body Storage Policy Recommended Answers",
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
        lines.append(f"| `{source['title']}` | {source['finding']} |")
    lines.extend([
        "",
        "## Owner Notes",
        "",
        packet["owner_notes"],
        "",
        "## Safety",
        "",
        "- Metadata-only policy review.",
        "- Does not store filled answer bodies in Odoo.",
        "- Does not enable answer-body storage or approve private storage.",
        "- Does not write attachments, write private storage, or change access policy.",
        "- Does not create Odoo records or clear owner gates.",
        "- Does not store credentials, call services, call AI models, post journals, or file submissions.",
        "- Does not mark production ready.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--json-out",
        type=Path,
        default=Path("docs/odoo-armenia-answer-body-storage-policy-recommended-answer-packet-latest.json"),
    )
    parser.add_argument(
        "--markdown-out",
        type=Path,
        default=Path("docs/odoo-armenia-answer-body-storage-policy-recommended-answer-packet-latest.md"),
    )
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
