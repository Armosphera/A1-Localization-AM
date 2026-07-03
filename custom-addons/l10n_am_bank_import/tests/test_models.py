# Part of l10n_am_bank_import. See LICENSE for copyright/license details.

import base64
from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_bank_import")
class TestModels(TransactionCase):
    """Tests for profile / run / line / match model behavior."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.amd = cls.env.ref("base.AMD")
        cls.profile_camt = cls.env.ref(
            "l10n_am_bank_import.bank_profile_ameriabank_camt_052"
        )
        cls.profile_csv = cls.env.ref(
            "l10n_am_bank_import.bank_profile_generic_csv"
        )

    def test_get_parser_settings_returns_clean_dict(self):
        settings = self.profile_camt.get_parser_settings()
        self.assertEqual(settings["currency_id"], self.amd)
        self.assertEqual(settings["language"], "hy")

    def test_get_column_map_parses_multiline_mapping(self):
        profile = self.profile_csv
        colmap = profile.get_column_map()
        self.assertEqual(colmap.get("date"), "Ամսաթիվ")
        self.assertEqual(colmap.get("ref"), "Փաստաթուղթ")
        self.assertIn("debit", colmap)
        self.assertIn("credit", colmap)

    def test_profile_default_currency_is_amd(self):
        self.assertEqual(self.profile_camt.currency_id, self.amd)
        self.assertEqual(self.profile_csv.currency_id, self.amd)

    def test_run_idempotency_field_generation(self):
        profile = self.profile_camt
        run = self.env["l10n_am.bank.statement.run"].create({
            "profile_id": profile.id,
            "name": "Idempotency test",
            "parser_kind": "camt_052",
            "currency_id": profile.currency_id.id,
            "period_start": date(2026, 6, 1),
            "period_end": date(2026, 6, 30),
        })
        line = self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id,
            "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1),
            "ref": "REF-IDEMPOTENT",
            "debit": 0.0,
            "credit": 100.0,
        })
        # Signature is deterministic for identical inputs
        second = self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id,
            "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1),
            "ref": "REF-IDEMPOTENT",
            "debit": 0.0,
            "credit": 100.0,
        })
        self.assertEqual(line.statement_signature, second.statement_signature)
        # Different amount → different signature
        third = self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id,
            "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1),
            "ref": "REF-IDEMPOTENT",
            "debit": 0.0,
            "credit": 200.0,
        })
        self.assertNotEqual(line.statement_signature, third.statement_signature)

    def test_run_recompute_totals(self):
        profile = self.profile_camt
        run = self.env["l10n_am.bank.statement.run"].create({
            "profile_id": profile.id,
            "name": "Totals test",
            "parser_kind": "camt_052",
            "currency_id": profile.currency_id.id,
            "period_start": date(2026, 6, 1),
            "period_end": date(2026, 6, 30),
        })
        self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id, "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1), "ref": "X",
            "debit": 100.0, "credit": 0.0,
        })
        self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id, "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1), "ref": "Y",
            "debit": 0.0, "credit": 250.0,
        })
        run.action_recompute_totals()
        self.assertEqual(run.line_count, 2)
        self.assertEqual(run.total_debit, 100.0)
        self.assertEqual(run.total_credit, 250.0)
        self.assertEqual(run.balance_difference, -150.0)

    def test_match_accept_and_reject_update_state(self):
        profile = self.profile_camt
        run = self.env["l10n_am.bank.statement.run"].create({
            "profile_id": profile.id,
            "name": "Match test",
            "parser_kind": "camt_052",
            "currency_id": profile.currency_id.id,
            "period_start": date(2026, 6, 1),
            "period_end": date(2026, 6, 30),
        })
        line = self.env["l10n_am.bank.statement.line"].create({
            "run_id": run.id, "date": date(2026, 6, 1),
            "value_date": date(2026, 6, 1), "ref": "M-1",
            "debit": 100.0, "credit": 0.0,
        })
        match = self.env["l10n_am.bank.statement.match"].create({
            "line_id": line.id,
            "candidate_model": "none",
            "candidate_label": "manual review",
            "state": "suggested",
        })
        match.action_accept()
        self.assertEqual(match.state, "manual")
        self.assertEqual(line.match_state, "manual")
        match.action_reject()
        self.assertEqual(match.state, "rejected")
        self.assertEqual(line.match_state, "rejected")
