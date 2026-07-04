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

from odoo import _, api, fields, models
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
PRIVATE_HAYHASHVAPAH_SUITE_HAYHASHVAPAH_PATH_COUNT = 27
GITHUB_DISCOVERY_OBSERVED_AT = "2026-07-04"
GITHUB_DISCOVERY_AUTH_ACCOUNT = "Armosphera"
GITHUB_DISCOVERY_OWNER_SCOPE = "SamStep74, Armosphera"
GITHUB_DISCOVERY_METHOD = "authenticated gh repo list/search/code/tree probes"
GITHUB_DISCOVERY_VISIBLE_REPO_COUNTS = (
    "SamStep74 visible repos: 10; Armosphera visible repos: 20 "
    "(8 private, 12 public) with current GitHub auth."
)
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
    "Armosphera/A1-Suite-Local-MAX tree read: apps/hayhashvapah product integration paths visible; no MCP server path",
    "Armosphera/A1-SMB-CRM-HY-MAX tree read: 214 blob paths; 56 integration paths; config-vault/OAuth registry patterns are reference-only",
    "Armosphera/A1-Platform-MAX tree read: 53 blob paths; 2 integration/product paths; 0 HayHashvapah paths; 0 MCP paths",
))
PRIVATE_HAYHASHVAPAH_APP_TREE_PATH_COUNT = 302
PRIVATE_HAYHASHVAPAH_APP_MCP_CODE_HIT_COUNT = 0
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
PRIVATE_PLATFORM_MAX_TREE_PATH_COUNT = 53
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
            candidate._compute_github_discovery()
            candidate._compute_platform_max_reference()
        return True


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
