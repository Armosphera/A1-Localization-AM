# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# HayHashvapah MCP connector contract tests.

import json

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestHayHashvapahMCP(TransactionCase):
    def test_seed_profile_is_disabled_and_no_secret_policy(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        self.assertEqual(profile.mode, "disabled")
        self.assertEqual(profile.contract_status, "missing_exact_repo")
        self.assertEqual(profile.credentials_policy, "not_stored")
        self.assertEqual(profile.certificate_policy, "not_stored")
        self.assertEqual(profile.validate_tool_name, "hayhashvapah.einvoice.validate")
        self.assertEqual(profile.prepare_tool_name, "hayhashvapah.einvoice.prepare")
        self.assertEqual(profile.submit_tool_name, "hayhashvapah.taxservice.submit")

    def test_profile_blocks_secret_storage_policy(self):
        profile = self.env.ref("l10n_am_einvoice.hayhashvapah_mcp_profile_disabled")
        with self.assertRaises(ValidationError):
            profile.write({"credentials_policy": "external_vault_required"})
        with self.assertRaises(ValidationError):
            profile.write({"certificate_policy": "external_signature_required"})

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
        payload = json.loads(request.payload_json)
        self.assertEqual(payload["schema"], "odoo_armenia_hayhashvapah_einvoice_payload.v1")
        self.assertEqual(payload["invoice"]["transactionType"], "Goods sale")
        self.assertEqual(payload["invoice"]["supplier"]["taxId"], "00000009")
        self.assertEqual(payload["invoice"]["buyer"]["taxId"], "00000001")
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
