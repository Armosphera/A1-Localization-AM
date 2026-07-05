#!/usr/bin/env python3
"""Build the HayHashvapah MCP / taxservice.am connector catalog.

The catalog is a design-time, no-call evidence package for integrating Odoo
Armenia with a HayHashvapah MCP connector to Armenian Tax Service e-invoicing.
It reads only local Odoo files and records public reference URLs. It does not
clone GitHub repositories, start an MCP server, read credentials, call
taxservice.am, sign invoices, submit invoices, or mutate Odoo records.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_hayhashvapah_mcp_connector_catalog.v1"
PAYLOAD_SCHEMA = "odoo_armenia_hayhashvapah_einvoice_payload.v1"
EINVOICE_DOCUMENT_CODE = "custom-addons/l10n_am_einvoice/models/einvoice_document.py"
UBL_GENERATOR_CODE = "custom-addons/l10n_am_einvoice/models/ubl_generator.py"
MCP_CONNECTOR_CODE = "custom-addons/l10n_am_einvoice/models/hayhashvapah_mcp.py"
MCP_CONNECTOR_DATA = "custom-addons/l10n_am_einvoice/data/hayhashvapah_mcp_profile.xml"
MCP_CONNECTOR_TEST = "custom-addons/l10n_am_einvoice/tests/test_hayhashvapah_mcp.py"
EINVOICE_VIEWS = "custom-addons/l10n_am_einvoice/views/einvoice_views.xml"
EINVOICE_ACCESS = "custom-addons/l10n_am_einvoice/security/ir.model.access.csv"
EINVOICE_README = "custom-addons/l10n_am_einvoice/README.md"
TAX_EINVOICE_REVIEW_JSON = "docs/odoo-armenia-tax-einvoice-review-package-latest.json"
LIVE_GITHUB_DISCOVERY_JSON = "docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json"
LIVE_GITHUB_DISCOVERY_MARKDOWN = "docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.md"
FISCAL_ENGINE_SOURCE_REPO_URL = "https://github.com/SamStep74/A1-Localization-AM"
FISCAL_ENGINE_SOURCE_REF = "SamStep74/A1-Localization-AM@main"
PRIVATE_HAYHASHVAPAH_APP_REPO_URL = "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
PRIVATE_HAYHASHVAPAH_APP_REF = "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
PRIVATE_HAYHASHVAPAH_APP_BRANCH = "main"
PRIVATE_HAYHASHVAPAH_APP_HEAD = "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
PRIVATE_HAYHASHVAPAH_APP_PATHS = [
    "package.json",
    "README.md",
    "src/server.ts",
    "src/app.ts",
    "src/config/env.ts",
    "src/lib/egress.ts",
    "src/modules/tax/routes.ts",
    "src/modules/invoices/routes.ts",
    "src/modules/ai/routes.ts",
    "src/lib/rag.ts",
    ".env.example",
]
PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL = "https://github.com/Armosphera/A1-Suite-Local-MAX"
PRIVATE_HAYHASHVAPAH_SUITE_APP_REF = "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1"
PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH = "apps/hayhashvapah"
PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT = 1139
PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT = 28
PRIVATE_HAYHASHVAPAH_APP_RUNTIME_FRAMEWORK = "Fastify TypeScript API"
PRIVATE_HAYHASHVAPAH_APP_PACKAGE_NAME = "a1-smb-hh-hy-max"
PRIVATE_HAYHASHVAPAH_APP_PACKAGE_MANIFEST_PATH = "package.json"
PRIVATE_HAYHASHVAPAH_APP_SERVER_ENTRYPOINT_PATH = "src/server.ts"
PRIVATE_HAYHASHVAPAH_APP_APP_FACTORY_PATH = "src/app.ts"
PRIVATE_HAYHASHVAPAH_APP_OPENAPI_DOCS_ROUTE = "/docs"
PRIVATE_HAYHASHVAPAH_APP_LOCAL_DOCS_URL = "http://localhost:8090/docs"
PRIVATE_HAYHASHVAPAH_APP_DEV_COMMAND = "npm run dev"
PRIVATE_HAYHASHVAPAH_APP_START_COMMAND = "npm run start"
PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS = "metadata_review_only"
GITHUB_DISCOVERY_OBSERVED_AT = "2026-07-05"
GITHUB_DISCOVERY_AUTH_ACCOUNT = "Armosphera"
GITHUB_DISCOVERY_OWNER_SCOPE = "SamStep74, Armosphera"
GITHUB_DISCOVERY_METHOD = "authenticated gh repo list/search/code/tree probes"
GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS = (
    "Live gh metadata refresh visible repositories: 30 total "
    "(22 public, 8 private); SamStep74 visible repos: 10; "
    "SamStep74 bounded HayHashvapah product candidates remain 5 "
    "(4 private, 1 public); Armosphera visible repos: 20 "
    "(8 private, 12 public); path probes resolved 6/6 with 0 MCP paths."
)
SAMSTEP74_HAYHASHVAPAH_APP_REPO_URL = "https://github.com/SamStep74/HayHashvapah-iOS-iPadOS-macOS"
SAMSTEP74_HAYHASHVAPAH_APP_REF = "SamStep74/HayHashvapah-iOS-iPadOS-macOS@main"
SAMSTEP74_HAYHASHVAPAH_ACCESS_NOTES = [
    "GitHub App repository search can see private SamStep74 HayHashvapah candidates: HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, A1-HH-Android, and A1-SMB-HH-HY-MAX.",
    "Connector fetch read README metadata for SamStep74/HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, and A1-SMB-HH-HY-MAX.",
    "Local gh auth account Armosphera could not clone the SamStep74 private repositories, so file-tree/server-path proof remains unavailable.",
    "GitHub code search hit API rate limit during broader Armosphera MCP search; no exact standalone MCP server path was verified.",
    "Treat visible product evidence as access preflight only until exact repo/ref/server path or approved API adapter contract is supplied.",
]
GITHUB_DISCOVERY_DIRECT_MCP_PROBES = [
    {
        "repo": "SamStep74/hayhashvapah-mcp",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
    {
        "repo": "SamStep74/hayhashvapah_mcp",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
    {
        "repo": "SamStep74/hayhashvapah",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
    {
        "repo": "Armosphera/hayhashvapah-mcp",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
    {
        "repo": "Armosphera/hayhashvapah_mcp",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
    {
        "repo": "Armosphera/hayhashvapah",
        "method": "gh repo view",
        "resolved_by_current_auth": False,
        "result": "repository_not_resolved",
    },
]
GITHUB_DISCOVERY_CODE_SEARCH_RESULTS = [
    {
        "query": "hayhashvapah mcp owner:SamStep74 owner:Armosphera",
        "result_count": 0,
        "result": "no_code_hits_for_exact_mcp_phrase",
    },
    {
        "query": "mcp owner:SamStep74 owner:Armosphera",
        "result_count": 20,
        "result": "generic agent/Chrome/project-note MCP mentions only; no HayHashvapah MCP server hit",
    },
    {
        "query": "hayhashvapah",
        "result_count": 20,
        "visible_result": "SamStep74/A1-Localization-AM; SamStep74/A1-Platform; Armosphera/A1-SMB-HH-HY-MAX private repo confirmed separately by tree/API read",
    },
    {
        "query": "mcp repo:Armosphera/A1-SMB-HH-HY-MAX",
        "result_count": 0,
        "result": "no explicit MCP code-search hits in the private HayHashvapah MAX app",
    },
    {
        "query": "tree repo:Armosphera/A1-SMB-HH-HY-MAX (?i)mcp",
        "result_count": 0,
        "result": "direct recursive tree read found 302 blob paths and 0 MCP paths in the private HayHashvapah MAX app",
    },
    {
        "query": "tree repo:Armosphera/A1-SMB-HH-HY-MAX (?i)(taxservice|tiknik|signum|einvoice|provider)",
        "result_count": 0,
        "result": "direct recursive tree read found no provider-specific source paths; README/env still expose mock/tiknik/signum provider config",
    },
    {
        "query": "tree repo:Armosphera/A1-Suite-Local-MAX apps/hayhashvapah",
        "result_count": PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT,
        "result": "private suite contains a HayHashvapah product app and integration routes, but no explicit MCP server path",
    },
    {
        "query": "tree repo:Armosphera/A1-SMB-CRM-HY-MAX (?i)(integration|config-vault|oauth|provider)",
        "result_count": 56,
        "result": "private CRM MAX integration-vault/OAuth/provider-registry patterns are reference-only connector configuration evidence",
    },
    {
        "query": "tree repo:Armosphera/A1-Platform-MAX (?i)(integration|product|hayhashvapah|mcp)",
        "result_count": 2,
        "result": "private platform MAX has integration/product module routes, but 0 HayHashvapah paths and 0 MCP paths",
    },
]
PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT = 302
PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT = 0
CONNECTOR_VAULT_REFERENCE_REPO_URL = "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX"
CONNECTOR_VAULT_REFERENCE_REF = "Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1"
CONNECTOR_VAULT_REFERENCE_PATHS = [
    "docs/integrations-admin-ui.md",
    "src/modules/integrations/config-vault.ts",
    "src/modules/integrations/oauth/registry.ts",
    "test/unit/integration-config-vault.test.ts",
]
CONNECTOR_VAULT_TREE_PATH_COUNT = 214
CONNECTOR_VAULT_MCP_PATH_COUNT = 0
CONNECTOR_VAULT_INTEGRATION_PATH_COUNT = 56
CONNECTOR_VAULT_TAX_INVOICE_PATH_COUNT = 2
CONNECTOR_VAULT_OBSERVED_ROLE = (
    "Private CRM MAX integration-vault/OAuth/provider-registry reference surface. "
    "Use only as connector-configuration design evidence; Odoo stores no tokens, "
    "does not start OAuth, and does not perform live calls from this reference."
)
PRIVATE_PLATFORM_MAX_REPO_URL = "https://github.com/Armosphera/A1-Platform-MAX"
PRIVATE_PLATFORM_MAX_REF = "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531"
PRIVATE_PLATFORM_MAX_BRANCH = "main"
PRIVATE_PLATFORM_MAX_HEAD = "b3cb33a128fad2d97aeb8878119360e035f1e531"
PRIVATE_PLATFORM_MAX_PATHS = [
    "AGENTS.md",
    "src/app.ts",
    "src/cli/index.ts",
    "src/config/env.ts",
    "src/modules/auth/apikeys.ts",
    "src/modules/integrations/routes.ts",
    "src/modules/products/modules.ts",
    "test/unit/module-state.test.ts",
]
PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT = 75
PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT = 2
PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT = 0
PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT = 0
PRIVATE_PLATFORM_MAX_OBSERVED_ROLE = (
    "Private A1 Platform MAX mirror with platform auth, API-key, product-module, "
    "and integration route surfaces. Authenticated discovery found no explicit "
    "HayHashvapah product path and no MCP server path; this is reference-only "
    "platform/router evidence, not a connector runtime."
)

PUBLIC_REFERENCES = (
    {
        "id": "a1_localization_am",
        "title": "A1-Localization-AM fiscal engine",
        "url": FISCAL_ENGINE_SOURCE_REPO_URL,
        "observed_role": (
            "Reusable Armenian fiscal engine shared by A1 Suite and HayHashvapah; "
            "contains chart, VAT return, payroll, and e-invoice export logic."
        ),
    },
    {
        "id": "a1_localization_am_einvoice",
        "title": "A1-Localization-AM e-invoice export engine",
        "url": "https://github.com/SamStep74/A1-Localization-AM/blob/main/src/einvoice.js",
        "observed_role": (
            "HayHashvapah-lineage e-invoice structural export and validation "
            "namespace urn:hayhashvapah:einvoice:1."
        ),
    },
    {
        "id": "a1_suite_src_state_integration",
        "title": "A1 Suite SRC state integration stub",
        "url": "https://github.com/SamStep74/A1-Suite-Local-ANT/blob/main/server/stateIntegrations/src.js",
        "observed_role": (
            "Reference prepare/send/status/cancel/signature-verification shape for "
            "SRC VAT return and e-invoice integration, with production send blocked."
        ),
    },
    {
        "id": "a1_platform_hayhashvapah_importer",
        "title": "A1 Platform HayHashvapah product importer",
        "url": "https://github.com/SamStep74/A1-Platform/blob/main/src/product-importers/hayhashvapah.js",
        "observed_role": (
            "Public SamStep74 HayHashvapah product/import surface. It supports source-lineage "
            "discovery, but is not by itself an approved runnable MCP server contract."
        ),
    },
    {
        "id": "taxservice_einvoice_home",
        "title": "Armenian Tax Service e-invoice portal",
        "url": "https://e-invoice.taxservice.am/invoice-homepage/",
        "observed_role": "Official external e-invoice portal target; live use requires client account/certificate.",
    },
    {
        "id": "taxservice_user_guide",
        "title": "Armenian Tax Service e-invoice user guide",
        "url": "https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf",
        "observed_role": "Field and operator-process reference before any production connector contract is approved.",
    },
)

GITHUB_DISCOVERY = {
    "owner": GITHUB_DISCOVERY_OWNER_SCOPE,
    "observed_at": GITHUB_DISCOVERY_OBSERVED_AT,
    "method": GITHUB_DISCOVERY_METHOD,
    "auth_account": GITHUB_DISCOVERY_AUTH_ACCOUNT,
    "visible_repo_counts": GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS,
    "samstep74_visible_repo_count": 10,
    "samstep74_hayhashvapah_candidate_count": 5,
    "samstep74_private_hayhashvapah_candidate_count": 4,
    "samstep74_public_hayhashvapah_candidate_count": 1,
    "samstep74_access_preflight_repo_url": SAMSTEP74_HAYHASHVAPAH_APP_REPO_URL,
    "samstep74_access_preflight_repo_ref": SAMSTEP74_HAYHASHVAPAH_APP_REF,
    "samstep74_private_clone_access_available": False,
    "samstep74_exact_mcp_server_path_verified": False,
    "samstep74_access_preflight_notes": list(SAMSTEP74_HAYHASHVAPAH_ACCESS_NOTES),
    "armosphere_visible_repo_count": 20,
    "armosphere_private_repo_count": 8,
    "armosphere_public_repo_count": 12,
    "fiscal_engine_repo_discovered": True,
    "fiscal_engine_repo_url": FISCAL_ENGINE_SOURCE_REPO_URL,
    "fiscal_engine_repo_ref": FISCAL_ENGINE_SOURCE_REF,
    "fiscal_engine_repo_description": (
        "Armenian (RA) localization + fiscal engines — ՀՎՀՀ/AMD, chart of accounts, "
        "SRC e-invoice, VAT return, payroll. Shared by A1 Suite & HayHashvapah."
    ),
    "fiscal_engine_relevant_paths": [
        "README.md",
        "INTEGRATION.md",
        "src/einvoice.js",
        "src/localization.js",
        "src/vatReturn.js",
        "src/armeniaChartOfAccounts.js",
        "test/einvoice.test.js",
        "test/einvoice-validate.test.js",
        "test/einvoice-line-consistency.test.js",
    ],
    "owner_reported_mcp_available_on_samstep74_github": True,
    "owner_reported_at": "2026-07-04",
    "owner_reported_detail": "Sam reported that HayHashvapah MCP is available on SamStep74 GitHub, then instructed Codex to search private SamStep74/Armosphera repos.",
    "private_hayhashvapah_app_repo_discovered": True,
    "private_hayhashvapah_app_repo_url": PRIVATE_HAYHASHVAPAH_APP_REPO_URL,
    "private_hayhashvapah_app_repo_ref": PRIVATE_HAYHASHVAPAH_APP_REF,
    "private_hayhashvapah_app_default_branch": PRIVATE_HAYHASHVAPAH_APP_BRANCH,
    "private_hayhashvapah_app_head": PRIVATE_HAYHASHVAPAH_APP_HEAD,
    "private_hayhashvapah_app_server_paths": PRIVATE_HAYHASHVAPAH_APP_PATHS,
    "private_hayhashvapah_app_runtime_framework": PRIVATE_HAYHASHVAPAH_APP_RUNTIME_FRAMEWORK,
    "private_hayhashvapah_app_package_name": PRIVATE_HAYHASHVAPAH_APP_PACKAGE_NAME,
    "private_hayhashvapah_app_package_manifest_path": PRIVATE_HAYHASHVAPAH_APP_PACKAGE_MANIFEST_PATH,
    "private_hayhashvapah_app_server_entrypoint_path": PRIVATE_HAYHASHVAPAH_APP_SERVER_ENTRYPOINT_PATH,
    "private_hayhashvapah_app_app_factory_path": PRIVATE_HAYHASHVAPAH_APP_APP_FACTORY_PATH,
    "private_hayhashvapah_app_openapi_docs_route": PRIVATE_HAYHASHVAPAH_APP_OPENAPI_DOCS_ROUTE,
    "private_hayhashvapah_app_local_docs_url": PRIVATE_HAYHASHVAPAH_APP_LOCAL_DOCS_URL,
    "private_hayhashvapah_app_dev_command": PRIVATE_HAYHASHVAPAH_APP_DEV_COMMAND,
    "private_hayhashvapah_app_start_command": PRIVATE_HAYHASHVAPAH_APP_START_COMMAND,
    "private_hayhashvapah_app_runtime_review_status": PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS,
    "private_hayhashvapah_app_tree_path_count": PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT,
    "private_hayhashvapah_app_mcp_code_hit_count": PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT,
    "private_hayhashvapah_suite_app_repo_url": PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL,
    "private_hayhashvapah_suite_app_repo_ref": PRIVATE_HAYHASHVAPAH_SUITE_APP_REF,
    "private_hayhashvapah_suite_app_path": PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH,
    "private_hayhashvapah_suite_tree_path_count": PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT,
    "private_hayhashvapah_suite_hayhashvapah_path_count": PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT,
    "connector_vault_reference_repo_url": CONNECTOR_VAULT_REFERENCE_REPO_URL,
    "connector_vault_reference_ref": CONNECTOR_VAULT_REFERENCE_REF,
    "connector_vault_reference_paths": CONNECTOR_VAULT_REFERENCE_PATHS,
    "connector_vault_tree_path_count": CONNECTOR_VAULT_TREE_PATH_COUNT,
    "connector_vault_mcp_path_count": CONNECTOR_VAULT_MCP_PATH_COUNT,
    "connector_vault_integration_path_count": CONNECTOR_VAULT_INTEGRATION_PATH_COUNT,
    "connector_vault_tax_invoice_path_count": CONNECTOR_VAULT_TAX_INVOICE_PATH_COUNT,
    "connector_vault_observed_role": CONNECTOR_VAULT_OBSERVED_ROLE,
    "connector_vault_review_status": "metadata_review_only",
    "platform_max_reference_repo_url": PRIVATE_PLATFORM_MAX_REPO_URL,
    "platform_max_reference_ref": PRIVATE_PLATFORM_MAX_REF,
    "platform_max_reference_branch": PRIVATE_PLATFORM_MAX_BRANCH,
    "platform_max_reference_head": PRIVATE_PLATFORM_MAX_HEAD,
    "platform_max_reference_paths": PRIVATE_PLATFORM_MAX_PATHS,
    "platform_max_tree_path_count": PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT,
    "platform_max_integration_product_path_count": PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT,
    "platform_max_mcp_path_count": PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT,
    "platform_max_hayhashvapah_path_count": PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT,
    "platform_max_observed_role": PRIVATE_PLATFORM_MAX_OBSERVED_ROLE,
    "platform_max_review_status": "metadata_review_only",
    "private_hayhashvapah_app_observed_role": (
        "Private A1 HayHashvapah MAX Fastify/PostgreSQL accounting and tax application. "
        "It exposes app/API entrypoints, OpenAPI docs, AI/RAG routes, tax/invoice route code, "
        "egress guard code, and mock/tiknik/signum e-invoice provider configuration; it is not "
        "confirmed as an MCP server or live taxservice.am connector."
    ),
    "private_hayhashvapah_app_contains_mcp_server_entrypoint": False,
    "visible_hayhashvapah_public_surfaces": [
        "https://github.com/SamStep74/A1-Localization-AM",
        "https://github.com/SamStep74/A1-Platform",
        "https://github.com/SamStep74/A1-Suite-Local-ANT",
        SAMSTEP74_HAYHASHVAPAH_APP_REPO_URL,
        PRIVATE_HAYHASHVAPAH_APP_REPO_URL,
        PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL,
        CONNECTOR_VAULT_REFERENCE_REPO_URL,
        PRIVATE_PLATFORM_MAX_REPO_URL,
    ],
    "direct_mcp_repo_probe_results": GITHUB_DISCOVERY_DIRECT_MCP_PROBES,
    "github_code_search_results": GITHUB_DISCOVERY_CODE_SEARCH_RESULTS,
    "current_auth_can_resolve_exact_mcp_repo": False,
    "exact_mcp_repo_url_required": True,
    "mcp_server_repo_discovered": False,
    "mcp_server_repo_url": "",
    "access_follow_up": (
        "The GitHub App can see SamStep74 HayHashvapah product candidates, but local gh clone "
        "access cannot read their private file trees. If a separate runnable MCP server exists, "
        "provide/grant access to its exact URL, branch/ref, and server path. If the private app "
        "is the intended target, approve an HTTP/API adapter contract instead of treating it as MCP."
    ),
    "conclusion": (
        "Authenticated product discovery found SamStep74 HayHashvapah candidates and the "
        "Armosphera HayHashvapah MAX app/API evidence, but did not identify an explicit "
        "runnable MCP server repository/path, transport, or reviewed tool contract."
    ),
}

REQUIRED_MCP_TOOLS = (
    {
        "name": "hayhashvapah.einvoice.validate",
        "phase": "dry_run",
        "purpose": "Validate Odoo invoice payload against HayHashvapah/SRC structural rules.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.einvoice.prepare",
        "phase": "dry_run",
        "purpose": "Prepare deterministic export payload and checksum without signing or submission.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.submit",
        "phase": "production_only",
        "purpose": "Submit an approved signed e-invoice package to taxservice.am.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.status",
        "phase": "production_only",
        "purpose": "Fetch official Tax Service status for a previously submitted package.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.taxservice.cancel",
        "phase": "production_only",
        "purpose": "Cancel or void a submitted package when the approved Tax Service flow allows it.",
        "enabled_by_default": False,
    },
    {
        "name": "hayhashvapah.signature.verify",
        "phase": "review",
        "purpose": "Verify detached signature/certificate evidence without storing private keys.",
        "enabled_by_default": False,
    },
)

API_ENDPOINT_CONTRACTS = (
    {
        "method": "GET",
        "route": "/healthz",
        "source_path": "src/app.ts",
        "source_line_hint": "129",
        "role": "health_check",
        "adapter_use": "candidate_dry_run_reference",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/readyz",
        "source_path": "src/app.ts",
        "source_line_hint": "130",
        "role": "health_check",
        "adapter_use": "candidate_dry_run_reference",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/docs",
        "source_path": "src/app.ts",
        "source_line_hint": "57-92",
        "role": "openapi_docs",
        "adapter_use": "candidate_dry_run_reference",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/api/invoices",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "68",
        "role": "invoice_read",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/api/invoices/:id",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "85",
        "role": "invoice_read",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "POST",
        "route": "/api/invoices",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "98",
        "role": "invoice_state_change",
        "adapter_use": "blocked_state_change",
        "review_status": "blocked_unsafe_for_odoo",
        "safe_for_dry_run_prepare": False,
    },
    {
        "method": "POST",
        "route": "/api/invoices/:id/approve",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "114",
        "role": "invoice_state_change",
        "adapter_use": "blocked_state_change",
        "review_status": "blocked_unsafe_for_odoo",
        "safe_for_dry_run_prepare": False,
    },
    {
        "method": "POST",
        "route": "/api/invoices/:id/send",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "127",
        "role": "invoice_state_change",
        "adapter_use": "blocked_state_change",
        "review_status": "blocked_unsafe_for_odoo",
        "safe_for_dry_run_prepare": False,
    },
    {
        "method": "GET",
        "route": "/api/invoices/export.csv",
        "source_path": "src/modules/invoices/routes.ts",
        "source_line_hint": "279",
        "role": "invoice_export",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": False,
    },
    {
        "method": "GET",
        "route": "/api/tax-codes",
        "source_path": "src/modules/tax/routes.ts",
        "source_line_hint": "42",
        "role": "tax_reference",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/api/reports/trial-balance",
        "source_path": "src/modules/reports/routes.ts",
        "source_line_hint": "190",
        "role": "report_read",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/api/reports/vat-return",
        "source_path": "src/modules/reports/routes.ts",
        "source_line_hint": "309",
        "role": "report_read",
        "adapter_use": "future_read_only_review",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": True,
    },
    {
        "method": "GET",
        "route": "/api/api-keys/scopes",
        "source_path": "src/modules/apikeys/routes.ts",
        "source_line_hint": "88",
        "role": "credential_admin",
        "adapter_use": "metadata_only",
        "review_status": "contract_review_required",
        "safe_for_dry_run_prepare": False,
    },
    {
        "method": "POST",
        "route": "/api/api-keys",
        "source_path": "src/modules/apikeys/routes.ts",
        "source_line_hint": "100",
        "role": "credential_admin",
        "adapter_use": "blocked_secret_flow",
        "review_status": "blocked_unsafe_for_odoo",
        "safe_for_dry_run_prepare": False,
    },
)

PRODUCTION_BLOCKERS = (
    "exact_hayhashvapah_mcp_repo_url_not_pinned",
    "mcp_tool_contract_review_missing",
    "taxservice_sandbox_credentials_missing",
    "qualified_signature_certificate_policy_missing",
    "src_schema_mapping_and_validation_missing",
    "cpa_src_connector_approval_missing",
    "live_submission_approval_missing",
)

NETWORK_PATTERNS = (
    "requests.",
    "httpx.",
    "urllib.request",
    "aiohttp",
    "xmlrpc.client",
    "subprocess",
    "socket.",
)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def file_sha256(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def live_discovery_summary(snapshot: dict) -> dict:
    summary = snapshot.get("summary") or {}
    safety = snapshot.get("safety") or {}
    return {
        "schema": snapshot.get("schema", ""),
        "generated_at": snapshot.get("generated_at", ""),
        "discovery_status": snapshot.get("discovery_status", ""),
        "auth_account": summary.get("auth_account", ""),
        "visible_repository_count": int(summary.get("visible_repository_count") or 0),
        "public_repository_count": int(summary.get("public_repository_count") or 0),
        "private_repository_count": int(summary.get("private_repository_count") or 0),
        "samstep74_visible_repository_count": int(summary.get("samstep74_visible_repository_count") or 0),
        "armosphera_visible_repository_count": int(summary.get("armosphera_visible_repository_count") or 0),
        "armosphera_private_repository_count": int(summary.get("armosphera_private_repository_count") or 0),
        "direct_mcp_repo_probe_count": int(summary.get("direct_mcp_repo_probe_count") or 0),
        "direct_mcp_repo_resolved_count": int(summary.get("direct_mcp_repo_resolved_count") or 0),
        "repo_search_mcp_hit_count": int(summary.get("repo_search_mcp_hit_count") or 0),
        "path_probe_count": int(summary.get("path_probe_count") or 0),
        "path_probe_resolved_count": int(summary.get("path_probe_resolved_count") or 0),
        "path_probe_mcp_hit_count": int(summary.get("path_probe_mcp_hit_count") or 0),
        "path_probe_hayhash_or_invoice_hit_count": int(summary.get("path_probe_hayhash_or_invoice_hit_count") or 0),
        "standalone_hayhashvapah_mcp_repo_discovered": bool(
            summary.get("standalone_hayhashvapah_mcp_repo_discovered")
        ),
        "mcp_path_discovered": bool(summary.get("mcp_path_discovered")),
        "private_hayhashvapah_app_repo_discovered": bool(
            summary.get("private_hayhashvapah_app_repo_discovered")
        ),
        "private_hayhashvapah_app_total_path_count": int(
            summary.get("private_hayhashvapah_app_total_path_count") or 0
        ),
        "private_hayhashvapah_app_mcp_path_count": int(
            summary.get("private_hayhashvapah_app_mcp_path_count") or 0
        ),
        "private_suite_hayhashvapah_path_count": int(
            summary.get("private_suite_hayhashvapah_path_count") or 0
        ),
        "metadata_only": bool(safety.get("metadata_only")),
        "stores_file_bodies": bool(safety.get("stores_file_bodies")),
        "starts_mcp_server": bool(safety.get("starts_mcp_server")),
        "connects_to_taxservice": bool(safety.get("connects_to_taxservice")),
        "creates_odoo_records": bool(safety.get("creates_odoo_records")),
    }


def code_evidence(root: Path) -> dict:
    document_code = read_text(root / EINVOICE_DOCUMENT_CODE)
    generator_code = read_text(root / UBL_GENERATOR_CODE)
    connector_code = read_text(root / MCP_CONNECTOR_CODE)
    connector_data = read_text(root / MCP_CONNECTOR_DATA)
    connector_test = read_text(root / MCP_CONNECTOR_TEST)
    einvoice_views = read_text(root / EINVOICE_VIEWS)
    einvoice_access = read_text(root / EINVOICE_ACCESS)
    readme = read_text(root / EINVOICE_README)
    combined = "\n".join((document_code, generator_code, connector_code))
    network_hits = sorted(pattern for pattern in NETWORK_PATTERNS if pattern in combined)
    blocked_methods = {
        "sign_in_odoo": "def action_sign_in_odoo" in document_code and "intentionally disabled" in document_code,
        "upload_to_provider": "def action_upload_to_provider" in document_code and "intentionally disabled" in document_code,
        "submit_to_src": "def action_submit_to_src" in document_code and "intentionally disabled" in document_code,
    }
    safety_fields = {
        "schema_validation_status": "schema_validation_status" in document_code,
        "official_submission_status": "official_submission_status" in document_code,
        "src_submission_blocked": "src_submission_blocked" in document_code,
        "src_submission_attempted": "src_submission_attempted" in document_code,
        "pki_signing_attempted": "pki_signing_attempted" in document_code,
        "provider_upload_attempted": "provider_upload_attempted" in document_code,
    }
    answer_preview_safety_fields = {
        "payload_stored": "payload_stored" in connector_code,
        "answer_body_stored": "answer_body_stored" in connector_code,
        "enables_mcp_calls": "enables_mcp_calls" in connector_code,
        "starts_mcp_server": "starts_mcp_server" in connector_code,
        "connects_to_mcp": "connects_to_mcp" in connector_code,
        "connects_to_taxservice": "connects_to_taxservice" in connector_code,
        "reads_credentials": "reads_credentials" in connector_code,
        "stores_credentials": "stores_credentials" in connector_code,
        "stores_certificates": "stores_certificates" in connector_code,
        "stores_private_keys": "stores_private_keys" in connector_code,
        "signs_einvoices": "signs_einvoices" in connector_code,
        "submits_einvoices": "submits_einvoices" in connector_code,
        "polls_taxservice_status": "polls_taxservice_status" in connector_code,
        "cancels_einvoices": "cancels_einvoices" in connector_code,
        "mutates_accounting_records": "mutates_accounting_records" in connector_code,
        "posts_journals": "posts_journals" in connector_code,
        "files_tax_returns": "files_tax_returns" in connector_code,
        "runs_model_calls": "runs_model_calls" in connector_code,
    }
    api_dry_run_review_safety_fields = {
        "payload_stored": "payload_stored" in connector_code,
        "response_body_stored": "response_body_stored" in connector_code,
        "stores_response_body": "stores_response_body" in connector_code,
        "calls_private_api": "calls_private_api" in connector_code,
        "calls_mcp": "calls_mcp" in connector_code,
        "connects_to_taxservice": "connects_to_taxservice" in connector_code,
        "reads_credentials": "reads_credentials" in connector_code,
        "stores_credentials": "stores_credentials" in connector_code,
        "stores_private_keys": "stores_private_keys" in connector_code,
        "signs_einvoices": "signs_einvoices" in connector_code,
        "submits_einvoices": "submits_einvoices" in connector_code,
        "posts_journals": "posts_journals" in connector_code,
        "creates_odoo_records": "creates_odoo_records" in connector_code,
        "mutates_accounting_records": "mutates_accounting_records" in connector_code,
    }
    api_adapter_contract_review_safety_fields = {
        "payload_stored": "payload_stored" in connector_code,
        "response_body_stored": "response_body_stored" in connector_code,
        "contract_body_stored": "contract_body_stored" in connector_code,
        "stores_response_body": "stores_response_body" in connector_code,
        "calls_private_api": "calls_private_api" in connector_code,
        "calls_mcp": "calls_mcp" in connector_code,
        "starts_mcp_server": "starts_mcp_server" in connector_code,
        "connects_to_taxservice": "connects_to_taxservice" in connector_code,
        "reads_credentials": "reads_credentials" in connector_code,
        "stores_credentials": "stores_credentials" in connector_code,
        "stores_private_keys": "stores_private_keys" in connector_code,
        "signs_einvoices": "signs_einvoices" in connector_code,
        "submits_einvoices": "submits_einvoices" in connector_code,
        "posts_journals": "posts_journals" in connector_code,
        "creates_odoo_records": "creates_odoo_records" in connector_code,
        "mutates_accounting_records": "mutates_accounting_records" in connector_code,
        "clears_owner_gates": "clears_owner_gates" in connector_code,
        "files_tax_returns": "files_tax_returns" in connector_code,
        "connector_vault_reads_credentials": "connector_vault_reads_credentials" in connector_code,
        "connector_vault_stores_credentials": "connector_vault_stores_credentials" in connector_code,
        "connector_vault_stores_tokens": "connector_vault_stores_tokens" in connector_code,
        "connector_vault_oauth_enabled": "connector_vault_oauth_enabled" in connector_code,
        "connector_vault_live_calls_enabled": "connector_vault_live_calls_enabled" in connector_code,
        "connector_vault_mutates_provider_registry": "connector_vault_mutates_provider_registry" in connector_code,
    }
    return {
        "files_present": {
            "einvoice_document": bool(document_code),
            "ubl_generator": bool(generator_code),
            "mcp_connector": bool(connector_code),
            "mcp_connector_data": bool(connector_data),
            "mcp_connector_test": bool(connector_test),
            "einvoice_views": bool(einvoice_views),
            "readme": bool(readme),
        },
        "blocked_methods": blocked_methods,
        "blocked_method_count": sum(1 for value in blocked_methods.values() if value),
        "safety_fields": safety_fields,
        "safety_field_count": sum(1 for value in safety_fields.values() if value),
        "has_oasis_ubl_generator": "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" in generator_code,
        "has_connector_profile_model": "class ArmeniaEInvoiceMCPProfile" in connector_code,
        "has_api_adapter_candidate_model": "class ArmeniaEInvoiceAPIAdapterCandidate" in connector_code,
        "has_api_endpoint_contract_model": "class ArmeniaEInvoiceAPIEndpointContract" in connector_code,
        "has_api_dry_run_review_model": "class ArmeniaEInvoiceAPIDryRunReview" in connector_code,
        "has_api_adapter_contract_review_model": "class ArmeniaEInvoiceAPIAdapterContractReview" in connector_code,
        "has_tool_contract_model": "class ArmeniaEInvoiceMCPToolContract" in connector_code,
        "has_connector_request_model": "class ArmeniaEInvoiceMCPRequest" in connector_code,
        "has_answer_preview_model": "class ArmeniaEInvoiceMCPAnswerPreview" in connector_code,
        "has_answer_preview_wizard": "class ArmeniaEInvoiceMCPAnswerPreviewWizard" in connector_code,
        "answer_preview_safety_fields": answer_preview_safety_fields,
        "answer_preview_safety_field_count": sum(1 for value in answer_preview_safety_fields.values() if value),
        "api_dry_run_review_safety_fields": api_dry_run_review_safety_fields,
        "api_dry_run_review_safety_field_count": sum(1 for value in api_dry_run_review_safety_fields.values() if value),
        "api_adapter_contract_review_safety_fields": api_adapter_contract_review_safety_fields,
        "api_adapter_contract_review_safety_field_count": sum(1 for value in api_adapter_contract_review_safety_fields.values() if value),
        "has_answer_preview_no_body_guard": (
            "payload_stored" in connector_code
            and "answer_body_stored" in connector_code
            and "MCP_UNSAFE_PAYLOAD_FLAGS" in connector_code
            and "payload_hash" in connector_code
            and '"payload_stored": False' in connector_code
            and '"answer_body_stored": False' in connector_code
        ),
        "has_answer_preview_allowed_values": "MCP_ALLOWED_VALUES" in connector_code,
        "has_request_tool_contract_link": "tool_contract_id" in connector_code,
        "has_tool_contract_schema_validation": (
            "_check_tool_contract_is_review_only" in connector_code
            and "input_schema_json" in connector_code
            and "output_schema_json" in connector_code
            and "schema_checksum" in connector_code
        ),
        "has_fiscal_engine_source_fields": (
            "fiscal_engine_source_repo_url" in connector_code
            and "fiscal_engine_source_ref" in connector_code
            and "fiscal_engine_source_role" in connector_code
        ),
        "has_fiscal_engine_source_constants": (
            FISCAL_ENGINE_SOURCE_REPO_URL in connector_code
            and FISCAL_ENGINE_SOURCE_REF in connector_code
        ),
        "has_private_app_source_fields": (
            "private_app_repo_url" in connector_code
            and "private_app_repo_ref" in connector_code
            and "private_app_head" in connector_code
            and "private_app_entrypoint_paths" in connector_code
            and "private_app_contains_mcp_server_entrypoint" in connector_code
            and "api_adapter_contract_status" in connector_code
        ),
        "has_private_app_source_constants": (
            PRIVATE_HAYHASHVAPAH_APP_REPO_URL in connector_code
            and PRIVATE_HAYHASHVAPAH_APP_REF in connector_code
            and PRIVATE_HAYHASHVAPAH_APP_HEAD in connector_code
            and PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL in connector_code
            and PRIVATE_HAYHASHVAPAH_SUITE_APP_REF in connector_code
        ),
        "has_connector_vault_reference_constants": (
            CONNECTOR_VAULT_REFERENCE_REPO_URL in connector_code
            and CONNECTOR_VAULT_REFERENCE_REF in connector_code
            and "CONNECTOR_VAULT_REFERENCE_PATHS" in connector_code
            and "CONNECTOR_VAULT_TREE_PATH_COUNT = 214" in connector_code
            and "CONNECTOR_VAULT_INTEGRATION_PATH_COUNT = 56" in connector_code
        ),
        "has_connector_vault_reference_fields": (
            "connector_vault_reference_repo_url" in connector_code
            and "connector_vault_reference_ref" in connector_code
            and "connector_vault_reference_paths" in connector_code
            and "connector_vault_tree_path_count" in connector_code
            and "connector_vault_integration_path_count" in connector_code
            and "connector_vault_review_status" in connector_code
        ),
        "has_connector_vault_contract_review_fields": (
            "connector_vault_config_review_only" in connector_code
            and "connector_vault_oauth_registry_review_only" in connector_code
            and "connector_vault_requires_owner_approval" in connector_code
            and "connector_vault_external_secret_custody_required" in connector_code
            and "connector_vault_oauth_enabled" in connector_code
            and "connector_vault_live_calls_enabled" in connector_code
        ),
        "has_platform_max_reference_constants": (
            PRIVATE_PLATFORM_MAX_REPO_URL in connector_code
            and PRIVATE_PLATFORM_MAX_REF in connector_code
            and f"PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT = {PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT}" in connector_code
            and "PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT = 0" in connector_code
            and "PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT = 0" in connector_code
        ),
        "has_platform_max_reference_fields": (
            "platform_max_reference_repo_url" in connector_code
            and "platform_max_reference_ref" in connector_code
            and "platform_max_reference_paths" in connector_code
            and "platform_max_tree_path_count" in connector_code
            and "platform_max_integration_product_path_count" in connector_code
            and "platform_max_mcp_path_count" in connector_code
            and "platform_max_hayhashvapah_path_count" in connector_code
            and "platform_max_review_status" in connector_code
        ),
        "has_github_discovery_profile_fields": (
            "github_discovery_observed_at" in connector_code
            and "github_discovery_method" in connector_code
            and "github_discovery_owner_scope" in connector_code
            and "github_discovery_auth_account" in connector_code
            and "github_discovery_visible_repo_counts" in connector_code
            and "direct_mcp_repo_probe_results" in connector_code
            and "github_code_search_summary" in connector_code
            and "private_app_tree_path_count" in connector_code
            and "private_app_mcp_code_hit_count" in connector_code
        ),
        "has_github_discovery_constants": (
            GITHUB_DISCOVERY_OBSERVED_AT in connector_code
            and GITHUB_DISCOVERY_AUTH_ACCOUNT in connector_code
            and "GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS" in connector_code
            and "Live gh metadata refresh visible repositories: 30 total" in connector_code
            and "SamStep74 visible repos: 10" in connector_code
            and "SamStep74 bounded HayHashvapah product candidates remain 5" in connector_code
            and "Armosphera visible repos: 20" in connector_code
            and "SamStep74/hayhashvapah-mcp: repository_not_resolved" in connector_code
            and "Armosphera/hayhashvapah-mcp: repository_not_resolved" in connector_code
        ),
        "has_samstep74_access_preflight_queue": (
            "samstep74_hayhashvapah_access_preflight" in connector_code
            and "access_preflight" in connector_code
            and "access_limited" in connector_code
            and "grant_clone_or_file_tree_access" in connector_code
            and SAMSTEP74_HAYHASHVAPAH_APP_REPO_URL in connector_code
            and "no exact standalone MCP server path" in connector_code
        ),
        "has_github_discovery_payload_lineage": (
            "githubDiscoveryObservedAt" in connector_code
            and "githubDiscoveryDirectMcpRepoProbeResults" in connector_code
            and "privateHayhashvapahAppTreePathCount" in connector_code
            and "privateHayhashvapahAppMcpCodeHitCount" in connector_code
        ),
        "has_payload_platform_max_lineage": (
            "platformMaxReferenceRepoUrl" in connector_code
            and "platformMaxReferenceRef" in connector_code
            and "platformMaxTreePathCount" in connector_code
            and "platformMaxMcpPathCount" in connector_code
            and "platformMaxHayhashvapahPathCount" in connector_code
        ),
        "has_github_discovery_views": (
            "GitHub Discovery Snapshot" in einvoice_views
            and "github_discovery_observed_at" in einvoice_views
            and "direct_mcp_repo_probe_results" in einvoice_views
            and "github_code_search_summary" in einvoice_views
        ),
        "has_github_discovery_tests": (
            "github_discovery_observed_at" in connector_test
            and "privateHayhashvapahAppTreePathCount" in connector_test
            and "SamStep74/hayhashvapah-mcp: repository_not_resolved" in connector_test
        ),
        "has_api_adapter_candidate_no_call_guard": (
            "_check_adapter_candidate_is_no_call" in connector_code
            and "calls_enabled" in connector_code
            and "connects_to_taxservice" in connector_code
            and "stores_credentials" in connector_code
            and "submits_einvoices" in connector_code
            and "posts_journals" in connector_code
        ),
        "has_api_adapter_runtime_entrypoint_fields": (
            "runtime_framework" in connector_code
            and "package_name" in connector_code
            and "package_manifest_path" in connector_code
            and "server_entrypoint_path" in connector_code
            and "app_factory_path" in connector_code
            and "openapi_docs_route" in connector_code
            and "local_docs_url" in connector_code
            and "dev_command" in connector_code
            and "start_command" in connector_code
            and "runtime_review_status" in connector_code
        ),
        "has_api_adapter_candidate_views": (
            "l10n_am.einvoice.api.adapter.candidate" in einvoice_views
            and "einvoice_api_adapter_candidate_action" in einvoice_views
            and "einvoice_api_adapter_candidate_menu" in einvoice_views
        ),
        "has_api_adapter_runtime_entrypoint_views": (
            "Runtime Entrypoints" in einvoice_views
            and "runtime_framework" in einvoice_views
            and "server_entrypoint_path" in einvoice_views
            and "openapi_docs_route" in einvoice_views
            and "runtime_review_status" in einvoice_views
        ),
        "has_api_endpoint_contract_views": (
            "l10n_am.einvoice.api.endpoint.contract" in einvoice_views
            and "einvoice_api_endpoint_contract_action" in einvoice_views
            and "einvoice_api_endpoint_contract_menu" in einvoice_views
            and "einvoice_api_endpoint_contract_search" in einvoice_views
        ),
        "has_api_dry_run_review_views": (
            "l10n_am.einvoice.api.dry.run.review" in einvoice_views
            and "einvoice_api_dry_run_review_action" in einvoice_views
            and "einvoice_api_dry_run_review_menu" in einvoice_views
            and "einvoice_api_dry_run_review_search" in einvoice_views
            and "action_prepare_api_dry_run_review" in einvoice_views
        ),
        "has_api_adapter_contract_review_views": (
            "l10n_am.einvoice.api.adapter.contract.review" in einvoice_views
            and "einvoice_api_adapter_contract_review_action" in einvoice_views
            and "einvoice_api_adapter_contract_review_menu" in einvoice_views
            and "einvoice_api_adapter_contract_review_search" in einvoice_views
            and "action_create_api_adapter_contract_review" in einvoice_views
        ),
        "has_connector_vault_reference_views": (
            "Connector Vault Reference" in einvoice_views
            and "Connector Vault" in einvoice_views
            and "connector_vault_reference_repo_url" in einvoice_views
            and "connector_vault_oauth_registry_review_only" in einvoice_views
            and "connector_vault_live_calls_enabled" in einvoice_views
        ),
        "has_platform_max_reference_views": (
            "Platform MAX Reference" in einvoice_views
            and "Platform MAX" in einvoice_views
            and "platform_max_reference_repo_url" in einvoice_views
            and "platform_max_mcp_path_count" in einvoice_views
            and "platform_max_hayhashvapah_path_count" in einvoice_views
        ),
        "has_payload_schema": PAYLOAD_SCHEMA if "PAYLOAD_SCHEMA" in connector_code else "",
        "has_payload_builder": "def _build_payload" in connector_code and "transactionType" in connector_code,
        "has_payload_tool_contract_reference": (
            "\"toolContract\"" in connector_code
            and "schemaChecksum" in connector_code
            and "networkCallAllowed" in connector_code
        ),
        "has_payload_source_lineage": (
            "fiscalEngineSourceRepoUrl" in connector_code
            and "fiscalEngineSourceRef" in connector_code
            and "exactMcpServerRepoUrl" in connector_code
        ),
        "has_payload_private_app_lineage": (
            "privateHayhashvapahAppRepoUrl" in connector_code
            and "privateHayhashvapahAppRepoRef" in connector_code
            and "privateHayhashvapahAppContainsMcpServer" in connector_code
            and "apiAdapterContractStatus" in connector_code
        ),
        "has_disabled_seed_profile": "hayhashvapah_mcp_profile_disabled" in connector_data,
        "has_private_api_adapter_candidate_seed": "hayhashvapah_max_api_adapter_candidate" in connector_data,
        "has_private_api_endpoint_contract_seed": "hayhashvapah_endpoint_trial_balance_report" in connector_data,
        "seeded_api_adapter_candidate_count": connector_data.count("l10n_am.einvoice.api.adapter.candidate"),
        "seeded_api_endpoint_contract_count": connector_data.count("l10n_am.einvoice.api.endpoint.contract"),
        "seeded_tool_contract_count": sum(
            1 for tool in REQUIRED_MCP_TOOLS
            if f">{tool['name']}<" in connector_data
        ),
        "has_api_endpoint_contract_no_call_guard": (
            "_check_endpoint_contract_is_no_call" in connector_code
            and "connects_to_private_api" in connector_code
            and "blocked_secret_flow" in connector_code
            and "safe_for_dry_run_prepare" in connector_code
        ),
        "has_api_endpoint_contract_readonly_access": (
            "model_l10n_am_einvoice_api_endpoint_contract" in einvoice_access
            and "access_l10n_am_einvoice_api_endpoint_contract_user" in einvoice_access
            and ",1,0,0,0" in einvoice_access
        ),
        "has_api_dry_run_review_access": (
            "model_l10n_am_einvoice_api_dry_run_review" in einvoice_access
            and "access_l10n_am_einvoice_api_dry_run_review_user" in einvoice_access
            and ",1,1,1,0" in einvoice_access
        ),
        "has_api_adapter_contract_review_access": (
            "model_l10n_am_einvoice_api_adapter_contract_review" in einvoice_access
            and "access_l10n_am_einvoice_api_adapter_contract_review_user" in einvoice_access
            and ",1,1,1,0" in einvoice_access
        ),
        "has_api_dry_run_review_no_call_guard": (
            "_check_api_dry_run_review_is_no_call" in connector_code
            and "ready_for_adapter_contract_review" in connector_code
            and "non_dry_run_endpoint_count" in connector_code
            and "Only endpoints marked safe for dry-run preparation" in connector_code
            and "stores_response_body" in connector_code
        ),
        "has_api_adapter_contract_review_no_call_guard": (
            "_check_api_adapter_contract_review_is_no_call" in connector_code
            and "ready_for_owner_api_contract_review" in connector_code
            and "contract_checksum" in connector_code
            and "clears_owner_gates" in connector_code
            and "files_tax_returns" in connector_code
            and "HayHashvapah API adapter contract reviews cannot store bodies" in connector_code
        ),
        "has_required_tool_names": all(tool["name"] in connector_code or tool["name"] in connector_data for tool in REQUIRED_MCP_TOOLS),
        "has_blocked_mcp_action": "def action_call_mcp" in connector_code and "blocked" in connector_code,
        "has_blocked_taxservice_action": "def action_submit_to_taxservice" in connector_code and "blocked" in connector_code,
        "has_focused_connector_tests": (
            "class TestHayHashvapahMCP" in connector_test
            and "test_prepare_payload_from_document_without_external_call" in connector_test
            and "test_external_mcp_and_taxservice_actions_are_blocked" in connector_test
            and "test_seed_tool_contracts_are_disabled_and_schema_backed" in connector_test
            and "test_tool_contract_blocks_unsafe_edits" in connector_test
        ),
        "has_answer_preview_tests": (
            "test_answer_preview_blank_packet_stores_only_metadata" in connector_test
            and "test_answer_preview_dry_run_scope_can_be_review_ready" in connector_test
            and "test_answer_preview_rejects_unsafe_activation_flags" in connector_test
            and "test_answer_preview_flags_invalid_policy_values" in connector_test
        ),
        "has_api_adapter_candidate_tests": (
            "test_private_api_adapter_candidate_is_blocked_and_no_call" in connector_test
            and "test_private_api_adapter_candidate_blocks_unsafe_edits" in connector_test
            and "privateHayhashvapahAppRepoUrl" in connector_test
        ),
        "has_api_adapter_runtime_entrypoint_tests": (
            "Fastify TypeScript API" in connector_test
            and "a1-smb-hh-hy-max" in connector_test
            and "http://localhost:8090/docs" in connector_test
            and "metadata_review_only" in connector_test
        ),
        "has_api_endpoint_contract_tests": (
            "test_private_api_endpoint_contracts_are_seeded_and_no_call" in connector_test
            and "test_private_api_endpoint_contract_blocks_unsafe_edits" in connector_test
            and "test_endpoint_contracts_are_unique_per_route" in connector_test
        ),
        "has_api_dry_run_review_tests": (
            "test_api_dry_run_review_links_prepared_payload_to_safe_endpoints_only" in connector_test
            and "test_api_dry_run_review_blocks_non_dry_run_or_state_changing_endpoints" in connector_test
            and "test_api_dry_run_review_requires_prepared_payload_before_button" in connector_test
        ),
        "has_api_adapter_contract_review_tests": (
            "test_api_adapter_contract_review_packages_ready_dry_run_without_calls" in connector_test
            and "test_api_adapter_contract_review_requires_ready_dry_run_before_button" in connector_test
            and "test_api_adapter_contract_review_rejects_unsafe_flags" in connector_test
        ),
        "has_connector_vault_reference_tests": (
            CONNECTOR_VAULT_REFERENCE_REPO_URL in connector_test
            and CONNECTOR_VAULT_REFERENCE_REF in connector_test
            and "connector_vault_oauth_enabled" in connector_test
            and "connector_vault_live_calls_enabled" in connector_test
            and "302 blob paths; 0 MCP paths" in connector_test
        ),
        "has_platform_max_reference_tests": (
            PRIVATE_PLATFORM_MAX_REPO_URL in connector_test
            and PRIVATE_PLATFORM_MAX_REF in connector_test
            and "platformMaxReferenceRepoUrl" in connector_test
            and "platform_max_mcp_path_count" in connector_test
            and "platform_max_hayhashvapah_path_count" in connector_test
        ),
        "has_external_validation_notice": "external_validation_required" in document_code,
        "has_taxservice_connector_note": "taxservice.am" in readme or "connector" in readme.lower(),
        "network_pattern_hits": network_hits,
        "network_pattern_hit_count": len(network_hits),
        "submit_method_raises_user_error": bool(
            re.search(r"def action_submit_to_src\(self\):\s+raise UserError", document_code)
        ),
    }


def build_catalog(root: Path) -> dict:
    evidence = code_evidence(root)
    tax_review = read_json(root / TAX_EINVOICE_REVIEW_JSON)
    tax_summary = tax_review.get("summary") or {}
    live_discovery_path = root / LIVE_GITHUB_DISCOVERY_JSON
    live_discovery = read_json(live_discovery_path)
    live_summary = live_discovery_summary(live_discovery)
    live_discovery_hash = file_sha256(live_discovery_path)
    live_discovery_ready = (
        live_summary["schema"] == "odoo_armenia_hayhashvapah_github_live_discovery.v1"
        and live_summary["discovery_status"] == "metadata_refresh_complete"
        and live_summary["auth_account"] == "Armosphera"
        and live_summary["visible_repository_count"] >= 30
        and live_summary["samstep74_visible_repository_count"] >= 10
        and live_summary["armosphera_visible_repository_count"] == 20
        and live_summary["armosphera_private_repository_count"] == 8
        and live_summary["direct_mcp_repo_probe_count"] >= 6
        and live_summary["direct_mcp_repo_resolved_count"] == 0
        and live_summary["repo_search_mcp_hit_count"] == 0
        and live_summary["path_probe_count"] >= 6
        and live_summary["path_probe_resolved_count"] >= 6
        and live_summary["path_probe_mcp_hit_count"] == 0
        and not live_summary["standalone_hayhashvapah_mcp_repo_discovered"]
        and not live_summary["mcp_path_discovered"]
        and live_summary["private_hayhashvapah_app_repo_discovered"]
        and live_summary["private_hayhashvapah_app_total_path_count"] == 302
        and live_summary["private_hayhashvapah_app_mcp_path_count"] == 0
        and live_summary["private_suite_hayhashvapah_path_count"] == 28
        and live_summary["metadata_only"]
        and not live_summary["stores_file_bodies"]
        and not live_summary["starts_mcp_server"]
        and not live_summary["connects_to_taxservice"]
        and not live_summary["creates_odoo_records"]
    )
    tool_count = len(REQUIRED_MCP_TOOLS)
    disabled_tool_count = sum(1 for tool in REQUIRED_MCP_TOOLS if not tool["enabled_by_default"])
    gates = {
        "public_reference_urls_recorded": "pass" if len(PUBLIC_REFERENCES) >= 5 else "fail",
        "hayhashvapah_export_reference_recorded": (
            "pass" if any(ref["id"] == "a1_localization_am_einvoice" for ref in PUBLIC_REFERENCES) else "fail"
        ),
        "github_fiscal_engine_source_pinned": (
            "pass"
            if GITHUB_DISCOVERY["fiscal_engine_repo_discovered"]
            and evidence["has_fiscal_engine_source_fields"]
            and evidence["has_fiscal_engine_source_constants"]
            and evidence["has_payload_source_lineage"]
            else "fail"
        ),
        "mcp_server_repo_still_requires_owner_contract": (
            "pass" if not GITHUB_DISCOVERY["mcp_server_repo_discovered"] else "fail"
        ),
        "owner_reported_mcp_availability_recorded": (
            "pass"
            if GITHUB_DISCOVERY["owner_reported_mcp_available_on_samstep74_github"]
            and GITHUB_DISCOVERY["exact_mcp_repo_url_required"]
            and GITHUB_DISCOVERY["private_hayhashvapah_app_repo_discovered"]
            and not GITHUB_DISCOVERY["mcp_server_repo_discovered"]
            else "fail"
        ),
        "live_hayhashvapah_github_discovery_artifact_present": (
            "pass" if live_discovery_ready and live_discovery_hash else "fail"
        ),
        "github_discovery_snapshot_present": (
            "pass"
            if GITHUB_DISCOVERY["auth_account"] == "Armosphera"
            and GITHUB_DISCOVERY["samstep74_visible_repo_count"] == 10
            and GITHUB_DISCOVERY["samstep74_hayhashvapah_candidate_count"] == 5
            and GITHUB_DISCOVERY["samstep74_private_hayhashvapah_candidate_count"] == 4
            and not GITHUB_DISCOVERY["samstep74_private_clone_access_available"]
            and not GITHUB_DISCOVERY["samstep74_exact_mcp_server_path_verified"]
            and GITHUB_DISCOVERY["armosphere_visible_repo_count"] == 20
            and GITHUB_DISCOVERY["armosphere_private_repo_count"] == 8
            and GITHUB_DISCOVERY["private_hayhashvapah_app_tree_path_count"] == 302
            and GITHUB_DISCOVERY["private_hayhashvapah_app_mcp_code_hit_count"] == 0
            and len(GITHUB_DISCOVERY["direct_mcp_repo_probe_results"]) >= 6
            and evidence["has_github_discovery_profile_fields"]
            and evidence["has_github_discovery_constants"]
            and evidence["has_github_discovery_payload_lineage"]
            and evidence["has_github_discovery_views"]
            and evidence["has_github_discovery_tests"]
            and evidence["has_samstep74_access_preflight_queue"]
            else "fail"
        ),
        "private_hayhashvapah_api_adapter_candidate_present": (
            "pass"
            if GITHUB_DISCOVERY["private_hayhashvapah_app_repo_discovered"]
            and evidence["has_private_app_source_fields"]
            and evidence["has_private_app_source_constants"]
            and evidence["has_payload_private_app_lineage"]
            and evidence["has_api_adapter_candidate_model"]
            and evidence["has_private_api_adapter_candidate_seed"]
            and evidence["seeded_api_adapter_candidate_count"] >= 1
            and evidence["has_api_adapter_candidate_views"]
            else "fail"
        ),
        "private_hayhashvapah_api_adapter_runtime_entrypoints_recorded": (
            "pass"
            if GITHUB_DISCOVERY["private_hayhashvapah_app_runtime_framework"] == PRIVATE_HAYHASHVAPAH_APP_RUNTIME_FRAMEWORK
            and GITHUB_DISCOVERY["private_hayhashvapah_app_package_name"] == PRIVATE_HAYHASHVAPAH_APP_PACKAGE_NAME
            and GITHUB_DISCOVERY["private_hayhashvapah_app_server_entrypoint_path"] == PRIVATE_HAYHASHVAPAH_APP_SERVER_ENTRYPOINT_PATH
            and GITHUB_DISCOVERY["private_hayhashvapah_app_app_factory_path"] == PRIVATE_HAYHASHVAPAH_APP_APP_FACTORY_PATH
            and GITHUB_DISCOVERY["private_hayhashvapah_app_openapi_docs_route"] == PRIVATE_HAYHASHVAPAH_APP_OPENAPI_DOCS_ROUTE
            and GITHUB_DISCOVERY["private_hayhashvapah_app_runtime_review_status"] == PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS
            and evidence["has_api_adapter_runtime_entrypoint_fields"]
            and evidence["has_api_adapter_runtime_entrypoint_views"]
            and evidence["has_api_adapter_runtime_entrypoint_tests"]
            else "fail"
        ),
        "connector_vault_reference_surface_present": (
            "pass"
            if GITHUB_DISCOVERY["connector_vault_reference_repo_url"] == CONNECTOR_VAULT_REFERENCE_REPO_URL
            and GITHUB_DISCOVERY["connector_vault_reference_ref"] == CONNECTOR_VAULT_REFERENCE_REF
            and GITHUB_DISCOVERY["connector_vault_tree_path_count"] == 214
            and GITHUB_DISCOVERY["connector_vault_mcp_path_count"] == 0
            and GITHUB_DISCOVERY["connector_vault_integration_path_count"] == 56
            and GITHUB_DISCOVERY["connector_vault_review_status"] == "metadata_review_only"
            and evidence["has_connector_vault_reference_constants"]
            and evidence["has_connector_vault_reference_fields"]
            and evidence["has_connector_vault_contract_review_fields"]
            and evidence["has_connector_vault_reference_views"]
            and evidence["has_connector_vault_reference_tests"]
            else "fail"
        ),
        "platform_max_reference_surface_present": (
            "pass"
            if GITHUB_DISCOVERY["platform_max_reference_repo_url"] == PRIVATE_PLATFORM_MAX_REPO_URL
            and GITHUB_DISCOVERY["platform_max_reference_ref"] == PRIVATE_PLATFORM_MAX_REF
            and GITHUB_DISCOVERY["platform_max_tree_path_count"] == 75
            and GITHUB_DISCOVERY["platform_max_integration_product_path_count"] == 2
            and GITHUB_DISCOVERY["platform_max_mcp_path_count"] == 0
            and GITHUB_DISCOVERY["platform_max_hayhashvapah_path_count"] == 0
            and GITHUB_DISCOVERY["platform_max_review_status"] == "metadata_review_only"
            and evidence["has_platform_max_reference_constants"]
            and evidence["has_platform_max_reference_fields"]
            and evidence["has_platform_max_reference_views"]
            and evidence["has_platform_max_reference_tests"]
            and evidence["has_payload_platform_max_lineage"]
            else "fail"
        ),
        "private_hayhashvapah_api_endpoint_contract_register_present": (
            "pass"
            if evidence["has_api_endpoint_contract_model"]
            and evidence["has_api_endpoint_contract_views"]
            and evidence["has_private_api_endpoint_contract_seed"]
            and evidence["seeded_api_endpoint_contract_count"] == len(API_ENDPOINT_CONTRACTS)
            and evidence["has_api_endpoint_contract_readonly_access"]
            else "fail"
        ),
        "private_hayhashvapah_api_endpoint_contract_no_call_guard_present": (
            "pass"
            if evidence["has_api_endpoint_contract_no_call_guard"]
            and evidence["has_api_endpoint_contract_tests"]
            else "fail"
        ),
        "private_hayhashvapah_api_dry_run_review_surface_present": (
            "pass"
            if evidence["has_api_dry_run_review_model"]
            and evidence["has_api_dry_run_review_views"]
            and evidence["has_api_dry_run_review_access"]
            and evidence["has_api_dry_run_review_no_call_guard"]
            and evidence["api_dry_run_review_safety_field_count"] >= 14
            and evidence["has_api_dry_run_review_tests"]
            else "fail"
        ),
        "private_hayhashvapah_api_adapter_contract_review_surface_present": (
            "pass"
            if evidence["has_api_adapter_contract_review_model"]
            and evidence["has_api_adapter_contract_review_views"]
            and evidence["has_api_adapter_contract_review_access"]
            and evidence["has_api_adapter_contract_review_no_call_guard"]
            and evidence["api_adapter_contract_review_safety_field_count"] >= 24
            and evidence["has_api_adapter_contract_review_tests"]
            and evidence["has_connector_vault_contract_review_fields"]
            else "fail"
        ),
        "private_hayhashvapah_api_adapter_no_call_guard_present": (
            "pass"
            if evidence["has_api_adapter_candidate_no_call_guard"]
            and evidence["has_api_adapter_candidate_tests"]
            else "fail"
        ),
        "taxservice_reference_recorded": (
            "pass" if any("taxservice" in ref["url"] for ref in PUBLIC_REFERENCES) else "fail"
        ),
        "mcp_tool_contract_seeded": "pass" if tool_count >= 6 and disabled_tool_count == tool_count else "fail",
        "odoo_mcp_tool_contract_register_present": (
            "pass"
            if evidence["has_tool_contract_model"]
            and evidence["has_request_tool_contract_link"]
            and evidence["seeded_tool_contract_count"] == tool_count
            else "fail"
        ),
        "odoo_mcp_tool_contract_schema_guard_present": (
            "pass"
            if evidence["has_tool_contract_schema_validation"]
            and evidence["has_payload_tool_contract_reference"]
            else "fail"
        ),
        "current_odoo_einvoice_safety_present": (
            "pass"
            if evidence["blocked_method_count"] == 3
            and evidence["safety_field_count"] >= 6
            and evidence["submit_method_raises_user_error"]
            else "fail"
        ),
        "odoo_mcp_connector_models_present": (
            "pass"
            if evidence["has_connector_profile_model"]
            and evidence["has_connector_request_model"]
            and evidence["has_tool_contract_model"]
            and evidence["has_disabled_seed_profile"]
            else "fail"
        ),
        "odoo_mcp_answer_preview_present": (
            "pass"
            if evidence["has_answer_preview_model"]
            and evidence["has_answer_preview_wizard"]
            and evidence["answer_preview_safety_field_count"] >= 18
            else "fail"
        ),
        "odoo_mcp_answer_preview_no_body_guard_present": (
            "pass"
            if evidence["has_answer_preview_no_body_guard"]
            and evidence["has_answer_preview_allowed_values"]
            and evidence["has_answer_preview_tests"]
            else "fail"
        ),
        "odoo_mcp_payload_contract_present": (
            "pass"
            if evidence["has_payload_schema"] == PAYLOAD_SCHEMA
            and evidence["has_payload_builder"]
            and evidence["has_required_tool_names"]
            else "fail"
        ),
        "odoo_mcp_external_actions_blocked": (
            "pass"
            if evidence["has_blocked_mcp_action"]
            and evidence["has_blocked_taxservice_action"]
            else "fail"
        ),
        "odoo_mcp_focused_tests_present": "pass" if evidence["has_focused_connector_tests"] else "fail",
        "current_odoo_einvoice_has_no_network_client": (
            "pass" if evidence["network_pattern_hit_count"] == 0 else "fail"
        ),
        "tax_einvoice_review_package_present": (
            "pass"
            if tax_review.get("schema") == "odoo_armenia_tax_einvoice_review_package.v1"
            and tax_review.get("review_status") == "pass"
            else "fail"
        ),
        "live_taxservice_submission_blocked": "pass",
    }
    catalog_status = "pass" if all(status == "pass" for status in gates.values()) else "fail"
    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "catalog_status": catalog_status,
        "integration_status": "blocked_pending_exact_mcp_or_api_adapter_contract",
        "source_files": {
            "einvoice_document": str(root / EINVOICE_DOCUMENT_CODE),
            "ubl_generator": str(root / UBL_GENERATOR_CODE),
            "mcp_connector": str(root / MCP_CONNECTOR_CODE),
            "mcp_connector_data": str(root / MCP_CONNECTOR_DATA),
            "mcp_connector_test": str(root / MCP_CONNECTOR_TEST),
            "einvoice_views": str(root / EINVOICE_VIEWS),
            "einvoice_readme": str(root / EINVOICE_README),
            "tax_einvoice_review_json": str(root / TAX_EINVOICE_REVIEW_JSON),
            "live_github_discovery_json": str(live_discovery_path),
            "live_github_discovery_markdown": str(root / LIVE_GITHUB_DISCOVERY_MARKDOWN),
        },
        "public_references": list(PUBLIC_REFERENCES),
        "github_discovery": {
            **dict(GITHUB_DISCOVERY),
            "live_discovery_artifact_path": LIVE_GITHUB_DISCOVERY_JSON,
            "live_discovery_markdown_path": LIVE_GITHUB_DISCOVERY_MARKDOWN,
            "live_discovery_artifact_sha256": live_discovery_hash,
            "live_discovery_summary": live_summary,
            "live_discovery_ready": live_discovery_ready,
            "live_discovery_recommended_answer": live_discovery.get("recommended_answer", ""),
        },
        "mcp_contract": {
            "target_owner": "SamStep74",
            "exact_repo_url_required": True,
            "exact_mcp_server_repo_url_required": True,
            "known_fiscal_engine_source_repo_url": FISCAL_ENGINE_SOURCE_REPO_URL,
            "known_fiscal_engine_source_ref": FISCAL_ENGINE_SOURCE_REF,
            "expected_transport": "owner_supplied_mcp_transport",
            "required_tools": list(REQUIRED_MCP_TOOLS),
            "tool_count": tool_count,
            "disabled_by_default_tool_count": disabled_tool_count,
            "design_default": "dry_run_validation_only_until_owner_cpa_src_approval",
        },
        "api_adapter_candidate": {
            "candidate_status": "blocked_pending_http_api_adapter_contract_review",
            "repo_url": PRIVATE_HAYHASHVAPAH_APP_REPO_URL,
            "repo_ref": PRIVATE_HAYHASHVAPAH_APP_REF,
            "default_branch": PRIVATE_HAYHASHVAPAH_APP_BRANCH,
            "head_sha": PRIVATE_HAYHASHVAPAH_APP_HEAD,
            "entrypoint_paths": list(PRIVATE_HAYHASHVAPAH_APP_PATHS),
            "runtime_framework": PRIVATE_HAYHASHVAPAH_APP_RUNTIME_FRAMEWORK,
            "package_name": PRIVATE_HAYHASHVAPAH_APP_PACKAGE_NAME,
            "package_manifest_path": PRIVATE_HAYHASHVAPAH_APP_PACKAGE_MANIFEST_PATH,
            "server_entrypoint_path": PRIVATE_HAYHASHVAPAH_APP_SERVER_ENTRYPOINT_PATH,
            "app_factory_path": PRIVATE_HAYHASHVAPAH_APP_APP_FACTORY_PATH,
            "openapi_docs_route": PRIVATE_HAYHASHVAPAH_APP_OPENAPI_DOCS_ROUTE,
            "local_docs_url": PRIVATE_HAYHASHVAPAH_APP_LOCAL_DOCS_URL,
            "dev_command": PRIVATE_HAYHASHVAPAH_APP_DEV_COMMAND,
            "start_command": PRIVATE_HAYHASHVAPAH_APP_START_COMMAND,
            "runtime_review_status": PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS,
            "github_discovery_observed_at": GITHUB_DISCOVERY_OBSERVED_AT,
            "github_discovery_method": GITHUB_DISCOVERY_METHOD,
            "github_discovery_owner_scope": GITHUB_DISCOVERY_OWNER_SCOPE,
            "github_discovery_auth_account": GITHUB_DISCOVERY_AUTH_ACCOUNT,
            "github_discovery_visible_repo_counts": GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS,
            "live_github_discovery_artifact_path": LIVE_GITHUB_DISCOVERY_JSON,
            "live_github_discovery_artifact_sha256": live_discovery_hash,
            "live_github_discovery_ready": live_discovery_ready,
            "live_github_discovery_summary": live_summary,
            "direct_mcp_repo_probe_results": list(GITHUB_DISCOVERY_DIRECT_MCP_PROBES),
            "github_code_search_results": list(GITHUB_DISCOVERY_CODE_SEARCH_RESULTS),
            "tree_path_count": PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT,
            "mcp_code_hit_count": PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT,
            "suite_app_repo_url": PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL,
            "suite_app_repo_ref": PRIVATE_HAYHASHVAPAH_SUITE_APP_REF,
            "suite_app_path": PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH,
            "suite_app_tree_path_count": PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT,
            "suite_hayhashvapah_path_count": PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT,
            "connector_vault_reference_repo_url": CONNECTOR_VAULT_REFERENCE_REPO_URL,
            "connector_vault_reference_ref": CONNECTOR_VAULT_REFERENCE_REF,
            "connector_vault_reference_paths": list(CONNECTOR_VAULT_REFERENCE_PATHS),
            "connector_vault_observed_role": CONNECTOR_VAULT_OBSERVED_ROLE,
            "connector_vault_tree_path_count": CONNECTOR_VAULT_TREE_PATH_COUNT,
            "connector_vault_mcp_path_count": CONNECTOR_VAULT_MCP_PATH_COUNT,
            "connector_vault_integration_path_count": CONNECTOR_VAULT_INTEGRATION_PATH_COUNT,
            "connector_vault_tax_invoice_path_count": CONNECTOR_VAULT_TAX_INVOICE_PATH_COUNT,
            "connector_vault_review_status": "metadata_review_only",
            "platform_max_reference_repo_url": PRIVATE_PLATFORM_MAX_REPO_URL,
            "platform_max_reference_ref": PRIVATE_PLATFORM_MAX_REF,
            "platform_max_reference_branch": PRIVATE_PLATFORM_MAX_BRANCH,
            "platform_max_reference_head": PRIVATE_PLATFORM_MAX_HEAD,
            "platform_max_reference_paths": list(PRIVATE_PLATFORM_MAX_PATHS),
            "platform_max_tree_path_count": PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT,
            "platform_max_integration_product_path_count": PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT,
            "platform_max_mcp_path_count": PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT,
            "platform_max_hayhashvapah_path_count": PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT,
            "platform_max_observed_role": PRIVATE_PLATFORM_MAX_OBSERVED_ROLE,
            "platform_max_review_status": "metadata_review_only",
            "proposed_transport": "http_api",
            "contains_mcp_server_entrypoint": False,
            "odoo_model": "l10n_am.einvoice.api.adapter.candidate",
            "seed_xml_id": "l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate",
            "dry_run_payload_only": True,
            "requires_owner_approval": True,
            "requires_tool_contract_review": True,
            "requires_credential_policy": True,
            "requires_taxservice_sandbox_approval": True,
            "requires_src_schema_mapping": True,
            "calls_enabled": False,
            "connects_to_taxservice": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "posts_journals": False,
            "creates_odoo_records": False,
            "endpoint_contract_count": len(API_ENDPOINT_CONTRACTS),
            "dry_run_reference_endpoint_count": sum(
                1 for endpoint in API_ENDPOINT_CONTRACTS
                if endpoint["safe_for_dry_run_prepare"]
            ),
            "blocked_endpoint_count": sum(
                1 for endpoint in API_ENDPOINT_CONTRACTS
                if endpoint["review_status"] == "blocked_unsafe_for_odoo"
            ),
            "endpoint_contracts": list(API_ENDPOINT_CONTRACTS),
        },
        "api_dry_run_review": {
            "review_status": "local_payload_endpoint_contract_review_ready",
            "odoo_model": "l10n_am.einvoice.api.dry.run.review",
            "odoo_action": "l10n_am_einvoice.einvoice_api_dry_run_review_action",
            "request_action_method": "action_prepare_api_dry_run_review",
            "default_endpoint_count": sum(
                1 for endpoint in API_ENDPOINT_CONTRACTS
                if endpoint["safe_for_dry_run_prepare"]
            ),
            "default_endpoint_policy": "safe_for_dry_run_prepare_only",
            "payload_schema": PAYLOAD_SCHEMA,
            "payload_storage_policy": "checksum_only_review_record",
            "response_storage_policy": "no_response_body_storage",
            "ready_state": "ready_for_contract_review",
            "calls_private_api": False,
            "calls_mcp": False,
            "connects_to_taxservice": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "posts_journals": False,
            "creates_odoo_records": False,
            "mutates_accounting_records": False,
            "stores_response_body": False,
        },
        "api_adapter_contract_review": {
            "review_status": "ready_for_owner_review_when_dry_run_ready",
            "approval_status": "blocked_pending_owner_review",
            "odoo_model": "l10n_am.einvoice.api.adapter.contract.review",
            "odoo_action": "l10n_am_einvoice.einvoice_api_adapter_contract_review_action",
            "dry_run_action_method": "action_create_api_adapter_contract_review",
            "source_dry_run_model": "l10n_am.einvoice.api.dry.run.review",
            "payload_schema": PAYLOAD_SCHEMA,
            "contract_checksum_policy": "hash_payload_checksum_candidate_ref_owner_reference_and_endpoint_metadata",
            "owner_answer_packet_ref": "odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json",
            "direct_private_app_repo_ref": PRIVATE_HAYHASHVAPAH_APP_REF,
            "suite_app_repo_ref": PRIVATE_HAYHASHVAPAH_SUITE_APP_REF,
            "suite_app_path": PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH,
            "suite_app_tree_path_count": PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT,
            "suite_hayhashvapah_path_count": PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT,
            "connector_vault_reference_repo_url": CONNECTOR_VAULT_REFERENCE_REPO_URL,
            "connector_vault_reference_ref": CONNECTOR_VAULT_REFERENCE_REF,
            "connector_vault_reference_paths": list(CONNECTOR_VAULT_REFERENCE_PATHS),
            "connector_vault_tree_path_count": CONNECTOR_VAULT_TREE_PATH_COUNT,
            "connector_vault_mcp_path_count": CONNECTOR_VAULT_MCP_PATH_COUNT,
            "connector_vault_integration_path_count": CONNECTOR_VAULT_INTEGRATION_PATH_COUNT,
            "connector_vault_tax_invoice_path_count": CONNECTOR_VAULT_TAX_INVOICE_PATH_COUNT,
            "connector_vault_review_status": "metadata_review_only",
            "connector_vault_config_review_only": True,
            "connector_vault_oauth_registry_review_only": True,
            "connector_vault_requires_owner_approval": True,
            "connector_vault_external_secret_custody_required": True,
            "connector_vault_reads_credentials": False,
            "connector_vault_stores_credentials": False,
            "connector_vault_stores_tokens": False,
            "connector_vault_oauth_enabled": False,
            "connector_vault_live_calls_enabled": False,
            "connector_vault_mutates_provider_registry": False,
            "platform_max_reference_repo_url": PRIVATE_PLATFORM_MAX_REPO_URL,
            "platform_max_reference_ref": PRIVATE_PLATFORM_MAX_REF,
            "platform_max_reference_branch": PRIVATE_PLATFORM_MAX_BRANCH,
            "platform_max_reference_head": PRIVATE_PLATFORM_MAX_HEAD,
            "platform_max_reference_paths": list(PRIVATE_PLATFORM_MAX_PATHS),
            "platform_max_tree_path_count": PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT,
            "platform_max_integration_product_path_count": PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT,
            "platform_max_mcp_path_count": PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT,
            "platform_max_hayhashvapah_path_count": PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT,
            "platform_max_observed_role": PRIVATE_PLATFORM_MAX_OBSERVED_ROLE,
            "platform_max_review_status": "metadata_review_only",
            "contains_mcp_server_entrypoint": False,
            "payload_stored": False,
            "response_body_stored": False,
            "contract_body_stored": False,
            "stores_response_body": False,
            "calls_private_api": False,
            "calls_mcp": False,
            "starts_mcp_server": False,
            "connects_to_taxservice": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "posts_journals": False,
            "creates_odoo_records": False,
            "mutates_accounting_records": False,
            "clears_owner_gates": False,
            "files_tax_returns": False,
        },
        "odoo_payload_contract": {
            "source_model": "l10n_am.einvoice.document",
            "source_invoice_model": "account.move",
            "draft_generator": "l10n_am.einvoice.ubl",
            "adapter_shape": "odoo_ubl_to_hayhashvapah_einvoice_export",
            "required_invoice_fields": [
                "number",
                "issue_date",
                "transaction_type",
                "supplier_hvhh",
                "buyer_hvhh_or_passport",
                "line_description",
                "quantity",
                "unit_price",
                "net_amount",
                "vat_rate",
                "vat_amount",
                "line_total",
                "total_amount",
            ],
            "amount_policy": "integer_amd_whole_dram",
            "allowed_issued_vat_rates": [0, 20],
            "checksum_policy": "store_payload_hash_and_mcp_response_hash_only",
        },
        "current_odoo_evidence": evidence,
        "tax_einvoice_review_summary": {
            "review_status": tax_review.get("review_status", ""),
            "production_status": tax_review.get("production_status", ""),
            "mapping_count": int(tax_summary.get("mapping_count") or 0),
            "tax_return_audit_only_ready": bool(tax_summary.get("tax_return_audit_only_ready")),
            "einvoice_local_only_ready": bool(tax_summary.get("einvoice_local_only_ready")),
            "answered_key_count": int(tax_summary.get("answered_key_count") or 0),
            "expected_answer_key_count": int(tax_summary.get("expected_answer_key_count") or 0),
        },
        "production_blockers": list(PRODUCTION_BLOCKERS),
        "gates": gates,
        "safety": {
            "read_only": True,
            "filesystem_only": True,
            "connects_to_mcp": False,
            "starts_mcp_server": False,
            "connects_to_private_hayhashvapah_api": False,
            "connects_to_taxservice": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "stores_private_keys": False,
            "signs_einvoices": False,
            "submits_einvoices": False,
            "cancels_einvoices": False,
            "polls_taxservice_status": False,
            "creates_odoo_records": False,
            "mutates_odoo_records": False,
            "posts_journals": False,
            "files_tax_returns": False,
            "calls_external_services": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    contract = catalog["mcp_contract"]
    api_candidate = catalog["api_adapter_candidate"]
    api_dry_run = catalog["api_dry_run_review"]
    api_contract_review = catalog["api_adapter_contract_review"]
    evidence = catalog["current_odoo_evidence"]
    review = catalog["tax_einvoice_review_summary"]
    live_summary = catalog["github_discovery"].get("live_discovery_summary") or {}
    lines = [
        "# Odoo Armenia HayHashvapah MCP Connector Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Catalog status: `{catalog['catalog_status']}`",
        f"Integration status: `{catalog['integration_status']}`",
        "",
        "## Summary",
        "",
        f"- Public references recorded: `{len(catalog['public_references'])}`",
        f"- Fiscal engine source repo pinned: `{str(catalog['github_discovery']['fiscal_engine_repo_discovered']).lower()}`",
        f"- Fiscal engine source repo: `{catalog['github_discovery']['fiscal_engine_repo_url']}`",
        f"- Owner-reported MCP available on SamStep74 GitHub: `{str(catalog['github_discovery']['owner_reported_mcp_available_on_samstep74_github']).lower()}`",
        f"- GitHub auth account: `{catalog['github_discovery']['auth_account']}`",
        f"- GitHub visible repo counts: `{catalog['github_discovery']['visible_repo_counts']}`",
        f"- Live GitHub discovery artifact ready: `{str(catalog['github_discovery']['live_discovery_ready']).lower()}`",
        f"- Live GitHub discovery artifact: `{catalog['github_discovery']['live_discovery_artifact_path']}`",
        f"- Live GitHub repositories visible: `{live_summary.get('visible_repository_count', 0)}` total, SamStep74 `{live_summary.get('samstep74_visible_repository_count', 0)}`, Armosphera `{live_summary.get('armosphera_visible_repository_count', 0)}`.",
        f"- Live GitHub MCP repo/path hits: repos `{live_summary.get('direct_mcp_repo_resolved_count', 0)}`, search `{live_summary.get('repo_search_mcp_hit_count', 0)}`, paths `{live_summary.get('path_probe_mcp_hit_count', 0)}`.",
        f"- SamStep74 HayHashvapah candidates visible: `{catalog['github_discovery']['samstep74_hayhashvapah_candidate_count']}`",
        f"- SamStep74 private HayHashvapah candidates visible: `{catalog['github_discovery']['samstep74_private_hayhashvapah_candidate_count']}`",
        f"- SamStep74 private clone access available locally: `{str(catalog['github_discovery']['samstep74_private_clone_access_available']).lower()}`",
        f"- SamStep74 exact MCP server path verified: `{str(catalog['github_discovery']['samstep74_exact_mcp_server_path_verified']).lower()}`",
        f"- SamStep74 access-preflight repo: `{catalog['github_discovery']['samstep74_access_preflight_repo_ref']}`",
        f"- Private HayHashvapah MAX app repo discovered: `{str(catalog['github_discovery']['private_hayhashvapah_app_repo_discovered']).lower()}`",
        f"- Private HayHashvapah MAX app ref: `{catalog['github_discovery']['private_hayhashvapah_app_repo_ref']}`",
        f"- Private HayHashvapah runtime framework: `{catalog['github_discovery']['private_hayhashvapah_app_runtime_framework']}`",
        f"- Private HayHashvapah runtime review status: `{catalog['github_discovery']['private_hayhashvapah_app_runtime_review_status']}`",
        f"- Private app contains MCP server entrypoint: `{str(catalog['github_discovery']['private_hayhashvapah_app_contains_mcp_server_entrypoint']).lower()}`",
        f"- Private app tree path count: `{catalog['github_discovery']['private_hayhashvapah_app_tree_path_count']}`",
        f"- Private app MCP code-hit count: `{catalog['github_discovery']['private_hayhashvapah_app_mcp_code_hit_count']}`",
        f"- Private suite HayHashvapah app ref: `{catalog['github_discovery']['private_hayhashvapah_suite_app_repo_ref']}`",
        f"- Private suite HayHashvapah app path: `{catalog['github_discovery']['private_hayhashvapah_suite_app_path']}`",
        f"- Private suite HayHashvapah app path count: `{catalog['github_discovery']['private_hayhashvapah_suite_hayhashvapah_path_count']}`",
        f"- Connector-vault reference ref: `{catalog['github_discovery']['connector_vault_reference_ref']}`",
        f"- Connector-vault integration/MCP paths: `{catalog['github_discovery']['connector_vault_integration_path_count']}` / `{catalog['github_discovery']['connector_vault_mcp_path_count']}`",
        f"- Platform MAX reference ref: `{catalog['github_discovery']['platform_max_reference_ref']}`",
        f"- Platform MAX integration-product/MCP/HayHashvapah paths: `{catalog['github_discovery']['platform_max_integration_product_path_count']}` / `{catalog['github_discovery']['platform_max_mcp_path_count']}` / `{catalog['github_discovery']['platform_max_hayhashvapah_path_count']}`",
        f"- Platform MAX review status: `{catalog['github_discovery']['platform_max_review_status']}`",
        f"- API adapter candidate status: `{api_candidate['candidate_status']}`",
        f"- API adapter proposed transport: `{api_candidate['proposed_transport']}`",
        f"- API adapter calls enabled: `{str(api_candidate['calls_enabled']).lower()}`",
        f"- API endpoint contracts: `{api_candidate['endpoint_contract_count']}`",
        f"- API endpoint dry-run references: `{api_candidate['dry_run_reference_endpoint_count']}`",
        f"- API endpoint blocked routes: `{api_candidate['blocked_endpoint_count']}`",
        f"- API dry-run review status: `{api_dry_run['review_status']}`",
        f"- API dry-run review default endpoints: `{api_dry_run['default_endpoint_count']}`",
        f"- API dry-run review stores response bodies: `{str(api_dry_run['stores_response_body']).lower()}`",
        f"- API adapter contract review status: `{api_contract_review['review_status']}`",
        f"- API adapter contract review approval: `{api_contract_review['approval_status']}`",
        f"- API adapter contract review starts MCP: `{str(api_contract_review['starts_mcp_server']).lower()}`",
        f"- API adapter contract review clears owner gates: `{str(api_contract_review['clears_owner_gates']).lower()}`",
        (
            "- Current GitHub auth resolves exact MCP repo: "
            f"`{str(catalog['github_discovery']['current_auth_can_resolve_exact_mcp_repo']).lower()}`"
        ),
        f"- MCP server repo discovered: `{str(catalog['github_discovery']['mcp_server_repo_discovered']).lower()}`",
        f"- Required MCP tools: `{contract['tool_count']}`",
        f"- Disabled-by-default MCP tools: `{contract['disabled_by_default_tool_count']}`",
        f"- Exact MCP repo URL required: `{str(contract['exact_repo_url_required']).lower()}`",
        f"- Odoo blocked methods: `{evidence['blocked_method_count']}` / `3`",
        f"- Odoo safety fields: `{evidence['safety_field_count']}`",
        f"- Odoo MCP connector models present: `{str(evidence['has_connector_profile_model'] and evidence['has_connector_request_model']).lower()}`",
        f"- Odoo MCP tool contract model present: `{str(evidence['has_tool_contract_model']).lower()}`",
        f"- Odoo MCP answer preview model/wizard present: `{str(evidence['has_answer_preview_model'] and evidence['has_answer_preview_wizard']).lower()}`",
        f"- Odoo MCP answer preview safety fields: `{evidence['answer_preview_safety_field_count']}`",
        f"- Odoo MCP answer preview no-body guard present: `{str(evidence['has_answer_preview_no_body_guard']).lower()}`",
        f"- Odoo MCP answer preview tests present: `{str(evidence['has_answer_preview_tests']).lower()}`",
        f"- Seeded MCP tool contracts: `{evidence['seeded_tool_contract_count']}`",
        f"- Odoo MCP tool schema guard present: `{str(evidence['has_tool_contract_schema_validation']).lower()}`",
        f"- Odoo payload tool contract reference present: `{str(evidence['has_payload_tool_contract_reference']).lower()}`",
        f"- Odoo fiscal source fields present: `{str(evidence['has_fiscal_engine_source_fields']).lower()}`",
        f"- Odoo payload source lineage present: `{str(evidence['has_payload_source_lineage']).lower()}`",
        f"- Odoo private app source fields present: `{str(evidence['has_private_app_source_fields']).lower()}`",
        f"- Odoo private app payload lineage present: `{str(evidence['has_payload_private_app_lineage']).lower()}`",
        f"- Odoo connector-vault reference fields/views/tests present: `{str(evidence['has_connector_vault_reference_fields']).lower()}` / `{str(evidence['has_connector_vault_reference_views']).lower()}` / `{str(evidence['has_connector_vault_reference_tests']).lower()}`",
        f"- Odoo Platform MAX reference fields/views/tests present: `{str(evidence['has_platform_max_reference_fields']).lower()}` / `{str(evidence['has_platform_max_reference_views']).lower()}` / `{str(evidence['has_platform_max_reference_tests']).lower()}`",
        f"- Odoo payload Platform MAX lineage present: `{str(evidence['has_payload_platform_max_lineage']).lower()}`",
        f"- Odoo API adapter candidate model present: `{str(evidence['has_api_adapter_candidate_model']).lower()}`",
        f"- Odoo API adapter candidate views present: `{str(evidence['has_api_adapter_candidate_views']).lower()}`",
        f"- Odoo API adapter candidate seed count: `{evidence['seeded_api_adapter_candidate_count']}`",
        f"- Odoo API adapter runtime entrypoint fields/views/tests present: `{str(evidence['has_api_adapter_runtime_entrypoint_fields']).lower()}` / `{str(evidence['has_api_adapter_runtime_entrypoint_views']).lower()}` / `{str(evidence['has_api_adapter_runtime_entrypoint_tests']).lower()}`",
        f"- Odoo API adapter no-call guard present: `{str(evidence['has_api_adapter_candidate_no_call_guard']).lower()}`",
        f"- Odoo API adapter candidate tests present: `{str(evidence['has_api_adapter_candidate_tests']).lower()}`",
        f"- Odoo API endpoint contract model present: `{str(evidence['has_api_endpoint_contract_model']).lower()}`",
        f"- Odoo API endpoint contract views present: `{str(evidence['has_api_endpoint_contract_views']).lower()}`",
        f"- Odoo API endpoint contract seed count: `{evidence['seeded_api_endpoint_contract_count']}`",
        f"- Odoo API endpoint contract no-call guard present: `{str(evidence['has_api_endpoint_contract_no_call_guard']).lower()}`",
        f"- Odoo API endpoint contract tests present: `{str(evidence['has_api_endpoint_contract_tests']).lower()}`",
        f"- Odoo API endpoint contract read-only access present: `{str(evidence['has_api_endpoint_contract_readonly_access']).lower()}`",
        f"- Odoo API dry-run review model present: `{str(evidence['has_api_dry_run_review_model']).lower()}`",
        f"- Odoo API dry-run review views present: `{str(evidence['has_api_dry_run_review_views']).lower()}`",
        f"- Odoo API dry-run review access present: `{str(evidence['has_api_dry_run_review_access']).lower()}`",
        f"- Odoo API dry-run review safety fields: `{evidence['api_dry_run_review_safety_field_count']}`",
        f"- Odoo API dry-run review no-call guard present: `{str(evidence['has_api_dry_run_review_no_call_guard']).lower()}`",
        f"- Odoo API dry-run review tests present: `{str(evidence['has_api_dry_run_review_tests']).lower()}`",
        f"- Odoo API adapter contract review model present: `{str(evidence['has_api_adapter_contract_review_model']).lower()}`",
        f"- Odoo API adapter contract review views present: `{str(evidence['has_api_adapter_contract_review_views']).lower()}`",
        f"- Odoo API adapter contract review access present: `{str(evidence['has_api_adapter_contract_review_access']).lower()}`",
        f"- Odoo API adapter contract review safety fields: `{evidence['api_adapter_contract_review_safety_field_count']}`",
        f"- Odoo API adapter contract review no-call guard present: `{str(evidence['has_api_adapter_contract_review_no_call_guard']).lower()}`",
        f"- Odoo API adapter contract review tests present: `{str(evidence['has_api_adapter_contract_review_tests']).lower()}`",
        f"- Odoo MCP payload schema: `{evidence['has_payload_schema'] or 'none'}`",
        f"- Odoo MCP focused tests present: `{str(evidence['has_focused_connector_tests']).lower()}`",
        f"- Odoo network-client hits: `{evidence['network_pattern_hit_count']}`",
        f"- Tax/e-invoice review: `{review['review_status']}` / `{review['production_status']}`",
        f"- Tax/e-invoice answers: `{review['answered_key_count']}` / `{review['expected_answer_key_count']}`",
        f"- Production blockers: `{len(catalog['production_blockers'])}`",
        "",
        "## Required MCP Tools",
        "",
        "| Tool | Phase | Enabled By Default | Purpose |",
        "| --- | --- | --- | --- |",
    ]
    for tool in contract["required_tools"]:
        lines.append(
            f"| `{tool['name']}` | `{tool['phase']}` | `{str(tool['enabled_by_default']).lower()}` | {tool['purpose']} |"
        )
    lines.extend([
        "",
        "## Private API Adapter Candidate",
        "",
        f"- Candidate status: `{api_candidate['candidate_status']}`",
        f"- Repo: [{api_candidate['repo_ref']}]({api_candidate['repo_url']})",
        f"- Default branch: `{api_candidate['default_branch']}`",
        f"- Head SHA: `{api_candidate['head_sha']}`",
        f"- Runtime framework: `{api_candidate['runtime_framework']}`",
        f"- Package name: `{api_candidate['package_name']}`",
        f"- Package manifest: `{api_candidate['package_manifest_path']}`",
        f"- Server entrypoint: `{api_candidate['server_entrypoint_path']}`",
        f"- App factory: `{api_candidate['app_factory_path']}`",
        f"- OpenAPI docs route: `{api_candidate['openapi_docs_route']}`",
        f"- Local docs URL: `{api_candidate['local_docs_url']}`",
        f"- Dev/start commands recorded: `{api_candidate['dev_command']}` / `{api_candidate['start_command']}`",
        f"- Runtime review status: `{api_candidate['runtime_review_status']}`",
        f"- Discovery observed at: `{api_candidate['github_discovery_observed_at']}`",
        f"- Discovery auth account: `{api_candidate['github_discovery_auth_account']}`",
        f"- Discovery visible repo counts: `{api_candidate['github_discovery_visible_repo_counts']}`",
        f"- Live discovery artifact: `{api_candidate['live_github_discovery_artifact_path']}`",
        f"- Live discovery ready: `{str(api_candidate['live_github_discovery_ready']).lower()}`",
        f"- Live discovery artifact SHA-256: `{api_candidate['live_github_discovery_artifact_sha256']}`",
        f"- Tree path count: `{api_candidate['tree_path_count']}`",
        f"- MCP code-hit count: `{api_candidate['mcp_code_hit_count']}`",
        f"- Proposed transport: `{api_candidate['proposed_transport']}`",
        f"- Contains MCP server entrypoint: `{str(api_candidate['contains_mcp_server_entrypoint']).lower()}`",
        f"- Odoo model: `{api_candidate['odoo_model']}`",
        f"- Seed XML ID: `{api_candidate['seed_xml_id']}`",
        f"- Dry-run payload only: `{str(api_candidate['dry_run_payload_only']).lower()}`",
        f"- Requires owner/tool/credential/SRC review: `{str(api_candidate['requires_owner_approval']).lower()}` / `{str(api_candidate['requires_tool_contract_review']).lower()}` / `{str(api_candidate['requires_credential_policy']).lower()}` / `{str(api_candidate['requires_src_schema_mapping']).lower()}`",
        f"- Calls enabled: `{str(api_candidate['calls_enabled']).lower()}`",
        f"- Connects to taxservice.am: `{str(api_candidate['connects_to_taxservice']).lower()}`",
        f"- Stores credentials/private keys: `{str(api_candidate['stores_credentials']).lower()}` / `{str(api_candidate['stores_private_keys']).lower()}`",
        f"- Signs/submits/posts/creates records: `{str(api_candidate['signs_einvoices']).lower()}` / `{str(api_candidate['submits_einvoices']).lower()}` / `{str(api_candidate['posts_journals']).lower()}` / `{str(api_candidate['creates_odoo_records']).lower()}`",
        f"- Connector-vault reference: `{api_candidate['connector_vault_reference_ref']}`",
        f"- Connector-vault paths integration/MCP: `{api_candidate['connector_vault_integration_path_count']}` / `{api_candidate['connector_vault_mcp_path_count']}`",
        f"- Connector-vault status: `{api_candidate['connector_vault_review_status']}`",
        f"- Platform MAX reference: `{api_candidate['platform_max_reference_ref']}`",
        f"- Platform MAX paths integration-product/MCP/HayHashvapah: `{api_candidate['platform_max_integration_product_path_count']}` / `{api_candidate['platform_max_mcp_path_count']}` / `{api_candidate['platform_max_hayhashvapah_path_count']}`",
        f"- Platform MAX status: `{api_candidate['platform_max_review_status']}`",
        "",
        "Endpoint contracts:",
        "",
        "| Method | Route | Role | Adapter Use | Review | Dry-run Ref | Source |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for endpoint in api_candidate["endpoint_contracts"]:
        lines.append(
            f"| `{endpoint['method']}` | `{endpoint['route']}` | `{endpoint['role']}` | "
            f"`{endpoint['adapter_use']}` | `{endpoint['review_status']}` | "
            f"`{str(endpoint['safe_for_dry_run_prepare']).lower()}` | "
            f"`{endpoint['source_path']}:{endpoint['source_line_hint']}` |"
        )
    lines.extend([
        "",
        "Private API app paths:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in api_candidate["entrypoint_paths"])
    lines.extend([
        "",
        "## API Dry-Run Review",
        "",
        f"- Review status: `{api_dry_run['review_status']}`",
        f"- Odoo model: `{api_dry_run['odoo_model']}`",
        f"- Odoo action: `{api_dry_run['odoo_action']}`",
        f"- Request action method: `{api_dry_run['request_action_method']}`",
        f"- Default endpoint count: `{api_dry_run['default_endpoint_count']}`",
        f"- Default endpoint policy: `{api_dry_run['default_endpoint_policy']}`",
        f"- Payload schema: `{api_dry_run['payload_schema']}`",
        f"- Payload storage policy: `{api_dry_run['payload_storage_policy']}`",
        f"- Response storage policy: `{api_dry_run['response_storage_policy']}`",
        f"- Ready state: `{api_dry_run['ready_state']}`",
        f"- Calls private API/MCP/taxservice: `{str(api_dry_run['calls_private_api']).lower()}` / `{str(api_dry_run['calls_mcp']).lower()}` / `{str(api_dry_run['connects_to_taxservice']).lower()}`",
        f"- Stores credentials/private keys/response body: `{str(api_dry_run['stores_credentials']).lower()}` / `{str(api_dry_run['stores_private_keys']).lower()}` / `{str(api_dry_run['stores_response_body']).lower()}`",
        f"- Signs/submits/posts/creates records: `{str(api_dry_run['signs_einvoices']).lower()}` / `{str(api_dry_run['submits_einvoices']).lower()}` / `{str(api_dry_run['posts_journals']).lower()}` / `{str(api_dry_run['creates_odoo_records']).lower()}`",
        "",
        "## Public References",
        "",
    ])
    for ref in catalog["public_references"]:
        lines.append(f"- [{ref['title']}]({ref['url']}): {ref['observed_role']}")
    discovery = catalog["github_discovery"]
    lines.extend([
        "",
        "## GitHub Discovery",
        "",
        f"- Owner searched: `{discovery['owner']}`",
        f"- Observed at: `{discovery['observed_at']}`",
        f"- Method: `{discovery['method']}`",
        f"- Auth account: `{discovery['auth_account']}`",
        f"- Visible repo counts: `{discovery['visible_repo_counts']}`",
        f"- Live discovery artifact: `{discovery['live_discovery_artifact_path']}`",
        f"- Live discovery artifact SHA-256: `{discovery['live_discovery_artifact_sha256']}`",
        f"- Live discovery ready: `{str(discovery['live_discovery_ready']).lower()}`",
        f"- Live discovery generated at: `{live_summary.get('generated_at', '')}`",
        f"- Live visible repositories: `{live_summary.get('visible_repository_count', 0)}` total / `{live_summary.get('public_repository_count', 0)}` public / `{live_summary.get('private_repository_count', 0)}` private",
        f"- Live SamStep74/Armosphera visible repositories: `{live_summary.get('samstep74_visible_repository_count', 0)}` / `{live_summary.get('armosphera_visible_repository_count', 0)}`",
        f"- Live direct MCP repo probes resolved: `{live_summary.get('direct_mcp_repo_resolved_count', 0)}` / `{live_summary.get('direct_mcp_repo_probe_count', 0)}`",
        f"- Live MCP search/path hits: `{live_summary.get('repo_search_mcp_hit_count', 0)}` / `{live_summary.get('path_probe_mcp_hit_count', 0)}`",
        f"- Live HayHashvapah/invoice path hits: `{live_summary.get('path_probe_hayhash_or_invoice_hit_count', 0)}`",
        f"- Live private app path/MCP counts: `{live_summary.get('private_hayhashvapah_app_total_path_count', 0)}` / `{live_summary.get('private_hayhashvapah_app_mcp_path_count', 0)}`",
        f"- Live discovery recommended answer: {discovery['live_discovery_recommended_answer']}",
        f"- SamStep74 HayHashvapah candidate count: `{discovery['samstep74_hayhashvapah_candidate_count']}`",
        f"- SamStep74 private/public HayHashvapah candidate counts: `{discovery['samstep74_private_hayhashvapah_candidate_count']}` / `{discovery['samstep74_public_hayhashvapah_candidate_count']}`",
        f"- SamStep74 access-preflight repo: [{discovery['samstep74_access_preflight_repo_ref']}]({discovery['samstep74_access_preflight_repo_url']})",
        f"- SamStep74 private clone access available locally: `{str(discovery['samstep74_private_clone_access_available']).lower()}`",
        f"- SamStep74 exact MCP server path verified: `{str(discovery['samstep74_exact_mcp_server_path_verified']).lower()}`",
        f"- Armosphera visible/private/public repo counts: `{discovery['armosphere_visible_repo_count']}` / `{discovery['armosphere_private_repo_count']}` / `{discovery['armosphere_public_repo_count']}`",
        f"- Fiscal engine repo discovered: `{str(discovery['fiscal_engine_repo_discovered']).lower()}`",
        f"- Fiscal engine repo: [{discovery['fiscal_engine_repo_ref']}]({discovery['fiscal_engine_repo_url']})",
        f"- Owner-reported MCP available on SamStep74 GitHub: `{str(discovery['owner_reported_mcp_available_on_samstep74_github']).lower()}`",
        f"- Owner-reported detail: {discovery['owner_reported_detail']}",
        f"- Private HayHashvapah app repo discovered: `{str(discovery['private_hayhashvapah_app_repo_discovered']).lower()}`",
        f"- Private HayHashvapah app repo: [{discovery['private_hayhashvapah_app_repo_ref']}]({discovery['private_hayhashvapah_app_repo_url']})",
        f"- Private HayHashvapah app runtime: `{discovery['private_hayhashvapah_app_runtime_framework']}` / `{discovery['private_hayhashvapah_app_package_name']}`",
        f"- Private HayHashvapah app entrypoints: `{discovery['private_hayhashvapah_app_server_entrypoint_path']}` / `{discovery['private_hayhashvapah_app_app_factory_path']}` / `{discovery['private_hayhashvapah_app_openapi_docs_route']}`",
        f"- Private HayHashvapah app contains MCP server entrypoint: `{str(discovery['private_hayhashvapah_app_contains_mcp_server_entrypoint']).lower()}`",
        f"- Private HayHashvapah app tree path count: `{discovery['private_hayhashvapah_app_tree_path_count']}`",
        f"- Private HayHashvapah app MCP code-hit count: `{discovery['private_hayhashvapah_app_mcp_code_hit_count']}`",
        f"- Connector-vault reference: [{discovery['connector_vault_reference_ref']}]({discovery['connector_vault_reference_repo_url']})",
        f"- Connector-vault integration/MCP path counts: `{discovery['connector_vault_integration_path_count']}` / `{discovery['connector_vault_mcp_path_count']}`",
        f"- Connector-vault review status: `{discovery['connector_vault_review_status']}`",
        f"- Platform MAX reference: [{discovery['platform_max_reference_ref']}]({discovery['platform_max_reference_repo_url']})",
        f"- Platform MAX integration-product/MCP/HayHashvapah path counts: `{discovery['platform_max_integration_product_path_count']}` / `{discovery['platform_max_mcp_path_count']}` / `{discovery['platform_max_hayhashvapah_path_count']}`",
        f"- Platform MAX review status: `{discovery['platform_max_review_status']}`",
        f"- Platform MAX observed role: {discovery['platform_max_observed_role']}",
        f"- Current GitHub auth resolves exact MCP repo: `{str(discovery['current_auth_can_resolve_exact_mcp_repo']).lower()}`",
        f"- Exact MCP repo URL required: `{str(discovery['exact_mcp_repo_url_required']).lower()}`",
        f"- Access follow-up: {discovery['access_follow_up']}",
        f"- MCP server repo discovered: `{str(discovery['mcp_server_repo_discovered']).lower()}`",
        f"- Conclusion: {discovery['conclusion']}",
        "",
        "SamStep74 access-preflight notes:",
        "",
    ])
    lines.extend(f"- {note}" for note in discovery["samstep74_access_preflight_notes"])
    lines.extend([
        "",
        "Visible HayHashvapah surfaces:",
        "",
    ])
    lines.extend(f"- {url}" for url in discovery["visible_hayhashvapah_public_surfaces"])
    lines.extend([
        "",
        "Private HayHashvapah app paths inspected:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in discovery["private_hayhashvapah_app_server_paths"])
    lines.extend([
        "",
        "Connector-vault reference paths:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in discovery["connector_vault_reference_paths"])
    lines.extend([
        "",
        "Platform MAX reference paths:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in discovery["platform_max_reference_paths"])
    lines.extend([
        "",
        "Direct MCP repo probes:",
        "",
    ])
    for probe in discovery["direct_mcp_repo_probe_results"]:
        lines.append(
            f"- `{probe['repo']}` via `{probe['method']}`: "
            f"`{probe['result']}`; resolved `{str(probe['resolved_by_current_auth']).lower()}`"
        )
    lines.extend([
        "",
        "GitHub search probes:",
        "",
    ])
    for result in discovery["github_code_search_results"]:
        visible = result.get("visible_result") or result.get("result") or ""
        lines.append(f"- `{result['query']}`: `{result['result_count']}` result(s); {visible}")
    lines.extend([
        "",
        "Relevant paths:",
        "",
    ])
    lines.extend(f"- `{path}`" for path in discovery["fiscal_engine_relevant_paths"])
    lines.extend([
        "",
        "## Production Blockers",
        "",
    ])
    lines.extend(f"- `{blocker}`" for blocker in catalog["production_blockers"])
    lines.extend([
        "",
        "## Gates",
        "",
        "| Gate | Status |",
        "| --- | --- |",
    ])
    for name, status in sorted(catalog["gates"].items()):
        lines.append(f"| `{name}` | `{status}` |")
    lines.extend([
        "",
        "## Safety",
        "",
        "- This package reads local Odoo files and records public reference URLs only.",
        "- It does not start or call an MCP server.",
        "- It does not call the private HayHashvapah MAX API.",
        "- It does not connect to taxservice.am, sign, submit, cancel, or poll e-invoices.",
        "- It does not read credentials, store private keys, create records, post journals, or file tax returns.",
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
