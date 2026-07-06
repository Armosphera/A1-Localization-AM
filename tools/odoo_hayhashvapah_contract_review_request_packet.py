#!/usr/bin/env python3
"""Build a HayHashvapah MCP/API adapter contract review request packet.

This packet turns the current HayHashvapah GitHub discovery, connector
catalog, recommended answer validation, and Tax Service endpoint discovery
artifacts into a focused reviewer request. It is intentionally no-call: it
reads only local generated JSON artifacts, does not clone repositories, does
not read private source bodies, does not start MCP, does not call the private
API or taxservice.am, and does not mutate Odoo records.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_hayhashvapah_contract_review_request.v1"
GITHUB_DISCOVERY_JSON = "docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json"
CONNECTOR_CATALOG_JSON = "docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json"
RECOMMENDED_ANSWER_VALIDATION_JSON = (
    "docs/odoo-armenia-hayhashvapah-mcp-recommended-answer-validation-latest.json"
)
TAXSERVICE_ENDPOINT_DISCOVERY_JSON = (
    "docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.json"
)

PRODUCTION_BLOCKERS = (
    "exact_mcp_server_repo_ref_path_transport_missing",
    "api_adapter_contract_owner_security_review_missing",
    "mcp_tool_contract_review_missing",
    "taxservice_sandbox_and_src_scope_missing",
    "credential_certificate_key_custody_policy_missing",
    "response_body_and_secret_storage_policy_missing",
    "cpa_src_connector_approval_missing",
    "live_submission_approval_missing",
)

REQUEST_SECTIONS = (
    {
        "request_id": "exact_mcp_identity",
        "title": "Exact MCP Server Identity",
        "reviewer": "owner_technical_security_review",
        "status": "pending_review",
        "context": (
            "The owner reported HayHashvapah MCP availability in SamStep74 GitHub, "
            "but the current authenticated metadata refresh did not resolve a "
            "standalone MCP repository or server path."
        ),
        "required_answers": [
            "Provide the exact MCP owner/repository URL.",
            "Pin the branch, tag, or commit ref to use for review.",
            "Provide the MCP server path and start command.",
            "Specify transport: stdio, HTTP, SSE, or another reviewed transport.",
            "List tool names, input schemas, output schemas, and dry-run/live boundaries.",
            "Confirm whether the current GitHub token/account should be granted file-tree access.",
        ],
        "required_evidence": [
            "MCP repo/ref/path evidence",
            "MCP tool contract schema evidence",
            "Deployment and transport review note",
        ],
    },
    {
        "request_id": "api_adapter_fallback",
        "title": "Private API Adapter Fallback",
        "reviewer": "owner_security_api_review",
        "status": "pending_review",
        "context": (
            "Private Armosphera HayHashvapah app/API surfaces are visible and "
            "pinned as metadata, but they are not confirmed as MCP. If this app "
            "is the intended runtime target, it needs an explicit HTTP/API "
            "adapter contract instead of being treated as MCP."
        ),
        "required_answers": [
            "Confirm whether Armosphera/A1-SMB-HH-HY-MAX is the intended adapter target.",
            "Approve or reject the HTTP/API adapter fallback path.",
            "Identify allowed dry-run endpoints and forbidden state-changing endpoints.",
            "Define request payload, response body, checksum, logging, and retention rules.",
            "Confirm external custody for API keys and any OAuth/provider registry material.",
        ],
        "required_evidence": [
            "Owner API adapter contract review",
            "Approved endpoint allowlist",
            "No-call dry-run review record",
        ],
    },
    {
        "request_id": "taxservice_src_sandbox",
        "title": "Tax Service / SRC Sandbox Scope",
        "reviewer": "cpa_src_legal_security_review",
        "status": "pending_review",
        "context": (
            "Tax Service public endpoint metadata is ready for review, including "
            "reachable portal, guide, and WSDL metadata. No SOAP requests, login, "
            "signing, submission, polling, or cancellation are allowed by this packet."
        ),
        "required_answers": [
            "Provide sandbox or test-account scope, if any, without storing credentials here.",
            "Confirm SRC schema mapping and e-invoice field validation scope.",
            "Define certificate/signature requirements and who controls signing.",
            "Define pilot company, document type, and live submission approval boundaries.",
            "Confirm whether status polling and cancellation are in or out of scope.",
        ],
        "required_evidence": [
            "SRC/Tax Service sandbox approval",
            "CPA/SRC mapping approval",
            "Certificate/signature custody policy",
        ],
    },
    {
        "request_id": "security_credential_custody",
        "title": "Security And Secret Custody",
        "reviewer": "security_owner_review",
        "status": "pending_review",
        "context": (
            "The Odoo-side design currently stores metadata and checksums only. "
            "It needs a reviewed credential, certificate, response-body, and audit "
            "policy before any runtime connector can be enabled."
        ),
        "required_answers": [
            "Confirm that Odoo and generated docs must not store credentials, certificates, or private keys.",
            "Define where secrets live and how operators authorize runtime use.",
            "Define response-body, request-body, and evidence redaction rules.",
            "Define audit log fields that may be stored safely.",
            "Confirm that owner gates cannot be cleared automatically from this packet.",
        ],
        "required_evidence": [
            "Secret custody policy",
            "Response-body storage policy",
            "Audit and redaction policy",
        ],
    },
)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {"exists": False, "error": "file missing", "data": {}}
    try:
        return {"exists": True, "error": "", "data": json.loads(path.read_text(encoding="utf-8"))}
    except Exception as exc:  # pragma: no cover - defensive for local artifacts.
        return {"exists": True, "error": str(exc), "data": {}}


def as_int(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def true_count(mapping: dict, keys: tuple[str, ...]) -> int:
    return sum(1 for key in keys if bool(mapping.get(key)))


def false_count(mapping: dict, keys: tuple[str, ...]) -> int:
    return sum(1 for key in keys if not bool(mapping.get(key)))


def build_review_requests() -> list[dict]:
    requests = []
    for section in REQUEST_SECTIONS:
        requests.append({
            **section,
            "runtime_allowed": False,
            "can_clear_owner_gate": False,
            "creates_odoo_records": False,
            "mutates_odoo_records": False,
            "files_tax_returns": False,
            "next_action": "reviewer_supplies_signed_or_owner_approved_contract_evidence",
        })
    return requests


def build_packet(root: Path) -> dict:
    github_json = read_json(root / GITHUB_DISCOVERY_JSON)
    catalog_json = read_json(root / CONNECTOR_CATALOG_JSON)
    recommended_validation_json = read_json(root / RECOMMENDED_ANSWER_VALIDATION_JSON)
    taxservice_json = read_json(root / TAXSERVICE_ENDPOINT_DISCOVERY_JSON)

    github = github_json["data"]
    catalog = catalog_json["data"]
    recommended_validation = recommended_validation_json["data"]
    taxservice = taxservice_json["data"]

    github_summary = github.get("summary") or {}
    github_safety = github.get("safety") or {}
    catalog_safety = catalog.get("safety") or {}
    connector_github = catalog.get("github_discovery") or {}
    mcp_contract = catalog.get("mcp_contract") or {}
    api_adapter = catalog.get("api_adapter_candidate") or {}
    api_dry_run = catalog.get("api_dry_run_review") or {}
    api_contract_review = catalog.get("api_adapter_contract_review") or {}
    endpoint_contracts = api_adapter.get("endpoint_contracts") or []
    taxservice_summary = taxservice.get("summary") or {}
    taxservice_safety = taxservice.get("safety") or {}
    required_tools = mcp_contract.get("required_tools") or []
    review_requests = build_review_requests()

    runtime_flags = {
        "github_starts_mcp_server": bool(github_safety.get("starts_mcp_server")),
        "github_connects_to_taxservice": bool(github_safety.get("connects_to_taxservice")),
        "github_creates_odoo_records": bool(github_safety.get("creates_odoo_records")),
        "catalog_connects_to_mcp": bool(catalog_safety.get("connects_to_mcp")),
        "catalog_starts_mcp_server": bool(catalog_safety.get("starts_mcp_server")),
        "catalog_calls_private_api": bool(catalog_safety.get("connects_to_private_hayhashvapah_api")),
        "catalog_connects_to_taxservice": bool(catalog_safety.get("connects_to_taxservice")),
        "catalog_creates_odoo_records": bool(catalog_safety.get("creates_odoo_records")),
        "catalog_mutates_odoo_records": bool(catalog_safety.get("mutates_odoo_records")),
        "catalog_posts_journals": bool(catalog_safety.get("posts_journals")),
        "catalog_files_tax_returns": bool(catalog_safety.get("files_tax_returns")),
        "api_adapter_calls_enabled": bool(api_adapter.get("calls_enabled")),
        "api_adapter_connects_to_taxservice": bool(api_adapter.get("connects_to_taxservice")),
        "api_dry_run_calls_private_api": bool(api_dry_run.get("calls_private_api")),
        "api_dry_run_calls_mcp": bool(api_dry_run.get("calls_mcp")),
        "api_dry_run_connects_to_taxservice": bool(api_dry_run.get("connects_to_taxservice")),
        "api_contract_calls_private_api": bool(api_contract_review.get("calls_private_api")),
        "api_contract_calls_mcp": bool(api_contract_review.get("calls_mcp")),
        "api_contract_starts_mcp_server": bool(api_contract_review.get("starts_mcp_server")),
        "api_contract_connects_to_taxservice": bool(api_contract_review.get("connects_to_taxservice")),
        "taxservice_sends_soap_requests": bool(taxservice_safety.get("sends_soap_requests")),
        "taxservice_submits_einvoices": bool(taxservice_safety.get("submits_einvoices")),
        "taxservice_polls_status": bool(taxservice_safety.get("polls_taxservice_status")),
        "taxservice_cancels_einvoices": bool(taxservice_safety.get("cancels_einvoices")),
    }
    credential_storage_flags = {
        "catalog_stores_credentials": bool(catalog_safety.get("stores_credentials")),
        "catalog_stores_private_keys": bool(catalog_safety.get("stores_private_keys")),
        "api_adapter_stores_credentials": bool(api_adapter.get("stores_credentials")),
        "api_adapter_stores_private_keys": bool(api_adapter.get("stores_private_keys")),
        "api_dry_run_stores_credentials": bool(api_dry_run.get("stores_credentials")),
        "api_dry_run_stores_private_keys": bool(api_dry_run.get("stores_private_keys")),
        "api_contract_stores_credentials": bool(api_contract_review.get("stores_credentials")),
        "api_contract_stores_private_keys": bool(api_contract_review.get("stores_private_keys")),
        "taxservice_stores_credentials": bool(taxservice_safety.get("stores_credentials")),
        "taxservice_stores_private_keys": bool(taxservice_safety.get("stores_private_keys")),
    }
    body_storage_flags = {
        "github_stores_file_bodies": bool(github_safety.get("stores_file_bodies")),
        "api_dry_run_stores_response_body": bool(api_dry_run.get("stores_response_body")),
        "api_contract_stores_response_body": bool(api_contract_review.get("stores_response_body")),
        "api_contract_response_body_stored": bool(api_contract_review.get("response_body_stored")),
        "api_contract_contract_body_stored": bool(api_contract_review.get("contract_body_stored")),
        "taxservice_stores_response_bodies": bool(taxservice_safety.get("stores_response_bodies")),
        "taxservice_stores_portal_body": bool(taxservice_safety.get("stores_portal_body")),
        "taxservice_stores_pdf_body": bool(taxservice_safety.get("stores_pdf_body")),
        "taxservice_stores_wsdl_body": bool(taxservice_safety.get("stores_wsdl_body")),
    }
    odoo_mutation_flags = {
        "catalog_creates_odoo_records": bool(catalog_safety.get("creates_odoo_records")),
        "catalog_mutates_odoo_records": bool(catalog_safety.get("mutates_odoo_records")),
        "catalog_posts_journals": bool(catalog_safety.get("posts_journals")),
        "catalog_files_tax_returns": bool(catalog_safety.get("files_tax_returns")),
        "api_adapter_creates_odoo_records": bool(api_adapter.get("creates_odoo_records")),
        "api_dry_run_creates_odoo_records": bool(api_dry_run.get("creates_odoo_records")),
        "api_dry_run_mutates_accounting_records": bool(api_dry_run.get("mutates_accounting_records")),
        "api_contract_creates_odoo_records": bool(api_contract_review.get("creates_odoo_records")),
        "api_contract_mutates_accounting_records": bool(api_contract_review.get("mutates_accounting_records")),
        "api_contract_clears_owner_gates": bool(api_contract_review.get("clears_owner_gates")),
        "taxservice_creates_odoo_records": bool(taxservice_safety.get("creates_odoo_records")),
        "taxservice_mutates_odoo_records": bool(taxservice_safety.get("mutates_odoo_records")),
        "taxservice_posts_journals": bool(taxservice_safety.get("posts_journals")),
        "taxservice_files_tax_returns": bool(taxservice_safety.get("files_tax_returns")),
    }

    production_only_tool_count = sum(1 for tool in required_tools if tool.get("phase") == "production_only")
    disabled_tool_count = as_int(mcp_contract.get("disabled_by_default_tool_count"))
    tool_count = as_int(mcp_contract.get("tool_count"))
    review_request_rows_safe = all(
        not row["runtime_allowed"]
        and not row["can_clear_owner_gate"]
        and not row["creates_odoo_records"]
        and not row["mutates_odoo_records"]
        and not row["files_tax_returns"]
        for row in review_requests
    )

    gates = {
        "github_discovery_present": (
            "pass"
            if github_json["exists"]
            and not github_json["error"]
            and github.get("schema") == "odoo_armenia_hayhashvapah_github_live_discovery.v1"
            and github.get("discovery_status") == "metadata_refresh_complete"
            else "fail"
        ),
        "connector_catalog_present": (
            "pass"
            if catalog_json["exists"]
            and not catalog_json["error"]
            and catalog.get("schema") == "odoo_armenia_hayhashvapah_mcp_connector_catalog.v1"
            and catalog.get("catalog_status") == "pass"
            else "fail"
        ),
        "recommended_answer_validation_present": (
            "pass"
            if recommended_validation_json["exists"]
            and not recommended_validation_json["error"]
            and recommended_validation.get("validation_status") == "ready_for_review"
            and bool(recommended_validation.get("ready_for_connector_contract_review"))
            else "fail"
        ),
        "taxservice_endpoint_discovery_present": (
            "pass"
            if taxservice_json["exists"]
            and not taxservice_json["error"]
            and taxservice.get("schema") == "odoo_armenia_taxservice_endpoint_discovery_catalog.v1"
            and taxservice.get("catalog_status") == "pass"
            else "fail"
        ),
        "standalone_mcp_unresolved": (
            "pass"
            if not github_summary.get("standalone_hayhashvapah_mcp_repo_discovered")
            and not github_summary.get("mcp_path_discovered")
            and as_int(github_summary.get("direct_mcp_repo_resolved_count")) == 0
            and as_int(github_summary.get("repo_search_mcp_hit_count")) == 0
            and as_int(github_summary.get("path_probe_mcp_hit_count")) == 0
            and not connector_github.get("mcp_server_repo_discovered")
            else "fail"
        ),
        "private_api_adapter_candidate_present": (
            "pass"
            if api_adapter.get("candidate_status") == "blocked_pending_http_api_adapter_contract_review"
            and api_adapter.get("repo_url") == "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
            and api_adapter.get("proposed_transport") == "http_api"
            and not api_adapter.get("contains_mcp_server_entrypoint")
            else "fail"
        ),
        "mcp_tool_contract_disabled": (
            "pass"
            if tool_count >= 6
            and disabled_tool_count == tool_count
            and production_only_tool_count == 3
            else "fail"
        ),
        "api_contract_review_blocked_and_no_call": (
            "pass"
            if api_contract_review.get("review_status") == "ready_for_owner_review_when_dry_run_ready"
            and api_contract_review.get("approval_status") == "blocked_pending_owner_review"
            and not any(runtime_flags.values())
            else "fail"
        ),
        "taxservice_metadata_ready_no_submission": (
            "pass"
            if taxservice.get("integration_status") == "metadata_ready_live_taxservice_calls_blocked"
            and as_int(taxservice_summary.get("required_reachable_endpoint_count")) == as_int(
                taxservice_summary.get("required_endpoint_count")
            )
            and bool(taxservice_summary.get("invoice_wsdl_parse_ok"))
            and as_int(taxservice_summary.get("submission_attempt_count")) == 0
            and as_int(taxservice_summary.get("soap_request_count")) == 0
            else "fail"
        ),
        "no_credentials_or_bodies_stored": (
            "pass"
            if not any(credential_storage_flags.values())
            and not any(body_storage_flags.values())
            else "fail"
        ),
        "no_odoo_mutation_or_gate_clear": (
            "pass" if not any(odoo_mutation_flags.values()) else "fail"
        ),
        "review_sections_present": (
            "pass"
            if [row["request_id"] for row in review_requests]
            == [row["request_id"] for row in REQUEST_SECTIONS]
            and review_request_rows_safe
            else "fail"
        ),
    }
    request_status = (
        "ready_for_mcp_or_api_adapter_contract_review"
        if all(status == "pass" for status in gates.values())
        else "incomplete_contract_review_request"
    )

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "request_status": request_status,
        "production_status": "blocked_pending_exact_mcp_or_reviewed_api_adapter_contract_and_cpa_src_approval",
        "source_files": {
            "hayhashvapah_github_discovery_json": str(root / GITHUB_DISCOVERY_JSON),
            "hayhashvapah_mcp_connector_catalog_json": str(root / CONNECTOR_CATALOG_JSON),
            "hayhashvapah_recommended_answer_validation_json": str(
                root / RECOMMENDED_ANSWER_VALIDATION_JSON
            ),
            "taxservice_endpoint_discovery_json": str(root / TAXSERVICE_ENDPOINT_DISCOVERY_JSON),
        },
        "summary": {
            "review_request_count": len(review_requests),
            "production_blocker_count": len(PRODUCTION_BLOCKERS),
            "visible_repository_count": as_int(github_summary.get("visible_repository_count")),
            "public_repository_count": as_int(github_summary.get("public_repository_count")),
            "private_repository_count": as_int(github_summary.get("private_repository_count")),
            "samstep74_visible_repository_count": as_int(
                github_summary.get("samstep74_visible_repository_count")
            ),
            "armosphera_visible_repository_count": as_int(
                github_summary.get("armosphera_visible_repository_count")
            ),
            "armosphera_private_repository_count": as_int(
                github_summary.get("armosphera_private_repository_count")
            ),
            "direct_mcp_repo_probe_count": as_int(github_summary.get("direct_mcp_repo_probe_count")),
            "direct_mcp_repo_resolved_count": as_int(
                github_summary.get("direct_mcp_repo_resolved_count")
            ),
            "repo_search_mcp_hit_count": as_int(github_summary.get("repo_search_mcp_hit_count")),
            "path_probe_mcp_hit_count": as_int(github_summary.get("path_probe_mcp_hit_count")),
            "standalone_hayhashvapah_mcp_repo_discovered": bool(
                github_summary.get("standalone_hayhashvapah_mcp_repo_discovered")
            ),
            "mcp_path_discovered": bool(github_summary.get("mcp_path_discovered")),
            "private_hayhashvapah_app_repo_discovered": bool(
                github_summary.get("private_hayhashvapah_app_repo_discovered")
            ),
            "private_hayhashvapah_app_mcp_path_count": as_int(
                github_summary.get("private_hayhashvapah_app_mcp_path_count")
            ),
            "private_suite_hayhashvapah_path_count": as_int(
                github_summary.get("private_suite_hayhashvapah_path_count")
            ),
            "api_endpoint_contract_count": len(endpoint_contracts)
            or as_int(api_adapter.get("endpoint_contract_count")),
            "api_endpoint_dry_run_reference_count": as_int(
                api_adapter.get("dry_run_reference_endpoint_count")
            ),
            "api_endpoint_blocked_count": as_int(api_adapter.get("blocked_endpoint_count")),
            "api_dry_run_default_endpoint_count": as_int(api_dry_run.get("default_endpoint_count")),
            "api_contract_review_ready_count": 1
            if api_contract_review.get("review_status") == "ready_for_owner_review_when_dry_run_ready"
            else 0,
            "tool_count": tool_count,
            "disabled_tool_count": disabled_tool_count,
            "production_only_tool_count": production_only_tool_count,
            "taxservice_required_endpoint_count": as_int(taxservice_summary.get("required_endpoint_count")),
            "taxservice_required_reachable_endpoint_count": as_int(
                taxservice_summary.get("required_reachable_endpoint_count")
            ),
            "taxservice_reachable_endpoint_count": as_int(taxservice_summary.get("reachable_endpoint_count")),
            "taxservice_endpoint_count": as_int(taxservice_summary.get("endpoint_count")),
            "taxservice_wsdl_parse_ok": bool(taxservice_summary.get("invoice_wsdl_parse_ok")),
            "taxservice_wsdl_operation_count": as_int(
                taxservice_summary.get("invoice_wsdl_operation_count")
            ),
            "external_runtime_call_allowed_count": true_count(runtime_flags, tuple(runtime_flags)),
            "credential_storage_allowed_count": true_count(
                credential_storage_flags,
                tuple(credential_storage_flags),
            ),
            "body_storage_allowed_count": true_count(body_storage_flags, tuple(body_storage_flags)),
            "odoo_mutation_allowed_count": true_count(odoo_mutation_flags, tuple(odoo_mutation_flags)),
            "credential_storage_blocked_count": false_count(
                credential_storage_flags,
                tuple(credential_storage_flags),
            ),
            "body_storage_blocked_count": false_count(body_storage_flags, tuple(body_storage_flags)),
            "request_rows_safe": review_request_rows_safe,
        },
        "current_evidence": {
            "owner_reported_mcp_available_on_samstep74_github": bool(
                connector_github.get("owner_reported_mcp_available_on_samstep74_github")
            ),
            "github_auth_account": github_summary.get("auth_account", ""),
            "private_app_repo_url": api_adapter.get("repo_url", ""),
            "private_app_repo_ref": api_adapter.get("repo_ref", ""),
            "private_app_head_sha": api_adapter.get("head_sha", ""),
            "private_app_runtime_framework": api_adapter.get("runtime_framework", ""),
            "private_app_server_entrypoint_path": api_adapter.get("server_entrypoint_path", ""),
            "private_app_openapi_docs_route": api_adapter.get("openapi_docs_route", ""),
            "api_adapter_candidate_status": api_adapter.get("candidate_status", ""),
            "api_adapter_contract_review_status": api_contract_review.get("review_status", ""),
            "api_adapter_contract_approval_status": api_contract_review.get("approval_status", ""),
            "taxservice_integration_status": taxservice.get("integration_status", ""),
            "recommended_answer_validation_status": recommended_validation.get("validation_status", ""),
            "recommended_answer_ready_for_connector_contract_review": bool(
                recommended_validation.get("ready_for_connector_contract_review")
            ),
            "recommended_answer_ready_for_production_use": bool(
                recommended_validation.get("ready_for_production_use")
            ),
        },
        "review_requests": review_requests,
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "network_call": False,
            "github_network_call": False,
            "clones_repositories": False,
            "reads_private_source_bodies": False,
            "stores_private_source_bodies": False,
            "starts_mcp_server": False,
            "connects_to_mcp": False,
            "calls_private_api": False,
            "connects_to_taxservice": False,
            "sends_soap_requests": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "stores_response_bodies": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "polls_taxservice_status": False,
            "cancels_einvoices": False,
            "creates_odoo_records": False,
            "mutates_odoo_records": False,
            "clears_owner_gates": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "production_ready": False,
        },
    }


def render_markdown(packet: dict) -> str:
    summary = packet["summary"]
    evidence = packet["current_evidence"]
    lines = [
        "# Odoo Armenia HayHashvapah Contract Review Request",
        "",
        f"Generated: `{packet['generated_at']}`",
        f"Schema: `{packet['schema']}`",
        f"Request status: `{packet['request_status']}`",
        f"Production status: `{packet['production_status']}`",
        "",
        "## Summary",
        "",
        f"- Review requests / production blockers: `{summary['review_request_count']}` / `{summary['production_blocker_count']}`",
        f"- GitHub visible/private repos: `{summary['visible_repository_count']}` / `{summary['private_repository_count']}`",
        f"- SamStep74/Armosphera visible repos: `{summary['samstep74_visible_repository_count']}` / `{summary['armosphera_visible_repository_count']}`",
        f"- MCP hits direct/search/path: `{summary['direct_mcp_repo_resolved_count']}` / `{summary['repo_search_mcp_hit_count']}` / `{summary['path_probe_mcp_hit_count']}`",
        f"- Private app discovered / MCP paths / suite HayHashvapah paths: `{str(summary['private_hayhashvapah_app_repo_discovered']).lower()}` / `{summary['private_hayhashvapah_app_mcp_path_count']}` / `{summary['private_suite_hayhashvapah_path_count']}`",
        f"- API endpoint contracts dry-run/blocked: `{summary['api_endpoint_dry_run_reference_count']}` / `{summary['api_endpoint_blocked_count']}` of `{summary['api_endpoint_contract_count']}`",
        f"- MCP tools disabled / total: `{summary['disabled_tool_count']}` / `{summary['tool_count']}`",
        f"- Tax Service required reachable / WSDL ops: `{summary['taxservice_required_reachable_endpoint_count']}` / `{summary['taxservice_required_endpoint_count']}`; `{summary['taxservice_wsdl_operation_count']}`",
        f"- Runtime/credential/body/Odoo mutation allowed: `{summary['external_runtime_call_allowed_count']}` / `{summary['credential_storage_allowed_count']}` / `{summary['body_storage_allowed_count']}` / `{summary['odoo_mutation_allowed_count']}`",
        "",
        "## Current Evidence",
        "",
        f"- Owner-reported MCP availability recorded: `{str(evidence['owner_reported_mcp_available_on_samstep74_github']).lower()}`",
        f"- GitHub auth account: `{evidence['github_auth_account'] or 'none'}`",
        f"- Private app: `{evidence['private_app_repo_url'] or 'none'}` at `{evidence['private_app_head_sha'] or 'none'}`",
        f"- Runtime candidate: `{evidence['private_app_runtime_framework'] or 'none'}`, entrypoint `{evidence['private_app_server_entrypoint_path'] or 'none'}`, docs `{evidence['private_app_openapi_docs_route'] or 'none'}`",
        f"- API adapter status: `{evidence['api_adapter_candidate_status'] or 'none'}` / `{evidence['api_adapter_contract_review_status'] or 'none'}` / `{evidence['api_adapter_contract_approval_status'] or 'none'}`",
        f"- Tax Service integration: `{evidence['taxservice_integration_status'] or 'none'}`",
        f"- Recommended answer validation: `{evidence['recommended_answer_validation_status'] or 'none'}`, production-ready `{str(evidence['recommended_answer_ready_for_production_use']).lower()}`",
        "",
        "## Review Requests",
        "",
        "| Request | Reviewer | Status | Runtime Allowed | Gate Clear |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in packet["review_requests"]:
        lines.append(
            f"| `{row['request_id']}` | `{row['reviewer']}` | `{row['status']}` | "
            f"`{str(row['runtime_allowed']).lower()}` | `{str(row['can_clear_owner_gate']).lower()}` |"
        )
    for row in packet["review_requests"]:
        lines.extend([
            "",
            f"### {row['title']}",
            "",
            row["context"],
            "",
            "Required answers:",
        ])
        lines.extend(f"- {answer}" for answer in row["required_answers"])
        lines.extend(["", "Required evidence:"])
        lines.extend(f"- {evidence_item}" for evidence_item in row["required_evidence"])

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
        "- Does not clone repositories, read private source bodies, start MCP, call a private API, call taxservice.am, read/store credentials, sign/submit/poll/cancel e-invoices, or store response bodies.",
        "- Does not create or mutate Odoo records, clear owner gates, post journals, or file tax returns.",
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
    return 0 if packet["request_status"] == "ready_for_mcp_or_api_adapter_contract_review" else 1


if __name__ == "__main__":
    raise SystemExit(main())
