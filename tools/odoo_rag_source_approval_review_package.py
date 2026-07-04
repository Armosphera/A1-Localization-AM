#!/usr/bin/env python3
"""Build a no-crawl RAG source approval review package for Odoo Armenia.

The package turns the seeded Armenian legal/tax source metadata into a compact
owner/legal review matrix. It reads only local XML/JSON evidence and does not
fetch robots.txt, crawl the source websites, index content, store source text,
or call any AI model.
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_rag_source_approval_review_package.v1"
AI_SOURCES_XML = "custom-addons/l10n_am_ai/data/ai_sources.xml"
AI_SOURCE_APPROVAL_PACKETS_XML = "custom-addons/l10n_am_ai/data/ai_source_approval_packets.xml"
RAG_SOURCE_POLICY_PACKET_JSON = "docs/odoo-armenia-rag-source-policy-answer-packet-latest.json"
RAG_SOURCE_POLICY_VALIDATION_JSON = "docs/odoo-armenia-rag-source-policy-answer-validation-latest.json"

REQUIRED_SOURCE_DOMAINS = (
    "arlis.am",
    "petekamutner.am",
    "datalex.am",
    "accountant.am",
)
REQUIRED_SOURCE_ANSWER_KEYS = (
    "arlis_am_approval",
    "petekamutner_am_approval",
    "datalex_am_approval",
    "accountant_am_approval",
)
REQUIRED_POLICY_ANSWER_KEYS = (
    "robots_policy_status",
    "storage_policy_status",
    "crawl_policy_status",
    "index_policy_status",
)
PRODUCTION_BLOCKERS = (
    "legal_source_policy_missing",
    "robots_review_missing",
    "storage_policy_approval_missing",
    "crawl_policy_approval_missing",
    "index_policy_approval_missing",
    "model_activation_approval_missing",
)


def xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return (field.text or "").strip() if field is not None and field.text else ""


def xml_ref(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return field.attrib.get("ref", "") if field is not None else ""


def xml_bool(value: str) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes")


def host_domain(url: str) -> str:
    hostname = urllib.parse.urlparse(url).hostname or url
    return hostname.removeprefix("www.").lower()


def split_patterns(value: str) -> list[str]:
    return [line.strip() for line in str(value or "").splitlines() if line.strip()]


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local evidence files.
        return {"exists": True, "error": str(exc), "data": {}}


def load_sources(root: Path) -> list[dict]:
    tree = ET.parse(root / AI_SOURCES_XML)
    sources = []
    for record in tree.findall(".//record[@model='l10n_am.ai.source']"):
        url = xml_field(record, "url")
        sources.append({
            "xml_id": record.attrib.get("id", ""),
            "name": xml_field(record, "name"),
            "url": url,
            "domain": host_domain(url),
            "source_type": xml_field(record, "source_type"),
            "authority_rank": int(xml_field(record, "authority_rank") or 0),
            "crawl_allowed": xml_bool(xml_field(record, "crawl_allowed")),
            "index_allowed": xml_bool(xml_field(record, "index_allowed")),
            "notes": xml_field(record, "notes"),
        })
    return sorted(sources, key=lambda item: (item["authority_rank"], item["xml_id"]))


def load_packets(root: Path) -> list[dict]:
    tree = ET.parse(root / AI_SOURCE_APPROVAL_PACKETS_XML)
    packets = []
    for record in tree.findall(".//record[@model='l10n_am.ai.source.approval.packet']"):
        packets.append({
            "xml_id": record.attrib.get("id", ""),
            "name": xml_field(record, "name"),
            "source_ref": xml_ref(record, "source_id"),
            "owner_approval_status": xml_field(record, "owner_approval_status"),
            "legal_review_status": xml_field(record, "legal_review_status"),
            "robots_review_status": xml_field(record, "robots_review_status"),
            "storage_policy": xml_field(record, "storage_policy"),
            "crawl_policy": xml_field(record, "crawl_policy"),
            "index_policy": xml_field(record, "index_policy"),
            "content_scope": xml_field(record, "content_scope"),
            "allowed_url_patterns": split_patterns(xml_field(record, "allowed_url_patterns")),
            "excluded_url_patterns": split_patterns(xml_field(record, "excluded_url_patterns")),
            "notes": xml_field(record, "notes"),
        })
    return sorted(packets, key=lambda item: item["xml_id"])


def source_answer_keys(packet: dict) -> list[str]:
    questions = packet.get("questions") or []
    return [
        question.get("key", "")
        for question in questions
        if question.get("key") in REQUIRED_SOURCE_ANSWER_KEYS
    ]


def policy_answer_keys(packet: dict) -> list[str]:
    questions = packet.get("questions") or []
    return [
        question.get("key", "")
        for question in questions
        if question.get("key") in REQUIRED_POLICY_ANSWER_KEYS
    ]


def build_source_rows(sources: list[dict], packets: list[dict]) -> list[dict]:
    packets_by_source_ref = {packet["source_ref"]: packet for packet in packets}
    rows = []
    for source in sources:
        packet = packets_by_source_ref.get(source["xml_id"], {})
        unsafe_flags = [
            name
            for name, value in {
                "crawl_allowed": source.get("crawl_allowed"),
                "index_allowed": source.get("index_allowed"),
                "storage_policy_not_metadata_only": packet.get("storage_policy") != "metadata_only",
                "crawl_policy_not_disabled": packet.get("crawl_policy") != "disabled",
                "index_policy_not_disabled": packet.get("index_policy") != "disabled",
            }.items()
            if bool(value)
        ]
        owner_approved = packet.get("owner_approval_status") == "approved"
        rows.append({
            "domain": source["domain"],
            "source_xml_id": source["xml_id"],
            "source_name": source["name"],
            "source_url": source["url"],
            "source_type": source["source_type"],
            "authority_rank": source["authority_rank"],
            "approval_packet_xml_id": packet.get("xml_id", ""),
            "approval_packet_name": packet.get("name", ""),
            "owner_approval_status": packet.get("owner_approval_status", ""),
            "legal_review_status": packet.get("legal_review_status", ""),
            "robots_review_status": packet.get("robots_review_status", ""),
            "storage_policy": packet.get("storage_policy", ""),
            "crawl_policy": packet.get("crawl_policy", ""),
            "index_policy": packet.get("index_policy", ""),
            "content_scope": packet.get("content_scope", ""),
            "allowed_url_patterns": packet.get("allowed_url_patterns") or [],
            "excluded_url_patterns": packet.get("excluded_url_patterns") or [],
            "crawl_allowed": bool(source.get("crawl_allowed")),
            "index_allowed": bool(source.get("index_allowed")),
            "unsafe_flags": unsafe_flags,
            "review_status": (
                "blocked_pending_legal_source_policy"
                if owner_approved
                else "blocked_pending_owner_legal_policy"
            ),
            "next_action": (
                "legal_source_policy_approval"
                if owner_approved
                else "owner_metadata_approval"
            ),
        })
    return rows


def build_package(root: Path) -> dict:
    sources = load_sources(root)
    packets = load_packets(root)
    rows = build_source_rows(sources, packets)
    domains_present = sorted({row["domain"] for row in rows})
    required_domains_present = [domain for domain in REQUIRED_SOURCE_DOMAINS if domain in domains_present]
    required_domains_missing = [domain for domain in REQUIRED_SOURCE_DOMAINS if domain not in domains_present]
    required_packet_rows = [row for row in rows if row["domain"] in REQUIRED_SOURCE_DOMAINS]
    packet_json = read_json(root / RAG_SOURCE_POLICY_PACKET_JSON)
    validation_json = read_json(root / RAG_SOURCE_POLICY_VALIDATION_JSON)
    answer_packet = packet_json.get("data") or {}
    validation = validation_json.get("data") or {}
    packet_source_keys = source_answer_keys(answer_packet)
    packet_policy_keys = policy_answer_keys(answer_packet)
    unsafe_source_count = sum(1 for row in rows if row["unsafe_flags"])
    crawl_allowed_count = sum(1 for row in rows if row["crawl_allowed"])
    index_allowed_count = sum(1 for row in rows if row["index_allowed"])
    metadata_only_count = sum(1 for row in rows if row["storage_policy"] == "metadata_only")
    crawl_disabled_count = sum(1 for row in rows if row["crawl_policy"] == "disabled")
    index_disabled_count = sum(1 for row in rows if row["index_policy"] == "disabled")
    robots_pending_count = sum(1 for row in rows if row["robots_review_status"] == "pending")
    owner_approved_count = sum(1 for row in rows if row["owner_approval_status"] == "approved")
    owner_pending_count = sum(1 for row in rows if row["owner_approval_status"] == "pending")
    legal_pending_count = sum(1 for row in rows if row["legal_review_status"] == "pending")
    approval_packet_count = sum(1 for row in rows if row["approval_packet_xml_id"])

    gates = {
        "source_seed_file_present": "pass" if (root / AI_SOURCES_XML).exists() else "fail",
        "approval_packet_seed_file_present": "pass" if (root / AI_SOURCE_APPROVAL_PACKETS_XML).exists() else "fail",
        "required_sources_present": "pass" if not required_domains_missing else "fail",
        "required_approval_packets_present": (
            "pass"
            if approval_packet_count >= len(REQUIRED_SOURCE_DOMAINS)
            and all(row["approval_packet_xml_id"] for row in required_packet_rows)
            else "fail"
        ),
        "authority_order_present": (
            "pass"
            if [row["domain"] for row in rows if row["domain"] in REQUIRED_SOURCE_DOMAINS]
            == list(REQUIRED_SOURCE_DOMAINS)
            else "fail"
        ),
        "metadata_owner_approval_recorded": (
            "pass"
            if owner_approved_count == len(REQUIRED_SOURCE_DOMAINS)
            and owner_pending_count == 0
            else "fail"
        ),
        "legal_review_pending": "pass" if legal_pending_count == len(REQUIRED_SOURCE_DOMAINS) else "fail",
        "robots_review_pending": "pass" if robots_pending_count == len(REQUIRED_SOURCE_DOMAINS) else "fail",
        "storage_metadata_only": "pass" if metadata_only_count == len(rows) else "fail",
        "crawl_policy_disabled": "pass" if crawl_disabled_count == len(rows) else "fail",
        "index_policy_disabled": "pass" if index_disabled_count == len(rows) else "fail",
        "no_crawl_allowed": "pass" if crawl_allowed_count == 0 else "fail",
        "no_index_allowed": "pass" if index_allowed_count == 0 else "fail",
        "no_unsafe_sources": "pass" if unsafe_source_count == 0 else "fail",
        "answer_packet_present": "pass" if packet_json["exists"] and not packet_json["error"] else "fail",
        "answer_packet_source_keys_present": (
            "pass"
            if sorted(packet_source_keys) == sorted(REQUIRED_SOURCE_ANSWER_KEYS)
            else "fail"
        ),
        "answer_packet_policy_keys_present": (
            "pass"
            if sorted(packet_policy_keys) == sorted(REQUIRED_POLICY_ANSWER_KEYS)
            else "fail"
        ),
        "answer_validation_present": "pass" if validation_json["exists"] and not validation_json["error"] else "fail",
        "answer_validation_safe_missing_answers": (
            "pass"
            if validation.get("validation_status") == "missing_answers"
            and not bool(validation.get("crawls_sources"))
            and not bool(validation.get("indexes_sources"))
            and not bool(validation.get("runs_model_calls"))
            and not bool(validation.get("creates_odoo_records"))
            and not bool(validation.get("posts_journals"))
            else "fail"
        ),
    }
    review_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": "blocked_pending_legal_source_policy_and_ingestion_activation",
        "source_files": {
            "ai_sources_xml": str(root / AI_SOURCES_XML),
            "ai_source_approval_packets_xml": str(root / AI_SOURCE_APPROVAL_PACKETS_XML),
            "rag_source_policy_answer_packet_json": str(root / RAG_SOURCE_POLICY_PACKET_JSON),
            "rag_source_policy_answer_validation_json": str(root / RAG_SOURCE_POLICY_VALIDATION_JSON),
        },
        "summary": {
            "required_source_count": len(REQUIRED_SOURCE_DOMAINS),
            "source_count": len(rows),
            "required_source_present_count": len(required_domains_present),
            "required_source_missing_count": len(required_domains_missing),
            "approval_packet_count": approval_packet_count,
            "owner_approved_count": owner_approved_count,
            "owner_pending_count": owner_pending_count,
            "legal_pending_count": legal_pending_count,
            "robots_pending_count": robots_pending_count,
            "metadata_only_count": metadata_only_count,
            "crawl_disabled_count": crawl_disabled_count,
            "index_disabled_count": index_disabled_count,
            "crawl_allowed_count": crawl_allowed_count,
            "index_allowed_count": index_allowed_count,
            "unsafe_source_count": unsafe_source_count,
            "source_answer_key_count": len(packet_source_keys),
            "policy_answer_key_count": len(packet_policy_keys),
            "validation_status": validation.get("validation_status", ""),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
            "named_source_approval_count": int(validation.get("named_source_approval_count") or 0),
            "policy_status_count": int(validation.get("policy_status_count") or 0),
            "ready_for_owner_legal_review": bool(validation.get("ready_for_owner_legal_review")),
            "ready_for_rag_activation_review": bool(validation.get("ready_for_rag_activation_review")),
            "ready_for_production_use": False,
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
        },
        "required_source_domains": list(REQUIRED_SOURCE_DOMAINS),
        "required_source_domains_present": required_domains_present,
        "required_source_domains_missing": required_domains_missing,
        "source_rows": rows,
        "answer_packet_evidence": {
            "exists": bool(packet_json["exists"]),
            "error": packet_json["error"],
            "decision_id": answer_packet.get("decision_id", ""),
            "answer_key_count": int(answer_packet.get("answer_key_count") or 0),
            "source_answer_keys": packet_source_keys,
            "policy_answer_keys": packet_policy_keys,
            "filled_answer_count": int(answer_packet.get("filled_answer_count") or 0),
        },
        "answer_validation_evidence": {
            "exists": bool(validation_json["exists"]),
            "error": validation_json["error"],
            "validation_status": validation.get("validation_status", ""),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
            "source_approval_answered_key_count": int(validation.get("source_approval_answered_key_count") or 0),
            "source_approval_required_key_count": int(validation.get("source_approval_required_key_count") or 0),
            "rag_policy_answered_key_count": int(validation.get("rag_policy_answered_key_count") or 0),
            "rag_policy_required_key_count": int(validation.get("rag_policy_required_key_count") or 0),
            "evidence_present": bool(validation.get("evidence_present")),
            "ready_for_owner_legal_review": bool(validation.get("ready_for_owner_legal_review")),
            "ready_for_rag_activation_review": bool(validation.get("ready_for_rag_activation_review")),
            "ready_for_production_use": False,
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "network_call": False,
            "robots_fetch": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "stores_source_content": False,
            "creates_rag_snippets": False,
            "runs_model_calls": False,
            "stores_credentials": False,
            "database_mutation": False,
            "creates_odoo_records": False,
            "approves_sources": False,
            "applies_source_policy": False,
            "updates_ai_sources": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    lines = [
        "# Odoo Armenia RAG Source Approval Review Package",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Required sources present: `{summary['required_source_present_count']}` / `{summary['required_source_count']}`",
        f"- Approval packets: `{summary['approval_packet_count']}`",
        f"- Metadata-only owner approval recorded: `{summary['owner_approved_count']}` / `{summary['required_source_count']}`",
        f"- Owner/legal pending: `{summary['owner_pending_count']}` / `{summary['legal_pending_count']}`",
        f"- Robots pending: `{summary['robots_pending_count']}`",
        f"- Metadata-only storage: `{summary['metadata_only_count']}`",
        f"- Crawl/index disabled: `{summary['crawl_disabled_count']}` / `{summary['index_disabled_count']}`",
        f"- Crawl/index allowed: `{summary['crawl_allowed_count']}` / `{summary['index_allowed_count']}`",
        f"- Unsafe source rows: `{summary['unsafe_source_count']}`",
        f"- Answer validation: `{summary['validation_status']}` with `{summary['answered_key_count']}` / `{summary['expected_answer_key_count']}` answered keys",
        "",
        "## Source Matrix",
        "",
        "| Rank | Domain | Type | Owner | Legal | Robots | Storage | Crawl | Index | Unsafe | Next Action |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- | --- | ---: | --- |",
    ]
    for row in package["source_rows"]:
        lines.append(
            f"| {row['authority_rank']} | `{row['domain']}` | `{row['source_type']}` | "
            f"`{row['owner_approval_status']}` | `{row['legal_review_status']}` | "
            f"`{row['robots_review_status']}` | `{row['storage_policy']}` | "
            f"`{row['crawl_policy']}` | `{row['index_policy']}` | "
            f"{len(row['unsafe_flags'])} | `{row['next_action']}` |"
        )

    lines.extend([
        "",
        "## Answer Packet Evidence",
        "",
        f"- Source approval keys: `{summary['source_answer_key_count']}` / `4`",
        f"- Policy status keys: `{summary['policy_answer_key_count']}` / `4`",
        f"- Named source approvals answered: `{summary['named_source_approval_count']}` / `4`",
        f"- Policy statuses answered: `{summary['policy_status_count']}` / `4`",
        f"- Ready for owner/legal review: `{str(summary['ready_for_owner_legal_review']).lower()}`",
        f"- Ready for RAG activation review: `{str(summary['ready_for_rag_activation_review']).lower()}`",
        f"- Ready for production use: `{str(summary['ready_for_production_use']).lower()}`",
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
    for gate, status in package["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only local XML and generated JSON evidence.",
        "- Does not fetch robots.txt, crawl source websites, index content, store source text, create snippets, store credentials, or call AI models.",
        "- Does not create Odoo records, approve sources, apply source policy, post journals, or file submissions.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    package = build_package(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(package), encoding="utf-8")
    print(render_markdown(package))
    return 0 if package["review_status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
