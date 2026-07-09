# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# HayHashvapah MCP connector contract.
#
# This file defines the Odoo-side payload contract for a future
# HayHashvapah MCP connector to taxservice.am. It intentionally performs no
# network I/O. Preparing a request only materializes deterministic JSON and a
# checksum for reviewer handoff. MCP calls, Tax Service submission, status
# polling, cancellation, and signature work are blocked until the exact MCP
# transport, credentials, certificate policy, SRC schema mapping, and CPA/SRC
# approvals are supplied.

import hashlib
import json
import re

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError


PAYLOAD_SCHEMA = "odoo_armenia_hayhashvapah_einvoice_payload.v1"
FISCAL_ENGINE_SOURCE_REPO_URL = "https://github.com/SamStep74/A1-Localization-AM"
FISCAL_ENGINE_SOURCE_REF = "SamStep74/A1-Localization-AM@main"
PRIVATE_HAYHASHVAPAH_APP_REPO_URL = "https://github.com/Armosphera/A1-SMB-HH-HY-MAX"
PRIVATE_HAYHASHVAPAH_APP_REF = "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
PRIVATE_HAYHASHVAPAH_APP_BRANCH = "main"
PRIVATE_HAYHASHVAPAH_APP_HEAD = "4f1dac9bf4763b267e07ef5a222fdff95a307d6e"
PRIVATE_HAYHASHVAPAH_APP_PATHS = "\n".join((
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
))
PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL = "https://github.com/Armosphera/A1-Suite-Local-MAX"
PRIVATE_HAYHASHVAPAH_SUITE_APP_REF = "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1"
PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH = "apps/hayhashvapah"
PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT = 1139
PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT = 28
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
SAMSTEP74_HAYHASHVAPAH_ACCESS_NOTES = "\n".join((
    "GitHub App repository search can see private SamStep74 HayHashvapah candidates: HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, A1-HH-Android, and A1-SMB-HH-HY-MAX.",
    "Connector fetch read README metadata for SamStep74/HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, and A1-SMB-HH-HY-MAX.",
    "Local gh auth account Armosphera could not clone the SamStep74 private repositories, so file-tree/server-path proof remains unavailable.",
    "GitHub code search hit API rate limit during broader Armosphera MCP search; no exact standalone MCP server path was verified.",
    "Treat visible product evidence as access preflight only until exact repo/ref/server path or approved API adapter contract is supplied.",
))
GITHUB_DISCOVERY_DIRECT_MCP_PROBES = "\n".join((
    "SamStep74/hayhashvapah-mcp: repository_not_resolved",
    "SamStep74/hayhashvapah_mcp: repository_not_resolved",
    "SamStep74/hayhashvapah: repository_not_resolved",
    "Armosphera/hayhashvapah-mcp: repository_not_resolved",
    "Armosphera/hayhashvapah_mcp: repository_not_resolved",
    "Armosphera/hayhashvapah: repository_not_resolved",
))
GITHUB_DISCOVERY_CODE_SEARCH_SUMMARY = "\n".join((
    "hayhashvapah mcp owner:SamStep74 owner:Armosphera: 0 exact MCP hits",
    "broad mcp owner:SamStep74 owner:Armosphera: generic agent/Chrome/project notes only; 0 HayHashvapah MCP server hits",
    "mcp repo:Armosphera/A1-SMB-HH-HY-MAX: 0 explicit MCP hits",
    "Armosphera/A1-SMB-HH-HY-MAX tree read: 302 blob paths; 0 MCP paths",
    "Armosphera/A1-SMB-HH-HY-MAX direct file read: env exposes mock/tiknik/signum provider config and egress guard",
    "Armosphera/A1-Suite-Local-MAX tree read: 1139 paths; 28 HayHashvapah product paths; no MCP server path",
    "Armosphera/A1-SMB-CRM-HY-MAX tree read: 214 blob paths; 56 integration paths; config-vault/OAuth registry patterns are reference-only",
    "Armosphera/A1-Platform-MAX tree read: 75 paths; 2 integration/product paths; 0 HayHashvapah paths; 0 MCP paths",
))
PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT = 302
PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT = 0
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
PRIVATE_HAYHASHVAPAH_APP_OBSERVED_ROLE = (
    "Private A1 HayHashvapah MAX Fastify/PostgreSQL accounting and tax application. "
    "Authenticated discovery found app/API entrypoints, tax/invoice routes, "
    "AI/RAG routes, egress guard code, and mock/tiknik/signum provider config, "
    "but no explicit MCP server entrypoint or live taxservice.am connector path."
)
CONNECTOR_VAULT_REFERENCE_REPO_URL = "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX"
CONNECTOR_VAULT_REFERENCE_REF = "Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1"
CONNECTOR_VAULT_REFERENCE_PATHS = "\n".join((
    "docs/integrations-admin-ui.md",
    "src/modules/integrations/config-vault.ts",
    "src/modules/integrations/oauth/registry.ts",
    "test/unit/integration-config-vault.test.ts",
))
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
PRIVATE_PLATFORM_MAX_PATHS = "\n".join((
    "AGENTS.md",
    "src/app.ts",
    "src/cli/index.ts",
    "src/config/env.ts",
    "src/modules/auth/apikeys.ts",
    "src/modules/integrations/routes.ts",
    "src/modules/products/modules.ts",
    "test/unit/module-state.test.ts",
))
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

MCP_ANSWER_KEYS = (
    "exact_mcp_repo_url",
    "mcp_transport",
    "mcp_server_ref",
    "mcp_tool_contract_review",
    "dry_run_payload_validation_scope",
    "taxservice_sandbox_credentials",
    "credentials_custody_policy",
    "certificate_custody_policy",
    "src_einvoice_schema_mapping",
    "signature_workflow_policy",
    "pilot_company_scope",
    "live_submission_approval_status",
    "approval_status",
)
MCP_CONTRACT_ANSWER_KEYS = (
    "exact_mcp_repo_url",
    "mcp_transport",
    "mcp_server_ref",
    "mcp_tool_contract_review",
    "dry_run_payload_validation_scope",
    "approval_status",
)
TAXSERVICE_ANSWER_KEYS = (
    "taxservice_sandbox_credentials",
    "src_einvoice_schema_mapping",
    "pilot_company_scope",
    "live_submission_approval_status",
    "approval_status",
)
SECURITY_ANSWER_KEYS = (
    "credentials_custody_policy",
    "certificate_custody_policy",
    "signature_workflow_policy",
    "approval_status",
)
TAXSERVICE_ENDPOINT_DISCOVERY_SCHEMA = "odoo_armenia_taxservice_endpoint_discovery_catalog.v1"
TAXSERVICE_ENDPOINT_DISCOVERY_STATUS = "metadata_ready_live_taxservice_calls_blocked"
TAXSERVICE_ENDPOINT_DISCOVERY_OBSERVED_AT = "2026-07-05"
TAXSERVICE_ENDPOINT_DISCOVERY_ENDPOINT_COUNT = 6
TAXSERVICE_ENDPOINT_DISCOVERY_REQUIRED_ENDPOINT_COUNT = 3
TAXSERVICE_ENDPOINT_DISCOVERY_REACHABLE_ENDPOINT_COUNT = 3
TAXSERVICE_ENDPOINT_DISCOVERY_REQUIRED_REACHABLE_ENDPOINT_COUNT = 3
TAXSERVICE_ENDPOINT_DISCOVERY_DNS_ERROR_COUNT = 2
TAXSERVICE_ENDPOINT_DISCOVERY_HTTP_ERROR_COUNT = 1
TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_OPERATION_COUNT = 40
TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SERVICE_COUNT = 11
TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SOAP_HOST_COUNT = 1
TAXSERVICE_ENDPOINT_DISCOVERY_STORED_BODY_COUNT = 0
TAXSERVICE_ENDPOINT_DISCOVERY_SOAP_REQUEST_COUNT = 0
TAXSERVICE_ENDPOINT_DISCOVERY_SUBMISSION_COUNT = 0
TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_JSON_PATH = (
    "docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.json"
)
TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_MARKDOWN_PATH = (
    "docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.md"
)
MCP_ALLOWED_VALUES = {
    "mcp_transport": {"stdio", "http", "docker_service", "local_service", "blocked"},
    "dry_run_payload_validation_scope": {
        "validate_only",
        "prepare_only",
        "validate_and_prepare",
        "blocked",
    },
    "credentials_custody_policy": {
        "not_stored_in_odoo",
        "external_vault_required",
        "local_env_only",
        "blocked",
    },
    "certificate_custody_policy": {
        "not_stored_in_odoo",
        "external_signature_process",
        "hardware_token",
        "external_vault_required",
        "blocked",
    },
    "signature_workflow_policy": {
        "external_signature_only",
        "verify_evidence_only",
        "hardware_token",
        "blocked",
    },
    "live_submission_approval_status": {
        "blocked",
        "under_review",
        "approved_for_pilot",
        "approved_for_production",
        "rejected_with_changes",
    },
    "approval_status": {
        "blocked",
        "approved_for_dry_run_review",
        "approved_for_sandbox_pilot",
        "approved_for_live_pilot",
        "rejected_with_changes",
    },
}
MCP_UNSAFE_PAYLOAD_FLAGS = (
    "creates_odoo_records",
    "clears_owner_gates",
    "enables_mcp_calls",
    "starts_mcp_server",
    "connects_to_mcp",
    "connects_to_taxservice",
    "reads_credentials",
    "stores_credentials",
    "stores_certificates",
    "stores_private_keys",
    "signs_einvoices",
    "submits_einvoices",
    "polls_taxservice_status",
    "cancels_einvoices",
    "mutates_accounting_records",
    "posts_journals",
    "files_tax_returns",
    "runs_model_calls",
)


class ArmeniaEInvoiceMCPProfile(models.Model):
    _name = "l10n_am.einvoice.mcp.profile"
    _description = "Armenia HayHashvapah MCP Connector Profile"
    _order = "name, id"

    name = fields.Char(required=True, default="HayHashvapah MCP (disabled)")
    active = fields.Boolean(default=True)
    mode = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("dry_run", "Dry-run payload only"),
        ],
        default="disabled",
        required=True,
        help="No production mode is available in this development slice.",
    )
    contract_status = fields.Selection(
        [
            ("missing_exact_repo", "Missing exact MCP repo/transport"),
            ("contract_review", "MCP contract review"),
            ("approved_for_dry_run", "Approved for dry-run only"),
        ],
        default="missing_exact_repo",
        required=True,
    )
    exact_mcp_repo_url = fields.Char(
        help="Owner-supplied GitHub URL for the HayHashvapah MCP server.",
    )
    fiscal_engine_source_repo_url = fields.Char(
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="Public fiscal-engine source repository used as lineage evidence. This is not the MCP server URL.",
    )
    fiscal_engine_source_ref = fields.Char(
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="Public source repository reference used for review lineage. This is not a runtime connector.",
    )
    fiscal_engine_source_role = fields.Selection(
        [
            ("reference_only", "Reference only"),
        ],
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="The discovered GitHub repository is reference evidence only; Odoo still needs the exact MCP server contract.",
    )
    private_app_repo_url = fields.Char(
        compute="_compute_private_app_source",
        store=True,
        readonly=True,
        help="Private HayHashvapah MAX app/API repository discovered by authenticated GitHub search. This is not an approved MCP server.",
    )
    private_app_repo_ref = fields.Char(
        compute="_compute_private_app_source",
        store=True,
        readonly=True,
        help="Pinned private app/API source reference used for adapter review.",
    )
    private_app_head = fields.Char(
        compute="_compute_private_app_source",
        store=True,
        readonly=True,
        help="Pinned private app/API commit SHA inspected for adapter planning.",
    )
    private_app_entrypoint_paths = fields.Text(
        compute="_compute_private_app_source",
        store=True,
        readonly=True,
        help="Private app/API paths inspected for adapter planning.",
    )
    private_app_contains_mcp_server_entrypoint = fields.Boolean(
        compute="_compute_private_app_source",
        store=True,
        readonly=True,
        help="False until a runnable MCP server entrypoint is identified.",
    )
    github_discovery_observed_at = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_method = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_owner_scope = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_auth_account = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_visible_repo_counts = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    direct_mcp_repo_probe_results = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_code_search_summary = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    private_app_tree_path_count = fields.Integer(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    private_app_mcp_code_hit_count = fields.Integer(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    platform_max_reference_repo_url = fields.Char(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
        help="Private platform MAX mirror used only as metadata evidence for product/integration routing.",
    )
    platform_max_reference_ref = fields.Char(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_reference_paths = fields.Text(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_observed_role = fields.Text(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_tree_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_integration_product_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_mcp_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_hayhashvapah_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_review_status = fields.Selection(
        [
            ("metadata_review_only", "Metadata review only"),
        ],
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
        default="metadata_review_only",
    )
    api_adapter_contract_status = fields.Selection(
        [
            ("blocked_pending_review", "Blocked pending API adapter review"),
            ("contract_review", "API adapter contract review"),
            ("approved_for_dry_run", "Approved for dry-run adapter only"),
        ],
        default="blocked_pending_review",
        required=True,
        help="No HTTP/API adapter may run until this is reviewed and still limited to dry-run.",
    )
    mcp_server_ref = fields.Char(
        help="Local MCP server reference or transport label. No secrets are stored here.",
    )
    validate_tool_name = fields.Char(default="hayhashvapah.einvoice.validate", required=True)
    prepare_tool_name = fields.Char(default="hayhashvapah.einvoice.prepare", required=True)
    submit_tool_name = fields.Char(default="hayhashvapah.taxservice.submit", required=True)
    status_tool_name = fields.Char(default="hayhashvapah.taxservice.status", required=True)
    cancel_tool_name = fields.Char(default="hayhashvapah.taxservice.cancel", required=True)
    signature_verify_tool_name = fields.Char(default="hayhashvapah.signature.verify", required=True)
    credentials_policy = fields.Selection(
        [
            ("not_stored", "Credentials not stored in Odoo"),
            ("external_vault_required", "External vault required"),
        ],
        default="not_stored",
        required=True,
    )
    certificate_policy = fields.Selection(
        [
            ("not_stored", "Private keys/certificates not stored in Odoo"),
            ("external_signature_required", "External signature process required"),
        ],
        default="not_stored",
        required=True,
    )
    notes = fields.Text()

    @api.depends("name", "exact_mcp_repo_url")
    def _compute_fiscal_engine_source(self):
        for record in self:
            record.fiscal_engine_source_repo_url = FISCAL_ENGINE_SOURCE_REPO_URL
            record.fiscal_engine_source_ref = FISCAL_ENGINE_SOURCE_REF
            record.fiscal_engine_source_role = "reference_only"

    @api.depends("name", "exact_mcp_repo_url")
    def _compute_private_app_source(self):
        for record in self:
            record.private_app_repo_url = PRIVATE_HAYHASHVAPAH_APP_REPO_URL
            record.private_app_repo_ref = PRIVATE_HAYHASHVAPAH_APP_REF
            record.private_app_head = PRIVATE_HAYHASHVAPAH_APP_HEAD
            record.private_app_entrypoint_paths = PRIVATE_HAYHASHVAPAH_APP_PATHS
            record.private_app_contains_mcp_server_entrypoint = False

    @api.depends("name", "exact_mcp_repo_url")
    def _compute_github_discovery(self):
        for record in self:
            record.github_discovery_observed_at = GITHUB_DISCOVERY_OBSERVED_AT
            record.github_discovery_method = GITHUB_DISCOVERY_METHOD
            record.github_discovery_owner_scope = GITHUB_DISCOVERY_OWNER_SCOPE
            record.github_discovery_auth_account = GITHUB_DISCOVERY_AUTH_ACCOUNT
            record.github_discovery_visible_repo_counts = GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS
            record.direct_mcp_repo_probe_results = GITHUB_DISCOVERY_DIRECT_MCP_PROBES
            record.github_code_search_summary = GITHUB_DISCOVERY_CODE_SEARCH_SUMMARY
            record.private_app_tree_path_count = PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT
            record.private_app_mcp_code_hit_count = PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT

    @api.depends("name", "exact_mcp_repo_url")
    def _compute_platform_max_reference(self):
        for record in self:
            record.platform_max_reference_repo_url = PRIVATE_PLATFORM_MAX_REPO_URL
            record.platform_max_reference_ref = PRIVATE_PLATFORM_MAX_REF
            record.platform_max_reference_paths = PRIVATE_PLATFORM_MAX_PATHS
            record.platform_max_observed_role = PRIVATE_PLATFORM_MAX_OBSERVED_ROLE
            record.platform_max_tree_path_count = PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT
            record.platform_max_integration_product_path_count = PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT
            record.platform_max_mcp_path_count = PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT
            record.platform_max_hayhashvapah_path_count = PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT
            record.platform_max_review_status = "metadata_review_only"

    @api.constrains("mode", "credentials_policy", "certificate_policy", "api_adapter_contract_status")
    def _check_fail_closed_policy(self):
        for record in self:
            if record.mode not in ("disabled", "dry_run"):
                raise ValidationError(_("HayHashvapah MCP production mode is not available yet."))
            if record.credentials_policy != "not_stored":
                raise ValidationError(_("Odoo must not store HayHashvapah/Tax Service credentials yet."))
            if record.certificate_policy != "not_stored":
                raise ValidationError(_("Odoo must not store private keys or certificates yet."))
            if record.api_adapter_contract_status == "approved_for_dry_run" and record.mode != "dry_run":
                raise ValidationError(_("API adapter dry-run approval requires dry-run payload-only mode."))

    @api.model
    def action_refresh_seed_github_discovery(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled", raise_if_not_found=False)
        if profile:
            profile._compute_private_app_source()
            profile._compute_github_discovery()
            profile._compute_platform_max_reference()
        candidate = self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate", raise_if_not_found=False)
        if candidate:
            candidate.write({
                "entrypoint_paths": PRIVATE_HAYHASHVAPAH_APP_PATHS,
                "observed_role": PRIVATE_HAYHASHVAPAH_APP_OBSERVED_ROLE,
            })
            candidate._compute_runtime_entrypoints()
            candidate._compute_github_discovery()
            candidate._compute_platform_max_reference()
        return True

    def action_open_private_github_discovery_queue(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah Private GitHub Discovery"),
            "res_model": "l10n_am.einvoice.private.github.discovery.queue",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
            "target": "current",
        }

    def action_open_taxservice_endpoint_discovery_queue(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("TaxService Endpoint Discovery"),
            "res_model": "l10n_am.einvoice.taxservice.endpoint.discovery.queue",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
            "target": "current",
        }

    def _adapter_candidate(self):
        candidate = self.env.ref(
            "l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate",
            raise_if_not_found=False,
        )
        if not candidate:
            raise UserError(_("No HayHashvapah API adapter candidate is available."))
        return candidate

    def action_open_api_adapter_candidate(self):
        self.ensure_one()
        candidate = self._adapter_candidate()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Candidate"),
            "res_model": "l10n_am.einvoice.api.adapter.candidate",
            "res_id": candidate.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_api_endpoint_contracts(self):
        self.ensure_one()
        candidate = self._adapter_candidate()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Endpoint Contracts"),
            "res_model": "l10n_am.einvoice.api.endpoint.contract",
            "view_mode": "list,form",
            "domain": [("candidate_id", "=", candidate.id)],
            "context": {"default_candidate_id": candidate.id},
            "target": "current",
        }

    def action_open_mcp_tool_contracts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Tool Contracts"),
            "res_model": "l10n_am.einvoice.mcp.tool.contract",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_api_dry_run_reviews(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Dry-Run Reviews"),
            "res_model": "l10n_am.einvoice.api.dry.run.review",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
            "target": "current",
        }

    def action_open_api_adapter_contract_reviews(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Contract Reviews"),
            "res_model": "l10n_am.einvoice.api.adapter.contract.review",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.id)],
            "target": "current",
        }


class ArmeniaEInvoiceAPIAdapterCandidate(models.Model):
    _name = "l10n_am.einvoice.api.adapter.candidate"
    _description = "Armenia HayHashvapah API Adapter Candidate"
    _order = "sequence, name, id"

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    adapter_kind = fields.Selection(
        [
            ("hayhashvapah_max_api", "HayHashvapah MAX API"),
        ],
        default="hayhashvapah_max_api",
        required=True,
    )
    repo_url = fields.Char(required=True)
    repo_ref = fields.Char(required=True)
    default_branch = fields.Char(default=PRIVATE_HAYHASHVAPAH_APP_BRANCH, required=True)
    head_sha = fields.Char(required=True)
    entrypoint_paths = fields.Text(required=True)
    observed_role = fields.Text(required=True)
    contains_mcp_server_entrypoint = fields.Boolean(default=False, readonly=True)
    runtime_framework = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
        help="Runtime framework observed in the pinned private app metadata. This does not run the app.",
    )
    package_name = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    package_manifest_path = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    server_entrypoint_path = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    app_factory_path = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    openapi_docs_route = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    local_docs_url = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
        help="Local URL advertised by the private app README. Odoo does not fetch it.",
    )
    dev_command = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    start_command = fields.Char(
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
    )
    runtime_review_status = fields.Selection(
        [
            ("metadata_review_only", "Metadata review only"),
        ],
        compute="_compute_runtime_entrypoints",
        store=True,
        readonly=True,
        default=PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS,
        help="Runtime entrypoints are recorded for adapter review only; Odoo never starts the app.",
    )
    github_discovery_observed_at = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_method = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_owner_scope = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_auth_account = fields.Char(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_discovery_visible_repo_counts = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    direct_mcp_repo_probe_results = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    github_code_search_summary = fields.Text(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    tree_path_count = fields.Integer(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    mcp_code_hit_count = fields.Integer(
        compute="_compute_github_discovery",
        store=True,
        readonly=True,
    )
    connector_vault_reference_repo_url = fields.Char(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
        help="Private integration-vault reference repository used only for adapter configuration review.",
    )
    connector_vault_reference_ref = fields.Char(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_reference_paths = fields.Text(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_observed_role = fields.Text(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_tree_path_count = fields.Integer(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_mcp_path_count = fields.Integer(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_integration_path_count = fields.Integer(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_tax_invoice_path_count = fields.Integer(
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
    )
    connector_vault_review_status = fields.Selection(
        [
            ("metadata_review_only", "Metadata review only"),
        ],
        compute="_compute_connector_vault_reference",
        store=True,
        readonly=True,
        default="metadata_review_only",
    )
    platform_max_reference_repo_url = fields.Char(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_reference_ref = fields.Char(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_reference_paths = fields.Text(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_observed_role = fields.Text(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_tree_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_integration_product_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_mcp_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_hayhashvapah_path_count = fields.Integer(
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
    )
    platform_max_review_status = fields.Selection(
        [
            ("metadata_review_only", "Metadata review only"),
        ],
        compute="_compute_platform_max_reference",
        store=True,
        readonly=True,
        default="metadata_review_only",
    )
    adapter_status = fields.Selection(
        [
            ("blocked_pending_contract", "Blocked pending adapter contract"),
            ("contract_review", "Adapter contract review"),
            ("approved_for_dry_run", "Approved for dry-run only"),
        ],
        default="blocked_pending_contract",
        required=True,
    )
    proposed_transport = fields.Selection(
        [
            ("http_api", "HTTP/API"),
            ("mcp", "MCP"),
            ("blocked", "Blocked"),
        ],
        default="http_api",
        required=True,
    )
    dry_run_payload_only = fields.Boolean(default=True, readonly=True)
    requires_owner_approval = fields.Boolean(default=True, readonly=True)
    requires_tool_contract_review = fields.Boolean(default=True, readonly=True)
    requires_credential_policy = fields.Boolean(default=True, readonly=True)
    requires_taxservice_sandbox_approval = fields.Boolean(default=True, readonly=True)
    requires_src_schema_mapping = fields.Boolean(default=True, readonly=True)
    calls_enabled = fields.Boolean(default=False)
    connects_to_taxservice = fields.Boolean(default=False)
    reads_credentials = fields.Boolean(default=False)
    stores_credentials = fields.Boolean(default=False)
    stores_private_keys = fields.Boolean(default=False)
    signs_einvoices = fields.Boolean(default=False)
    submits_einvoices = fields.Boolean(default=False)
    posts_journals = fields.Boolean(default=False)
    creates_odoo_records = fields.Boolean(default=False)
    endpoint_contract_ids = fields.One2many(
        "l10n_am.einvoice.api.endpoint.contract",
        "candidate_id",
        string="Endpoint Contracts",
        readonly=True,
    )
    endpoint_contract_count = fields.Integer(
        compute="_compute_endpoint_contract_count",
        store=True,
        readonly=True,
    )
    notes = fields.Text()

    @api.depends("endpoint_contract_ids")
    def _compute_endpoint_contract_count(self):
        for record in self:
            record.endpoint_contract_count = len(record.endpoint_contract_ids)

    def action_open_endpoint_contracts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Endpoint Contracts"),
            "res_model": "l10n_am.einvoice.api.endpoint.contract",
            "view_mode": "list,form",
            "domain": [("candidate_id", "=", self.id)],
            "context": {"default_candidate_id": self.id},
            "target": "current",
        }

    @api.depends("repo_url", "repo_ref")
    def _compute_runtime_entrypoints(self):
        for record in self:
            record.runtime_framework = PRIVATE_HAYHASHVAPAH_APP_RUNTIME_FRAMEWORK
            record.package_name = PRIVATE_HAYHASHVAPAH_APP_PACKAGE_NAME
            record.package_manifest_path = PRIVATE_HAYHASHVAPAH_APP_PACKAGE_MANIFEST_PATH
            record.server_entrypoint_path = PRIVATE_HAYHASHVAPAH_APP_SERVER_ENTRYPOINT_PATH
            record.app_factory_path = PRIVATE_HAYHASHVAPAH_APP_APP_FACTORY_PATH
            record.openapi_docs_route = PRIVATE_HAYHASHVAPAH_APP_OPENAPI_DOCS_ROUTE
            record.local_docs_url = PRIVATE_HAYHASHVAPAH_APP_LOCAL_DOCS_URL
            record.dev_command = PRIVATE_HAYHASHVAPAH_APP_DEV_COMMAND
            record.start_command = PRIVATE_HAYHASHVAPAH_APP_START_COMMAND
            record.runtime_review_status = PRIVATE_HAYHASHVAPAH_APP_RUNTIME_REVIEW_STATUS

    @api.depends("repo_url", "repo_ref")
    def _compute_github_discovery(self):
        for record in self:
            record.github_discovery_observed_at = GITHUB_DISCOVERY_OBSERVED_AT
            record.github_discovery_method = GITHUB_DISCOVERY_METHOD
            record.github_discovery_owner_scope = GITHUB_DISCOVERY_OWNER_SCOPE
            record.github_discovery_auth_account = GITHUB_DISCOVERY_AUTH_ACCOUNT
            record.github_discovery_visible_repo_counts = GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS
            record.direct_mcp_repo_probe_results = GITHUB_DISCOVERY_DIRECT_MCP_PROBES
            record.github_code_search_summary = GITHUB_DISCOVERY_CODE_SEARCH_SUMMARY
            record.tree_path_count = PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT
            record.mcp_code_hit_count = PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT

    @api.depends("repo_url", "repo_ref")
    def _compute_connector_vault_reference(self):
        for record in self:
            record.connector_vault_reference_repo_url = CONNECTOR_VAULT_REFERENCE_REPO_URL
            record.connector_vault_reference_ref = CONNECTOR_VAULT_REFERENCE_REF
            record.connector_vault_reference_paths = CONNECTOR_VAULT_REFERENCE_PATHS
            record.connector_vault_observed_role = CONNECTOR_VAULT_OBSERVED_ROLE
            record.connector_vault_tree_path_count = CONNECTOR_VAULT_TREE_PATH_COUNT
            record.connector_vault_mcp_path_count = CONNECTOR_VAULT_MCP_PATH_COUNT
            record.connector_vault_integration_path_count = CONNECTOR_VAULT_INTEGRATION_PATH_COUNT
            record.connector_vault_tax_invoice_path_count = CONNECTOR_VAULT_TAX_INVOICE_PATH_COUNT
            record.connector_vault_review_status = "metadata_review_only"

    @api.depends("repo_url", "repo_ref")
    def _compute_platform_max_reference(self):
        for record in self:
            record.platform_max_reference_repo_url = PRIVATE_PLATFORM_MAX_REPO_URL
            record.platform_max_reference_ref = PRIVATE_PLATFORM_MAX_REF
            record.platform_max_reference_paths = PRIVATE_PLATFORM_MAX_PATHS
            record.platform_max_observed_role = PRIVATE_PLATFORM_MAX_OBSERVED_ROLE
            record.platform_max_tree_path_count = PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT
            record.platform_max_integration_product_path_count = PRIVATE_PLATFORM_MAX_INTEGRATION_PRODUCT_PATH_COUNT
            record.platform_max_mcp_path_count = PRIVATE_PLATFORM_MAX_MCP_PATH_COUNT
            record.platform_max_hayhashvapah_path_count = PRIVATE_PLATFORM_MAX_HAYHASHVAPAH_PATH_COUNT
            record.platform_max_review_status = "metadata_review_only"

    @api.constrains(
        "calls_enabled",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "adapter_status",
        "proposed_transport",
        "tree_path_count",
        "mcp_code_hit_count",
        "connector_vault_tree_path_count",
        "connector_vault_mcp_path_count",
        "connector_vault_integration_path_count",
        "connector_vault_tax_invoice_path_count",
    )
    def _check_adapter_candidate_is_no_call(self):
        for record in self:
            unsafe = [
                record.calls_enabled,
                record.connects_to_taxservice,
                record.reads_credentials,
                record.stores_credentials,
                record.stores_private_keys,
                record.signs_einvoices,
                record.submits_einvoices,
                record.posts_journals,
                record.creates_odoo_records,
            ]
            if any(unsafe):
                raise ValidationError(_("HayHashvapah API adapter candidates are review-only and must not enable calls or side effects."))
            if record.proposed_transport == "mcp" and not record.contains_mcp_server_entrypoint:
                raise ValidationError(_("Do not classify the private HayHashvapah MAX app as MCP until a server entrypoint is identified."))
            if record.adapter_status == "approved_for_dry_run" and record.proposed_transport != "http_api":
                raise ValidationError(_("Dry-run approval is only modeled for the reviewed HTTP/API adapter candidate."))
            counters = (
                record.tree_path_count,
                record.mcp_code_hit_count,
                record.connector_vault_tree_path_count,
                record.connector_vault_mcp_path_count,
                record.connector_vault_integration_path_count,
                record.connector_vault_tax_invoice_path_count,
            )
            if any(counter < 0 for counter in counters):
                raise ValidationError(_("GitHub discovery counters must not be negative."))


class ArmeniaEInvoiceAPIEndpointContract(models.Model):
    _name = "l10n_am.einvoice.api.endpoint.contract"
    _description = "Armenia HayHashvapah API Endpoint Contract"
    _order = "sequence, route_path, http_method, id"

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    candidate_id = fields.Many2one(
        "l10n_am.einvoice.api.adapter.candidate",
        required=True,
        ondelete="restrict",
    )
    source_path = fields.Char(required=True)
    source_line_hint = fields.Char(required=True)
    http_method = fields.Selection(
        [
            ("GET", "GET"),
            ("POST", "POST"),
            ("PATCH", "PATCH"),
            ("DELETE", "DELETE"),
        ],
        required=True,
    )
    route_path = fields.Char(required=True, index=True)
    endpoint_role = fields.Selection(
        [
            ("health_check", "Health check"),
            ("openapi_docs", "OpenAPI docs"),
            ("invoice_read", "Invoice read"),
            ("invoice_state_change", "Invoice state change"),
            ("invoice_export", "Invoice export"),
            ("tax_reference", "Tax reference"),
            ("tax_write", "Tax write"),
            ("report_read", "Report read"),
            ("credential_admin", "Credential admin"),
        ],
        required=True,
    )
    odoo_adapter_use = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("candidate_dry_run_reference", "Candidate dry-run reference"),
            ("future_read_only_review", "Future read-only review"),
            ("blocked_state_change", "Blocked state change"),
            ("blocked_secret_flow", "Blocked secret flow"),
        ],
        default="metadata_only",
        required=True,
    )
    review_status = fields.Selection(
        [
            ("observed_only", "Observed only"),
            ("contract_review_required", "Contract review required"),
            ("blocked_unsafe_for_odoo", "Blocked unsafe for Odoo"),
            ("approved_for_metadata_only", "Approved for metadata only"),
        ],
        default="observed_only",
        required=True,
    )
    required_scope = fields.Char(
        help="Observed private-app permission scope, if the route declares one.",
    )
    request_policy = fields.Selection(
        [
            ("no_payload", "No payload"),
            ("metadata_only", "Metadata only"),
            ("draft_payload_only", "Draft payload only"),
            ("external_state_change_blocked", "External state change blocked"),
            ("credential_secret_generation_blocked", "Credential secret generation blocked"),
        ],
        default="metadata_only",
        required=True,
    )
    response_policy = fields.Selection(
        [
            ("hash_and_counts_only", "Hash/count metadata only"),
            ("no_body_storage", "No body storage"),
            ("external_state_response_forbidden", "External state response forbidden"),
            ("secret_response_forbidden", "Secret response forbidden"),
        ],
        default="no_body_storage",
        required=True,
    )
    observed_external_effect = fields.Selection(
        [
            ("none", "None observed"),
            ("external_read", "External read"),
            ("external_export", "External export"),
            ("external_state_change", "External state change"),
            ("external_financial_mutation", "External financial mutation"),
            ("secret_material_return", "Secret material return"),
        ],
        default="none",
        required=True,
    )
    safe_for_metadata_review = fields.Boolean(default=True, readonly=True)
    safe_for_dry_run_prepare = fields.Boolean(default=False, readonly=True)
    calls_enabled = fields.Boolean(default=False, readonly=True)
    connects_to_private_api = fields.Boolean(default=False, readonly=True)
    connects_to_taxservice = fields.Boolean(default=False, readonly=True)
    reads_credentials = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    signs_einvoices = fields.Boolean(default=False, readonly=True)
    submits_einvoices = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    creates_odoo_records = fields.Boolean(default=False, readonly=True)
    mutates_accounting_records = fields.Boolean(default=False, readonly=True)
    notes = fields.Text()

    _endpoint_unique = models.Constraint(
        "UNIQUE(candidate_id, http_method, route_path)",
        "Each HayHashvapah API endpoint contract must be unique per adapter candidate.",
    )

    def action_open_candidate(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Candidate"),
            "res_model": "l10n_am.einvoice.api.adapter.candidate",
            "res_id": self.candidate_id.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.constrains(
        "route_path",
        "calls_enabled",
        "connects_to_private_api",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "mutates_accounting_records",
        "safe_for_metadata_review",
        "safe_for_dry_run_prepare",
        "odoo_adapter_use",
        "review_status",
        "observed_external_effect",
    )
    def _check_endpoint_contract_is_no_call(self):
        for record in self:
            if not (record.route_path or "").startswith("/"):
                raise ValidationError(_("HayHashvapah API endpoint routes must start with '/'."))
            unsafe = [
                record.calls_enabled,
                record.connects_to_private_api,
                record.connects_to_taxservice,
                record.reads_credentials,
                record.stores_credentials,
                record.stores_private_keys,
                record.signs_einvoices,
                record.submits_einvoices,
                record.posts_journals,
                record.creates_odoo_records,
                record.mutates_accounting_records,
            ]
            if any(unsafe):
                raise ValidationError(_("HayHashvapah API endpoint contracts are no-call metadata only."))
            if not record.safe_for_metadata_review:
                raise ValidationError(_("Endpoint contracts must stay safe for metadata review."))
            if (
                record.safe_for_dry_run_prepare
                and record.observed_external_effect not in ("none", "external_read")
            ):
                raise ValidationError(_("Dry-run preparation cannot target state-changing API endpoints."))
            if record.odoo_adapter_use in ("blocked_state_change", "blocked_secret_flow"):
                if record.review_status != "blocked_unsafe_for_odoo":
                    raise ValidationError(_("Blocked endpoint contracts must keep blocked review status."))


class ArmeniaEInvoiceAPIDryRunReview(models.Model):
    _name = "l10n_am.einvoice.api.dry.run.review"
    _description = "Armenia HayHashvapah API Dry-Run Review"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="HayHashvapah API dry-run review")
    request_id = fields.Many2one(
        "l10n_am.einvoice.mcp.request",
        required=True,
        ondelete="restrict",
    )
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        related="request_id.profile_id",
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="request_id.company_id",
        store=True,
        readonly=True,
    )
    candidate_id = fields.Many2one(
        "l10n_am.einvoice.api.adapter.candidate",
        required=True,
        default=lambda self: self._default_candidate(),
        ondelete="restrict",
    )
    endpoint_contract_ids = fields.Many2many(
        "l10n_am.einvoice.api.endpoint.contract",
        "l10n_am_einvoice_api_dry_run_endpoint_rel",
        "review_id",
        "endpoint_id",
        string="Endpoint Contracts",
        default=lambda self: self._default_endpoint_contracts(),
    )
    payload_schema = fields.Char(default=PAYLOAD_SCHEMA, required=True, readonly=True)
    payload_checksum = fields.Char(
        related="request_id.payload_checksum",
        store=True,
        readonly=True,
    )
    request_state = fields.Selection(
        related="request_id.state",
        store=True,
        readonly=True,
    )
    endpoint_contract_count = fields.Integer(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    safe_endpoint_count = fields.Integer(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    non_dry_run_endpoint_count = fields.Integer(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    blocked_endpoint_count = fields.Integer(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    wrong_candidate_endpoint_count = fields.Integer(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    review_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready_for_contract_review", "Ready for contract review"),
            ("blocked_missing_payload", "Blocked: missing prepared payload"),
            ("blocked_missing_endpoint", "Blocked: missing endpoint contracts"),
            ("blocked_wrong_candidate", "Blocked: endpoint candidate mismatch"),
            ("blocked_unsafe_endpoint", "Blocked: unsafe endpoint"),
            ("blocked_external_call", "Blocked: external call attempted"),
        ],
        compute="_compute_review_status",
        store=True,
        readonly=True,
        default="draft",
    )
    ready_for_adapter_contract_review = fields.Boolean(
        compute="_compute_review_status",
        store=True,
        readonly=True,
    )
    next_action_code = fields.Selection(
        [
            ("prepare_local_payload", "Prepare local payload"),
            ("select_safe_endpoint_contracts", "Select safe endpoint contracts"),
            ("review_endpoint_candidate_mismatch", "Review endpoint candidate mismatch"),
            ("remove_blocked_endpoint", "Remove blocked endpoint"),
            ("external_call_blocked", "External call blocked"),
            ("review_api_adapter_contract", "Review API adapter contract"),
        ],
        compute="_compute_review_status",
        store=True,
        readonly=True,
        default="prepare_local_payload",
    )
    payload_stored = fields.Boolean(default=False, readonly=True)
    response_body_stored = fields.Boolean(default=False, readonly=True)
    calls_private_api = fields.Boolean(default=False, readonly=True)
    calls_mcp = fields.Boolean(default=False, readonly=True)
    connects_to_taxservice = fields.Boolean(default=False, readonly=True)
    reads_credentials = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    signs_einvoices = fields.Boolean(default=False, readonly=True)
    submits_einvoices = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    creates_odoo_records = fields.Boolean(default=False, readonly=True)
    mutates_accounting_records = fields.Boolean(default=False, readonly=True)
    stores_response_body = fields.Boolean(default=False, readonly=True)
    notes = fields.Text()

    @api.model
    def _default_candidate(self):
        return self.env.ref(
            "l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate",
            raise_if_not_found=False,
        )

    @api.model
    def _default_endpoint_contracts(self):
        candidate = self._default_candidate()
        if not candidate:
            return False
        endpoints = self.env["l10n_am.einvoice.api.endpoint.contract"].search([
            ("candidate_id", "=", candidate.id),
            ("safe_for_dry_run_prepare", "=", True),
            ("odoo_adapter_use", "not in", ("blocked_state_change", "blocked_secret_flow")),
            ("review_status", "!=", "blocked_unsafe_for_odoo"),
            ("active", "=", True),
        ])
        return [(6, 0, endpoints.ids)]

    def action_open_request(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Request"),
            "res_model": "l10n_am.einvoice.mcp.request",
            "res_id": self.request_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_candidate(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Candidate"),
            "res_model": "l10n_am.einvoice.api.adapter.candidate",
            "res_id": self.candidate_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_endpoint_contracts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Endpoint Contracts"),
            "res_model": "l10n_am.einvoice.api.endpoint.contract",
            "view_mode": "list,form",
            "domain": [("id", "in", self.endpoint_contract_ids.ids)],
            "target": "current",
        }

    def action_create_api_adapter_contract_review(self):
        self.ensure_one()
        if not self.ready_for_adapter_contract_review:
            raise UserError(_("Create the API adapter contract review only after the dry-run review is ready."))
        review = self.env["l10n_am.einvoice.api.adapter.contract.review"].create({
            "name": _("HayHashvapah API adapter contract review for %s") % self.display_name,
            "dry_run_review_id": self.id,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Contract Review"),
            "res_model": "l10n_am.einvoice.api.adapter.contract.review",
            "res_id": review.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.depends(
        "request_id.state",
        "request_id.payload_checksum",
        "candidate_id",
        "endpoint_contract_ids",
        "endpoint_contract_ids.candidate_id",
        "endpoint_contract_ids.safe_for_dry_run_prepare",
        "endpoint_contract_ids.odoo_adapter_use",
        "endpoint_contract_ids.review_status",
        "endpoint_contract_ids.observed_external_effect",
        "endpoint_contract_ids.calls_enabled",
        "endpoint_contract_ids.connects_to_private_api",
        "endpoint_contract_ids.connects_to_taxservice",
        "endpoint_contract_ids.reads_credentials",
        "endpoint_contract_ids.stores_credentials",
        "endpoint_contract_ids.stores_private_keys",
        "endpoint_contract_ids.signs_einvoices",
        "endpoint_contract_ids.submits_einvoices",
        "endpoint_contract_ids.posts_journals",
        "endpoint_contract_ids.creates_odoo_records",
        "endpoint_contract_ids.mutates_accounting_records",
        "payload_stored",
        "response_body_stored",
        "calls_private_api",
        "calls_mcp",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "mutates_accounting_records",
        "stores_response_body",
    )
    def _compute_review_status(self):
        for record in self:
            endpoints = record.endpoint_contract_ids
            wrong_candidate = endpoints.filtered(
                lambda endpoint: endpoint.candidate_id != record.candidate_id
            )
            blocked = endpoints.filtered(
                lambda endpoint: endpoint.odoo_adapter_use in ("blocked_state_change", "blocked_secret_flow")
                or endpoint.review_status == "blocked_unsafe_for_odoo"
            )
            non_dry_run = endpoints.filtered(lambda endpoint: not endpoint.safe_for_dry_run_prepare)
            safe = endpoints - wrong_candidate - blocked - non_dry_run
            unsafe_endpoint = endpoints.filtered(record._endpoint_has_unsafe_effect)
            unsafe_review = record._has_external_call_flags()

            record.endpoint_contract_count = len(endpoints)
            record.safe_endpoint_count = len(safe)
            record.non_dry_run_endpoint_count = len(non_dry_run)
            record.blocked_endpoint_count = len(blocked)
            record.wrong_candidate_endpoint_count = len(wrong_candidate)
            record.ready_for_adapter_contract_review = False

            if unsafe_review:
                record.review_status = "blocked_external_call"
                record.next_action_code = "external_call_blocked"
            elif record.request_id.state != "prepared" or not record.request_id.payload_checksum:
                record.review_status = "blocked_missing_payload"
                record.next_action_code = "prepare_local_payload"
            elif not endpoints:
                record.review_status = "blocked_missing_endpoint"
                record.next_action_code = "select_safe_endpoint_contracts"
            elif wrong_candidate:
                record.review_status = "blocked_wrong_candidate"
                record.next_action_code = "review_endpoint_candidate_mismatch"
            elif blocked or non_dry_run or unsafe_endpoint:
                record.review_status = "blocked_unsafe_endpoint"
                record.next_action_code = "remove_blocked_endpoint"
            else:
                record.review_status = "ready_for_contract_review"
                record.ready_for_adapter_contract_review = True
                record.next_action_code = "review_api_adapter_contract"

    def _endpoint_has_unsafe_effect(self, endpoint):
        return (
            endpoint.calls_enabled
            or endpoint.connects_to_private_api
            or endpoint.connects_to_taxservice
            or endpoint.reads_credentials
            or endpoint.stores_credentials
            or endpoint.stores_private_keys
            or endpoint.signs_einvoices
            or endpoint.submits_einvoices
            or endpoint.posts_journals
            or endpoint.creates_odoo_records
            or endpoint.mutates_accounting_records
            or endpoint.observed_external_effect not in ("none", "external_read")
        )

    def _has_external_call_flags(self):
        self.ensure_one()
        return any((
            self.payload_stored,
            self.response_body_stored,
            self.calls_private_api,
            self.calls_mcp,
            self.connects_to_taxservice,
            self.reads_credentials,
            self.stores_credentials,
            self.stores_private_keys,
            self.signs_einvoices,
            self.submits_einvoices,
            self.posts_journals,
            self.creates_odoo_records,
            self.mutates_accounting_records,
            self.stores_response_body,
        ))

    @api.constrains(
        "candidate_id",
        "endpoint_contract_ids",
        "payload_schema",
        "payload_stored",
        "response_body_stored",
        "calls_private_api",
        "calls_mcp",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "mutates_accounting_records",
        "stores_response_body",
    )
    def _check_api_dry_run_review_is_no_call(self):
        for record in self:
            if record.payload_schema != PAYLOAD_SCHEMA:
                raise ValidationError(_("HayHashvapah API dry-run reviews must keep the local Odoo payload schema."))
            if record._has_external_call_flags():
                raise ValidationError(_("HayHashvapah API dry-run reviews cannot store payloads, response bodies, secrets, or enable calls."))
            for endpoint in record.endpoint_contract_ids:
                if endpoint.candidate_id != record.candidate_id:
                    raise ValidationError(_("Dry-run endpoint contracts must belong to the selected API adapter candidate."))
                if not endpoint.safe_for_dry_run_prepare:
                    raise ValidationError(_("Only endpoints marked safe for dry-run preparation can be selected."))
                if endpoint.odoo_adapter_use in ("blocked_state_change", "blocked_secret_flow"):
                    raise ValidationError(_("Blocked state-changing or secret-generating endpoints cannot be selected."))
                if endpoint.review_status == "blocked_unsafe_for_odoo":
                    raise ValidationError(_("Blocked endpoint contracts cannot be selected for dry-run review."))
                if record._endpoint_has_unsafe_effect(endpoint):
                    raise ValidationError(_("Dry-run review endpoints must not have external effects or unsafe runtime flags."))


class ArmeniaEInvoiceAPIAdapterContractReview(models.Model):
    _name = "l10n_am.einvoice.api.adapter.contract.review"
    _description = "Armenia HayHashvapah API Adapter Contract Review"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="HayHashvapah API adapter contract review")
    dry_run_review_id = fields.Many2one(
        "l10n_am.einvoice.api.dry.run.review",
        required=True,
        ondelete="restrict",
    )
    request_id = fields.Many2one(
        "l10n_am.einvoice.mcp.request",
        related="dry_run_review_id.request_id",
        store=True,
        readonly=True,
    )
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        related="dry_run_review_id.profile_id",
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="dry_run_review_id.company_id",
        store=True,
        readonly=True,
    )
    candidate_id = fields.Many2one(
        "l10n_am.einvoice.api.adapter.candidate",
        related="dry_run_review_id.candidate_id",
        store=True,
        readonly=True,
    )
    request_state = fields.Selection(
        related="dry_run_review_id.request_state",
        store=True,
        readonly=True,
    )
    dry_run_review_status = fields.Selection(
        string="Dry-Run Review Status",
        related="dry_run_review_id.review_status",
        store=True,
        readonly=True,
    )
    dry_run_ready = fields.Boolean(
        related="dry_run_review_id.ready_for_adapter_contract_review",
        store=True,
        readonly=True,
    )
    payload_schema = fields.Char(
        related="dry_run_review_id.payload_schema",
        store=True,
        readonly=True,
    )
    payload_checksum = fields.Char(
        related="dry_run_review_id.payload_checksum",
        store=True,
        readonly=True,
    )
    endpoint_contract_count = fields.Integer(
        related="dry_run_review_id.endpoint_contract_count",
        store=True,
        readonly=True,
    )
    safe_endpoint_count = fields.Integer(
        related="dry_run_review_id.safe_endpoint_count",
        store=True,
        readonly=True,
    )
    blocked_endpoint_count = fields.Integer(
        related="dry_run_review_id.blocked_endpoint_count",
        store=True,
        readonly=True,
    )
    non_dry_run_endpoint_count = fields.Integer(
        related="dry_run_review_id.non_dry_run_endpoint_count",
        store=True,
        readonly=True,
    )
    wrong_candidate_endpoint_count = fields.Integer(
        related="dry_run_review_id.wrong_candidate_endpoint_count",
        store=True,
        readonly=True,
    )
    adapter_repo_url = fields.Char(
        related="candidate_id.repo_url",
        store=True,
        readonly=True,
    )
    adapter_repo_ref = fields.Char(
        related="candidate_id.repo_ref",
        store=True,
        readonly=True,
    )
    adapter_default_branch = fields.Char(
        related="candidate_id.default_branch",
        store=True,
        readonly=True,
    )
    adapter_head_sha = fields.Char(
        related="candidate_id.head_sha",
        store=True,
        readonly=True,
    )
    adapter_entrypoint_paths = fields.Text(
        related="candidate_id.entrypoint_paths",
        store=True,
        readonly=True,
    )
    adapter_observed_role = fields.Text(
        related="candidate_id.observed_role",
        store=True,
        readonly=True,
    )
    adapter_contains_mcp_server_entrypoint = fields.Boolean(
        related="candidate_id.contains_mcp_server_entrypoint",
        store=True,
        readonly=True,
    )
    suite_app_repo_url = fields.Char(
        default=PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL,
        required=True,
        readonly=True,
    )
    suite_app_repo_ref = fields.Char(
        default=PRIVATE_HAYHASHVAPAH_SUITE_APP_REF,
        required=True,
        readonly=True,
    )
    suite_app_path = fields.Char(
        default=PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH,
        required=True,
        readonly=True,
    )
    suite_app_tree_path_count = fields.Integer(
        default=PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT,
        readonly=True,
    )
    suite_hayhashvapah_path_count = fields.Integer(
        default=PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT,
        readonly=True,
    )
    connector_vault_reference_repo_url = fields.Char(
        related="candidate_id.connector_vault_reference_repo_url",
        store=True,
        readonly=True,
    )
    connector_vault_reference_ref = fields.Char(
        related="candidate_id.connector_vault_reference_ref",
        store=True,
        readonly=True,
    )
    connector_vault_reference_paths = fields.Text(
        related="candidate_id.connector_vault_reference_paths",
        store=True,
        readonly=True,
    )
    connector_vault_observed_role = fields.Text(
        related="candidate_id.connector_vault_observed_role",
        store=True,
        readonly=True,
    )
    connector_vault_tree_path_count = fields.Integer(
        related="candidate_id.connector_vault_tree_path_count",
        store=True,
        readonly=True,
    )
    connector_vault_mcp_path_count = fields.Integer(
        related="candidate_id.connector_vault_mcp_path_count",
        store=True,
        readonly=True,
    )
    connector_vault_integration_path_count = fields.Integer(
        related="candidate_id.connector_vault_integration_path_count",
        store=True,
        readonly=True,
    )
    connector_vault_tax_invoice_path_count = fields.Integer(
        related="candidate_id.connector_vault_tax_invoice_path_count",
        store=True,
        readonly=True,
    )
    connector_vault_review_status = fields.Selection(
        related="candidate_id.connector_vault_review_status",
        store=True,
        readonly=True,
    )
    platform_max_reference_repo_url = fields.Char(
        related="candidate_id.platform_max_reference_repo_url",
        store=True,
        readonly=True,
    )
    platform_max_reference_ref = fields.Char(
        related="candidate_id.platform_max_reference_ref",
        store=True,
        readonly=True,
    )
    platform_max_reference_paths = fields.Text(
        related="candidate_id.platform_max_reference_paths",
        store=True,
        readonly=True,
    )
    platform_max_observed_role = fields.Text(
        related="candidate_id.platform_max_observed_role",
        store=True,
        readonly=True,
    )
    platform_max_tree_path_count = fields.Integer(
        related="candidate_id.platform_max_tree_path_count",
        store=True,
        readonly=True,
    )
    platform_max_integration_product_path_count = fields.Integer(
        related="candidate_id.platform_max_integration_product_path_count",
        store=True,
        readonly=True,
    )
    platform_max_mcp_path_count = fields.Integer(
        related="candidate_id.platform_max_mcp_path_count",
        store=True,
        readonly=True,
    )
    platform_max_hayhashvapah_path_count = fields.Integer(
        related="candidate_id.platform_max_hayhashvapah_path_count",
        store=True,
        readonly=True,
    )
    platform_max_review_status = fields.Selection(
        related="candidate_id.platform_max_review_status",
        store=True,
        readonly=True,
    )
    owner_answer_packet_ref = fields.Char(
        default="odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json",
        required=True,
        help="Review evidence reference only. Answer bodies, secrets, and credentials are not stored here.",
    )
    source_evidence_summary = fields.Text(
        default=lambda self: self._default_source_evidence_summary(),
        required=True,
    )
    contract_checksum = fields.Char(
        compute="_compute_contract_review_status",
        store=True,
        readonly=True,
    )
    review_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready_for_owner_review", "Ready for owner/API contract review"),
            ("blocked_missing_dry_run", "Blocked: missing ready dry-run review"),
            ("blocked_missing_owner_reference", "Blocked: missing owner answer reference"),
            ("blocked_unsafe_contract", "Blocked: unsafe contract flags"),
        ],
        string="Contract Review Status",
        compute="_compute_contract_review_status",
        store=True,
        readonly=True,
        default="draft",
    )
    approval_status = fields.Selection(
        [
            ("blocked_pending_owner_review", "Blocked pending owner/API contract review"),
        ],
        compute="_compute_contract_review_status",
        store=True,
        readonly=True,
        default="blocked_pending_owner_review",
    )
    ready_for_owner_api_contract_review = fields.Boolean(
        compute="_compute_contract_review_status",
        store=True,
        readonly=True,
    )
    next_action_code = fields.Selection(
        [
            ("prepare_api_dry_run_review", "Prepare API dry-run review"),
            ("add_owner_reference", "Add owner answer reference"),
            ("restore_no_call_contract", "Restore no-call contract"),
            ("review_private_api_contract", "Review private API adapter contract"),
        ],
        compute="_compute_contract_review_status",
        store=True,
        readonly=True,
        default="prepare_api_dry_run_review",
    )
    payload_stored = fields.Boolean(default=False, readonly=True)
    response_body_stored = fields.Boolean(default=False, readonly=True)
    contract_body_stored = fields.Boolean(default=False, readonly=True)
    stores_response_body = fields.Boolean(default=False, readonly=True)
    calls_private_api = fields.Boolean(default=False, readonly=True)
    calls_mcp = fields.Boolean(default=False, readonly=True)
    starts_mcp_server = fields.Boolean(default=False, readonly=True)
    connects_to_taxservice = fields.Boolean(default=False, readonly=True)
    reads_credentials = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    signs_einvoices = fields.Boolean(default=False, readonly=True)
    submits_einvoices = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    creates_odoo_records = fields.Boolean(default=False, readonly=True)
    mutates_accounting_records = fields.Boolean(default=False, readonly=True)
    clears_owner_gates = fields.Boolean(default=False, readonly=True)
    files_tax_returns = fields.Boolean(default=False, readonly=True)
    connector_vault_config_review_only = fields.Boolean(default=True, readonly=True)
    connector_vault_oauth_registry_review_only = fields.Boolean(default=True, readonly=True)
    connector_vault_requires_owner_approval = fields.Boolean(default=True, readonly=True)
    connector_vault_external_secret_custody_required = fields.Boolean(default=True, readonly=True)
    connector_vault_reads_credentials = fields.Boolean(default=False, readonly=True)
    connector_vault_stores_credentials = fields.Boolean(default=False, readonly=True)
    connector_vault_stores_tokens = fields.Boolean(default=False, readonly=True)
    connector_vault_oauth_enabled = fields.Boolean(default=False, readonly=True)
    connector_vault_live_calls_enabled = fields.Boolean(default=False, readonly=True)
    connector_vault_mutates_provider_registry = fields.Boolean(default=False, readonly=True)
    notes = fields.Text()

    @api.model
    def _default_source_evidence_summary(self):
        return _(
            "Authenticated GitHub review evidence: direct private app "
            "%(direct)s; suite app %(suite)s at %(path)s; connector-vault "
            "reference %(vault)s; platform MAX reference %(platform)s. No "
            "explicit MCP server entrypoint was identified; this record is for "
            "owner/API adapter contract review only."
        ) % {
            "direct": PRIVATE_HAYHASHVAPAH_APP_REF,
            "suite": PRIVATE_HAYHASHVAPAH_SUITE_APP_REF,
            "path": PRIVATE_HAYHASHVAPAH_SUITE_APP_PATH,
            "vault": CONNECTOR_VAULT_REFERENCE_REF,
            "platform": PRIVATE_PLATFORM_MAX_REF,
        }

    def action_open_dry_run_review(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Dry-Run Review"),
            "res_model": "l10n_am.einvoice.api.dry.run.review",
            "res_id": self.dry_run_review_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_request(self):
        self.ensure_one()
        return self.dry_run_review_id.action_open_request()

    def action_open_candidate(self):
        self.ensure_one()
        return self.dry_run_review_id.action_open_candidate()

    def action_open_endpoint_contracts(self):
        self.ensure_one()
        return self.dry_run_review_id.action_open_endpoint_contracts()

    @api.depends(
        "dry_run_review_id.ready_for_adapter_contract_review",
        "dry_run_review_id.review_status",
        "dry_run_review_id.payload_checksum",
        "dry_run_review_id.endpoint_contract_ids",
        "dry_run_review_id.endpoint_contract_ids.http_method",
        "dry_run_review_id.endpoint_contract_ids.route_path",
        "dry_run_review_id.endpoint_contract_ids.odoo_adapter_use",
        "dry_run_review_id.endpoint_contract_ids.review_status",
        "candidate_id.repo_ref",
        "candidate_id.connector_vault_reference_ref",
        "candidate_id.connector_vault_reference_paths",
        "candidate_id.connector_vault_review_status",
        "candidate_id.platform_max_reference_ref",
        "candidate_id.platform_max_reference_paths",
        "candidate_id.platform_max_review_status",
        "owner_answer_packet_ref",
        "payload_stored",
        "response_body_stored",
        "contract_body_stored",
        "stores_response_body",
        "calls_private_api",
        "calls_mcp",
        "starts_mcp_server",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "mutates_accounting_records",
        "clears_owner_gates",
        "files_tax_returns",
        "connector_vault_reads_credentials",
        "connector_vault_stores_credentials",
        "connector_vault_stores_tokens",
        "connector_vault_oauth_enabled",
        "connector_vault_live_calls_enabled",
        "connector_vault_mutates_provider_registry",
    )
    def _compute_contract_review_status(self):
        for record in self:
            endpoint_contracts = record.dry_run_review_id.endpoint_contract_ids
            endpoint_payload = sorted(
                (
                    endpoint.http_method,
                    endpoint.route_path,
                    endpoint.odoo_adapter_use,
                    endpoint.review_status,
                )
                for endpoint in endpoint_contracts
            )
            checksum_payload = {
                "schema": PAYLOAD_SCHEMA,
                "dry_run_review_id": record.dry_run_review_id.id or 0,
                "payload_checksum": record.payload_checksum or "",
                "candidate_ref": record.candidate_id.repo_ref or "",
                "owner_answer_packet_ref": record.owner_answer_packet_ref or "",
                "endpoints": endpoint_payload,
                "suite_app_ref": record.suite_app_repo_ref or "",
                "suite_app_path": record.suite_app_path or "",
                "connector_vault_ref": record.connector_vault_reference_ref or "",
                "connector_vault_paths": record.connector_vault_reference_paths or "",
                "connector_vault_status": record.connector_vault_review_status or "",
                "platform_max_ref": record.platform_max_reference_ref or "",
                "platform_max_paths": record.platform_max_reference_paths or "",
                "platform_max_status": record.platform_max_review_status or "",
            }
            checksum_text = json.dumps(checksum_payload, sort_keys=True, ensure_ascii=False)
            record.contract_checksum = hashlib.sha256(checksum_text.encode("utf-8")).hexdigest()
            record.approval_status = "blocked_pending_owner_review"
            record.ready_for_owner_api_contract_review = False

            if record._has_unsafe_contract_flags():
                record.review_status = "blocked_unsafe_contract"
                record.next_action_code = "restore_no_call_contract"
            elif not record.dry_run_review_id or not record.dry_run_ready:
                record.review_status = "blocked_missing_dry_run"
                record.next_action_code = "prepare_api_dry_run_review"
            elif not record.owner_answer_packet_ref:
                record.review_status = "blocked_missing_owner_reference"
                record.next_action_code = "add_owner_reference"
            else:
                record.review_status = "ready_for_owner_review"
                record.ready_for_owner_api_contract_review = True
                record.next_action_code = "review_private_api_contract"

    def _has_unsafe_contract_flags(self):
        self.ensure_one()
        return any((
            self.payload_stored,
            self.response_body_stored,
            self.contract_body_stored,
            self.stores_response_body,
            self.calls_private_api,
            self.calls_mcp,
            self.starts_mcp_server,
            self.connects_to_taxservice,
            self.reads_credentials,
            self.stores_credentials,
            self.stores_private_keys,
            self.signs_einvoices,
            self.submits_einvoices,
            self.posts_journals,
            self.creates_odoo_records,
            self.mutates_accounting_records,
            self.clears_owner_gates,
            self.files_tax_returns,
            self.connector_vault_reads_credentials,
            self.connector_vault_stores_credentials,
            self.connector_vault_stores_tokens,
            self.connector_vault_oauth_enabled,
            self.connector_vault_live_calls_enabled,
            self.connector_vault_mutates_provider_registry,
        ))

    @api.constrains(
        "payload_schema",
        "payload_stored",
        "response_body_stored",
        "contract_body_stored",
        "stores_response_body",
        "calls_private_api",
        "calls_mcp",
        "starts_mcp_server",
        "connects_to_taxservice",
        "reads_credentials",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
        "creates_odoo_records",
        "mutates_accounting_records",
        "clears_owner_gates",
        "files_tax_returns",
        "connector_vault_reads_credentials",
        "connector_vault_stores_credentials",
        "connector_vault_stores_tokens",
        "connector_vault_oauth_enabled",
        "connector_vault_live_calls_enabled",
        "connector_vault_mutates_provider_registry",
    )
    def _check_api_adapter_contract_review_is_no_call(self):
        for record in self:
            if record.payload_schema and record.payload_schema != PAYLOAD_SCHEMA:
                raise ValidationError(_("HayHashvapah API adapter contract reviews must keep the local Odoo payload schema."))
            if record._has_unsafe_contract_flags():
                raise ValidationError(_("HayHashvapah API adapter contract reviews cannot store bodies, clear gates, enable calls, read secrets, sign, submit, file, post, or mutate accounting records."))


class ArmeniaEInvoicePrivateGitHubDiscoveryQueue(models.Model):
    _name = "l10n_am.einvoice.private.github.discovery.queue"
    _description = "Armenia HayHashvapah Private GitHub Discovery Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    queue_key = fields.Char(readonly=True)
    name = fields.Char(readonly=True)
    evidence_type = fields.Selection(
        [
            ("mcp_repo_probe", "MCP repo probe"),
            ("private_app_candidate", "Private app candidate"),
            ("suite_app_reference", "Suite app reference"),
            ("connector_vault_reference", "Connector vault reference"),
            ("platform_reference", "Platform reference"),
            ("access_preflight", "Access preflight"),
            ("endpoint_contracts", "Endpoint contracts"),
            ("tool_contracts", "Tool contracts"),
            ("answer_preview", "Answer preview"),
        ],
        readonly=True,
    )
    profile_id = fields.Many2one("l10n_am.einvoice.mcp.profile", readonly=True)
    candidate_id = fields.Many2one("l10n_am.einvoice.api.adapter.candidate", readonly=True)
    repo_url = fields.Char(readonly=True)
    repo_ref = fields.Char(readonly=True)
    source_scope = fields.Char(readonly=True)
    discovery_observed_at = fields.Char(readonly=True)
    discovery_status = fields.Selection(
        [
            ("not_resolved", "Not resolved"),
            ("private_app_visible", "Private app visible"),
            ("reference_visible", "Reference visible"),
            ("access_limited", "Access limited"),
            ("contract_catalog_ready", "Contract catalog ready"),
            ("owner_packet_waiting", "Owner packet waiting"),
        ],
        readonly=True,
    )
    review_status = fields.Char(readonly=True)
    next_action_code = fields.Selection(
        [
            ("provide_exact_mcp_repo_url", "Provide exact MCP repo URL"),
            ("review_private_api_adapter_contract", "Review private API adapter contract"),
            ("review_suite_app_reference", "Review suite app reference"),
            ("review_connector_vault_reference", "Review connector vault reference"),
            ("review_platform_reference", "Review platform reference"),
            ("grant_clone_or_file_tree_access", "Grant clone or file-tree access"),
            ("create_api_dry_run_review", "Create API dry-run review"),
            ("review_mcp_tool_contracts", "Review MCP tool contracts"),
            ("fill_hayhashvapah_mcp_answer_packet", "Fill HayHashvapah MCP answer packet"),
        ],
        readonly=True,
    )
    private_repo_visible = fields.Boolean(readonly=True)
    visible_private_repo_count = fields.Integer(readonly=True)
    tree_path_count = fields.Integer(readonly=True)
    mcp_path_count = fields.Integer(readonly=True)
    hayhashvapah_path_count = fields.Integer(readonly=True)
    mcp_code_hit_count = fields.Integer(readonly=True)
    endpoint_contract_count = fields.Integer(readonly=True)
    dry_run_endpoint_count = fields.Integer(readonly=True)
    blocked_endpoint_count = fields.Integer(readonly=True)
    tool_contract_count = fields.Integer(readonly=True)
    disabled_tool_contract_count = fields.Integer(readonly=True)
    answer_preview_count = fields.Integer(readonly=True)
    exact_mcp_repo_resolved = fields.Boolean(readonly=True)
    contains_mcp_server_entrypoint = fields.Boolean(readonly=True)
    owner_review_required = fields.Boolean(readonly=True)
    ready_for_contract_review = fields.Boolean(readonly=True)
    ready_for_dry_run_review = fields.Boolean(readonly=True)
    ready_for_production_use = fields.Boolean(readonly=True)
    calls_private_api = fields.Boolean(readonly=True)
    starts_mcp_server = fields.Boolean(readonly=True)
    connects_to_taxservice = fields.Boolean(readonly=True)
    reads_credentials = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    signs_einvoices = fields.Boolean(readonly=True)
    submits_einvoices = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    notes = fields.Text(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH profile AS (
                    SELECT
                        min(id) AS profile_id,
                        count(*)::int AS profile_count,
                        max(github_discovery_observed_at) AS discovery_observed_at,
                        max(github_discovery_owner_scope) AS owner_scope,
                        bool_or(coalesce(exact_mcp_repo_url, '') <> '') AS exact_mcp_repo_resolved,
                        bool_or(private_app_contains_mcp_server_entrypoint) AS contains_mcp_server_entrypoint,
                        max(contract_status) AS contract_status,
                        max(private_app_repo_url) AS private_app_repo_url,
                        max(private_app_repo_ref) AS private_app_repo_ref,
                        max(private_app_tree_path_count)::int AS private_app_tree_path_count,
                        max(private_app_mcp_code_hit_count)::int AS private_app_mcp_code_hit_count
                    FROM l10n_am_einvoice_mcp_profile
                ),
                candidate AS (
                    SELECT
                        min(id) AS candidate_id,
                        count(*)::int AS candidate_count,
                        max(github_discovery_observed_at) AS discovery_observed_at,
                        max(github_discovery_owner_scope) AS owner_scope,
                        max(repo_url) AS repo_url,
                        max(repo_ref) AS repo_ref,
                        bool_or(contains_mcp_server_entrypoint) AS contains_mcp_server_entrypoint,
                        max(tree_path_count)::int AS tree_path_count,
                        max(mcp_code_hit_count)::int AS mcp_code_hit_count,
                        max(adapter_status) AS adapter_status,
                        max(connector_vault_reference_repo_url) AS connector_vault_reference_repo_url,
                        max(connector_vault_reference_ref) AS connector_vault_reference_ref,
                        max(connector_vault_tree_path_count)::int AS connector_vault_tree_path_count,
                        max(connector_vault_mcp_path_count)::int AS connector_vault_mcp_path_count,
                        max(connector_vault_integration_path_count)::int AS connector_vault_integration_path_count,
                        max(connector_vault_review_status) AS connector_vault_review_status,
                        max(platform_max_reference_repo_url) AS platform_max_reference_repo_url,
                        max(platform_max_reference_ref) AS platform_max_reference_ref,
                        max(platform_max_tree_path_count)::int AS platform_max_tree_path_count,
                        max(platform_max_mcp_path_count)::int AS platform_max_mcp_path_count,
                        max(platform_max_hayhashvapah_path_count)::int AS platform_max_hayhashvapah_path_count,
                        max(platform_max_review_status) AS platform_max_review_status,
                        bool_or(
                            calls_enabled
                            OR connects_to_taxservice
                            OR reads_credentials
                            OR stores_credentials
                            OR stores_private_keys
                            OR signs_einvoices
                            OR submits_einvoices
                            OR posts_journals
                            OR creates_odoo_records
                        ) AS unsafe_candidate
                    FROM l10n_am_einvoice_api_adapter_candidate
                ),
                endpoints AS (
                    SELECT
                        count(*)::int AS endpoint_contract_count,
                        count(*) FILTER (WHERE safe_for_dry_run_prepare)::int AS dry_run_endpoint_count,
                        count(*) FILTER (
                            WHERE review_status = 'blocked_unsafe_for_odoo'
                              AND odoo_adapter_use IN ('blocked_state_change', 'blocked_secret_flow')
                        )::int AS blocked_endpoint_count,
                        bool_or(
                            calls_enabled
                            OR connects_to_private_api
                            OR connects_to_taxservice
                            OR reads_credentials
                            OR stores_credentials
                            OR stores_private_keys
                            OR signs_einvoices
                            OR submits_einvoices
                            OR posts_journals
                            OR creates_odoo_records
                            OR mutates_accounting_records
                            OR NOT safe_for_metadata_review
                        ) AS unsafe_endpoints
                    FROM l10n_am_einvoice_api_endpoint_contract
                ),
                tools_cte AS (
                    SELECT
                        count(*)::int AS tool_contract_count,
                        count(*) FILTER (WHERE NOT enabled_by_default)::int AS disabled_tool_contract_count,
                        bool_or(
                            enabled_by_default
                            OR network_call_allowed
                            OR starts_mcp_server
                            OR stores_credentials
                            OR stores_private_keys
                            OR signs_einvoices
                            OR submits_einvoices
                            OR posts_journals
                        ) AS unsafe_tools
                    FROM l10n_am_einvoice_mcp_tool_contract
                ),
                previews AS (
                    SELECT
                        count(*)::int AS answer_preview_count,
                        count(*) FILTER (WHERE ready_for_connector_contract_review)::int AS contract_ready_count,
                        count(*) FILTER (WHERE ready_for_dry_run_connector_review)::int AS dry_run_ready_count,
                        count(*) FILTER (WHERE ready_for_production_use)::int AS production_ready_count,
                        bool_or(
                            payload_stored
                            OR answer_body_stored
                            OR creates_odoo_records
                            OR clears_owner_gates
                            OR enables_mcp_calls
                            OR starts_mcp_server
                            OR connects_to_mcp
                            OR connects_to_taxservice
                            OR reads_credentials
                            OR stores_credentials
                            OR stores_certificates
                            OR stores_private_keys
                            OR signs_einvoices
                            OR submits_einvoices
                            OR polls_taxservice_status
                            OR cancels_einvoices
                            OR mutates_accounting_records
                            OR posts_journals
                            OR files_tax_returns
                            OR runs_model_calls
                        ) AS unsafe_previews
                    FROM l10n_am_einvoice_mcp_answer_preview
                )
                SELECT
                    1 AS id,
                    10 AS sequence,
                    'direct_mcp_repo_probes' AS queue_key,
                    'Direct HayHashvapah MCP repo probes' AS name,
                    'mcp_repo_probe' AS evidence_type,
                    p.profile_id AS profile_id,
                    NULL::integer AS candidate_id,
                    '' AS repo_url,
                    '' AS repo_ref,
                    p.owner_scope AS source_scope,
                    p.discovery_observed_at AS discovery_observed_at,
                    'not_resolved' AS discovery_status,
                    p.contract_status AS review_status,
                    'provide_exact_mcp_repo_url' AS next_action_code,
                    false AS private_repo_visible,
                    8 AS visible_private_repo_count,
                    0 AS tree_path_count,
                    0 AS mcp_path_count,
                    0 AS hayhashvapah_path_count,
                    0 AS mcp_code_hit_count,
                    0 AS endpoint_contract_count,
                    0 AS dry_run_endpoint_count,
                    0 AS blocked_endpoint_count,
                    0 AS tool_contract_count,
                    0 AS disabled_tool_contract_count,
                    0 AS answer_preview_count,
                    coalesce(p.exact_mcp_repo_resolved, false) AS exact_mcp_repo_resolved,
                    coalesce(p.contains_mcp_server_entrypoint, false) AS contains_mcp_server_entrypoint,
                    true AS owner_review_required,
                    false AS ready_for_contract_review,
                    false AS ready_for_dry_run_review,
                    false AS ready_for_production_use,
                    false AS calls_private_api,
                    false AS starts_mcp_server,
                    false AS connects_to_taxservice,
                    false AS reads_credentials,
                    false AS stores_credentials,
                    false AS stores_private_keys,
                    false AS signs_einvoices,
                    false AS submits_einvoices,
                    false AS posts_journals,
                    false AS creates_odoo_records,
                    false AS clears_owner_gates,
                    'Six direct SamStep74/Armosphera HayHashvapah MCP repo probes are still unresolved; exact MCP repo/ref/server path remains owner-gated.' AS notes
                FROM profile p
                UNION ALL
                SELECT
                    2, 15, 'samstep74_hayhashvapah_access_preflight', 'SamStep74 HayHashvapah access preflight',
                    'access_preflight', p.profile_id, NULL::integer,
                    '{SAMSTEP74_HAYHASHVAPAH_APP_REPO_URL}', '{SAMSTEP74_HAYHASHVAPAH_APP_REF}',
                    p.owner_scope, p.discovery_observed_at,
                    'access_limited', 'clone_or_file_tree_access_required',
                    'grant_clone_or_file_tree_access', true, 4, 0, 0, 0, 0,
                    0, 0, 0, 0, 0, 0,
                    coalesce(p.exact_mcp_repo_resolved, false), false, true,
                    false, false, false,
                    false, false, false, false, false, false, false, false, false, false, false,
                    '{SAMSTEP74_HAYHASHVAPAH_ACCESS_NOTES}' AS notes
                FROM profile p
                UNION ALL
                SELECT
                    3, 20, 'private_hayhashvapah_max_api', 'Private HayHashvapah MAX API candidate',
                    'private_app_candidate', NULL::integer, c.candidate_id,
                    coalesce(c.repo_url, ''), coalesce(c.repo_ref, ''), c.owner_scope,
                    c.discovery_observed_at, 'private_app_visible', c.adapter_status,
                    'review_private_api_adapter_contract', coalesce(c.candidate_count, 0) > 0,
                    8, coalesce(c.tree_path_count, 0), 0, 0, coalesce(c.mcp_code_hit_count, 0),
                    coalesce(e.endpoint_contract_count, 0), coalesce(e.dry_run_endpoint_count, 0), coalesce(e.blocked_endpoint_count, 0),
                    0, 0, 0, false, coalesce(c.contains_mcp_server_entrypoint, false), true,
                    false, false, false,
                    coalesce(c.unsafe_candidate, false), false, coalesce(c.unsafe_candidate, false),
                    coalesce(c.unsafe_candidate, false), coalesce(c.unsafe_candidate, false), coalesce(c.unsafe_candidate, false),
                    coalesce(c.unsafe_candidate, false), coalesce(c.unsafe_candidate, false), coalesce(c.unsafe_candidate, false),
                    coalesce(c.unsafe_candidate, false), false,
                    'Private API app is visible and pinned as adapter evidence, but no MCP server entrypoint is identified and no API calls are enabled.' AS notes
                FROM candidate c CROSS JOIN endpoints e
                UNION ALL
                SELECT
                    4, 30, 'private_suite_hayhashvapah_app', 'A1 Suite Local HayHashvapah app reference',
                    'suite_app_reference', NULL::integer, c.candidate_id,
                    '{PRIVATE_HAYHASHVAPAH_SUITE_APP_REPO_URL}', '{PRIVATE_HAYHASHVAPAH_SUITE_APP_REF}', c.owner_scope,
                    c.discovery_observed_at, 'reference_visible', 'metadata_review_only',
                    'review_suite_app_reference', true, 8, {PRIVATE_HAYHASHVAPAH_SUITE_APP_TREE_PATH_COUNT},
                    0, {PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT}, 0,
                    0, 0, 0, 0, 0, 0, false, false, true, false, false, false,
                    false, false, false, false, false, false, false, false, false, false, false,
                    'Suite app reference shows HayHashvapah product paths for design review, not a runnable Odoo connector or MCP server.' AS notes
                FROM candidate c
                UNION ALL
                SELECT
                    5, 40, 'connector_vault_reference', 'CRM MAX connector vault reference',
                    'connector_vault_reference', NULL::integer, c.candidate_id,
                    coalesce(c.connector_vault_reference_repo_url, ''), coalesce(c.connector_vault_reference_ref, ''),
                    c.owner_scope, c.discovery_observed_at, 'reference_visible', c.connector_vault_review_status,
                    'review_connector_vault_reference', coalesce(c.candidate_count, 0) > 0, 8,
                    coalesce(c.connector_vault_tree_path_count, 0), coalesce(c.connector_vault_mcp_path_count, 0),
                    0, 0, 0, 0, 0, 0, 0, 0, false, false, true, false, false, false,
                    false, false, false, false, false, false, false, false, false, false, false,
                    'Connector-vault/OAuth registry evidence is configuration-design reference only; Odoo stores no tokens and starts no OAuth.' AS notes
                FROM candidate c
                UNION ALL
                SELECT
                    6, 50, 'platform_max_reference', 'A1 Platform MAX reference',
                    'platform_reference', NULL::integer, c.candidate_id,
                    coalesce(c.platform_max_reference_repo_url, ''), coalesce(c.platform_max_reference_ref, ''),
                    c.owner_scope, c.discovery_observed_at, 'reference_visible', c.platform_max_review_status,
                    'review_platform_reference', coalesce(c.candidate_count, 0) > 0, 8,
                    coalesce(c.platform_max_tree_path_count, 0), coalesce(c.platform_max_mcp_path_count, 0),
                    coalesce(c.platform_max_hayhashvapah_path_count, 0), 0,
                    0, 0, 0, 0, 0, 0, false, false, true, false, false, false,
                    false, false, false, false, false, false, false, false, false, false, false,
                    'Platform MAX reference is product/router evidence only; no HayHashvapah MCP path was found there.' AS notes
                FROM candidate c
                UNION ALL
                SELECT
                    7, 60, 'api_endpoint_contract_catalog', 'Private API endpoint contract catalog',
                    'endpoint_contracts', NULL::integer, c.candidate_id,
                    coalesce(c.repo_url, ''), coalesce(c.repo_ref, ''), c.owner_scope,
                    c.discovery_observed_at, 'contract_catalog_ready', 'metadata_only_no_call',
                    'create_api_dry_run_review', coalesce(c.candidate_count, 0) > 0, 8,
                    coalesce(c.tree_path_count, 0), 0, 0, coalesce(c.mcp_code_hit_count, 0),
                    coalesce(e.endpoint_contract_count, 0), coalesce(e.dry_run_endpoint_count, 0),
                    coalesce(e.blocked_endpoint_count, 0), 0, 0, 0, false, false, true,
                    false, false, false,
                    coalesce(e.unsafe_endpoints, false), false, coalesce(e.unsafe_endpoints, false),
                    coalesce(e.unsafe_endpoints, false), coalesce(e.unsafe_endpoints, false), coalesce(e.unsafe_endpoints, false),
                    coalesce(e.unsafe_endpoints, false), coalesce(e.unsafe_endpoints, false), coalesce(e.unsafe_endpoints, false),
                    coalesce(e.unsafe_endpoints, false), false,
                    'Endpoint catalog is ready for local dry-run payload review only; blocked state-changing and secret routes remain blocked.' AS notes
                FROM candidate c CROSS JOIN endpoints e
                UNION ALL
                SELECT
                    8, 70, 'mcp_tool_contract_catalog', 'HayHashvapah MCP tool contract catalog',
                    'tool_contracts', p.profile_id, NULL::integer,
                    '', '', p.owner_scope, p.discovery_observed_at,
                    'contract_catalog_ready', 'disabled_schema_catalog',
                    'review_mcp_tool_contracts', false, 8, 0, 0, 0, 0,
                    0, 0, 0, coalesce(t.tool_contract_count, 0), coalesce(t.disabled_tool_contract_count, 0),
                    0, coalesce(p.exact_mcp_repo_resolved, false), false, true, false, false, false,
                    false, coalesce(t.unsafe_tools, false), false, false, coalesce(t.unsafe_tools, false),
                    coalesce(t.unsafe_tools, false), coalesce(t.unsafe_tools, false), coalesce(t.unsafe_tools, false),
                    coalesce(t.unsafe_tools, false), false, false,
                    'Six tool contracts are schema evidence only and stay disabled until exact MCP repo/transport and owner review exist.' AS notes
                FROM profile p CROSS JOIN tools_cte t
                UNION ALL
                SELECT
                    9, 80, 'hayhashvapah_answer_preview_status', 'HayHashvapah owner answer preview status',
                    'answer_preview', p.profile_id, NULL::integer,
                    '', '', p.owner_scope, p.discovery_observed_at,
                    'owner_packet_waiting', 'metadata_only_answer_preview',
                    'fill_hayhashvapah_mcp_answer_packet', false, 8, 0, 0, 0, 0,
                    0, 0, 0, 0, 0, coalesce(v.answer_preview_count, 0),
                    coalesce(p.exact_mcp_repo_resolved, false), false, true,
                    coalesce(v.contract_ready_count, 0) > 0,
                    coalesce(v.dry_run_ready_count, 0) > 0,
                    coalesce(v.production_ready_count, 0) > 0,
                    coalesce(v.unsafe_previews, false), coalesce(v.unsafe_previews, false),
                    coalesce(v.unsafe_previews, false), coalesce(v.unsafe_previews, false),
                    coalesce(v.unsafe_previews, false), coalesce(v.unsafe_previews, false),
                    coalesce(v.unsafe_previews, false), coalesce(v.unsafe_previews, false),
                    coalesce(v.unsafe_previews, false), coalesce(v.unsafe_previews, false),
                    coalesce(v.unsafe_previews, false),
                    'No-body answer preview row summarizes whether owner-supplied MCP/TaxService/security answers are ready without storing answer bodies.' AS notes
                FROM profile p CROSS JOIN previews v
            )
        """)

    def action_open_profile(self):
        self.ensure_one()
        profile = self.profile_id or self.env.ref(
            "l10n_am_einvoice.hayhashvapah_mcp_profile_disabled",
            raise_if_not_found=False,
        )
        if not profile:
            raise UserError(_("No HayHashvapah MCP profile is available."))
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Profile"),
            "res_model": "l10n_am.einvoice.mcp.profile",
            "res_id": profile.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_candidate(self):
        self.ensure_one()
        candidate = self.candidate_id or self.env.ref(
            "l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate",
            raise_if_not_found=False,
        )
        if not candidate:
            raise UserError(_("No HayHashvapah API adapter candidate is available."))
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Adapter Candidate"),
            "res_model": "l10n_am.einvoice.api.adapter.candidate",
            "res_id": candidate.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_endpoint_contracts(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Endpoint Contracts"),
            "res_model": "l10n_am.einvoice.api.endpoint.contract",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_tool_contracts(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Tool Contracts"),
            "res_model": "l10n_am.einvoice.mcp.tool.contract",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_answer_previews(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah Answer Previews"),
            "res_model": "l10n_am.einvoice.mcp.answer.preview",
            "view_mode": "list,form",
            "target": "current",
        }

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("Private GitHub discovery queue rows are read-only."))

    def write(self, vals):
        raise UserError(_("Private GitHub discovery queue rows are read-only."))

    def unlink(self):
        raise UserError(_("Private GitHub discovery queue rows are read-only."))


class ArmeniaEInvoiceTaxServiceEndpointDiscoveryQueue(models.Model):
    _name = "l10n_am.einvoice.taxservice.endpoint.discovery.queue"
    _description = "Armenia TaxService Endpoint Discovery Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    endpoint_key = fields.Char(readonly=True)
    name = fields.Char(readonly=True)
    endpoint_kind = fields.Char(readonly=True)
    profile_id = fields.Many2one("l10n_am.einvoice.mcp.profile", readonly=True)
    url = fields.Char(readonly=True)
    http_method = fields.Char(readonly=True)
    required_for_review = fields.Boolean(readonly=True)
    review_status = fields.Char(readonly=True)
    http_status = fields.Integer(readonly=True)
    error_type = fields.Char(readonly=True)
    discovery_schema = fields.Char(readonly=True)
    integration_status = fields.Char(readonly=True)
    discovery_observed_at = fields.Char(readonly=True)
    catalog_json_path = fields.Char(readonly=True)
    catalog_markdown_path = fields.Char(readonly=True)
    metadata_summary = fields.Text(readonly=True)
    endpoint_count = fields.Integer(readonly=True)
    required_endpoint_count = fields.Integer(readonly=True)
    reachable_endpoint_count = fields.Integer(readonly=True)
    required_reachable_endpoint_count = fields.Integer(readonly=True)
    dns_error_count = fields.Integer(readonly=True)
    http_error_count = fields.Integer(readonly=True)
    wsdl_operation_count = fields.Integer(readonly=True)
    wsdl_service_count = fields.Integer(readonly=True)
    wsdl_soap_host_count = fields.Integer(readonly=True)
    stored_response_body_count = fields.Integer(readonly=True)
    soap_request_count = fields.Integer(readonly=True)
    submission_attempt_count = fields.Integer(readonly=True)
    public_endpoint_metadata_only = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    sends_soap_requests = fields.Boolean(readonly=True)
    logs_in = fields.Boolean(readonly=True)
    reads_credentials = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    stores_response_bodies = fields.Boolean(readonly=True)
    signs_einvoices = fields.Boolean(readonly=True)
    submits_einvoices = fields.Boolean(readonly=True)
    polls_taxservice_status = fields.Boolean(readonly=True)
    cancels_einvoices = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    mutates_accounting_records = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    next_action_code = fields.Char(readonly=True)
    notes = fields.Text(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH profile AS (
                    SELECT min(id) AS profile_id
                    FROM l10n_am_einvoice_mcp_profile
                ),
                rows AS (
                    SELECT *
                    FROM (VALUES
                        (
                            1, 5, 'taxservice_discovery_summary',
                            'TaxService endpoint discovery summary', 'summary',
                            '', 'METADATA', false, 'metadata_ready', 0, '',
                            'Catalog {TAXSERVICE_ENDPOINT_DISCOVERY_SCHEMA}; integration {TAXSERVICE_ENDPOINT_DISCOVERY_STATUS}; 6 endpoints, 3 required reachable, no stored bodies, SOAP requests, submissions, credentials, signing, journals, or filings.',
                            {TAXSERVICE_ENDPOINT_DISCOVERY_ENDPOINT_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_REQUIRED_ENDPOINT_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_REACHABLE_ENDPOINT_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_REQUIRED_REACHABLE_ENDPOINT_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_DNS_ERROR_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_HTTP_ERROR_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_OPERATION_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SERVICE_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SOAP_HOST_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_STORED_BODY_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_SOAP_REQUEST_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_SUBMISSION_COUNT},
                            'keep_blocked_until_cpa_src_approval',
                            'Review-only summary row. It synchronizes the generated public endpoint catalog into Odoo without enabling runtime TaxService, MCP, SOAP, credential, signing, submission, journal, or filing behavior.'
                        ),
                        (
                            2, 10, 'e_invoice_portal_root',
                            'Tax Service e-invoice portal root', 'portal',
                            'https://e-invoice.taxservice.am/', 'GET', true, 'reachable', 200, '',
                            'HTTP 200 public portal root metadata; content-type text/html;charset=UTF-8; content-length 6441; HTML title extracted; response body not stored.',
                            0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                            'review_public_metadata',
                            'Required review endpoint is reachable for metadata inspection only. Odoo performs no login and no TaxService action.'
                        ),
                        (
                            3, 20, 'e_invoice_legacy_invoice_homepage',
                            'Tax Service legacy invoice homepage path', 'portal_alias',
                            'https://e-invoice.taxservice.am/invoice-homepage/', 'GET', false, 'review_required', 404, 'http_error',
                            'HTTP 404 recorded for legacy invoice-homepage alias; content-type text/html;charset=utf-8; review required; response body not stored.',
                            0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0,
                            'review_legacy_alias',
                            'Optional legacy alias is kept as an evidence row so a reviewer can decide whether it remains useful.'
                        ),
                        (
                            4, 30, 'e_invoice_user_guide_pdf',
                            'Tax Service e-invoice user guide PDF', 'user_guide_pdf',
                            'https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf', 'HEAD', true, 'reachable', 200, '',
                            'HEAD 200 public PDF metadata; content-type application/pdf; content-length 4359630; last-modified 2023-12-14; no PDF body read.',
                            0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
                            'review_public_metadata',
                            'Required user-guide endpoint is reachable by HEAD metadata only. The PDF body is not stored in Odoo.'
                        ),
                        (
                            5, 40, 'ews_invoice_service_wsdl',
                            'Tax Service invoiceService WSDL', 'soap_wsdl',
                            'https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl', 'GET', true, 'reachable', 200, '',
                            'Bounded GET 200 InvoiceService WSDL metadata; parse ok; namespace http://www.taxservice.am/tp3/invoice/definitions; 40 operations, 11 services, 11 ports, 11 bindings; SOAP host ews.taxservice.am; no SOAP request sent.',
                            0, 0, 0, 0, 0, 0,
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_OPERATION_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SERVICE_COUNT},
                            {TAXSERVICE_ENDPOINT_DISCOVERY_WSDL_SOAP_HOST_COUNT},
                            0, 0, 0,
                            'review_wsdl_contract',
                            'Required WSDL endpoint is metadata-ready for contract review, but SOAP login, signing, submission, polling, and cancellation remain blocked.'
                        ),
                        (
                            6, 50, 'taxservice_root_domain',
                            'Bare taxservice.am root DNS probe', 'root_domain_probe',
                            'https://taxservice.am/', 'HEAD', false, 'review_required', 0, 'url_error',
                            'Optional root-domain HEAD probe recorded URL/DNS error: nodename nor servname provided, or not known.',
                            0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0,
                            'review_dns_aliases',
                            'Optional root-domain probe is retained only for reviewer context; it is not required for the connector contract.'
                        ),
                        (
                            7, 60, 'taxservice_www_root_domain',
                            'www.taxservice.am root DNS probe', 'root_domain_probe',
                            'https://www.taxservice.am/', 'HEAD', false, 'review_required', 0, 'url_error',
                            'Optional www root-domain HEAD probe recorded URL/DNS error: nodename nor servname provided, or not known.',
                            0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0,
                            'review_dns_aliases',
                            'Optional www root-domain probe is retained only for reviewer context; it is not required for the connector contract.'
                        )
                    ) AS row(
                        id, sequence, endpoint_key, name, endpoint_kind, url,
                        http_method, required_for_review, review_status,
                        http_status, error_type, metadata_summary,
                        endpoint_count, required_endpoint_count,
                        reachable_endpoint_count, required_reachable_endpoint_count,
                        dns_error_count, http_error_count, wsdl_operation_count,
                        wsdl_service_count, wsdl_soap_host_count,
                        stored_response_body_count, soap_request_count,
                        submission_attempt_count, next_action_code, notes
                    )
                )
                SELECT
                    row.id,
                    row.sequence,
                    row.endpoint_key,
                    row.name,
                    row.endpoint_kind,
                    p.profile_id,
                    row.url,
                    row.http_method,
                    row.required_for_review,
                    row.review_status,
                    row.http_status,
                    row.error_type,
                    '{TAXSERVICE_ENDPOINT_DISCOVERY_SCHEMA}' AS discovery_schema,
                    '{TAXSERVICE_ENDPOINT_DISCOVERY_STATUS}' AS integration_status,
                    '{TAXSERVICE_ENDPOINT_DISCOVERY_OBSERVED_AT}' AS discovery_observed_at,
                    '{TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_JSON_PATH}' AS catalog_json_path,
                    '{TAXSERVICE_ENDPOINT_DISCOVERY_CATALOG_MARKDOWN_PATH}' AS catalog_markdown_path,
                    row.metadata_summary,
                    row.endpoint_count,
                    row.required_endpoint_count,
                    row.reachable_endpoint_count,
                    row.required_reachable_endpoint_count,
                    row.dns_error_count,
                    row.http_error_count,
                    row.wsdl_operation_count,
                    row.wsdl_service_count,
                    row.wsdl_soap_host_count,
                    row.stored_response_body_count,
                    row.soap_request_count,
                    row.submission_attempt_count,
                    true AS public_endpoint_metadata_only,
                    false AS calls_taxservice,
                    false AS sends_soap_requests,
                    false AS logs_in,
                    false AS reads_credentials,
                    false AS stores_credentials,
                    false AS stores_private_keys,
                    false AS stores_response_bodies,
                    false AS signs_einvoices,
                    false AS submits_einvoices,
                    false AS polls_taxservice_status,
                    false AS cancels_einvoices,
                    false AS creates_odoo_records,
                    false AS mutates_accounting_records,
                    false AS posts_journals,
                    false AS files_tax_returns,
                    false AS clears_owner_gates,
                    false AS production_ready,
                    row.next_action_code,
                    row.notes
                FROM rows row
                CROSS JOIN profile p
            )
        """)

    def action_open_profile(self):
        self.ensure_one()
        profile = self.profile_id or self.env.ref(
            "l10n_am_einvoice.hayhashvapah_mcp_profile_disabled",
            raise_if_not_found=False,
        )
        if not profile:
            raise UserError(_("No HayHashvapah MCP profile is available."))
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Profile"),
            "res_model": "l10n_am.einvoice.mcp.profile",
            "res_id": profile.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_endpoint_contracts(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Endpoint Contracts"),
            "res_model": "l10n_am.einvoice.api.endpoint.contract",
            "view_mode": "list,form",
            "target": "current",
        }

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("TaxService endpoint discovery queue rows are read-only."))

    def write(self, vals):
        raise UserError(_("TaxService endpoint discovery queue rows are read-only."))

    def unlink(self):
        raise UserError(_("TaxService endpoint discovery queue rows are read-only."))


class ArmeniaEInvoiceMCPToolContract(models.Model):
    _name = "l10n_am.einvoice.mcp.tool.contract"
    _description = "Armenia HayHashvapah MCP Tool Contract"
    _order = "sequence, tool_name, id"

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    tool_name = fields.Char(required=True, index=True)
    phase = fields.Selection(
        [
            ("dry_run", "Dry-run"),
            ("review", "Review"),
            ("production_only", "Production only"),
        ],
        required=True,
        default="dry_run",
    )
    purpose = fields.Text(required=True)
    input_schema_json = fields.Text(required=True)
    output_schema_json = fields.Text(required=True)
    schema_checksum = fields.Char(compute="_compute_schema_checksum", store=True, readonly=True)
    enabled_by_default = fields.Boolean(default=False)
    network_call_allowed = fields.Boolean(default=False)
    starts_mcp_server = fields.Boolean(default=False)
    connects_to_taxservice = fields.Boolean(default=False)
    stores_credentials = fields.Boolean(default=False)
    stores_private_keys = fields.Boolean(default=False)
    signs_einvoices = fields.Boolean(default=False)
    submits_einvoices = fields.Boolean(default=False)
    posts_journals = fields.Boolean(default=False)
    approval_required = fields.Boolean(default=True)
    exact_mcp_repo_required = fields.Boolean(default=True)
    notes = fields.Text()

    _tool_name_unique = models.Constraint(
        "UNIQUE(tool_name)",
        "Each HayHashvapah MCP tool contract must have a unique tool name.",
    )

    @api.depends("tool_name", "input_schema_json", "output_schema_json")
    def _compute_schema_checksum(self):
        for record in self:
            payload = json.dumps(
                {
                    "tool_name": record.tool_name or "",
                    "input_schema": record._json_or_empty(record.input_schema_json),
                    "output_schema": record._json_or_empty(record.output_schema_json),
                },
                sort_keys=True,
                ensure_ascii=False,
            )
            record.schema_checksum = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @api.constrains(
        "input_schema_json",
        "output_schema_json",
        "enabled_by_default",
        "network_call_allowed",
        "starts_mcp_server",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
    )
    def _check_tool_contract_is_review_only(self):
        for record in self:
            for field_name in ("input_schema_json", "output_schema_json"):
                schema = record._json_or_empty(record[field_name])
                if schema.get("type") != "object":
                    raise ValidationError(_("%s must be a JSON object schema.", field_name))
            if record.enabled_by_default:
                raise ValidationError(_("HayHashvapah MCP tools must remain disabled by default."))
            if record.network_call_allowed or record.starts_mcp_server:
                raise ValidationError(_("Tool contracts must not allow network calls or start MCP servers."))
            if record.stores_credentials or record.stores_private_keys:
                raise ValidationError(_("Tool contracts must not store credentials or private keys."))
            if record.signs_einvoices or record.submits_einvoices or record.posts_journals:
                raise ValidationError(_("Tool contracts must not sign, submit, or post accounting entries."))

    @staticmethod
    def _json_or_empty(value):
        if not value:
            return {}
        try:
            return json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(_("Tool contract schemas must be valid JSON: %(error)s", error=str(exc)))


class ArmeniaEInvoiceMCPAnswerPreview(models.Model):
    _name = "l10n_am.einvoice.mcp.answer.preview"
    _description = "Armenia HayHashvapah MCP Answer Preview"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        required=True,
        ondelete="restrict",
    )
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    received_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    validation_status = fields.Selection(
        [
            ("invalid_json", "Invalid JSON"),
            ("unsafe_payload", "Unsafe payload"),
            ("invalid_values", "Invalid values"),
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_contract_review", "Ready for contract review"),
            ("ready_for_dry_run_review", "Ready for dry-run review"),
            ("ready_for_sandbox_review", "Ready for sandbox review"),
            ("ready_for_live_review", "Ready for live review"),
        ],
        required=True,
        index=True,
    )
    payload_hash = fields.Char(readonly=True, index=True)
    expected_answer_key_count = fields.Integer(readonly=True)
    answered_key_count = fields.Integer(readonly=True)
    missing_key_count = fields.Integer(readonly=True)
    unknown_key_count = fields.Integer(readonly=True)
    invalid_value_count = fields.Integer(readonly=True)
    mcp_contract_answered_key_count = fields.Integer(readonly=True)
    mcp_contract_missing_key_count = fields.Integer(readonly=True)
    taxservice_answered_key_count = fields.Integer(readonly=True)
    taxservice_missing_key_count = fields.Integer(readonly=True)
    security_answered_key_count = fields.Integer(readonly=True)
    security_missing_key_count = fields.Integer(readonly=True)
    missing_keys = fields.Text(readonly=True)
    unknown_keys = fields.Text(readonly=True)
    invalid_values = fields.Text(readonly=True)
    evidence_present = fields.Boolean(readonly=True)
    owner_notes_present = fields.Boolean(readonly=True)
    exact_repo_url_present = fields.Boolean(readonly=True)
    mcp_transport_present = fields.Boolean(readonly=True)
    tool_contract_review_present = fields.Boolean(readonly=True)
    dry_run_scope_present = fields.Boolean(readonly=True)
    sandbox_credentials_reference_present = fields.Boolean(readonly=True)
    credential_policy_present = fields.Boolean(readonly=True)
    certificate_policy_present = fields.Boolean(readonly=True)
    src_schema_mapping_present = fields.Boolean(readonly=True)
    signature_policy_present = fields.Boolean(readonly=True)
    pilot_scope_present = fields.Boolean(readonly=True)
    live_submission_approval_present = fields.Boolean(readonly=True)
    approval_status_present = fields.Boolean(readonly=True)
    ready_for_connector_contract_review = fields.Boolean(readonly=True)
    ready_for_dry_run_connector_review = fields.Boolean(readonly=True)
    ready_for_taxservice_sandbox_review = fields.Boolean(readonly=True)
    ready_for_live_submission_review = fields.Boolean(readonly=True)
    ready_for_production_use = fields.Boolean(readonly=True)
    payload_stored = fields.Boolean(default=False, readonly=True)
    answer_body_stored = fields.Boolean(default=False, readonly=True)
    creates_odoo_records = fields.Boolean(default=False, readonly=True)
    clears_owner_gates = fields.Boolean(default=False, readonly=True)
    enables_mcp_calls = fields.Boolean(default=False, readonly=True)
    starts_mcp_server = fields.Boolean(default=False, readonly=True)
    connects_to_mcp = fields.Boolean(default=False, readonly=True)
    connects_to_taxservice = fields.Boolean(default=False, readonly=True)
    reads_credentials = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_certificates = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    signs_einvoices = fields.Boolean(default=False, readonly=True)
    submits_einvoices = fields.Boolean(default=False, readonly=True)
    polls_taxservice_status = fields.Boolean(default=False, readonly=True)
    cancels_einvoices = fields.Boolean(default=False, readonly=True)
    mutates_accounting_records = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    files_tax_returns = fields.Boolean(default=False, readonly=True)
    runs_model_calls = fields.Boolean(default=False, readonly=True)

    def action_open_profile(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Profile"),
            "res_model": "l10n_am.einvoice.mcp.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_tool_contracts(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Tool Contracts"),
            "res_model": "l10n_am.einvoice.mcp.tool.contract",
            "view_mode": "list,form",
            "target": "current",
        }


class ArmeniaEInvoiceMCPRequest(models.Model):
    _name = "l10n_am.einvoice.mcp.request"
    _description = "Armenia HayHashvapah MCP Request"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="HayHashvapah MCP request")
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile", required=True, ondelete="restrict",
    )
    document_id = fields.Many2one(
        "l10n_am.einvoice.document", required=True, ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company", related="document_id.company_id", store=True, readonly=True,
    )
    move_id = fields.Many2one(
        "account.move", related="document_id.move_id", store=True, readonly=True,
    )
    request_kind = fields.Selection(
        [
            ("validate", "Validate payload"),
            ("prepare", "Prepare payload"),
            ("submit", "Submit to Tax Service"),
            ("status", "Fetch Tax Service status"),
            ("cancel", "Cancel Tax Service document"),
            ("signature_verify", "Verify signature evidence"),
        ],
        default="prepare",
        required=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("prepared", "Prepared locally"),
            ("blocked", "Blocked before external call"),
        ],
        default="draft",
        required=True,
    )
    tool_name = fields.Char(compute="_compute_tool_name", store=True, readonly=True)
    tool_contract_id = fields.Many2one(
        "l10n_am.einvoice.mcp.tool.contract",
        compute="_compute_tool_contract_id",
        store=True,
        readonly=True,
    )
    payload_json = fields.Text(readonly=True)
    payload_checksum = fields.Char(readonly=True, index=True)
    blocked_reason = fields.Text(readonly=True)
    mcp_call_blocked = fields.Boolean(default=True, readonly=True)
    mcp_call_attempted = fields.Boolean(default=False, readonly=True)
    taxservice_submission_blocked = fields.Boolean(default=True, readonly=True)
    taxservice_submission_attempted = fields.Boolean(default=False, readonly=True)
    credentials_stored = fields.Boolean(default=False, readonly=True)
    private_key_stored = fields.Boolean(default=False, readonly=True)
    response_metadata_json = fields.Text(readonly=True)

    @api.depends(
        "request_kind",
        "profile_id.validate_tool_name",
        "profile_id.prepare_tool_name",
        "profile_id.submit_tool_name",
        "profile_id.status_tool_name",
        "profile_id.cancel_tool_name",
        "profile_id.signature_verify_tool_name",
    )
    def _compute_tool_name(self):
        field_by_kind = {
            "validate": "validate_tool_name",
            "prepare": "prepare_tool_name",
            "submit": "submit_tool_name",
            "status": "status_tool_name",
            "cancel": "cancel_tool_name",
            "signature_verify": "signature_verify_tool_name",
        }
        for record in self:
            record.tool_name = getattr(
                record.profile_id, field_by_kind.get(record.request_kind, "prepare_tool_name"), ""
            )

    @api.depends("tool_name")
    def _compute_tool_contract_id(self):
        contracts = self.env["l10n_am.einvoice.mcp.tool.contract"].sudo()
        for record in self:
            record.tool_contract_id = contracts.search([
                ("tool_name", "=", record.tool_name),
                ("active", "=", True),
            ], limit=1)

    def action_prepare_payload(self):
        for record in self:
            if record.request_kind not in ("validate", "prepare"):
                record.write({
                    "state": "blocked",
                    "blocked_reason": _(
                        "Only validate/prepare payloads can be materialized before "
                        "the HayHashvapah MCP contract and live Tax Service approvals exist."
                    ),
                })
                raise UserError(record.blocked_reason)
            payload = record._build_payload()
            payload_text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
            record.write({
                "payload_json": payload_text,
                "payload_checksum": hashlib.sha256(payload_text.encode("utf-8")).hexdigest(),
                "state": "prepared",
                "blocked_reason": _(
                    "Payload prepared locally only. MCP calls and Tax Service submission are still blocked."
                ),
            })
        return True

    def action_prepare_api_dry_run_review(self):
        self.ensure_one()
        if self.state != "prepared" or not self.payload_checksum:
            raise UserError(_("Prepare the local HayHashvapah payload before creating an API dry-run review."))
        review = self.env["l10n_am.einvoice.api.dry.run.review"].create({
            "name": _("HayHashvapah API dry-run review for %s") % self.display_name,
            "request_id": self.id,
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah API Dry-Run Review"),
            "res_model": "l10n_am.einvoice.api.dry.run.review",
            "res_id": review.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_call_mcp(self):
        raise UserError(_(
            "HayHashvapah MCP calls are blocked in Odoo until the exact MCP repo/transport, "
            "tool contract, credentials policy, certificate policy, SRC schema mapping, and "
            "CPA/SRC approvals are supplied."
        ))

    def action_submit_to_taxservice(self):
        raise UserError(_(
            "taxservice.am submission is blocked in Odoo. Prepare a local payload only; "
            "do not submit until live Tax Service approval and credential/certificate custody are approved."
        ))

    def action_fetch_taxservice_status(self):
        raise UserError(_("Tax Service status polling is blocked until the approved MCP connector exists."))

    def action_cancel_taxservice_document(self):
        raise UserError(_("Tax Service cancellation is blocked until the approved MCP connector exists."))

    def action_verify_signature_evidence(self):
        raise UserError(_("Signature verification is blocked until the approved MCP connector exists."))

    def _build_payload(self):
        self.ensure_one()
        document = self.document_id
        if document.state == "draft" or not document.raw_payload:
            raise UserError(_(
                "Generate the local draft XML before preparing a HayHashvapah MCP payload."
            ))
        lines = []
        for line in document.line_ids:
            lines.append({
                "description": line.name or "",
                "quantity": line.quantity or 0.0,
                "unitPrice": self._round_amd(line.unit_price),
                "netAmount": self._round_amd(line.line_extension_amount),
                "vatRate": line.tax_rate or 0.0,
                "vatAmount": self._round_amd(line.tax_amount),
                "lineTotal": self._round_amd(line.line_extension_amount_with_tax),
            })
        return {
            "schema": PAYLOAD_SCHEMA,
            "source": {
                "system": "odoo",
                "module": "l10n_am_einvoice",
                "documentModel": "l10n_am.einvoice.document",
                "documentId": document.id,
                "documentState": document.state,
                "moveId": document.move_id.id,
                "rawPayloadChecksum": document.xml_checksum or "",
            },
            "profile": {
                "profileId": self.profile_id.id,
                "mode": self.profile_id.mode,
                "contractStatus": self.profile_id.contract_status,
                "toolName": self.tool_name,
                "exactMcpRepoUrl": self.profile_id.exact_mcp_repo_url or "",
                "exactMcpServerRepoUrl": self.profile_id.exact_mcp_repo_url or "",
                "fiscalEngineSourceRepoUrl": self.profile_id.fiscal_engine_source_repo_url or "",
                "fiscalEngineSourceRef": self.profile_id.fiscal_engine_source_ref or "",
                "fiscalEngineSourceRole": self.profile_id.fiscal_engine_source_role or "",
                "privateHayhashvapahAppRepoUrl": self.profile_id.private_app_repo_url or "",
                "privateHayhashvapahAppRepoRef": self.profile_id.private_app_repo_ref or "",
                "privateHayhashvapahAppHead": self.profile_id.private_app_head or "",
                "privateHayhashvapahAppEntrypointPaths": [
                    path for path in (self.profile_id.private_app_entrypoint_paths or "").splitlines()
                    if path.strip()
                ],
                "privateHayhashvapahAppContainsMcpServer": bool(
                    self.profile_id.private_app_contains_mcp_server_entrypoint
                ),
                "githubDiscoveryObservedAt": self.profile_id.github_discovery_observed_at or "",
                "githubDiscoveryMethod": self.profile_id.github_discovery_method or "",
                "githubDiscoveryOwnerScope": self.profile_id.github_discovery_owner_scope or "",
                "githubDiscoveryAuthAccount": self.profile_id.github_discovery_auth_account or "",
                "githubDiscoveryVisibleRepoCounts": self.profile_id.github_discovery_visible_repo_counts or "",
                "githubDiscoveryDirectMcpRepoProbeResults": [
                    line for line in (self.profile_id.direct_mcp_repo_probe_results or "").splitlines()
                    if line.strip()
                ],
                "githubDiscoveryCodeSearchSummary": [
                    line for line in (self.profile_id.github_code_search_summary or "").splitlines()
                    if line.strip()
                ],
                "privateHayhashvapahAppTreePathCount": self.profile_id.private_app_tree_path_count,
                "privateHayhashvapahAppMcpCodeHitCount": self.profile_id.private_app_mcp_code_hit_count,
                "platformMaxReferenceRepoUrl": self.profile_id.platform_max_reference_repo_url or "",
                "platformMaxReferenceRef": self.profile_id.platform_max_reference_ref or "",
                "platformMaxReferencePaths": [
                    path for path in (self.profile_id.platform_max_reference_paths or "").splitlines()
                    if path.strip()
                ],
                "platformMaxTreePathCount": self.profile_id.platform_max_tree_path_count,
                "platformMaxIntegrationProductPathCount": (
                    self.profile_id.platform_max_integration_product_path_count
                ),
                "platformMaxMcpPathCount": self.profile_id.platform_max_mcp_path_count,
                "platformMaxHayhashvapahPathCount": self.profile_id.platform_max_hayhashvapah_path_count,
                "platformMaxReviewStatus": self.profile_id.platform_max_review_status or "",
                "apiAdapterContractStatus": self.profile_id.api_adapter_contract_status,
                "mcpServerRef": self.profile_id.mcp_server_ref or "",
            },
            "toolContract": {
                "toolName": self.tool_contract_id.tool_name or self.tool_name,
                "phase": self.tool_contract_id.phase or "",
                "schemaChecksum": self.tool_contract_id.schema_checksum or "",
                "enabledByDefault": bool(self.tool_contract_id.enabled_by_default),
                "networkCallAllowed": bool(self.tool_contract_id.network_call_allowed),
                "approvalRequired": bool(self.tool_contract_id.approval_required),
            },
            "invoice": {
                "number": document.move_id.name or document.name or "",
                "issueDate": document.issue_date.isoformat() if document.issue_date else "",
                "creationDate": document.issue_date.isoformat() if document.issue_date else "",
                "dueDate": document.due_date.isoformat() if document.due_date else "",
                "currency": document.currency_id.name or "AMD",
                "transactionType": document.src_transaction_type or "",
                "supplier": {
                    "name": document.seller_name or "",
                    "taxId": self._normalize_hvhh(document.seller_tax_id),
                    "vatId": self._normalize_hvhh(document.seller_tax_id),
                    "address": document.seller_address or "",
                },
                "buyer": {
                    "name": document.buyer_name or "",
                    "taxId": self._normalize_hvhh(document.buyer_tax_id),
                    "address": document.buyer_address or "",
                },
                "lines": lines,
                "totals": {
                    "totalNet": self._round_amd(document.line_extension_amount),
                    "totalVat": self._round_amd(sum(document.line_ids.mapped("tax_amount"))),
                    "totalAmount": self._round_amd(document.payable_amount),
                },
            },
            "safety": {
                "draftOnly": True,
                "mcpCallBlocked": True,
                "taxserviceSubmissionBlocked": True,
                "credentialsIncluded": False,
                "privateKeyIncluded": False,
                "odooAccountingMutation": False,
            },
        }

    @staticmethod
    def _round_amd(value):
        try:
            return int(round(float(value or 0.0)))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _normalize_hvhh(value):
        digits = re.sub(r"\D", "", value or "")
        if len(digits) > 8 and digits.startswith("374"):
            digits = digits[-8:]
        return digits[-8:] if len(digits) >= 8 else digits


class ArmeniaEInvoiceMCPAnswerPreviewWizard(models.TransientModel):
    _name = "l10n_am.einvoice.mcp.answer.preview.wizard"
    _description = "Armenia HayHashvapah MCP Answer Preview Wizard"

    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        required=True,
        default=lambda self: self.env.ref(
            "l10n_am_einvoice.hayhashvapah_mcp_profile_disabled",
            raise_if_not_found=False,
        ),
    )
    answer_payload = fields.Text(required=True)

    def action_create_preview(self):
        self.ensure_one()
        preview = self.env["l10n_am.einvoice.mcp.answer.preview"].create(
            self._prepare_preview_values()
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Answer Preview"),
            "res_model": "l10n_am.einvoice.mcp.answer.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_preview_values(self):
        self.ensure_one()
        payload_text = self.answer_payload or ""
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        base_values = self._base_preview_values(payload_hash)
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["valid_json"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }
        if not isinstance(payload, dict):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["json_object"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }
        answers = self._answers_from_payload(payload)
        if not isinstance(answers, dict):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["answers"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }

        answered_keys = [
            key for key in MCP_ANSWER_KEYS
            if self._answer_value(answers, key)
        ]
        answered_set = set(answered_keys)
        missing_keys = [key for key in MCP_ANSWER_KEYS if key not in answered_set]
        unknown_keys = sorted(set(answers) - set(MCP_ANSWER_KEYS))
        invalid_values = self._invalid_values(answers)
        unsafe_flags = self._unsafe_flags(payload)
        evidence_present = bool(str(payload.get("evidence") or "").strip())
        owner_notes_present = bool(str(payload.get("owner_notes") or "").strip())
        mcp_answered = [key for key in MCP_CONTRACT_ANSWER_KEYS if key in answered_set]
        taxservice_answered = [key for key in TAXSERVICE_ANSWER_KEYS if key in answered_set]
        security_answered = [key for key in SECURITY_ANSWER_KEYS if key in answered_set]
        mcp_missing = [key for key in MCP_CONTRACT_ANSWER_KEYS if key not in answered_set]
        taxservice_missing = [key for key in TAXSERVICE_ANSWER_KEYS if key not in answered_set]
        security_missing = [key for key in SECURITY_ANSWER_KEYS if key not in answered_set]
        approval = self._answer_value(answers, "approval_status")
        dry_run_scope = self._answer_value(answers, "dry_run_payload_validation_scope")
        live_approval = self._answer_value(answers, "live_submission_approval_status")
        contract_ready = (
            not mcp_missing
            and evidence_present
            and not invalid_values
            and not unsafe_flags
        )
        dry_run_ready = (
            contract_ready
            and dry_run_scope in {"validate_only", "prepare_only", "validate_and_prepare"}
            and approval in {
                "approved_for_dry_run_review",
                "approved_for_sandbox_pilot",
                "approved_for_live_pilot",
            }
        )
        sandbox_ready = (
            dry_run_ready
            and not taxservice_missing
            and not security_missing
            and approval in {"approved_for_sandbox_pilot", "approved_for_live_pilot"}
        )
        live_ready = (
            sandbox_ready
            and live_approval in {"approved_for_pilot", "approved_for_production"}
            and approval == "approved_for_live_pilot"
        )
        if unsafe_flags:
            validation_status = "unsafe_payload"
        elif invalid_values:
            validation_status = "invalid_values"
        elif live_ready:
            validation_status = "ready_for_live_review"
        elif sandbox_ready:
            validation_status = "ready_for_sandbox_review"
        elif dry_run_ready:
            validation_status = "ready_for_dry_run_review"
        elif contract_ready:
            validation_status = "ready_for_contract_review"
        elif missing_keys:
            validation_status = "missing_answers"
        elif not evidence_present:
            validation_status = "missing_evidence"
        else:
            validation_status = "missing_answers"
        return {
            **base_values,
            "validation_status": validation_status,
            "answered_key_count": len(answered_keys),
            "missing_key_count": len(missing_keys),
            "unknown_key_count": len(unknown_keys),
            "invalid_value_count": len(invalid_values),
            "mcp_contract_answered_key_count": len(mcp_answered),
            "mcp_contract_missing_key_count": len(mcp_missing),
            "taxservice_answered_key_count": len(taxservice_answered),
            "taxservice_missing_key_count": len(taxservice_missing),
            "security_answered_key_count": len(security_answered),
            "security_missing_key_count": len(security_missing),
            "missing_keys": "\n".join(missing_keys),
            "unknown_keys": "\n".join(unknown_keys),
            "invalid_values": "\n".join(invalid_values),
            "evidence_present": evidence_present,
            "owner_notes_present": owner_notes_present,
            "exact_repo_url_present": "exact_mcp_repo_url" in answered_set,
            "mcp_transport_present": "mcp_transport" in answered_set,
            "tool_contract_review_present": "mcp_tool_contract_review" in answered_set,
            "dry_run_scope_present": "dry_run_payload_validation_scope" in answered_set,
            "sandbox_credentials_reference_present": "taxservice_sandbox_credentials" in answered_set,
            "credential_policy_present": "credentials_custody_policy" in answered_set,
            "certificate_policy_present": "certificate_custody_policy" in answered_set,
            "src_schema_mapping_present": "src_einvoice_schema_mapping" in answered_set,
            "signature_policy_present": "signature_workflow_policy" in answered_set,
            "pilot_scope_present": "pilot_company_scope" in answered_set,
            "live_submission_approval_present": "live_submission_approval_status" in answered_set,
            "approval_status_present": "approval_status" in answered_set,
            "ready_for_connector_contract_review": contract_ready,
            "ready_for_dry_run_connector_review": dry_run_ready,
            "ready_for_taxservice_sandbox_review": sandbox_ready,
            "ready_for_live_submission_review": live_ready,
            "ready_for_production_use": False,
            **{flag: flag in unsafe_flags for flag in MCP_UNSAFE_PAYLOAD_FLAGS},
        }

    def _base_preview_values(self, payload_hash):
        return {
            "name": _("HayHashvapah MCP answer preview"),
            "profile_id": self.profile_id.id,
            "payload_hash": payload_hash,
            "expected_answer_key_count": len(MCP_ANSWER_KEYS),
            "answered_key_count": 0,
            "missing_key_count": len(MCP_ANSWER_KEYS),
            "unknown_key_count": 0,
            "invalid_value_count": 0,
            "mcp_contract_answered_key_count": 0,
            "mcp_contract_missing_key_count": len(MCP_CONTRACT_ANSWER_KEYS),
            "taxservice_answered_key_count": 0,
            "taxservice_missing_key_count": len(TAXSERVICE_ANSWER_KEYS),
            "security_answered_key_count": 0,
            "security_missing_key_count": len(SECURITY_ANSWER_KEYS),
            "missing_keys": "\n".join(MCP_ANSWER_KEYS),
            "unknown_keys": "",
            "invalid_values": "",
            "evidence_present": False,
            "owner_notes_present": False,
            "payload_stored": False,
            "answer_body_stored": False,
            **{flag: False for flag in MCP_UNSAFE_PAYLOAD_FLAGS},
        }

    @staticmethod
    def _answers_from_payload(payload):
        answer_template = payload.get("answer_template")
        if isinstance(answer_template, dict) and isinstance(answer_template.get("answers"), dict):
            return answer_template["answers"]
        return payload.get("answers")

    @staticmethod
    def _answer_value(answers, key):
        return str(answers.get(key) or "").strip()

    @staticmethod
    def _invalid_values(answers):
        invalid = []
        for key, allowed_values in MCP_ALLOWED_VALUES.items():
            value = str(answers.get(key) or "").strip()
            if value and value not in allowed_values:
                invalid.append("%s=%s" % (key, value))
        return invalid

    @staticmethod
    def _unsafe_flags(payload):
        containers = [payload]
        for key in ("safety", "flags", "effects"):
            value = payload.get(key)
            if isinstance(value, dict):
                containers.append(value)
        unsafe = set()
        for container in containers:
            for flag in MCP_UNSAFE_PAYLOAD_FLAGS:
                if bool(container.get(flag)):
                    unsafe.add(flag)
        return unsafe
