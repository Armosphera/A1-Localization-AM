#!/usr/bin/env python3
"""Build a no-activation AI copilot path review package for Odoo Armenia.

The package answers the practical AI path question for the Armenia
localization: can the project choose lawful Odoo Enterprise/Odoo Online AI, the
Community Armenian RAG primary path, or a hybrid review path, and what still blocks
activation. It reads only local seed files and generated metadata evidence. It
does not activate providers, store credentials, call models, crawl sources,
index content, create snippets, or mutate Odoo/accounting records.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from odoo_ai_bridge_fallback_catalog import (
    SCHEMA_VERSION as AI_BRIDGE_FALLBACK_CATALOG_SCHEMA_VERSION,
    build_catalog as build_ai_bridge_fallback_catalog,
)
from odoo_ai_copilot_path_answer_validate import COMMUNITY_RAG_KEYS, ENTERPRISE_BRIDGE_KEYS
from odoo_ai_hf_model_catalog import (
    REQUIRED_MODEL_IDS,
    SCHEMA_VERSION as AI_HF_MODEL_CATALOG_SCHEMA_VERSION,
)
from odoo_rag_source_approval_review_package import (
    SCHEMA_VERSION as RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_SCHEMA_VERSION,
)


SCHEMA_VERSION = "odoo_armenia_ai_copilot_path_review_package.v1"
AI_BRIDGE_FALLBACK_CATALOG_JSON = "docs/odoo-armenia-ai-bridge-fallback-catalog-latest.json"
AI_HF_MODEL_CATALOG_JSON = "docs/odoo-armenia-ai-hf-model-catalog-latest.json"
AI_COPILOT_PATH_PACKET_JSON = "docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json"
AI_COPILOT_PATH_VALIDATION_JSON = "docs/odoo-armenia-ai-copilot-path-answer-validation-latest.json"
RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_JSON = "docs/odoo-armenia-rag-source-approval-review-package-latest.json"

PRODUCTION_BLOCKERS = (
    "primary_ai_copilot_path_missing",
    "lawful_enterprise_ai_access_or_explicit_fallback_decision_missing",
    "ai_credentials_storage_policy_missing",
    "odoo_ai_proxy_contract_missing_if_enterprise",
    "ate2_and_generation_model_owner_confirmation_missing_if_community",
    "rag_source_owner_legal_policy_missing",
    "ai_provider_activation_approval_missing",
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local evidence files.
        return {"exists": True, "error": str(exc), "data": {}}


def _bridge_backend_names(catalog: dict, key: str) -> list[str]:
    return [
        backend.get("name", "")
        for backend in (catalog.get(key) or {}).get("backend_candidates") or []
        if backend.get("name")
    ]


def build_choice_rows(
    bridge_catalog: dict,
    hf_catalog: dict,
    validation: dict,
    rag_review: dict,
) -> list[dict]:
    bridge_summary = bridge_catalog.get("summary") or {}
    hf_summary = hf_catalog.get("summary") or {}
    rag_summary = rag_review.get("summary") or {}
    enterprise_answered = int(validation.get("enterprise_bridge_answered_key_count") or 0)
    enterprise_required = int(validation.get("enterprise_bridge_required_key_count") or len(ENTERPRISE_BRIDGE_KEYS))
    community_answered = int(validation.get("community_rag_answered_key_count") or 0)
    community_required = int(validation.get("community_rag_required_key_count") or len(COMMUNITY_RAG_KEYS))
    fallback_models = int(validation.get("fallback_model_count") or 0)
    required_models_present = len(hf_summary.get("required_model_ids_present") or [])
    required_models_live_found = int(hf_summary.get("required_model_ids_live_found_count") or 0)
    required_model_count = int(hf_summary.get("required_model_count") or len(REQUIRED_MODEL_IDS))
    required_sources_present = int(rag_summary.get("required_source_present_count") or 0)
    required_source_count = int(rag_summary.get("required_source_count") or 0)

    return [
        {
            "path": "enterprise_bridge",
            "label": "Odoo Enterprise/Odoo Online AI bridge",
            "locally_seeded": bool(bridge_summary.get("enterprise_backend_present")),
            "review_ready_without_owner_answers": False,
            "activation_ready": False,
            "required_answer_key_count": enterprise_required,
            "answered_key_count": enterprise_answered,
            "ready_input_count": enterprise_answered,
            "required_input_count": enterprise_required,
            "backend_candidates": _bridge_backend_names(bridge_catalog, "enterprise_bridge"),
            "model_or_source_evidence": [
                "enterprise backend seeded",
                "proxy payload tools disabled",
                "source scope restricted to l10n_am_ai",
            ],
            "blocked_by": [
                "lawful_enterprise_ai_access_missing",
                "odoo_ai_proxy_contract_missing",
                "credentials_storage_policy_missing",
                "owner_provider_approval_missing",
            ],
            "next_action": "fill_ai_copilot_path_answer_packet",
        },
        {
            "path": "community_rag_fallback",
            "label": "Community Armenian RAG fallback",
            "locally_seeded": bool(bridge_summary.get("ate2_embedding_backend_present"))
            and bool(bridge_summary.get("armenian_generation_backend_present"))
            and required_models_present == required_model_count
            and required_sources_present == required_source_count,
            "review_ready_without_owner_answers": False,
            "activation_ready": False,
            "required_answer_key_count": community_required,
            "answered_key_count": community_answered,
            "ready_input_count": community_answered + fallback_models,
            "required_input_count": community_required + 2,
            "backend_candidates": _bridge_backend_names(bridge_catalog, "community_rag_fallback"),
            "model_or_source_evidence": [
                f"{REQUIRED_MODEL_IDS[0]} seeded",
                f"{REQUIRED_MODEL_IDS[1]} seeded",
                f"required HF models live-found {required_models_live_found}/{required_model_count}",
                f"required RAG sources present {required_sources_present}/{required_source_count}",
            ],
            "blocked_by": [
                "primary_copilot_path_missing",
                "fallback_model_owner_confirmation_missing",
                "rag_source_owner_legal_policy_missing",
                "ai_provider_activation_approval_missing",
            ],
            "next_action": "fill_ai_copilot_path_answer_packet_and_rag_source_policy_packet",
        },
        {
            "path": "hybrid_review",
            "label": "Hybrid review, Enterprise bridge primary when licensed with Community fallback",
            "locally_seeded": "hybrid_review" in (bridge_summary.get("seeded_provider_kinds") or []),
            "review_ready_without_owner_answers": False,
            "activation_ready": False,
            "required_answer_key_count": len(set(ENTERPRISE_BRIDGE_KEYS | COMMUNITY_RAG_KEYS)),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "ready_input_count": int(validation.get("answered_key_count") or 0) + fallback_models,
            "required_input_count": len(set(ENTERPRISE_BRIDGE_KEYS | COMMUNITY_RAG_KEYS)) + 2,
            "backend_candidates": (
                _bridge_backend_names(bridge_catalog, "enterprise_bridge")
                + _bridge_backend_names(bridge_catalog, "community_rag_fallback")
            ),
            "model_or_source_evidence": [
                "enterprise bridge seed present",
                "community fallback seed present",
                "hybrid provider policy kind seeded",
            ],
            "blocked_by": list(PRODUCTION_BLOCKERS),
            "next_action": "choose_primary_path_and_fill_owner_provider_answers",
        },
    ]


def build_package(root: Path) -> dict:
    bridge_generated = build_ai_bridge_fallback_catalog(root)
    bridge_loaded = read_json(root / AI_BRIDGE_FALLBACK_CATALOG_JSON)
    hf_loaded = read_json(root / AI_HF_MODEL_CATALOG_JSON)
    packet_loaded = read_json(root / AI_COPILOT_PATH_PACKET_JSON)
    validation_loaded = read_json(root / AI_COPILOT_PATH_VALIDATION_JSON)
    rag_review_loaded = read_json(root / RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_JSON)
    bridge = (bridge_loaded.get("data") or {}) or bridge_generated
    hf = hf_loaded.get("data") or {}
    packet = packet_loaded.get("data") or {}
    validation = validation_loaded.get("data") or {}
    rag_review = rag_review_loaded.get("data") or {}
    bridge_summary = bridge.get("summary") or {}
    hf_summary = hf.get("summary") or {}
    rag_summary = rag_review.get("summary") or {}
    choices = build_choice_rows(bridge, hf, validation, rag_review)
    ready_choice_count = sum(1 for row in choices if row["locally_seeded"])
    activation_ready_choice_count = sum(1 for row in choices if row["activation_ready"])
    required_model_count = int(hf_summary.get("required_model_count") or len(REQUIRED_MODEL_IDS))
    required_models_present_count = len(hf_summary.get("required_model_ids_present") or [])
    required_models_live_found_count = int(hf_summary.get("required_model_ids_live_found_count") or 0)
    required_source_count = int(rag_summary.get("required_source_count") or 0)
    required_source_present_count = int(rag_summary.get("required_source_present_count") or 0)

    gates = {
        "bridge_catalog_present": "pass" if bridge_loaded["exists"] and not bridge_loaded["error"] else "fail",
        "bridge_catalog_schema": (
            "pass" if bridge.get("schema") == AI_BRIDGE_FALLBACK_CATALOG_SCHEMA_VERSION else "fail"
        ),
        "bridge_catalog_ready": (
            "pass"
            if bridge.get("catalog_status") == "pass"
            and bool(bridge_summary.get("enterprise_backend_present"))
            and bool(bridge_summary.get("ate2_embedding_backend_present"))
            and bool(bridge_summary.get("armenian_generation_backend_present"))
            and int(bridge_summary.get("unsafe_backend_count") or 0) == 0
            and int(bridge_summary.get("source_policy_unsafe_count") or 0) == 0
            else "fail"
        ),
        "hf_model_catalog_present": "pass" if hf_loaded["exists"] and not hf_loaded["error"] else "fail",
        "hf_model_catalog_schema": (
            "pass" if hf.get("schema") == AI_HF_MODEL_CATALOG_SCHEMA_VERSION else "fail"
        ),
        "hf_required_models_ready": (
            "pass"
            if hf.get("catalog_status") == "pass"
            and required_models_present_count == required_model_count
            and required_models_live_found_count == required_model_count
            and int(hf_summary.get("unsafe_backend_count") or 0) == 0
            else "fail"
        ),
        "answer_packet_present": (
            "pass"
            if packet_loaded["exists"] and not packet_loaded["error"]
            and int(packet.get("answer_key_count") or 0) == 8
            else "fail"
        ),
        "answer_validation_missing_answers": (
            "pass"
            if validation_loaded["exists"] and not validation_loaded["error"]
            and validation.get("validation_status") == "missing_answers"
            and int(validation.get("answered_key_count") or 0) == 0
            and int(validation.get("enterprise_bridge_answered_key_count") or 0) == 0
            and int(validation.get("community_rag_answered_key_count") or 0) == 0
            and int(validation.get("fallback_model_count") or 0) == 0
            else "fail"
        ),
        "rag_source_review_present": (
            "pass"
            if rag_review_loaded["exists"] and not rag_review_loaded["error"]
            and rag_review.get("schema") == RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_SCHEMA_VERSION
            else "fail"
        ),
        "rag_sources_ready_for_review_not_activation": (
            "pass"
            if rag_review.get("review_status") == "pass"
            and rag_review.get("production_status") == "blocked_pending_legal_source_policy_and_ingestion_activation"
            and required_source_present_count == required_source_count
            and int(rag_summary.get("unsafe_source_count") or 0) == 0
            and int(rag_summary.get("crawl_allowed_count") or 0) == 0
            and int(rag_summary.get("index_allowed_count") or 0) == 0
            else "fail"
        ),
        "choices_seeded": "pass" if ready_choice_count == len(choices) else "fail",
        "activation_stays_blocked": "pass" if activation_ready_choice_count == 0 else "fail",
        "no_unsafe_ai_actions": (
            "pass"
            if int(bridge_summary.get("network_enabled_count") or 0) == 0
            and int(bridge_summary.get("model_calls_enabled_count") or 0) == 0
            and int(bridge_summary.get("approved_backend_count") or 0) == 0
            else "fail"
        ),
    }
    review_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    production_ready = (
        validation.get("ready_for_ai_provider_activation_review")
        and rag_review.get("production_status") != "blocked_pending_legal_source_policy_and_ingestion_activation"
    )
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "review_status": review_status,
        "production_status": (
            "ready_for_ai_provider_activation_review" if production_ready
            else "blocked_pending_owner_provider_ai_path_and_source_policy"
        ),
        "source_files": {
            "ai_bridge_fallback_catalog_json": str(root / AI_BRIDGE_FALLBACK_CATALOG_JSON),
            "ai_hf_model_catalog_json": str(root / AI_HF_MODEL_CATALOG_JSON),
            "ai_copilot_path_packet_json": str(root / AI_COPILOT_PATH_PACKET_JSON),
            "ai_copilot_path_validation_json": str(root / AI_COPILOT_PATH_VALIDATION_JSON),
            "rag_source_approval_review_package_json": str(root / RAG_SOURCE_APPROVAL_REVIEW_PACKAGE_JSON),
        },
        "summary": {
            "choice_count": len(choices),
            "seeded_choice_count": ready_choice_count,
            "activation_ready_choice_count": activation_ready_choice_count,
            "bridge_catalog_status": bridge.get("catalog_status", ""),
            "enterprise_backend_present": bool(bridge_summary.get("enterprise_backend_present")),
            "ate2_embedding_backend_present": bool(bridge_summary.get("ate2_embedding_backend_present")),
            "armenian_generation_backend_present": bool(bridge_summary.get("armenian_generation_backend_present")),
            "required_model_count": required_model_count,
            "required_models_present_count": required_models_present_count,
            "required_models_live_found_count": required_models_live_found_count,
            "required_source_count": required_source_count,
            "required_source_present_count": required_source_present_count,
            "rag_source_review_status": rag_review.get("review_status", ""),
            "rag_source_production_status": rag_review.get("production_status", ""),
            "answer_key_count": int(packet.get("answer_key_count") or 0),
            "validation_status": validation.get("validation_status", ""),
            "answered_key_count": int(validation.get("answered_key_count") or 0),
            "expected_answer_key_count": int(validation.get("expected_answer_key_count") or 0),
            "enterprise_bridge_answered_key_count": int(validation.get("enterprise_bridge_answered_key_count") or 0),
            "enterprise_bridge_required_key_count": int(
                validation.get("enterprise_bridge_required_key_count") or len(ENTERPRISE_BRIDGE_KEYS)
            ),
            "community_rag_answered_key_count": int(validation.get("community_rag_answered_key_count") or 0),
            "community_rag_required_key_count": int(
                validation.get("community_rag_required_key_count") or len(COMMUNITY_RAG_KEYS)
            ),
            "fallback_model_count": int(validation.get("fallback_model_count") or 0),
            "owner_provider_ready": bool(validation.get("ready_for_owner_provider_review")),
            "enterprise_bridge_ready": bool(validation.get("ready_for_enterprise_bridge_review")),
            "community_rag_ready": bool(validation.get("ready_for_community_rag_fallback_review")),
            "activation_review_ready": bool(validation.get("ready_for_ai_provider_activation_review")),
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
            "unsafe_backend_count": int(bridge_summary.get("unsafe_backend_count") or 0),
            "network_enabled_count": int(bridge_summary.get("network_enabled_count") or 0),
            "model_calls_enabled_count": int(bridge_summary.get("model_calls_enabled_count") or 0),
            "source_policy_unsafe_count": int(bridge_summary.get("source_policy_unsafe_count") or 0),
        },
        "path_choices": choices,
        "operator_choice": {
            "ready_choices": [row["path"] for row in choices if row["locally_seeded"]],
            "recommended_default": "community_rag_primary",
            "allowed_values": [row["path"] for row in choices],
            "answer_key": "primary_copilot_path",
            "next_answer_packet": AI_COPILOT_PATH_PACKET_JSON,
            "next_source_policy_packet": "docs/odoo-armenia-rag-source-policy-answer-packet-latest.json",
        },
        "model_evidence": {
            "required_models": list(REQUIRED_MODEL_IDS),
            "required_models_present": hf_summary.get("required_model_ids_present") or [],
            "required_models_live_found": hf_summary.get("required_model_ids_live_found") or [],
            "answer_values_included": False,
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "calls_odoo_enterprise_ai": False,
            "calls_open_source_models": False,
            "calls_huggingface_inference": False,
            "calls_local_model_server": False,
            "calls_external_services": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_filled_answer_bodies": False,
            "approves_ai_provider_policy": False,
            "activates_ai_provider": False,
            "approves_sources": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "creates_odoo_records": False,
            "writes_odoo_database": False,
            "database_mutation": False,
            "mutates_accounting_records": False,
            "posts_journals": False,
            "files_submissions": False,
            "enables_tool_execution": False,
        },
    }


def render_markdown(package: dict) -> str:
    summary = package["summary"]
    lines = [
        "# Odoo Armenia AI Copilot Path Review Package",
        "",
        f"Generated: `{package['generated_at']}`",
        f"Schema: `{package['schema']}`",
        f"Review status: `{package['review_status']}`",
        f"Production status: `{package['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Seeded path choices: `{summary['seeded_choice_count']}` / `{summary['choice_count']}`",
        f"- Activation-ready choices: `{summary['activation_ready_choice_count']}` / `{summary['choice_count']}`",
        f"- Enterprise backend present: `{str(summary['enterprise_backend_present']).lower()}`",
        f"- ATE-2 embedding backend present: `{str(summary['ate2_embedding_backend_present']).lower()}`",
        f"- Armenian generation backend present: `{str(summary['armenian_generation_backend_present']).lower()}`",
        f"- Required HF models present/live: `{summary['required_models_present_count']}` / `{summary['required_model_count']}`; `{summary['required_models_live_found_count']}` / `{summary['required_model_count']}`",
        f"- Required RAG sources present: `{summary['required_source_present_count']}` / `{summary['required_source_count']}`",
        f"- AI path answers: `{summary['answered_key_count']}` / `{summary['expected_answer_key_count']}`",
        f"- Enterprise answers: `{summary['enterprise_bridge_answered_key_count']}` / `{summary['enterprise_bridge_required_key_count']}`",
        f"- Community RAG answers: `{summary['community_rag_answered_key_count']}` / `{summary['community_rag_required_key_count']}`",
        f"- Fallback model confirmations: `{summary['fallback_model_count']}` / `2`",
        "",
        "## Path Choices",
        "",
        "| Path | Seeded | Activation Ready | Answers | Evidence | Next Action |",
        "| --- | --- | --- | ---: | --- | --- |",
    ]
    for row in package["path_choices"]:
        evidence = "; ".join(row["model_or_source_evidence"])
        lines.append(
            f"| `{row['path']}` | `{str(row['locally_seeded']).lower()}` | "
            f"`{str(row['activation_ready']).lower()}` | "
            f"{row['answered_key_count']}/{row['required_answer_key_count']} | "
            f"{evidence} | `{row['next_action']}` |"
        )
    lines.extend([
        "",
        "## Operator Choice",
        "",
        f"- Ready local choices: `{', '.join(package['operator_choice']['ready_choices'])}`",
        f"- Recommended default: `{package['operator_choice']['recommended_default']}`",
        f"- Answer key to fill: `{package['operator_choice']['answer_key']}`",
        f"- Next answer packet: `{package['operator_choice']['next_answer_packet']}`",
        f"- Next source policy packet: `{package['operator_choice']['next_source_policy_packet']}`",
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
    for name, status in sorted(package["gates"].items()):
        lines.append(f"| `{name}` | `{status}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- Reads only local seed files and generated metadata evidence.",
        "- Does not activate Odoo Enterprise AI, call Hugging Face/local models, or call external services.",
        "- Does not store credentials or filled answer bodies.",
        "- Does not crawl, index, create RAG snippets, approve sources, or approve provider policy.",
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
    package = build_package(root)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(package)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
