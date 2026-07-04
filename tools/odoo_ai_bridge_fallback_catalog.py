#!/usr/bin/env python3
"""Build a read-only AI bridge/fallback catalog for Odoo Armenia.

The catalog proves the project has two synchronized AI paths without enabling
either one:

* lawful Odoo Enterprise/Odoo Online AI bridge through a read-only proxy
* Community Armenian RAG fallback through approved sources plus local/open
  model candidates

It is filesystem-only. It does not call Odoo Online, Hugging Face inference,
local model endpoints, crawl sources, index content, read credentials, create
Odoo records, or mutate accounting records.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from odoo_ai_copilot_path_answer_packet import QUESTION_METADATA
from odoo_ai_copilot_path_answer_validate import COMMUNITY_RAG_KEYS, ENTERPRISE_BRIDGE_KEYS
from odoo_ai_hf_model_catalog import REQUIRED_MODEL_IDS, load_seeded_backends


SCHEMA_VERSION = "odoo_armenia_ai_bridge_fallback_catalog.v1"
AI_SOURCES_XML = "custom-addons/l10n_am_ai/data/ai_sources.xml"
AI_SOURCE_APPROVAL_PACKETS_XML = "custom-addons/l10n_am_ai/data/ai_source_approval_packets.xml"
AI_PROVIDER_POLICIES_XML = "custom-addons/l10n_am_ai/data/ai_provider_policies.xml"
AI_PROVIDER_CODE = "custom-addons/l10n_am_ai/models/ai_provider.py"
AI_PROVIDER_POLICY_CODE = "custom-addons/l10n_am_ai/models/ai_provider_policy.py"
AI_PROVIDER_TEST = "custom-addons/l10n_am_ai/tests/test_provider_facade.py"

REQUIRED_SOURCE_DOMAINS = (
    "arlis.am",
    "petekamutner.am",
    "datalex.am",
    "accountant.am",
)
REQUIRED_PROVIDER_KINDS = (
    "enterprise_bridge",
    "community_rag",
    "hybrid_review",
)
PUBLIC_ODOO_REFERENCES = (
    {
        "id": "odoo_19_ai",
        "title": "Odoo 19 AI user documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai.html",
        "local_implication": (
            "Use the paid Ask AI surface only through an approved bridge; the "
            "Armenia implementation keeps the default bridge advisory and read-only."
        ),
    },
    {
        "id": "odoo_19_ai_agents",
        "title": "Odoo 19 AI agents documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai/agents.html",
        "local_implication": (
            "Mirror the agent/topics/sources/tools structure, but keep tools disabled "
            "until a separate execution approval exists."
        ),
    },
    {
        "id": "odoo_19_ai_api_keys",
        "title": "Odoo 19 AI API keys documentation",
        "url": "https://www.odoo.com/documentation/19.0/applications/productivity/ai/apikeys.html",
        "local_implication": (
            "Credentials are policy-controlled; this catalog records no keys and "
            "does not activate provider credentials."
        ),
    },
    {
        "id": "odoo_19_source_install",
        "title": "Odoo 19 source install documentation",
        "url": "https://www.odoo.com/documentation/19.0/administration/on_premise/source.html",
        "local_implication": (
            "Keep Community source and extra/custom add-ons separate so upstream and "
            "localization updates can be synchronized."
        ),
    },
    {
        "id": "odoo_19_community_to_enterprise",
        "title": "Odoo 19 Community to Enterprise documentation",
        "url": "https://www.odoo.com/documentation/19.0/administration/on_premise/community_to_enterprise.html",
        "local_implication": (
            "Enterprise capability is a licensed add-on path, not code vendored into "
            "the Community localization."
        ),
    },
    {
        "id": "odoo_19_external_api",
        "title": "Odoo 19 external JSON-2 API documentation",
        "url": "https://www.odoo.com/documentation/19.0/developer/reference/external_api.html",
        "local_implication": (
            "Any remote bridge/API use remains plan and credential dependent, so the "
            "development default must fail closed."
        ),
    },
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


def load_ai_sources(root: Path) -> list[dict]:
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


def load_source_approval_packets(root: Path) -> list[dict]:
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
            "allowed_url_patterns": xml_field(record, "allowed_url_patterns"),
            "excluded_url_patterns": xml_field(record, "excluded_url_patterns"),
        })
    return sorted(packets, key=lambda item: item["xml_id"])


def load_provider_policy_seeds(root: Path) -> list[dict]:
    tree = ET.parse(root / AI_PROVIDER_POLICIES_XML)
    policies = []
    for record in tree.findall(".//record[@model='l10n_am.ai.provider.policy']"):
        policies.append({
            "xml_id": record.attrib.get("id", ""),
            "name": xml_field(record, "name"),
            "provider_kind": xml_field(record, "provider_kind"),
            "state": xml_field(record, "state"),
            "notes": xml_field(record, "notes"),
        })
    return sorted(policies, key=lambda item: item["xml_id"])


def code_evidence(root: Path) -> dict:
    provider = (root / AI_PROVIDER_CODE).read_text(encoding="utf-8")
    policy = (root / AI_PROVIDER_POLICY_CODE).read_text(encoding="utf-8")
    test = (root / AI_PROVIDER_TEST).read_text(encoding="utf-8")
    provider_kind_support = {
        kind: bool(re.search(rf"\(\"{re.escape(kind)}\"", policy))
        for kind in REQUIRED_PROVIDER_KINDS
    }
    return {
        "provider_code": AI_PROVIDER_CODE,
        "provider_policy_code": AI_PROVIDER_POLICY_CODE,
        "provider_test": AI_PROVIDER_TEST,
        "odoo_online_provider_class": "class OdooOnlineProvider" in provider,
        "odoo_proxy_config_parameter": 'ODOO_AI_PROXY_URL = "l10n_am_ai.odoo_online_proxy_url"' in provider,
        "provider_blocks_without_model_flag": "model_calls_allowed" in provider and "blocked_by_policy" in provider,
        "provider_blocks_without_network_flag": "network_allowed" in provider and "blocked_by_policy" in provider,
        "provider_registry_has_enterprise": '"odoo_enterprise": OdooOnlineProvider' in provider,
        "enterprise_proxy_tools_disabled": '"tools_enabled": False' in provider,
        "enterprise_proxy_sources_restricted": '"sources": "l10n_am_ai"' in provider,
        "provider_surface_mentions_no_tool_execution": "never exposes tool-call execution" in provider,
        "policy_supports_provider_kinds": provider_kind_support,
        "policy_supports_all_required_kinds": all(provider_kind_support.values()),
        "test_has_enterprise_proxy_payload_case": "test_odoo_online_provider_proxy_payload_is_read_only" in test,
        "test_asserts_tools_disabled": 'self.assertFalse(payload["tools_enabled"])' in test,
        "test_asserts_sources_restricted": 'self.assertEqual(payload["sources"], "l10n_am_ai")' in test,
    }


def build_catalog(root: Path) -> dict:
    backends = load_seeded_backends(root)
    sources = load_ai_sources(root)
    approval_packets = load_source_approval_packets(root)
    provider_policy_seeds = load_provider_policy_seeds(root)
    code = code_evidence(root)

    backend_role_counts = Counter(backend["role"] for backend in backends)
    backend_type_counts = Counter(backend["backend_type"] for backend in backends)
    source_domains = sorted({source["domain"] for source in sources})
    missing_source_domains = [domain for domain in REQUIRED_SOURCE_DOMAINS if domain not in source_domains]
    unsafe_backends = [
        backend for backend in backends
        if backend["network_allowed"] or backend["model_calls_allowed"] or backend["approval_status"] == "approved"
    ]
    source_policy_unsafe = [
        source for source in sources
        if source["crawl_allowed"] or source["index_allowed"]
    ]
    packet_metadata_owner_approved = [
        packet for packet in approval_packets
        if (
            packet["owner_approval_status"] == "approved"
            and packet["storage_policy"] == "metadata_only"
            and packet["crawl_policy"] == "disabled"
            and packet["index_policy"] == "disabled"
        )
    ]
    packet_policy_unsafe = [
        packet for packet in approval_packets
        if (
            packet["owner_approval_status"] not in ("pending", "approved")
            or packet["legal_review_status"] != "pending"
            or packet["robots_review_status"] != "pending"
            or packet["storage_policy"] != "metadata_only"
            or packet["crawl_policy"] != "disabled"
            or packet["index_policy"] != "disabled"
        )
    ]
    seeded_provider_kinds = sorted({policy["provider_kind"] for policy in provider_policy_seeds})
    missing_answer_keys = [
        key for key in sorted(ENTERPRISE_BRIDGE_KEYS | COMMUNITY_RAG_KEYS)
        if key not in QUESTION_METADATA
    ]
    enterprise_backend_present = any(
        backend["backend_type"] == "odoo_enterprise"
        and backend["role"] == "enterprise_agent"
        and backend["model_id"] == "odoo_enterprise_ai"
        for backend in backends
    )
    embedding_backend_present = any(
        backend["model_id"] == REQUIRED_MODEL_IDS[0] and backend["role"] == "embedding"
        for backend in backends
    )
    generation_backend_present = any(
        backend["model_id"] == REQUIRED_MODEL_IDS[1]
        and backend["role"] in ("generation", "fallback_generation")
        for backend in backends
    )
    code_flags = (
        "odoo_online_provider_class",
        "odoo_proxy_config_parameter",
        "provider_blocks_without_model_flag",
        "provider_blocks_without_network_flag",
        "provider_registry_has_enterprise",
        "enterprise_proxy_tools_disabled",
        "enterprise_proxy_sources_restricted",
        "provider_surface_mentions_no_tool_execution",
        "policy_supports_all_required_kinds",
        "test_has_enterprise_proxy_payload_case",
        "test_asserts_tools_disabled",
        "test_asserts_sources_restricted",
    )
    code_ready = all(bool(code.get(flag)) for flag in code_flags)
    catalog_status = "pass" if (
        enterprise_backend_present
        and embedding_backend_present
        and generation_backend_present
        and not unsafe_backends
        and not missing_source_domains
        and not source_policy_unsafe
        and len(approval_packets) >= len(REQUIRED_SOURCE_DOMAINS)
        and not packet_policy_unsafe
        and "hybrid_review" in seeded_provider_kinds
        and not missing_answer_keys
        and code_ready
    ) else "blocked"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "catalog_status": catalog_status,
        "public_odoo_references": list(PUBLIC_ODOO_REFERENCES),
        "sources": {
            "ai_sources_xml": AI_SOURCES_XML,
            "ai_source_approval_packets_xml": AI_SOURCE_APPROVAL_PACKETS_XML,
            "ai_provider_policies_xml": AI_PROVIDER_POLICIES_XML,
            "ai_provider_code": AI_PROVIDER_CODE,
            "ai_provider_policy_code": AI_PROVIDER_POLICY_CODE,
            "ai_provider_test": AI_PROVIDER_TEST,
        },
        "summary": {
            "backend_count": len(backends),
            "backend_role_counts": dict(sorted(backend_role_counts.items())),
            "backend_type_counts": dict(sorted(backend_type_counts.items())),
            "enterprise_backend_present": enterprise_backend_present,
            "ate2_embedding_backend_present": embedding_backend_present,
            "armenian_generation_backend_present": generation_backend_present,
            "unsafe_backend_count": len(unsafe_backends),
            "network_enabled_count": len([backend for backend in backends if backend["network_allowed"]]),
            "model_calls_enabled_count": len([backend for backend in backends if backend["model_calls_allowed"]]),
            "approved_backend_count": len([backend for backend in backends if backend["approval_status"] == "approved"]),
            "source_count": len(sources),
            "required_source_domains": list(REQUIRED_SOURCE_DOMAINS),
            "required_source_domains_present": [domain for domain in REQUIRED_SOURCE_DOMAINS if domain in source_domains],
            "required_source_domains_missing": missing_source_domains,
            "source_policy_unsafe_count": len(source_policy_unsafe),
            "approval_packet_count": len(approval_packets),
            "approval_packet_metadata_owner_approved_count": len(packet_metadata_owner_approved),
            "approval_packet_unsafe_count": len(packet_policy_unsafe),
            "seeded_provider_kinds": seeded_provider_kinds,
            "required_provider_kinds": list(REQUIRED_PROVIDER_KINDS),
            "answer_key_count": len(QUESTION_METADATA),
            "enterprise_answer_key_count": len(ENTERPRISE_BRIDGE_KEYS),
            "community_rag_answer_key_count": len(COMMUNITY_RAG_KEYS),
            "missing_path_answer_keys": missing_answer_keys,
            "code_ready": code_ready,
        },
        "enterprise_bridge": {
            "available_as_local_code": True,
            "requires_lawful_odoo_enterprise_or_online_access": True,
            "requires_proxy_url": True,
            "requires_credentials_storage_policy": True,
            "requires_owner_provider_answer_packet": True,
            "tools_enabled_default": False,
            "source_scope": "l10n_am_ai",
            "backend_candidates": [
                backend for backend in backends
                if backend["backend_type"] == "odoo_enterprise" or backend["role"] == "enterprise_agent"
            ],
        },
        "community_rag_fallback": {
            "available_as_local_code": True,
            "requires_source_approval_packets": True,
            "requires_owner_legal_robots_storage_crawl_index_approval": True,
            "required_embedding_model": REQUIRED_MODEL_IDS[0],
            "required_generation_model": REQUIRED_MODEL_IDS[1],
            "source_domains": source_domains,
            "source_records": sources,
            "source_approval_packets": approval_packets,
            "backend_candidates": [
                backend for backend in backends
                if backend["backend_type"] != "odoo_enterprise"
            ],
        },
        "provider_policy": {
            "seeded_policies": provider_policy_seeds,
            "supported_provider_kinds": code["policy_supports_provider_kinds"],
            "answer_questions": [
                {
                    "key": key,
                    "enterprise_bridge": key in ENTERPRISE_BRIDGE_KEYS,
                    "community_rag": key in COMMUNITY_RAG_KEYS,
                    "question": QUESTION_METADATA[key]["question"],
                }
                for key in QUESTION_METADATA
            ],
        },
        "code_evidence": code,
        "safety": {
            "filesystem_only": True,
            "calls_odoo_enterprise_ai": False,
            "calls_open_source_models": False,
            "calls_huggingface_inference": False,
            "calls_local_model_server": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "activates_ai_provider": False,
            "approves_ai_provider_policy": False,
            "approves_sources": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "creates_odoo_records": False,
            "writes_odoo_database": False,
            "posts_journals": False,
            "files_submissions": False,
            "mutates_accounting_records": False,
            "enables_tool_execution": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia AI Bridge/Fallback Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Status: `{catalog['catalog_status']}`",
        f"AI backends: `{summary['backend_count']}`",
        f"Unsafe seeded backends: `{summary['unsafe_backend_count']}`",
        f"Required source domains: `{len(summary['required_source_domains_present'])}` / `{len(summary['required_source_domains'])}`",
        f"Approval packets: `{summary['approval_packet_count']}`; metadata owner approved: `{summary['approval_packet_metadata_owner_approved_count']}`; unsafe packets: `{summary['approval_packet_unsafe_count']}`",
        f"Code/test bridge evidence ready: `{str(summary['code_ready']).lower()}`",
        "",
        "## Official Odoo References",
        "",
        "| Reference | Local implication |",
        "| --- | --- |",
    ]
    for reference in catalog["public_odoo_references"]:
        lines.append(
            f"| [{reference['title']}]({reference['url']}) | {reference['local_implication']} |"
        )

    enterprise = catalog["enterprise_bridge"]
    lines.extend([
        "",
        "## Enterprise Bridge",
        "",
        f"- Requires lawful Odoo Enterprise/Odoo Online AI access: `{str(enterprise['requires_lawful_odoo_enterprise_or_online_access']).lower()}`.",
        f"- Requires proxy URL and credential storage policy: `{str(enterprise['requires_proxy_url']).lower()}` / `{str(enterprise['requires_credentials_storage_policy']).lower()}`.",
        f"- Proxy payload keeps tools disabled by default: `{str(not enterprise['tools_enabled_default']).lower()}`.",
        f"- Source scope: `{enterprise['source_scope']}`.",
        "",
        "| Backend | Type | Role | Model | Network | Model calls | Approval |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for backend in enterprise["backend_candidates"]:
        lines.append(
            f"| `{backend['name']}` | `{backend['backend_type']}` | `{backend['role']}` | "
            f"`{backend['model_id']}` | `{str(backend['network_allowed']).lower()}` | "
            f"`{str(backend['model_calls_allowed']).lower()}` | `{backend['approval_status']}` |"
        )

    fallback = catalog["community_rag_fallback"]
    lines.extend([
        "",
        "## Community RAG Fallback",
        "",
        f"- Required embedding model: `{fallback['required_embedding_model']}`.",
        f"- Required generation model: `{fallback['required_generation_model']}`.",
        f"- Requires source approval packets: `{str(fallback['requires_source_approval_packets']).lower()}`.",
        "",
        "| Source | Domain | Type | Rank | Crawl | Index |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for source in fallback["source_records"]:
        lines.append(
            f"| `{source['name']}` | `{source['domain']}` | `{source['source_type']}` | "
            f"`{source['authority_rank']}` | `{str(source['crawl_allowed']).lower()}` | "
            f"`{str(source['index_allowed']).lower()}` |"
        )

    code = catalog["code_evidence"]
    lines.extend([
        "",
        "## Code Evidence",
        "",
        f"- Odoo Online provider class: `{str(code['odoo_online_provider_class']).lower()}`.",
        f"- Enterprise provider registered: `{str(code['provider_registry_has_enterprise']).lower()}`.",
        f"- Proxy tools disabled in code: `{str(code['enterprise_proxy_tools_disabled']).lower()}`.",
        f"- Proxy source scope restricted: `{str(code['enterprise_proxy_sources_restricted']).lower()}`.",
        f"- Test asserts tools disabled: `{str(code['test_asserts_tools_disabled']).lower()}`.",
        f"- Test asserts sources restricted: `{str(code['test_asserts_sources_restricted']).lower()}`.",
        "",
        "## Safety",
        "",
        "- Filesystem-only catalog over seeded XML, provider code, provider tests, and official reference URLs.",
        "- Does not call Odoo AI, Hugging Face inference, local model servers, or external services.",
        "- Does not read or store credentials, activate providers, approve sources, crawl, index, or create snippets.",
        "- Does not create Odoo records, post journals, file submissions, or mutate accounting records.",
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
