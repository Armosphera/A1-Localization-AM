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
        self.assertFalse(profile.exact_mcp_repo_url)
        self.assertEqual(profile.credentials_policy, "not_stored")
        self.assertEqual(profile.certificate_policy, "not_stored")
        self.assertEqual(profile.validate_tool_name, "hayhashvapah.einvoice.validate")
        self.assertEqual(profile.prepare_tool_name, "hayhashvapah.einvoice.prepare")
        self.assertEqual(profile.submit_tool_name, "hayhashvapah.taxservice.submit")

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

    def test_tool_contract_names_are_unique(self):
        contract = self.env.ref("l10n_am_einvoice.hayhashvapah_tool_prepare")
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.env.cr.savepoint():
            contract.copy({"name": "Duplicate prepare contract"})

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
