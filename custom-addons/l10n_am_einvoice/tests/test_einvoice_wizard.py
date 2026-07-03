# Part of l10n_am_einvoice. See LICENSE for copyright/license details.

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestEInvoiceWizard(TransactionCase):
    """Smoke tests for the e-invoice generation wizard."""

    def test_wizard_form_action_registered(self):
        action = self.env.ref(
            "l10n_am_einvoice.einvoice_generate_wizard_action",
            raise_if_not_found=False,
        )
        self.assertTrue(action.exists(), "E-Invoice generation wizard action must be registered")
        self.assertEqual(action.res_model, "l10n_am.einvoice.generate.wizard")

    def test_einvoice_menu_registered(self):
        menu = self.env.ref(
            "l10n_am_einvoice.einvoice_menu", raise_if_not_found=False,
        )
        self.assertTrue(menu.exists(), "E-Invoice top menu must be registered")

    def test_einvoice_ubl_namespace_correct(self):
        """The generator must emit XML under the UBL 2.1 namespace."""
        company = self.env.ref("base.main_company")
        document = self.env["l10n_am.einvoice.document"].new({
            "name": "Namespace smoke",
            "company_id": company.id,
            "partner_id": self.env["res.partner"].create({
                "name": "NS Buyer", "vat": "AM00000001",
            }).id,
            "currency_id": self.env.ref("base.AMD").id,
        })
        xml = self.env["l10n_am.einvoice.ubl"].generate(document)
        self.assertIn(
            'xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"',
            xml,
        )
        self.assertIn(
            'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"',
            xml,
        )
        self.assertIn(
            'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"',
            xml,
        )

    def test_wizard_generates_from_posted_invoice_without_side_effects(self):
        move = self._posted_invoice()
        after_setup_moves = self.env["account.move"].search_count([])
        after_setup_lines = self.env["account.move.line"].search_count([])
        after_setup_payments = self.env["account.payment"].search_count([])

        wizard = self.env["l10n_am.einvoice.generate.wizard"].create({
            "name": "Posted invoice E-Invoice test",
            "move_id": move.id,
        })
        action = wizard.action_run()
        document = self.env["l10n_am.einvoice.document"].browse(action["res_id"])

        self.assertEqual(document.state, "generated")
        self.assertTrue(document.raw_payload)
        self.assertTrue(document.xml_checksum)
        self.assertEqual(len(document.line_ids), 1)
        self.assertEqual(document.schema_validation_status, "external_validation_required")
        self.assertEqual(document.official_submission_status, "operator_review")
        self.assertTrue(document.src_submission_blocked)
        self.assertFalse(document.src_submission_attempted)
        self.assertFalse(document.pki_signing_attempted)
        self.assertFalse(document.provider_upload_attempted)
        self.assertEqual(self.env["account.move"].search_count([]), after_setup_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), after_setup_lines)
        self.assertEqual(self.env["account.payment"].search_count([]), after_setup_payments)

    def test_sign_upload_and_src_submit_actions_are_blocked(self):
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "Blocked e-invoice action test",
            "move_id": self._posted_invoice().id,
            "partner_id": self.env["res.partner"].create({
                "name": "Blocked Buyer",
                "vat": "AM00000002",
            }).id,
        })
        for method_name in (
            "action_sign_in_odoo",
            "action_upload_to_provider",
            "action_submit_to_src",
        ):
            with self.assertRaises(UserError):
                getattr(document, method_name)()
        self.assertTrue(document.src_submission_blocked)
        self.assertFalse(document.src_submission_attempted)
        self.assertFalse(document.pki_signing_attempted)
        self.assertFalse(document.provider_upload_attempted)

    def _posted_invoice(self):
        company = self.env.ref("base.main_company")
        partner = self.env["res.partner"].create({
            "name": "E-Invoice Buyer",
            "vat": "AM00000001",
        })
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "company_id": company.id,
            "currency_id": company.currency_id.id,
            "partner_id": partner.id,
            "invoice_date": "2026-06-01",
            "invoice_line_ids": [(0, 0, {
                "name": "E-invoice smoke service",
                "quantity": 1.0,
                "price_unit": 1000.0,
                "account_id": company.income_account_id.id,
            })],
        })
        move.action_post()
        return move
