import base64

from odoo.tests import TransactionCase, tagged

from odoo.addons.l10n_am_bank_import.parsers.generic_csv import parse_generic_csv


@tagged("post_install", "-at_install", "l10n_am_bank_import")
class TestArmeniaBankStatementImport(TransactionCase):
    """Verify bank-statement imports stay in read-only review tables."""

    def _generic_bank_csv(self):
        return (
            "Ամսաթիվ,Արժեքային ամսաթիվ,Փաստաթուղթ,Կոնտրագենտ,Հաշիվ,Նպատակ,Դեբետ,Կրեդիտ\n"
            '03.07.2026,03.07.2026,DOC-001,Customer LLC,AM001,Invoice payment,"0,00","100000,00"\n'
            '03.07.2026,03.07.2026,DOC-002,Supplier LLC,AM002,Supplier payment,"25000,00","0,00"\n'
        )

    def test_seeded_profiles_are_metadata_only(self):
        profiles = self.env["l10n_am.bank.statement.profile"].search([])
        self.assertEqual(len(profiles), 3)
        self.assertEqual(
            set(profiles.mapped("parser_kind")),
            {"camt_052", "mt940", "generic_csv"},
        )
        self.assertTrue(all(profile.active for profile in profiles))
        self.assertEqual(
            self.env["l10n_am.bank.statement.run"].search_count([]),
            0,
            "Seeded bank profiles must not create import runs.",
        )

    def test_generic_csv_parser_handles_armenian_headers(self):
        profile = self.env.ref("l10n_am_bank_import.bank_profile_generic_csv")
        parsed = parse_generic_csv(self._generic_bank_csv(), **profile.get_parser_settings())

        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["ref"], "DOC-001")
        self.assertEqual(parsed[0]["credit"], 100000.0)
        self.assertEqual(parsed[1]["ref"], "DOC-002")
        self.assertEqual(parsed[1]["debit"], 25000.0)
        self.assertEqual(parsed[0]["date"].isoformat(), "2026-07-03")

    def test_wizard_imports_generic_csv_without_accounting_mutation(self):
        profile = self.env.ref("l10n_am_bank_import.bank_profile_generic_csv")
        before_move_count = self.env["account.move"].search_count([])
        before_move_line_count = self.env["account.move.line"].search_count([])

        wizard = self.env["l10n_am.bank.statement.import.wizard"].create({
            "profile_id": profile.id,
            "parser_kind_override": "generic_csv",
            "source_file_name": "armenian-bank-statement.csv",
            "source_file": base64.b64encode(self._generic_bank_csv().encode("utf-8")),
        })
        action = wizard.action_import_statement()
        run = self.env["l10n_am.bank.statement.run"].browse(action["res_id"])

        self.assertTrue(run.exists())
        self.assertEqual(run.state, "parsed")
        self.assertEqual(run.parser_kind, "generic_csv")
        self.assertEqual(run.line_count, 2)
        self.assertEqual(run.unmatched_line_count, 2)
        self.assertEqual(run.matched_line_count, 0)
        self.assertEqual(run.period_start.isoformat(), "2026-07-03")
        self.assertEqual(run.period_end.isoformat(), "2026-07-03")
        self.assertEqual(run.total_debit, 25000.0)
        self.assertEqual(run.total_credit, 100000.0)
        self.assertEqual(run.balance_difference, -75000.0)
        self.assertEqual(len(run.line_ids), 2)
        self.assertEqual(set(run.line_ids.mapped("ref")), {"DOC-001", "DOC-002"})
        self.assertEqual(self.env["account.move"].search_count([]), before_move_count)
        self.assertEqual(self.env["account.move.line"].search_count([]), before_move_line_count)
