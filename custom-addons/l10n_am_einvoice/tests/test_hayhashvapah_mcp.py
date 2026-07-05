# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# HayHashvapah MCP connector contract tests.

import json

from psycopg2 import IntegrityError

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestHayHashvapahMCP(TransactionCase):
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

    def test_seed_profile_is_disabled_and_no_secret_policy(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        self.assertEqual(profile.mode, "disabled")
        self.assertEqual(profile.contract_status, "missing_exact_repo")
        self.assertEqual(profile.fiscal_engine_source_repo_url, "https://github.com/SamStep74/A1-Localization-AM")
        self.assertEqual(profile.fiscal_engine_source_ref, "SamStep74/A1-Localization-AM@main")
        self.assertEqual(profile.fiscal_engine_source_role, "reference_only")
        self.assertEqual(profile.private_app_repo_url, "https://github.com/Armosphera/A1-SMB-HH-HY-MAX")
        self.assertEqual(
            profile.private_app_repo_ref,
            "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e",
        )
        self.assertEqual(profile.private_app_head, "4f1dac9bf4763b267e07ef5a222fdff95a307d6e")
        self.assertIn("src/server.ts", profile.private_app_entrypoint_paths)
        self.assertIn("src/app.ts", profile.private_app_entrypoint_paths)
        self.assertIn("src/config/env.ts", profile.private_app_entrypoint_paths)
        self.assertIn("src/lib/egress.ts", profile.private_app_entrypoint_paths)
        self.assertIn("src/modules/tax/routes.ts", profile.private_app_entrypoint_paths)
        self.assertIn("src/modules/invoices/routes.ts", profile.private_app_entrypoint_paths)
        self.assertFalse(profile.private_app_contains_mcp_server_entrypoint)
        self.assertEqual(profile.github_discovery_observed_at, "2026-07-05")
        self.assertEqual(profile.github_discovery_auth_account, "Armosphera")
        self.assertIn("SamStep74", profile.github_discovery_owner_scope)
        self.assertIn("20 (8 private, 12 public)", profile.github_discovery_visible_repo_counts)
        self.assertIn("SamStep74/hayhashvapah-mcp: repository_not_resolved", profile.direct_mcp_repo_probe_results)
        self.assertIn("Armosphera/hayhashvapah-mcp: repository_not_resolved", profile.direct_mcp_repo_probe_results)
        self.assertIn("0 explicit MCP hits", profile.github_code_search_summary)
        self.assertIn("302 blob paths; 0 MCP paths", profile.github_code_search_summary)
        self.assertIn("mock/tiknik/signum provider config", profile.github_code_search_summary)
        self.assertIn("config-vault/OAuth registry patterns are reference-only", profile.github_code_search_summary)
        self.assertIn("A1-Platform-MAX tree read: 75 paths", profile.github_code_search_summary)
        self.assertEqual(profile.private_app_tree_path_count, 302)
        self.assertEqual(profile.private_app_mcp_code_hit_count, 0)
        self.assertEqual(profile.platform_max_reference_repo_url, "https://github.com/Armosphera/A1-Platform-MAX")
        self.assertEqual(
            profile.platform_max_reference_ref,
            "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531",
        )
        self.assertIn("src/modules/integrations/routes.ts", profile.platform_max_reference_paths)
        self.assertIn("src/modules/products/modules.ts", profile.platform_max_reference_paths)
        self.assertEqual(profile.platform_max_tree_path_count, 75)
        self.assertEqual(profile.platform_max_integration_product_path_count, 2)
        self.assertEqual(profile.platform_max_mcp_path_count, 0)
        self.assertEqual(profile.platform_max_hayhashvapah_path_count, 0)
        self.assertEqual(profile.platform_max_review_status, "metadata_review_only")
        self.assertIn("reference-only platform/router evidence", profile.platform_max_observed_role)
        self.assertEqual(profile.api_adapter_contract_status, "blocked_pending_review")
        self.assertFalse(profile.exact_mcp_repo_url)
        self.assertEqual(profile.credentials_policy, "not_stored")
        self.assertEqual(profile.certificate_policy, "not_stored")
        self.assertEqual(profile.validate_tool_name, "hayhashvapah.einvoice.validate")
        self.assertEqual(profile.prepare_tool_name, "hayhashvapah.einvoice.prepare")
        self.assertEqual(profile.submit_tool_name, "hayhashvapah.taxservice.submit")

    def test_mcp_profile_review_navigation_is_no_call(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        before_requests = self.env["l10n_am.einvoice.mcp.request"].search_count([])
        before_dry_runs = self.env["l10n_am.einvoice.api.dry.run.review"].search_count([])
        before_contract_reviews = self.env["l10n_am.einvoice.api.adapter.contract.review"].search_count([])

        private_action = profile.action_open_private_github_discovery_queue()
        taxservice_action = profile.action_open_taxservice_endpoint_discovery_queue()
        candidate_action = profile.action_open_api_adapter_candidate()
        endpoint_action = profile.action_open_api_endpoint_contracts()
        tool_action = profile.action_open_mcp_tool_contracts()
        dry_run_action = profile.action_open_api_dry_run_reviews()
        contract_review_action = profile.action_open_api_adapter_contract_reviews()

        self.assertEqual(private_action["res_model"], "l10n_am.einvoice.private.github.discovery.queue")
        self.assertIn(("profile_id", "=", profile.id), private_action["domain"])
        self.assertEqual(taxservice_action["res_model"], "l10n_am.einvoice.taxservice.endpoint.discovery.queue")
        self.assertIn(("profile_id", "=", profile.id), taxservice_action["domain"])
        self.assertEqual(candidate_action["res_model"], "l10n_am.einvoice.api.adapter.candidate")
        self.assertEqual(candidate_action["res_id"], self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate").id)
        self.assertEqual(endpoint_action["res_model"], "l10n_am.einvoice.api.endpoint.contract")
        self.assertEqual(tool_action["res_model"], "l10n_am.einvoice.mcp.tool.contract")
        self.assertEqual(dry_run_action["res_model"], "l10n_am.einvoice.api.dry.run.review")
        self.assertIn(("profile_id", "=", profile.id), dry_run_action["domain"])
        self.assertEqual(contract_review_action["res_model"], "l10n_am.einvoice.api.adapter.contract.review")
        self.assertIn(("profile_id", "=", profile.id), contract_review_action["domain"])
        self.assertEqual(before_requests, self.env["l10n_am.einvoice.mcp.request"].search_count([]))
        self.assertEqual(before_dry_runs, self.env["l10n_am.einvoice.api.dry.run.review"].search_count([]))
        self.assertEqual(before_contract_reviews, self.env["l10n_am.einvoice.api.adapter.contract.review"].search_count([]))
        self.assertEqual(profile.mode, "disabled")
        self.assertEqual(profile.credentials_policy, "not_stored")
        self.assertEqual(profile.certificate_policy, "not_stored")

    def test_private_api_adapter_candidate_is_blocked_and_no_call(self):
        candidate = self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate")
        self.assertEqual(candidate.adapter_kind, "hayhashvapah_max_api")
        self.assertEqual(candidate.proposed_transport, "http_api")
        self.assertEqual(candidate.adapter_status, "blocked_pending_contract")
        self.assertEqual(candidate.repo_url, "https://github.com/Armosphera/A1-SMB-HH-HY-MAX")
        self.assertEqual(
            candidate.repo_ref,
            "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e",
        )
        self.assertEqual(candidate.head_sha, "4f1dac9bf4763b267e07ef5a222fdff95a307d6e")
        self.assertEqual(candidate.runtime_framework, "Fastify TypeScript API")
        self.assertEqual(candidate.package_name, "a1-smb-hh-hy-max")
        self.assertEqual(candidate.package_manifest_path, "package.json")
        self.assertEqual(candidate.server_entrypoint_path, "src/server.ts")
        self.assertEqual(candidate.app_factory_path, "src/app.ts")
        self.assertEqual(candidate.openapi_docs_route, "/docs")
        self.assertEqual(candidate.local_docs_url, "http://localhost:8090/docs")
        self.assertEqual(candidate.dev_command, "npm run dev")
        self.assertEqual(candidate.start_command, "npm run start")
        self.assertEqual(candidate.runtime_review_status, "metadata_review_only")
        self.assertIn("src/server.ts", candidate.entrypoint_paths)
        self.assertIn("src/config/env.ts", candidate.entrypoint_paths)
        self.assertIn("src/lib/egress.ts", candidate.entrypoint_paths)
        self.assertIn("src/modules/tax/routes.ts", candidate.entrypoint_paths)
        self.assertIn("src/modules/invoices/routes.ts", candidate.entrypoint_paths)
        self.assertIn("src/modules/ai/routes.ts", candidate.entrypoint_paths)
        self.assertIn("mock/tiknik/signum", candidate.observed_role)
        self.assertIn("egress guard", candidate.observed_role)
        self.assertFalse(candidate.contains_mcp_server_entrypoint)
        self.assertEqual(candidate.github_discovery_observed_at, "2026-07-05")
        self.assertEqual(candidate.github_discovery_auth_account, "Armosphera")
        self.assertIn("SamStep74", candidate.github_discovery_owner_scope)
        self.assertIn("20 (8 private, 12 public)", candidate.github_discovery_visible_repo_counts)
        self.assertIn("Armosphera/hayhashvapah: repository_not_resolved", candidate.direct_mcp_repo_probe_results)
        self.assertIn("0 explicit MCP hits", candidate.github_code_search_summary)
        self.assertIn("302 blob paths; 0 MCP paths", candidate.github_code_search_summary)
        self.assertIn("mock/tiknik/signum provider config", candidate.github_code_search_summary)
        self.assertIn("config-vault/OAuth registry patterns are reference-only", candidate.github_code_search_summary)
        self.assertIn("A1-Platform-MAX tree read: 75 paths", candidate.github_code_search_summary)
        self.assertEqual(candidate.tree_path_count, 302)
        self.assertEqual(candidate.mcp_code_hit_count, 0)
        self.assertEqual(candidate.connector_vault_reference_repo_url, "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX")
        self.assertEqual(
            candidate.connector_vault_reference_ref,
            "Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1",
        )
        self.assertIn("src/modules/integrations/config-vault.ts", candidate.connector_vault_reference_paths)
        self.assertIn("src/modules/integrations/oauth/registry.ts", candidate.connector_vault_reference_paths)
        self.assertEqual(candidate.connector_vault_tree_path_count, 214)
        self.assertEqual(candidate.connector_vault_mcp_path_count, 0)
        self.assertEqual(candidate.connector_vault_integration_path_count, 56)
        self.assertEqual(candidate.connector_vault_tax_invoice_path_count, 2)
        self.assertEqual(candidate.connector_vault_review_status, "metadata_review_only")
        self.assertIn("integration-vault/OAuth/provider-registry", candidate.connector_vault_observed_role)
        self.assertEqual(candidate.platform_max_reference_repo_url, "https://github.com/Armosphera/A1-Platform-MAX")
        self.assertEqual(
            candidate.platform_max_reference_ref,
            "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531",
        )
        self.assertIn("src/modules/integrations/routes.ts", candidate.platform_max_reference_paths)
        self.assertIn("src/modules/products/modules.ts", candidate.platform_max_reference_paths)
        self.assertEqual(candidate.platform_max_tree_path_count, 75)
        self.assertEqual(candidate.platform_max_integration_product_path_count, 2)
        self.assertEqual(candidate.platform_max_mcp_path_count, 0)
        self.assertEqual(candidate.platform_max_hayhashvapah_path_count, 0)
        self.assertEqual(candidate.platform_max_review_status, "metadata_review_only")
        self.assertIn("reference-only platform/router evidence", candidate.platform_max_observed_role)
        self.assertTrue(candidate.dry_run_payload_only)
        self.assertTrue(candidate.requires_owner_approval)
        self.assertTrue(candidate.requires_tool_contract_review)
        self.assertTrue(candidate.requires_credential_policy)
        self.assertTrue(candidate.requires_taxservice_sandbox_approval)
        self.assertTrue(candidate.requires_src_schema_mapping)
        self.assertFalse(candidate.calls_enabled)
        self.assertFalse(candidate.connects_to_taxservice)
        self.assertFalse(candidate.reads_credentials)
        self.assertFalse(candidate.stores_credentials)
        self.assertFalse(candidate.stores_private_keys)
        self.assertFalse(candidate.signs_einvoices)
        self.assertFalse(candidate.submits_einvoices)
        self.assertFalse(candidate.posts_journals)
        self.assertFalse(candidate.creates_odoo_records)
        self.assertEqual(candidate.endpoint_contract_count, 14)

    def test_private_github_discovery_queue_is_metadata_only(self):
        rows = self.env["l10n_am.einvoice.private.github.discovery.queue"].search([])
        self.assertEqual(len(rows), 9)
        by_key = {row.queue_key: row for row in rows}
        self.assertEqual(set(by_key), {
            "direct_mcp_repo_probes",
            "samstep74_hayhashvapah_access_preflight",
            "private_hayhashvapah_max_api",
            "private_suite_hayhashvapah_app",
            "connector_vault_reference",
            "platform_max_reference",
            "api_endpoint_contract_catalog",
            "mcp_tool_contract_catalog",
            "hayhashvapah_answer_preview_status",
        })

        self.assertEqual(by_key["direct_mcp_repo_probes"].discovery_status, "not_resolved")
        self.assertFalse(by_key["direct_mcp_repo_probes"].exact_mcp_repo_resolved)
        self.assertEqual(
            by_key["direct_mcp_repo_probes"].next_action_code,
            "provide_exact_mcp_repo_url",
        )
        self.assertIn("SamStep74", by_key["direct_mcp_repo_probes"].source_scope)

        access = by_key["samstep74_hayhashvapah_access_preflight"]
        self.assertEqual(access.evidence_type, "access_preflight")
        self.assertEqual(access.discovery_status, "access_limited")
        self.assertEqual(
            access.repo_url,
            "https://github.com/SamStep74/HayHashvapah-iOS-iPadOS-macOS",
        )
        self.assertEqual(
            access.repo_ref,
            "SamStep74/HayHashvapah-iOS-iPadOS-macOS@main",
        )
        self.assertEqual(access.next_action_code, "grant_clone_or_file_tree_access")
        self.assertTrue(access.private_repo_visible)
        self.assertEqual(access.visible_private_repo_count, 4)
        self.assertFalse(access.exact_mcp_repo_resolved)
        self.assertFalse(access.contains_mcp_server_entrypoint)
        self.assertFalse(access.ready_for_contract_review)
        self.assertFalse(access.ready_for_dry_run_review)
        self.assertFalse(access.ready_for_production_use)
        self.assertIn("could not clone", access.notes)
        self.assertIn("no exact standalone MCP server path", access.notes)

        private_app = by_key["private_hayhashvapah_max_api"]
        self.assertEqual(private_app.discovery_status, "private_app_visible")
        self.assertEqual(private_app.repo_url, "https://github.com/Armosphera/A1-SMB-HH-HY-MAX")
        self.assertEqual(
            private_app.repo_ref,
            "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e",
        )
        self.assertEqual(private_app.tree_path_count, 302)
        self.assertEqual(private_app.mcp_code_hit_count, 0)
        self.assertFalse(private_app.contains_mcp_server_entrypoint)

        self.assertEqual(
            by_key["private_suite_hayhashvapah_app"].repo_ref,
            "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1",
        )
        self.assertEqual(by_key["private_suite_hayhashvapah_app"].tree_path_count, 1139)
        self.assertEqual(by_key["private_suite_hayhashvapah_app"].hayhashvapah_path_count, 28)
        self.assertEqual(by_key["private_suite_hayhashvapah_app"].mcp_path_count, 0)

        self.assertEqual(
            by_key["connector_vault_reference"].repo_ref,
            "Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1",
        )
        self.assertEqual(by_key["connector_vault_reference"].tree_path_count, 214)
        self.assertEqual(by_key["connector_vault_reference"].mcp_path_count, 0)

        self.assertEqual(
            by_key["platform_max_reference"].repo_ref,
            "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531",
        )
        self.assertEqual(by_key["platform_max_reference"].tree_path_count, 75)
        self.assertEqual(by_key["platform_max_reference"].hayhashvapah_path_count, 0)

        endpoint_catalog = by_key["api_endpoint_contract_catalog"]
        self.assertEqual(endpoint_catalog.endpoint_contract_count, 14)
        self.assertEqual(endpoint_catalog.dry_run_endpoint_count, 8)
        self.assertEqual(endpoint_catalog.blocked_endpoint_count, 4)
        self.assertEqual(endpoint_catalog.discovery_status, "contract_catalog_ready")

        tool_catalog = by_key["mcp_tool_contract_catalog"]
        self.assertEqual(tool_catalog.tool_contract_count, 6)
        self.assertEqual(tool_catalog.disabled_tool_contract_count, 6)
        self.assertEqual(tool_catalog.next_action_code, "review_mcp_tool_contracts")

        answer_status = by_key["hayhashvapah_answer_preview_status"]
        self.assertEqual(answer_status.discovery_status, "owner_packet_waiting")
        self.assertEqual(answer_status.next_action_code, "fill_hayhashvapah_mcp_answer_packet")
        self.assertFalse(answer_status.ready_for_production_use)

        for row in rows:
            self.assertTrue(row.owner_review_required)
            self.assertFalse(row.starts_mcp_server)
            self.assertFalse(row.connects_to_taxservice)
            self.assertFalse(row.reads_credentials)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.stores_private_keys)
            self.assertFalse(row.signs_einvoices)
            self.assertFalse(row.submits_einvoices)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.creates_odoo_records)
            self.assertFalse(row.clears_owner_gates)

        self.assertEqual(private_app.action_open_candidate()["res_id"], private_app.candidate_id.id)
        self.assertEqual(by_key["direct_mcp_repo_probes"].action_open_profile()["res_model"], "l10n_am.einvoice.mcp.profile")
        self.assertEqual(endpoint_catalog.action_open_endpoint_contracts()["res_model"], "l10n_am.einvoice.api.endpoint.contract")
        self.assertEqual(tool_catalog.action_open_tool_contracts()["res_model"], "l10n_am.einvoice.mcp.tool.contract")
        self.assertEqual(answer_status.action_open_answer_previews()["res_model"], "l10n_am.einvoice.mcp.answer.preview")

        with self.assertRaises(UserError):
            private_app.write({"notes": "unsafe mutation"})
        with self.assertRaises(UserError):
            private_app.unlink()

    def test_taxservice_endpoint_discovery_queue_is_metadata_only(self):
        rows = self.env["l10n_am.einvoice.taxservice.endpoint.discovery.queue"].search([])
        self.assertEqual(len(rows), 7)
        by_key = {row.endpoint_key: row for row in rows}
        self.assertEqual(set(by_key), {
            "taxservice_discovery_summary",
            "e_invoice_portal_root",
            "e_invoice_legacy_invoice_homepage",
            "e_invoice_user_guide_pdf",
            "ews_invoice_service_wsdl",
            "taxservice_root_domain",
            "taxservice_www_root_domain",
        })

        summary = by_key["taxservice_discovery_summary"]
        self.assertEqual(summary.discovery_schema, "odoo_armenia_taxservice_endpoint_discovery_catalog.v1")
        self.assertEqual(summary.integration_status, "metadata_ready_live_taxservice_calls_blocked")
        self.assertEqual(summary.review_status, "metadata_ready")
        self.assertEqual(summary.endpoint_count, 6)
        self.assertEqual(summary.required_endpoint_count, 3)
        self.assertEqual(summary.reachable_endpoint_count, 3)
        self.assertEqual(summary.required_reachable_endpoint_count, 3)
        self.assertEqual(summary.dns_error_count, 2)
        self.assertEqual(summary.http_error_count, 1)
        self.assertEqual(summary.wsdl_operation_count, 40)
        self.assertEqual(summary.wsdl_service_count, 11)
        self.assertEqual(summary.wsdl_soap_host_count, 1)
        self.assertEqual(summary.stored_response_body_count, 0)
        self.assertEqual(summary.soap_request_count, 0)
        self.assertEqual(summary.submission_attempt_count, 0)
        self.assertEqual(summary.next_action_code, "keep_blocked_until_cpa_src_approval")

        portal = by_key["e_invoice_portal_root"]
        self.assertTrue(portal.required_for_review)
        self.assertEqual(portal.http_method, "GET")
        self.assertEqual(portal.review_status, "reachable")
        self.assertEqual(portal.http_status, 200)
        self.assertIn("content-length 6441", portal.metadata_summary)

        legacy = by_key["e_invoice_legacy_invoice_homepage"]
        self.assertFalse(legacy.required_for_review)
        self.assertEqual(legacy.review_status, "review_required")
        self.assertEqual(legacy.http_status, 404)
        self.assertEqual(legacy.error_type, "http_error")

        user_guide = by_key["e_invoice_user_guide_pdf"]
        self.assertTrue(user_guide.required_for_review)
        self.assertEqual(user_guide.http_method, "HEAD")
        self.assertEqual(user_guide.review_status, "reachable")
        self.assertEqual(user_guide.http_status, 200)
        self.assertIn("application/pdf", user_guide.metadata_summary)

        wsdl = by_key["ews_invoice_service_wsdl"]
        self.assertTrue(wsdl.required_for_review)
        self.assertEqual(wsdl.http_method, "GET")
        self.assertEqual(wsdl.review_status, "reachable")
        self.assertEqual(wsdl.http_status, 200)
        self.assertEqual(wsdl.wsdl_operation_count, 40)
        self.assertEqual(wsdl.wsdl_service_count, 11)
        self.assertEqual(wsdl.wsdl_soap_host_count, 1)
        self.assertIn("InvoiceService", wsdl.metadata_summary)
        self.assertIn("ews.taxservice.am", wsdl.metadata_summary)

        for key in ("taxservice_root_domain", "taxservice_www_root_domain"):
            row = by_key[key]
            self.assertEqual(row.review_status, "review_required")
            self.assertEqual(row.http_status, 0)
            self.assertEqual(row.error_type, "url_error")
            self.assertEqual(row.next_action_code, "review_dns_aliases")

        for row in rows:
            self.assertTrue(row.public_endpoint_metadata_only)
            self.assertFalse(row.calls_taxservice)
            self.assertFalse(row.sends_soap_requests)
            self.assertFalse(row.logs_in)
            self.assertFalse(row.reads_credentials)
            self.assertFalse(row.stores_credentials)
            self.assertFalse(row.stores_private_keys)
            self.assertFalse(row.stores_response_bodies)
            self.assertFalse(row.signs_einvoices)
            self.assertFalse(row.submits_einvoices)
            self.assertFalse(row.polls_taxservice_status)
            self.assertFalse(row.cancels_einvoices)
            self.assertFalse(row.creates_odoo_records)
            self.assertFalse(row.mutates_accounting_records)
            self.assertFalse(row.posts_journals)
            self.assertFalse(row.files_tax_returns)
            self.assertFalse(row.clears_owner_gates)
            self.assertFalse(row.production_ready)

        self.assertEqual(summary.action_open_profile()["res_model"], "l10n_am.einvoice.mcp.profile")
        self.assertEqual(wsdl.action_open_endpoint_contracts()["res_model"], "l10n_am.einvoice.api.endpoint.contract")

        with self.assertRaises(UserError):
            wsdl.write({"notes": "unsafe mutation"})
        with self.assertRaises(UserError):
            wsdl.unlink()

    def test_private_api_adapter_candidate_blocks_unsafe_edits(self):
        candidate = self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate")
        for values in (
            {"calls_enabled": True},
            {"connects_to_taxservice": True},
            {"stores_credentials": True},
            {"stores_private_keys": True},
            {"signs_einvoices": True},
            {"submits_einvoices": True},
            {"posts_journals": True},
            {"creates_odoo_records": True},
            {"proposed_transport": "mcp"},
        ):
            with self.assertRaises(ValidationError):
                candidate.write(values)

    def test_seed_tool_contracts_are_disabled_and_schema_backed(self):
        contracts = self.env["l10n_am.einvoice.mcp.tool.contract"].search([])
        self.assertEqual(len(contracts), 6)
        self.assertEqual(set(contracts.mapped("tool_name")), {
            "hayhashvapah.einvoice.validate",
            "hayhashvapah.einvoice.prepare",
            "hayhashvapah.taxservice.submit",
            "hayhashvapah.taxservice.status",
            "hayhashvapah.taxservice.cancel",
            "hayhashvapah.signature.verify",
        })
        self.assertFalse(any(contracts.mapped("enabled_by_default")))
        self.assertFalse(any(contracts.mapped("network_call_allowed")))
        self.assertFalse(any(contracts.mapped("starts_mcp_server")))
        self.assertFalse(any(contracts.mapped("stores_credentials")))
        self.assertFalse(any(contracts.mapped("stores_private_keys")))
        self.assertFalse(any(contracts.mapped("signs_einvoices")))
        self.assertFalse(any(contracts.mapped("submits_einvoices")))
        self.assertFalse(any(contracts.mapped("posts_journals")))
        self.assertTrue(all(contracts.mapped("schema_checksum")))
        for contract in contracts:
            self.assertEqual(json.loads(contract.input_schema_json)["type"], "object")
            self.assertEqual(json.loads(contract.output_schema_json)["type"], "object")

    def test_private_api_endpoint_contracts_are_seeded_and_no_call(self):
        candidate = self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate")
        endpoints = self.env["l10n_am.einvoice.api.endpoint.contract"].search([
            ("candidate_id", "=", candidate.id),
        ])
        self.assertEqual(len(endpoints), 14)
        self.assertEqual(candidate.endpoint_contract_count, 14)
        self.assertIn("/api/invoices", endpoints.mapped("route_path"))
        self.assertIn("/api/reports/trial-balance", endpoints.mapped("route_path"))
        self.assertIn("/api/reports/vat-return", endpoints.mapped("route_path"))
        self.assertIn("/api/api-keys", endpoints.mapped("route_path"))
        self.assertEqual(
            endpoints.filtered(lambda endpoint: endpoint.odoo_adapter_use == "blocked_state_change").mapped("review_status"),
            ["blocked_unsafe_for_odoo", "blocked_unsafe_for_odoo", "blocked_unsafe_for_odoo"],
        )
        secret_endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_api_key_create")
        self.assertEqual(secret_endpoint.odoo_adapter_use, "blocked_secret_flow")
        self.assertEqual(secret_endpoint.response_policy, "secret_response_forbidden")
        dry_run_routes = endpoints.filtered("safe_for_dry_run_prepare").mapped("route_path")
        self.assertIn("/healthz", dry_run_routes)
        self.assertIn("/api/tax-codes", dry_run_routes)
        self.assertFalse(any(endpoints.mapped("calls_enabled")))
        self.assertFalse(any(endpoints.mapped("connects_to_private_api")))
        self.assertFalse(any(endpoints.mapped("connects_to_taxservice")))
        self.assertFalse(any(endpoints.mapped("reads_credentials")))
        self.assertFalse(any(endpoints.mapped("stores_credentials")))
        self.assertFalse(any(endpoints.mapped("stores_private_keys")))
        self.assertFalse(any(endpoints.mapped("signs_einvoices")))
        self.assertFalse(any(endpoints.mapped("submits_einvoices")))
        self.assertFalse(any(endpoints.mapped("posts_journals")))
        self.assertFalse(any(endpoints.mapped("creates_odoo_records")))
        self.assertFalse(any(endpoints.mapped("mutates_accounting_records")))

    def test_private_api_endpoint_contract_blocks_unsafe_edits(self):
        endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_invoice_list")
        for values in (
            {"calls_enabled": True},
            {"connects_to_private_api": True},
            {"connects_to_taxservice": True},
            {"reads_credentials": True},
            {"stores_credentials": True},
            {"stores_private_keys": True},
            {"signs_einvoices": True},
            {"submits_einvoices": True},
            {"posts_journals": True},
            {"creates_odoo_records": True},
            {"mutates_accounting_records": True},
            {"route_path": "api/invoices"},
        ):
            with self.assertRaises(ValidationError):
                endpoint.write(values)
        blocked = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_invoice_create")
        with self.assertRaises(ValidationError):
            blocked.write({"review_status": "contract_review_required"})
        with self.assertRaises(ValidationError):
            blocked.write({"safe_for_dry_run_prepare": True})

    def test_tool_contract_names_are_unique(self):
        contract = self.env.ref("l10n_am_einvoice.hayhashvapah_tool_prepare")
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.env.cr.savepoint():
            contract.copy({"name": "Duplicate prepare contract"})

    def test_endpoint_contracts_are_unique_per_route(self):
        endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_invoice_list")
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.env.cr.savepoint():
            endpoint.copy({"name": "Duplicate invoice list endpoint"})

    def test_tool_contract_blocks_unsafe_edits(self):
        contract = self.env.ref("l10n_am_einvoice.hayhashvapah_tool_prepare")
        with self.assertRaises(ValidationError):
            contract.write({"enabled_by_default": True})
        with self.assertRaises(ValidationError):
            contract.write({"network_call_allowed": True})
        with self.assertRaises(ValidationError):
            contract.write({"stores_credentials": True})
        with self.assertRaises(ValidationError):
            contract.write({"input_schema_json": "{\"type\":\"array\"}"})

    def test_profile_blocks_secret_storage_policy(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        with self.assertRaises(ValidationError):
            profile.write({"credentials_policy": "external_vault_required"})
        with self.assertRaises(ValidationError):
            profile.write({"certificate_policy": "external_signature_required"})

    def test_answer_preview_blank_packet_stores_only_metadata(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        request_count = self.env["l10n_am.einvoice.mcp.request"].search_count([])
        payload = {
            "answers": {key: "" for key in self.MCP_ANSWER_KEYS},
            "evidence": "",
            "owner_notes": "",
        }
        preview = self._create_answer_preview(payload, profile)

        self.assertEqual(preview.validation_status, "missing_answers")
        self.assertEqual(preview.expected_answer_key_count, 13)
        self.assertEqual(preview.answered_key_count, 0)
        self.assertEqual(preview.missing_key_count, 13)
        self.assertFalse(preview.evidence_present)
        self.assertFalse(preview.payload_stored)
        self.assertFalse(preview.answer_body_stored)
        self.assertFalse(preview.enables_mcp_calls)
        self.assertFalse(preview.connects_to_taxservice)
        self.assertFalse(preview.stores_credentials)
        self.assertFalse(preview.posts_journals)
        self.assertEqual(self.env["l10n_am.einvoice.mcp.request"].search_count([]), request_count)
        self.assertFalse(profile.exact_mcp_repo_url)
        self.assertEqual(profile.mode, "disabled")

    def test_answer_preview_dry_run_scope_can_be_review_ready(self):
        preview = self._create_answer_preview({
            "answers": {
                "exact_mcp_repo_url": "https://github.com/SamStep74/A1-Localization-AM",
                "mcp_transport": "stdio",
                "mcp_server_ref": "hayhashvapah-mcp-local",
                "mcp_tool_contract_review": "private-review-ref://hayhashvapah-tool-contract",
                "dry_run_payload_validation_scope": "validate_and_prepare",
                "approval_status": "approved_for_dry_run_review",
            },
            "evidence": "private-review-ref://hayhashvapah-dry-run-review",
            "owner_notes": "Dry-run review only.",
        })

        self.assertEqual(preview.validation_status, "ready_for_dry_run_review")
        self.assertEqual(preview.mcp_contract_answered_key_count, 6)
        self.assertEqual(preview.mcp_contract_missing_key_count, 0)
        self.assertEqual(preview.taxservice_answered_key_count, 1)
        self.assertEqual(preview.security_answered_key_count, 1)
        self.assertTrue(preview.ready_for_connector_contract_review)
        self.assertTrue(preview.ready_for_dry_run_connector_review)
        self.assertFalse(preview.ready_for_taxservice_sandbox_review)
        self.assertFalse(preview.ready_for_live_submission_review)
        self.assertFalse(preview.ready_for_production_use)
        self.assertTrue(preview.evidence_present)
        self.assertFalse(preview.answer_body_stored)

    def test_answer_preview_rejects_unsafe_activation_flags(self):
        preview = self._create_answer_preview({
            "answers": {
                "exact_mcp_repo_url": "https://github.com/SamStep74/A1-Localization-AM",
                "mcp_transport": "stdio",
                "mcp_server_ref": "hayhashvapah-mcp-local",
                "mcp_tool_contract_review": "private-review-ref://hayhashvapah-tool-contract",
                "dry_run_payload_validation_scope": "validate_and_prepare",
                "approval_status": "approved_for_dry_run_review",
            },
            "evidence": "private-review-ref://hayhashvapah-dry-run-review",
            "enables_mcp_calls": True,
            "connects_to_taxservice": True,
            "stores_private_keys": True,
            "posts_journals": True,
        })

        self.assertEqual(preview.validation_status, "unsafe_payload")
        self.assertTrue(preview.enables_mcp_calls)
        self.assertTrue(preview.connects_to_taxservice)
        self.assertTrue(preview.stores_private_keys)
        self.assertTrue(preview.posts_journals)
        self.assertFalse(preview.ready_for_connector_contract_review)
        self.assertFalse(preview.ready_for_dry_run_connector_review)
        self.assertFalse(preview.ready_for_production_use)
        self.assertFalse(preview.answer_body_stored)

    def test_answer_preview_flags_invalid_policy_values(self):
        preview = self._create_answer_preview({
            "answers": {
                "exact_mcp_repo_url": "https://github.com/SamStep74/A1-Localization-AM",
                "mcp_transport": "unsupported_transport",
                "mcp_server_ref": "hayhashvapah-mcp-local",
                "mcp_tool_contract_review": "private-review-ref://hayhashvapah-tool-contract",
                "dry_run_payload_validation_scope": "validate_and_prepare",
                "approval_status": "approved_for_dry_run_review",
            },
            "evidence": "private-review-ref://hayhashvapah-dry-run-review",
        })

        self.assertEqual(preview.validation_status, "invalid_values")
        self.assertEqual(preview.invalid_value_count, 1)
        self.assertIn("mcp_transport=unsupported_transport", preview.invalid_values)
        self.assertFalse(preview.ready_for_connector_contract_review)

    def test_prepare_payload_from_document_without_external_call(self):
        document = self._generated_document()
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        before_moves = self.env["account.move"].search_count([])
        before_lines = self.env["account.move.line"].search_count([])

        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Local HayHashvapah payload",
            "profile_id": profile.id,
            "document_id": document.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()

        self.assertEqual(request.state, "prepared")
        self.assertTrue(request.payload_json)
        self.assertTrue(request.payload_checksum)
        self.assertEqual(request.tool_name, "hayhashvapah.einvoice.prepare")
        self.assertEqual(request.tool_contract_id.tool_name, "hayhashvapah.einvoice.prepare")
        payload = json.loads(request.payload_json)
        self.assertEqual(payload["schema"], "odoo_armenia_hayhashvapah_einvoice_payload.v1")
        self.assertEqual(payload["toolContract"]["toolName"], "hayhashvapah.einvoice.prepare")
        self.assertEqual(payload["toolContract"]["phase"], "dry_run")
        self.assertTrue(payload["toolContract"]["schemaChecksum"])
        self.assertFalse(payload["toolContract"]["enabledByDefault"])
        self.assertFalse(payload["toolContract"]["networkCallAllowed"])
        self.assertTrue(payload["toolContract"]["approvalRequired"])
        self.assertEqual(payload["invoice"]["transactionType"], "Goods sale")
        self.assertEqual(payload["invoice"]["supplier"]["taxId"], "00000009")
        self.assertEqual(payload["invoice"]["buyer"]["taxId"], "00000001")
        self.assertEqual(payload["profile"]["fiscalEngineSourceRepoUrl"], "https://github.com/SamStep74/A1-Localization-AM")
        self.assertEqual(payload["profile"]["fiscalEngineSourceRef"], "SamStep74/A1-Localization-AM@main")
        self.assertEqual(payload["profile"]["fiscalEngineSourceRole"], "reference_only")
        self.assertEqual(payload["profile"]["privateHayhashvapahAppRepoUrl"], "https://github.com/Armosphera/A1-SMB-HH-HY-MAX")
        self.assertEqual(
            payload["profile"]["privateHayhashvapahAppRepoRef"],
            "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e",
        )
        self.assertEqual(payload["profile"]["privateHayhashvapahAppHead"], "4f1dac9bf4763b267e07ef5a222fdff95a307d6e")
        self.assertIn("src/server.ts", payload["profile"]["privateHayhashvapahAppEntrypointPaths"])
        self.assertIn("src/config/env.ts", payload["profile"]["privateHayhashvapahAppEntrypointPaths"])
        self.assertIn("src/lib/egress.ts", payload["profile"]["privateHayhashvapahAppEntrypointPaths"])
        self.assertIn("src/modules/tax/routes.ts", payload["profile"]["privateHayhashvapahAppEntrypointPaths"])
        self.assertIn("src/modules/invoices/routes.ts", payload["profile"]["privateHayhashvapahAppEntrypointPaths"])
        self.assertFalse(payload["profile"]["privateHayhashvapahAppContainsMcpServer"])
        self.assertEqual(payload["profile"]["githubDiscoveryObservedAt"], "2026-07-05")
        self.assertEqual(payload["profile"]["githubDiscoveryAuthAccount"], "Armosphera")
        self.assertIn("SamStep74", payload["profile"]["githubDiscoveryOwnerScope"])
        self.assertIn("20 (8 private, 12 public)", payload["profile"]["githubDiscoveryVisibleRepoCounts"])
        self.assertIn(
            "SamStep74/hayhashvapah-mcp: repository_not_resolved",
            payload["profile"]["githubDiscoveryDirectMcpRepoProbeResults"],
        )
        self.assertIn(
            "mcp repo:Armosphera/A1-SMB-HH-HY-MAX: 0 explicit MCP hits",
            payload["profile"]["githubDiscoveryCodeSearchSummary"],
        )
        discovery_summary = "\n".join(payload["profile"]["githubDiscoveryCodeSearchSummary"])
        self.assertIn("302 blob paths; 0 MCP paths", discovery_summary)
        self.assertIn("mock/tiknik/signum provider config", discovery_summary)
        self.assertIn("config-vault/OAuth registry patterns are reference-only", discovery_summary)
        self.assertIn("A1-Platform-MAX tree read: 75 paths", discovery_summary)
        self.assertEqual(payload["profile"]["privateHayhashvapahAppTreePathCount"], 302)
        self.assertEqual(payload["profile"]["privateHayhashvapahAppMcpCodeHitCount"], 0)
        self.assertEqual(payload["profile"]["platformMaxReferenceRepoUrl"], "https://github.com/Armosphera/A1-Platform-MAX")
        self.assertEqual(
            payload["profile"]["platformMaxReferenceRef"],
            "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531",
        )
        self.assertIn("src/modules/integrations/routes.ts", payload["profile"]["platformMaxReferencePaths"])
        self.assertIn("src/modules/products/modules.ts", payload["profile"]["platformMaxReferencePaths"])
        self.assertEqual(payload["profile"]["platformMaxTreePathCount"], 75)
        self.assertEqual(payload["profile"]["platformMaxIntegrationProductPathCount"], 2)
        self.assertEqual(payload["profile"]["platformMaxMcpPathCount"], 0)
        self.assertEqual(payload["profile"]["platformMaxHayhashvapahPathCount"], 0)
        self.assertEqual(payload["profile"]["platformMaxReviewStatus"], "metadata_review_only")
        self.assertEqual(payload["profile"]["apiAdapterContractStatus"], "blocked_pending_review")
        self.assertEqual(payload["profile"]["exactMcpServerRepoUrl"], "")
        self.assertEqual(payload["invoice"]["lines"][0]["vatRate"], 20.0)
        self.assertEqual(payload["invoice"]["lines"][0]["vatAmount"], 200)
        self.assertTrue(payload["safety"]["mcpCallBlocked"])
        self.assertTrue(payload["safety"]["taxserviceSubmissionBlocked"])
        self.assertFalse(payload["safety"]["credentialsIncluded"])
        self.assertFalse(payload["safety"]["privateKeyIncluded"])
        self.assertFalse(request.mcp_call_attempted)
        self.assertFalse(request.taxservice_submission_attempted)
        self.assertFalse(request.credentials_stored)
        self.assertFalse(request.private_key_stored)
        self.assertEqual(self.env["account.move"].search_count([]), before_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), before_lines)

    def test_document_action_prepares_local_payload_request(self):
        document = self._generated_document()
        action = document.action_prepare_hayhashvapah_mcp_payload()
        request = self.env["l10n_am.einvoice.mcp.request"].browse(action["res_id"])
        self.assertEqual(request.state, "prepared")
        self.assertEqual(request.document_id, document)
        self.assertEqual(request.request_kind, "prepare")
        self.assertIn("odoo_armenia_hayhashvapah_einvoice_payload.v1", request.payload_json)

    def test_api_dry_run_review_links_prepared_payload_to_safe_endpoints_only(self):
        document = self._generated_document()
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        before_moves = self.env["account.move"].search_count([])
        before_lines = self.env["account.move.line"].search_count([])

        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Local payload for API review",
            "profile_id": profile.id,
            "document_id": document.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()
        action = request.action_prepare_api_dry_run_review()
        review = self.env["l10n_am.einvoice.api.dry.run.review"].browse(action["res_id"])

        self.assertEqual(review.request_id, request)
        self.assertEqual(review.profile_id, profile)
        self.assertEqual(review.payload_schema, "odoo_armenia_hayhashvapah_einvoice_payload.v1")
        self.assertEqual(review.payload_checksum, request.payload_checksum)
        self.assertEqual(review.request_state, "prepared")
        self.assertEqual(review.candidate_id, self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate"))
        self.assertEqual(review.endpoint_contract_count, 8)
        self.assertEqual(review.safe_endpoint_count, 8)
        self.assertEqual(review.non_dry_run_endpoint_count, 0)
        self.assertEqual(review.blocked_endpoint_count, 0)
        self.assertEqual(review.wrong_candidate_endpoint_count, 0)
        self.assertEqual(review.review_status, "ready_for_contract_review")
        self.assertEqual(review.next_action_code, "review_api_adapter_contract")
        self.assertTrue(review.ready_for_adapter_contract_review)
        self.assertIn("/healthz", review.endpoint_contract_ids.mapped("route_path"))
        self.assertIn("/api/reports/trial-balance", review.endpoint_contract_ids.mapped("route_path"))
        self.assertFalse(any(
            review[field_name]
            for field_name in (
                "payload_stored",
                "response_body_stored",
                "stores_response_body",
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
            )
        ))
        self.assertEqual(review.action_open_request()["res_id"], request.id)
        self.assertEqual(review.action_open_candidate()["res_id"], review.candidate_id.id)
        endpoint_action = review.action_open_endpoint_contracts()
        self.assertEqual(endpoint_action["res_model"], "l10n_am.einvoice.api.endpoint.contract")
        self.assertEqual(self.env["account.move"].search_count([]), before_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), before_lines)

    def test_api_dry_run_review_blocks_non_dry_run_or_state_changing_endpoints(self):
        document = self._generated_document()
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        candidate = self.env.ref("l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate")
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Endpoint guard review",
            "profile_id": profile.id,
            "document_id": document.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()
        safe_endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_healthz")
        blocked_endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_invoice_create")
        export_endpoint = self.env.ref("l10n_am_einvoice.hayhashvapah_endpoint_invoice_export_csv")

        Review = self.env["l10n_am.einvoice.api.dry.run.review"]
        for endpoint in (blocked_endpoint, export_endpoint):
            with self.assertRaises(ValidationError):
                Review.create({
                    "name": "Unsafe endpoint review",
                    "request_id": request.id,
                    "candidate_id": candidate.id,
                    "endpoint_contract_ids": [(6, 0, [safe_endpoint.id, endpoint.id])],
                })

        review = Review.create({
            "name": "Safe endpoint review",
            "request_id": request.id,
            "candidate_id": candidate.id,
            "endpoint_contract_ids": [(6, 0, [safe_endpoint.id])],
        })
        with self.assertRaises(ValidationError):
            review.write({"calls_private_api": True})
        with self.assertRaises(ValidationError):
            review.write({"endpoint_contract_ids": [(4, blocked_endpoint.id)]})

    def test_api_dry_run_review_requires_prepared_payload_before_button(self):
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Draft payload review",
            "profile_id": self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled").id,
            "document_id": self._generated_document().id,
            "request_kind": "prepare",
        })
        review = self.env["l10n_am.einvoice.api.dry.run.review"].create({
            "name": "Draft payload review",
            "request_id": request.id,
        })

        self.assertEqual(review.review_status, "blocked_missing_payload")
        self.assertEqual(review.next_action_code, "prepare_local_payload")
        self.assertFalse(review.ready_for_adapter_contract_review)
        self.assertFalse(review.payload_checksum)
        with self.assertRaises(UserError):
            request.action_prepare_api_dry_run_review()

    def test_api_adapter_contract_review_packages_ready_dry_run_without_calls(self):
        document = self._generated_document()
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        before_moves = self.env["account.move"].search_count([])
        before_lines = self.env["account.move.line"].search_count([])

        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Contract review payload",
            "profile_id": profile.id,
            "document_id": document.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()
        dry_run_action = request.action_prepare_api_dry_run_review()
        dry_run = self.env["l10n_am.einvoice.api.dry.run.review"].browse(dry_run_action["res_id"])
        action = dry_run.action_create_api_adapter_contract_review()
        review = self.env["l10n_am.einvoice.api.adapter.contract.review"].browse(action["res_id"])

        self.assertEqual(review.dry_run_review_id, dry_run)
        self.assertEqual(review.request_id, request)
        self.assertEqual(review.profile_id, profile)
        self.assertEqual(review.payload_schema, "odoo_armenia_hayhashvapah_einvoice_payload.v1")
        self.assertEqual(review.payload_checksum, request.payload_checksum)
        self.assertEqual(review.endpoint_contract_count, 8)
        self.assertEqual(review.safe_endpoint_count, 8)
        self.assertEqual(review.blocked_endpoint_count, 0)
        self.assertEqual(review.review_status, "ready_for_owner_review")
        self.assertEqual(review.approval_status, "blocked_pending_owner_review")
        self.assertEqual(review.next_action_code, "review_private_api_contract")
        self.assertTrue(review.ready_for_owner_api_contract_review)
        self.assertEqual(len(review.contract_checksum), 64)
        self.assertEqual(review.adapter_repo_ref, "Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e")
        self.assertEqual(review.suite_app_repo_ref, "Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1")
        self.assertEqual(review.suite_app_path, "apps/hayhashvapah")
        self.assertEqual(review.suite_hayhashvapah_path_count, 28)
        self.assertEqual(review.connector_vault_reference_repo_url, "https://github.com/Armosphera/A1-SMB-CRM-HY-MAX")
        self.assertEqual(
            review.connector_vault_reference_ref,
            "Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1",
        )
        self.assertIn("src/modules/integrations/config-vault.ts", review.connector_vault_reference_paths)
        self.assertEqual(review.connector_vault_tree_path_count, 214)
        self.assertEqual(review.connector_vault_mcp_path_count, 0)
        self.assertEqual(review.connector_vault_integration_path_count, 56)
        self.assertEqual(review.connector_vault_tax_invoice_path_count, 2)
        self.assertEqual(review.connector_vault_review_status, "metadata_review_only")
        self.assertTrue(review.connector_vault_config_review_only)
        self.assertTrue(review.connector_vault_oauth_registry_review_only)
        self.assertTrue(review.connector_vault_requires_owner_approval)
        self.assertTrue(review.connector_vault_external_secret_custody_required)
        self.assertIn("connector-vault reference", review.source_evidence_summary)
        self.assertIn("platform MAX reference", review.source_evidence_summary)
        self.assertEqual(review.platform_max_reference_repo_url, "https://github.com/Armosphera/A1-Platform-MAX")
        self.assertEqual(
            review.platform_max_reference_ref,
            "Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531",
        )
        self.assertIn("src/modules/integrations/routes.ts", review.platform_max_reference_paths)
        self.assertIn("src/modules/products/modules.ts", review.platform_max_reference_paths)
        self.assertEqual(review.platform_max_tree_path_count, 75)
        self.assertEqual(review.platform_max_integration_product_path_count, 2)
        self.assertEqual(review.platform_max_mcp_path_count, 0)
        self.assertEqual(review.platform_max_hayhashvapah_path_count, 0)
        self.assertEqual(review.platform_max_review_status, "metadata_review_only")
        self.assertIn("reference-only platform/router evidence", review.platform_max_observed_role)
        self.assertIn("odoo-armenia-hayhashvapah-mcp-recommended-answer-packet-latest.json", review.owner_answer_packet_ref)
        self.assertFalse(review.adapter_contains_mcp_server_entrypoint)
        self.assertFalse(any(
            review[field_name]
            for field_name in (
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
        ))
        self.assertEqual(review.action_open_dry_run_review()["res_id"], dry_run.id)
        self.assertEqual(review.action_open_request()["res_id"], request.id)
        self.assertEqual(review.action_open_candidate()["res_id"], review.candidate_id.id)
        self.assertEqual(
            review.action_open_endpoint_contracts()["res_model"],
            "l10n_am.einvoice.api.endpoint.contract",
        )
        self.assertEqual(self.env["account.move"].search_count([]), before_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), before_lines)

    def test_api_adapter_contract_review_requires_ready_dry_run_before_button(self):
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Draft contract review",
            "profile_id": self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled").id,
            "document_id": self._generated_document().id,
            "request_kind": "prepare",
        })
        dry_run = self.env["l10n_am.einvoice.api.dry.run.review"].create({
            "name": "Draft contract dry-run",
            "request_id": request.id,
        })
        review = self.env["l10n_am.einvoice.api.adapter.contract.review"].create({
            "name": "Blocked adapter contract review",
            "dry_run_review_id": dry_run.id,
        })

        self.assertEqual(review.review_status, "blocked_missing_dry_run")
        self.assertEqual(review.approval_status, "blocked_pending_owner_review")
        self.assertEqual(review.next_action_code, "prepare_api_dry_run_review")
        self.assertFalse(review.ready_for_owner_api_contract_review)
        with self.assertRaises(UserError):
            dry_run.action_create_api_adapter_contract_review()

    def test_api_adapter_contract_review_rejects_unsafe_flags(self):
        document = self._generated_document()
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Unsafe contract guard",
            "profile_id": self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled").id,
            "document_id": document.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()
        dry_run = self.env["l10n_am.einvoice.api.dry.run.review"].browse(
            request.action_prepare_api_dry_run_review()["res_id"]
        )
        review = self.env["l10n_am.einvoice.api.adapter.contract.review"].create({
            "name": "Unsafe contract guard",
            "dry_run_review_id": dry_run.id,
        })

        for field_name in (
            "calls_private_api",
            "contract_body_stored",
            "clears_owner_gates",
            "connector_vault_oauth_enabled",
            "connector_vault_stores_tokens",
            "connector_vault_live_calls_enabled",
        ):
            with self.assertRaises(ValidationError):
                review.write({field_name: True})

    def test_external_mcp_and_taxservice_actions_are_blocked(self):
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Blocked live connector",
            "profile_id": self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled").id,
            "document_id": self._generated_document().id,
            "request_kind": "prepare",
        })
        for method_name in (
            "action_call_mcp",
            "action_submit_to_taxservice",
            "action_fetch_taxservice_status",
            "action_cancel_taxservice_document",
            "action_verify_signature_evidence",
        ):
            with self.assertRaises(UserError):
                getattr(request, method_name)()
        self.assertTrue(request.mcp_call_blocked)
        self.assertTrue(request.taxservice_submission_blocked)
        self.assertFalse(request.mcp_call_attempted)
        self.assertFalse(request.taxservice_submission_attempted)

    def test_submit_kind_cannot_materialize_before_approval(self):
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "Blocked submit payload",
            "profile_id": self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled").id,
            "document_id": self._generated_document().id,
            "request_kind": "submit",
        })
        with self.assertRaises(UserError):
            request.action_prepare_payload()
        self.assertEqual(request.state, "draft")
        self.assertFalse(request.payload_json)
        self.assertFalse(request.mcp_call_attempted)
        self.assertFalse(request.taxservice_submission_attempted)

    def _generated_document(self):
        company = self.env.ref("base.main_company")
        company.write({"vat": "AM00000009"})
        partner = self.env["res.partner"].create({
            "name": "HayHashvapah Buyer",
            "vat": "AM00000001",
        })
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "company_id": company.id,
            "currency_id": company.currency_id.id,
            "partner_id": partner.id,
            "invoice_date": "2026-06-01",
            "invoice_line_ids": [(0, 0, {
                "name": "MCP smoke service",
                "quantity": 1.0,
                "price_unit": 1000.0,
                "account_id": company.income_account_id.id,
            })],
        })
        move.action_post()
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "HayHashvapah payload source",
            "company_id": company.id,
            "move_id": move.id,
            "partner_id": partner.id,
            "issue_date": "2026-06-01",
            "currency_id": company.currency_id.id,
            "src_transaction_type": "Goods sale",
        })
        document.line_ids.unlink()
        self.env["l10n_am.einvoice.document.line"].create({
            "document_id": document.id,
            "sequence": 10,
            "name": "MCP smoke service",
            "quantity": 1.0,
            "unit_price": 1000.0,
            "tax_rate": 20.0,
            "tax_amount": 200.0,
        })
        xml = self.env["l10n_am.einvoice.ubl"].generate(document)
        document.write({
            "raw_payload": xml,
            "xml_checksum": "payload-checksum",
            "state": "generated",
            "schema_validation_status": "external_validation_required",
            "official_submission_status": "operator_review",
        })
        return document

    def _create_answer_preview(self, payload, profile=None):
        profile = profile or self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        wizard = self.env["l10n_am.einvoice.mcp.answer.preview.wizard"].create({
            "profile_id": profile.id,
            "answer_payload": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        })
        action = wizard.action_create_preview()
        return self.env["l10n_am.einvoice.mcp.answer.preview"].browse(action["res_id"])
