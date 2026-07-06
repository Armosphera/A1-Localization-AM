#!/usr/bin/env python3
"""Build a RAG source legal/robots review request packet.

This packet turns the current Armenian RAG source discovery and approval
evidence into a focused reviewer request. It is intentionally no-crawl and
no-activation: it reads only generated local JSON artifacts, does not fetch
websites, does not store source bodies, does not index content, and does not
call any AI model.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_rag_source_legal_review_request.v1"
DISCOVERY_JSON = "docs/odoo-armenia-rag-source-discovery-catalog-latest.json"
APPROVAL_REVIEW_JSON = "docs/odoo-armenia-rag-source-approval-review-package-latest.json"
RECOMMENDED_ANSWER_PACKET_JSON = (
    "docs/odoo-armenia-rag-source-policy-recommended-answer-packet-latest.json"
)
RECOMMENDED_ANSWER_VALIDATION_JSON = (
    "docs/odoo-armenia-rag-source-policy-recommended-answer-validation-latest.json"
)
REQUIRED_SOURCE_DOMAINS = (
    "arlis.am",
    "petekamutner.am",
    "datalex.am",
    "accountant.am",
)

SOURCE_ROLES = {
    "arlis.am": {
        "authority_role": "official_law_source",
        "recommended_rag_role": "primary_authoritative_law",
        "review_note": "Use only as official legal text after legal/robots/storage approval.",
    },
    "petekamutner.am": {
        "authority_role": "official_tax_authority_source",
        "recommended_rag_role": "primary_tax_authority_guidance",
        "review_note": "Use only for tax authority guidance/forms after legal/robots/storage approval.",
    },
    "datalex.am": {
        "authority_role": "official_court_context_source",
        "recommended_rag_role": "secondary_authoritative_case_law_context",
        "review_note": "Use only for legal/case-law context after legal/robots/storage approval.",
    },
    "accountant.am": {
        "authority_role": "professional_commentary_source",
        "recommended_rag_role": "secondary_non_authoritative_professional_context",
        "review_note": "Use only as non-authoritative commentary after explicit legal/source approval.",
    },
}

LEGAL_REVIEW_QUESTIONS = (
    "Is metadata-only tracking of the source domain, URL, title, HTTP status, and robots status allowed?",
    "May page content be crawled for Armenia accounting/tax RAG? If yes, specify exact paths, rate limits, retention, and attribution.",
    "May excerpts, snippets, embeddings, or summaries be stored? If yes, specify retention, citation, and deletion requirements.",
    "Is a missing, unavailable, or HTTP 404 robots.txt response acceptable for metadata-only/manual review, and what extra caution is required?",
    "For accountant.am, may professional commentary be used only as secondary, non-authoritative context below official sources?",
)

PRODUCTION_BLOCKERS = (
    "legal_review_missing",
    "robots_review_missing",
    "source_storage_policy_missing",
    "crawl_scope_missing",
    "index_embedding_policy_missing",
    "retention_attribution_policy_missing",
    "model_activation_approval_missing",
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local artifacts.
        return {"exists": True, "error": str(exc), "data": {}}


def row_by_domain(rows: list[dict]) -> dict[str, dict]:
    return {str(row.get("domain") or "").lower(): row for row in rows}


def discovery_status(row: dict) -> dict:
    homepage = row.get("homepage_metadata") or {}
    robots = row.get("robots_metadata") or {}
    robots_directives = robots.get("robots") or {}
    return {
        "homepage_url": row.get("recommended_homepage_url") or row.get("url") or row.get("source_url") or "",
        "homepage_url_status": row.get("recommended_homepage_url_status") or "",
        "homepage_status": int(homepage.get("status") or 0),
        "homepage_title": homepage.get("title") or "",
        "homepage_error_type": homepage.get("error_type") or "",
        "robots_status": int(robots.get("status") or 0),
        "robots_error_type": robots.get("error_type") or "",
        "robots_policy_signal": robots_directives.get("crawl_policy_signal") or "",
        "source_content_stored": False,
        "crawl_allowed": bool(row.get("crawl_allowed")),
        "index_allowed": bool(row.get("index_allowed")),
    }


def build_source_requests(discovery: dict, approval: dict) -> list[dict]:
    discovery_rows = row_by_domain(discovery.get("source_rows") or [])
    approval_rows = row_by_domain(approval.get("source_rows") or [])
    requests = []
    for domain in REQUIRED_SOURCE_DOMAINS:
        source_discovery = discovery_rows.get(domain, {})
        source_approval = approval_rows.get(domain, {})
        role = SOURCE_ROLES[domain]
        storage_policy = source_approval.get("storage_policy") or "metadata_only"
        crawl_policy = source_approval.get("crawl_policy") or "disabled"
        index_policy = source_approval.get("index_policy") or "disabled"
        legal_pending = source_approval.get("legal_review_status") == "pending"
        robots_pending = source_approval.get("robots_review_status") == "pending"
        owner_metadata_approved = source_approval.get("owner_approval_status") == "approved"
        unsafe_flags = list(source_approval.get("unsafe_flags") or [])
        status = discovery_status(source_discovery)
        can_crawl = False
        can_index = False
        can_call_model = False
        safe_to_ingest = False
        requests.append({
            "domain": domain,
            "source_name": source_approval.get("source_name") or source_discovery.get("name") or "",
            "source_type": source_approval.get("source_type") or source_discovery.get("source_type") or "",
            "authority_rank": int(source_approval.get("authority_rank") or source_discovery.get("authority_rank") or 0),
            "authority_role": role["authority_role"],
            "recommended_rag_role": role["recommended_rag_role"],
            "review_note": role["review_note"],
            "homepage_metadata": status,
            "owner_metadata_approved": owner_metadata_approved,
            "legal_review_status": source_approval.get("legal_review_status") or "pending",
            "robots_review_status": source_approval.get("robots_review_status") or "pending",
            "legal_review_required": legal_pending,
            "robots_review_required": robots_pending,
            "storage_policy": storage_policy,
            "crawl_policy": crawl_policy,
            "index_policy": index_policy,
            "requested_storage_policy_after_review": "legal_reviewer_to_approve_metadata_snippet_embedding_or_body_policy",
            "requested_crawl_scope_after_review": "legal_reviewer_to_approve_exact_paths_rate_limits_and_retention",
            "requested_index_policy_after_review": "legal_reviewer_to_approve_embedding_snippet_and_citation_policy",
            "metadata_only_currently": storage_policy == "metadata_only",
            "crawl_disabled_currently": crawl_policy == "disabled",
            "index_disabled_currently": index_policy == "disabled",
            "source_content_stored": False,
            "can_crawl": can_crawl,
            "can_index": can_index,
            "can_call_model": can_call_model,
            "safe_to_ingest": safe_to_ingest,
            "unsafe_flags": unsafe_flags,
            "legal_review_questions": list(LEGAL_REVIEW_QUESTIONS),
            "next_action": "legal_robots_storage_crawl_index_review",
        })
    return requests


def safe_true_count(rows: list[dict], key: str) -> int:
    return sum(1 for row in rows if bool(row.get(key)))


def status_count(rows: list[dict], key: str, value: str) -> int:
    return sum(1 for row in rows if row.get(key) == value)


def build_packet(root: Path) -> dict:
    discovery_json = read_json(root / DISCOVERY_JSON)
    approval_json = read_json(root / APPROVAL_REVIEW_JSON)
    recommended_packet_json = read_json(root / RECOMMENDED_ANSWER_PACKET_JSON)
    recommended_validation_json = read_json(root / RECOMMENDED_ANSWER_VALIDATION_JSON)
    discovery = discovery_json.get("data") or {}
    approval = approval_json.get("data") or {}
    recommended_packet = recommended_packet_json.get("data") or {}
    recommended_validation = recommended_validation_json.get("data") or {}
    source_requests = build_source_requests(discovery, approval)
    official_source_count = sum(
        1
        for row in source_requests
        if row["authority_role"] in {
            "official_law_source",
            "official_tax_authority_source",
            "official_court_context_source",
        }
    )
    secondary_context_source_count = sum(
        1 for row in source_requests if row["authority_role"] == "professional_commentary_source"
    )
    unsafe_count = sum(1 for row in source_requests if row.get("unsafe_flags"))
    gates = {
        "discovery_catalog_present": (
            "pass"
            if discovery_json["exists"] and not discovery_json["error"]
            and discovery.get("schema") == "odoo_armenia_rag_source_discovery_catalog.v1"
            else "fail"
        ),
        "approval_review_package_present": (
            "pass"
            if approval_json["exists"] and not approval_json["error"]
            and approval.get("schema") == "odoo_armenia_rag_source_approval_review_package.v1"
            else "fail"
        ),
        "recommended_answer_packet_present": (
            "pass"
            if recommended_packet_json["exists"] and not recommended_packet_json["error"]
            and recommended_packet.get("schema") == "odoo_armenia_rag_source_policy_recommended_answer_packet.v1"
            else "fail"
        ),
        "recommended_answer_validation_present": (
            "pass"
            if recommended_validation_json["exists"] and not recommended_validation_json["error"]
            and recommended_validation.get("validation_status") == "ready_for_review"
            else "fail"
        ),
        "required_sources_present": (
            "pass"
            if [row["domain"] for row in source_requests] == list(REQUIRED_SOURCE_DOMAINS)
            else "fail"
        ),
        "metadata_only_owner_approval_recorded": (
            "pass" if safe_true_count(source_requests, "owner_metadata_approved") == 4 else "fail"
        ),
        "legal_reviews_pending": (
            "pass" if status_count(source_requests, "legal_review_status", "pending") == 4 else "fail"
        ),
        "robots_reviews_pending": (
            "pass" if status_count(source_requests, "robots_review_status", "pending") == 4 else "fail"
        ),
        "metadata_storage_only": (
            "pass" if status_count(source_requests, "storage_policy", "metadata_only") == 4 else "fail"
        ),
        "crawl_policy_disabled": (
            "pass" if status_count(source_requests, "crawl_policy", "disabled") == 4 else "fail"
        ),
        "index_policy_disabled": (
            "pass" if status_count(source_requests, "index_policy", "disabled") == 4 else "fail"
        ),
        "no_content_storage": (
            "pass" if safe_true_count(source_requests, "source_content_stored") == 0 else "fail"
        ),
        "no_crawl_index_model_activation": (
            "pass"
            if safe_true_count(source_requests, "can_crawl") == 0
            and safe_true_count(source_requests, "can_index") == 0
            and safe_true_count(source_requests, "can_call_model") == 0
            else "fail"
        ),
        "no_unsafe_flags": "pass" if unsafe_count == 0 else "fail",
    }
    request_status = (
        "ready_for_legal_robots_review"
        if all(status == "pass" for status in gates.values())
        else "incomplete_review_request"
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "request_status": request_status,
        "production_status": "blocked_pending_legal_robots_storage_crawl_index_approval",
        "source_files": {
            "rag_source_discovery_catalog_json": str(root / DISCOVERY_JSON),
            "rag_source_approval_review_package_json": str(root / APPROVAL_REVIEW_JSON),
            "rag_source_policy_recommended_answer_packet_json": str(root / RECOMMENDED_ANSWER_PACKET_JSON),
            "rag_source_policy_recommended_answer_validation_json": str(root / RECOMMENDED_ANSWER_VALIDATION_JSON),
        },
        "summary": {
            "source_count": len(source_requests),
            "required_source_count": len(REQUIRED_SOURCE_DOMAINS),
            "recommended_metadata_only_count": status_count(source_requests, "storage_policy", "metadata_only"),
            "owner_metadata_approved_count": safe_true_count(source_requests, "owner_metadata_approved"),
            "legal_pending_count": status_count(source_requests, "legal_review_status", "pending"),
            "robots_pending_count": status_count(source_requests, "robots_review_status", "pending"),
            "crawl_disabled_count": status_count(source_requests, "crawl_policy", "disabled"),
            "index_disabled_count": status_count(source_requests, "index_policy", "disabled"),
            "source_content_stored_count": safe_true_count(source_requests, "source_content_stored"),
            "crawl_allowed_count": safe_true_count(source_requests, "can_crawl"),
            "index_allowed_count": safe_true_count(source_requests, "can_index"),
            "model_call_allowed_count": safe_true_count(source_requests, "can_call_model"),
            "legal_review_request_count": safe_true_count(source_requests, "legal_review_required"),
            "robots_review_request_count": safe_true_count(source_requests, "robots_review_required"),
            "official_source_count": official_source_count,
            "secondary_context_source_count": secondary_context_source_count,
            "unsafe_count": unsafe_count,
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
        },
        "required_source_domains": list(REQUIRED_SOURCE_DOMAINS),
        "source_requests": source_requests,
        "recommended_legal_questions": list(LEGAL_REVIEW_QUESTIONS),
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
            "stores_page_bodies": False,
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
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    lines = [
        "# Odoo Armenia RAG Source Legal Review Request",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Request status: `{packet['request_status']}`",
        f"Production status: `{packet['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Sources: `{summary['source_count']}` / `{summary['required_source_count']}`",
        f"- Metadata-only owner approved: `{summary['owner_metadata_approved_count']}`",
        f"- Legal/robots review requests: `{summary['legal_review_request_count']}` / `{summary['robots_review_request_count']}`",
        f"- Crawl/index disabled: `{summary['crawl_disabled_count']}` / `{summary['index_disabled_count']}`",
        f"- Content stored / crawl allowed / index allowed / model allowed: `{summary['source_content_stored_count']}` / `{summary['crawl_allowed_count']}` / `{summary['index_allowed_count']}` / `{summary['model_call_allowed_count']}`",
        f"- Official/secondary sources: `{summary['official_source_count']}` / `{summary['secondary_context_source_count']}`",
        f"- Unsafe rows: `{summary['unsafe_count']}`",
        "",
        "## Source Requests",
        "",
        "| Rank | Domain | Role | Homepage | Robots | Legal | Storage | Crawl | Index | Safe To Ingest |",
        "| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in packet["source_requests"]:
        homepage = row.get("homepage_metadata") or {}
        lines.append(
            f"| {row['authority_rank']} | `{row['domain']}` | `{row['recommended_rag_role']}` | "
            f"`{homepage.get('homepage_status', 0)}` `{homepage.get('homepage_url_status') or 'none'}` | "
            f"`{homepage.get('robots_status', 0)}` `{homepage.get('robots_policy_signal') or homepage.get('robots_error_type') or 'none'}` | "
            f"`{row['legal_review_status']}` | `{row['storage_policy']}` | "
            f"`{row['crawl_policy']}` | `{row['index_policy']}` | "
            f"`{str(row['safe_to_ingest']).lower()}` |"
        )

    lines.extend([
        "",
        "## Review Questions",
        "",
    ])
    lines.extend(f"- {question}" for question in packet["recommended_legal_questions"])

    lines.extend([
        "",
        "## Production Blockers",
        "",
    ])
    lines.extend(f"- `{blocker}`" for blocker in packet["production_blockers"])

    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for gate, status in packet["gates"].items():
        lines.append(f"| `{gate}` | `{status}` |")

    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only local generated JSON evidence.",
        "- Does not fetch websites or robots.txt, crawl, index, store source text, create snippets, store credentials, or call AI models.",
        "- Does not create Odoo records, approve/apply source policy, post journals, or file submissions.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    packet = build_packet(args.root.resolve())
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(render_markdown(packet), encoding="utf-8")
    print(render_markdown(packet))
    return 0 if packet["request_status"] == "ready_for_legal_robots_review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
