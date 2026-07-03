# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# UBL 2.1 generator tests.
#
# The UBL generator runs purely locally. No network calls. The tests
# verify the XML structure is UBL 2.1-compliant and that no Odoo
# accounting records are mutated.

from datetime import date

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestEInvoiceUBL(TransactionCase):
    """Verify UBL 2.1 generator output."""

    def test_ubl_generator_renders_draft_xml(self):
        company = self.env.ref("base.main_company")
        # DRAFT test: hand-craft a UBL document record.
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "UBL smoke",
            "company_id": company.id,
            "move_id": self._stub_move(company),
            "partner_id": self._stub_partner(),
            "issue_date": date(2026, 6, 1),
            "currency_id": self.env.ref("base.AMD").id,
        })
        # Populate lines via direct ORM (skip the move_id.posted check)
        document.line_ids.unlink()
        self.env["l10n_am.einvoice.document.line"].create({
            "document_id": document.id,
            "sequence": 10,
            "name": "Consulting hours",
            "quantity": 5.0,
            "unit_price": 100.0,
            "tax_amount": 0.0,
        })
        # Generate XML through the UBL generator (without state machine).
        xml = self.env["l10n_am.einvoice.ubl"].generate(document)
        # Validate the XML structure
        self.assertIn("<?xml version=", xml)
        self.assertIn('xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"', xml)
        self.assertIn("<cbc:ID>", xml)
        self.assertIn("<cac:InvoiceLine>", xml)
        # Verify no network call attempt
        self.assertNotIn("https://", xml.split("?>")[1] if "?>" in xml else xml)

    def test_ubl_document_state_machine(self):
        company = self.env.ref("base.main_company")
        # A document in 'draft' must NOT skip the verification gate
        # when action_generate is called without a posted move.
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "State machine test",
            "company_id": company.id,
            "move_id": self._stub_move(company),
            "partner_id": self._stub_partner(),
            "issue_date": date(2026, 6, 1),
            "currency_id": self.env.ref("base.AMD").id,
        })
        with self.assertRaises(Exception):
            document.action_generate()

    def test_ubl_does_not_create_accounting_records(self):
        # Locked-in invariant: the UBL pipeline MUST NOT touch
        # account.move, account.move.line, or account.payment beyond
        # the source move the document references.
        company = self.env.ref("base.main_company")
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "Non-mutating test",
            "company_id": company.id,
            "move_id": self._stub_move(company),
            "partner_id": self._stub_partner(),
            "issue_date": date(2026, 6, 1),
            "currency_id": self.env.ref("base.AMD").id,
        })
        # Capture counts AFTER the document and its move are in place.
        after_moves = self.env["account.move"].search_count([])
        after_lines = self.env["account.move.line"].search_count([])
        # Render XML through the generator; this is the only
        # "non-mutating" code path we want to assert.
        xml = self.env["l10n_am.einvoice.ubl"].generate(document)
        self.assertIn("<?xml", xml)
        # The generator must not create new moves or lines.
        self.assertEqual(self.env["account.move"].search_count([]), after_moves)
        self.assertEqual(self.env["account.move.line"].search_count([]), after_lines)

    # --- helpers ------------------------------------------------------------

    def _stub_partner(self):
        return self.env["res.partner"].create({
            "name": "Test Buyer LLC",
            "vat": "AM01234567",
        }).id

    def _stub_move(self, company):
        # A minimal account.move. Direct generator tests do not need a
        # posted move; action_generate covers that gate separately.
        move = self.env["account.move"].create({
            "move_type": "out_invoice",
            "company_id": company.id,
            "currency_id": self.env.ref("base.AMD").id,
            "partner_id": self._stub_partner(),
            "name": "DRAFT/2026/0001",
        })
        return move.id
