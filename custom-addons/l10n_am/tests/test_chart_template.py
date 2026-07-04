import csv
from pathlib import Path

from odoo.exceptions import UserError
from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am")
class TestArmeniaChartTemplate(TransactionCase):
    """Smoke tests for the Armenian chart-template files and rollback proof."""

    def _read_template_csv(self, filename):
        path = Path(get_module_path("l10n_am")) / "data" / "template" / filename
        self.assertTrue(path.exists(), "%s is missing from data/template" % filename)
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def _has_armenian_text(self, value):
        return any("\u0530" <= char <= "\u058f" for char in value or "")

    def test_module_installed(self):
        mod = self.env["ir.module.module"].search([("name", "=", "l10n_am")], limit=1)
        self.assertTrue(mod.exists(), "l10n_am module row missing")
        self.assertEqual(mod.state, "installed")
        self.assertTrue(
            (mod.latest_version or "").startswith("19.0.0.2"),
            "l10n_am version should start with 19.0.0.2; got %s" % mod.latest_version,
        )

    def test_base_am_xml_id_registered(self):
        country = self.env.ref("base.am")
        self.assertEqual(country.code, "AM")

    def test_chart_template_files_have_required_payload(self):
        accounts = self._read_template_csv("account.account-am.csv")
        groups = self._read_template_csv("account.group-am.csv")
        tax_groups = self._read_template_csv("account.tax.group-am.csv")
        taxes = self._read_template_csv("account.tax-am.csv")
        fiscal_positions = self._read_template_csv("account.fiscal.position-am.csv")

        self.assertGreaterEqual(len(accounts), 90)
        self.assertGreaterEqual(len(groups), 20)
        self.assertEqual(len(tax_groups), 4)
        self.assertEqual(len([tax for tax in taxes if tax.get("id")]), 4)
        self.assertEqual(len(fiscal_positions), 2)
        self.assertTrue(all(self._has_armenian_text(row.get("name@hy")) for row in accounts))
        self.assertTrue(all(self._has_armenian_text(row.get("name@hy")) for row in groups))
        self.assertTrue(all(self._has_armenian_text(row.get("name@hy")) for row in tax_groups))
        self.assertTrue(all(self._has_armenian_text(row.get("description@hy")) for row in taxes))

        codes = {row["code"] for row in accounts}
        self.assertFalse([code for code in codes if not code.isdigit()])
        self.assertFalse([code for code in codes if len(code) != 4])
        for code in ("1110", "1210", "1310", "3110", "6110", "7110"):
            self.assertIn(code, codes)

        account_ids = {row["id"] for row in accounts}
        tax_ids = {row["id"] for row in taxes if row.get("id")}
        for xml_id in (
            "am_account_1110",
            "am_account_1210",
            "am_account_1310",
            "am_account_3110",
            "am_account_6110",
            "am_account_7110",
        ):
            self.assertIn(xml_id, account_ids)
        for xml_id in ("am_vat_20_sale", "am_vat_20_purchase"):
            self.assertIn(xml_id, tax_ids)

    def test_relation_headers_use_chart_loader_format(self):
        tax_groups = self._read_template_csv("account.tax.group-am.csv")
        taxes = self._read_template_csv("account.tax-am.csv")
        fiscal_positions = self._read_template_csv("account.fiscal.position-am.csv")

        self.assertIn("country_id", tax_groups[0])
        self.assertIn("tax_receivable_account_id", tax_groups[0])
        self.assertNotIn("country_id/id", tax_groups[0])
        self.assertIn("tax_group_id", taxes[0])
        self.assertIn("country_id", taxes[0])
        self.assertNotIn("tax_group_id/id", taxes[0])
        self.assertIn("country_id", fiscal_positions[0])
        self.assertNotIn("country_id/id", fiscal_positions[0])

    def test_rollback_chart_load_proof_passes_and_persists_only_proof(self):
        Proof = self.env["l10n_am.chart.load.proof"]
        Company = self.env["res.company"]
        marker = "AM Chart Load Proof Rollback"
        before_count = Company.search_count([("name", "ilike", marker)])

        proof = Proof.create({"name": "Automated Armenia chart-load proof"})
        proof.action_run_rollback_proof()

        self.assertEqual(proof.state, "passed", proof.error_message or proof.proof_message)
        self.assertEqual(proof.chart_template_code, "am")
        self.assertEqual(proof.country_code, "AM")
        self.assertEqual(proof.fiscal_country_code, "AM")
        self.assertGreaterEqual(proof.account_count, 90)
        self.assertGreaterEqual(proof.tax_count, 4)
        self.assertEqual(proof.missing_required_code_count, 0)
        self.assertEqual(proof.pos_receivable_code, "1310")
        self.assertEqual(proof.sale_tax_name, "VAT 20%")
        self.assertEqual(proof.purchase_tax_name, "VAT 20%")
        self.assertTrue(proof.rollback_confirmed)
        self.assertFalse(proof.journal_posting_attempted)
        self.assertEqual(Company.search_count([("name", "ilike", marker)]), before_count)

    def test_seeded_chart_approval_packet_blocks_without_side_effects(self):
        packet = self.env.ref("l10n_am.chart_approval_packet_am_draft")
        Source = self.env["l10n_am.chart.source"]
        Account = self.env["account.account"]
        Tax = self.env["account.tax"]
        before_sources = Source.search_count([])
        before_accounts = Account.search_count([])
        before_taxes = Tax.search_count([])

        packet.action_evaluate_packet()

        self.assertEqual(packet.state, "blocked")
        self.assertIn("accountant approval", packet.approval_blockers)
        self.assertGreaterEqual(packet.account_template_rows, 90)
        self.assertGreaterEqual(packet.tax_template_rows, 4)
        self.assertEqual(packet.missing_required_code_count, 0)
        self.assertEqual(packet.non_digit_code_count, 0)
        self.assertEqual(packet.non_4_digit_code_count, 0)
        self.assertFalse(packet.source_write_applied)
        self.assertFalse(packet.journal_posting_attempted)
        with self.assertRaises(UserError):
            packet.action_apply_to_source()
        self.assertEqual(Source.search_count([]), before_sources)
        self.assertEqual(Account.search_count([]), before_accounts)
        self.assertEqual(Tax.search_count([]), before_taxes)

    def test_approved_chart_packet_creates_source_candidate_only(self):
        proof = self.env["l10n_am.chart.load.proof"].create({"name": "Packet approval chart proof"})
        proof.action_run_rollback_proof()
        self.assertEqual(proof.state, "passed")
        packet = self.env.ref("l10n_am.chart_approval_packet_am_draft")
        Account = self.env["account.account"]
        Tax = self.env["account.tax"]
        before_accounts = Account.search_count([])
        before_taxes = Tax.search_count([])
        packet.write({
            "accountant_approval_status": "approved",
            "cpa_review_status": "approved",
            "tax_mapping_review_status": "approved",
            "source_document_reference": "temporary-test-chart-source",
            "approval_reference": "temporary-test-approval",
        })

        packet.action_evaluate_packet()
        self.assertEqual(packet.state, "ready_for_source_apply")

        packet.action_apply_to_source()

        self.assertEqual(packet.state, "applied_to_source")
        self.assertTrue(packet.source_write_applied)
        self.assertTrue(packet.chart_source_id)
        self.assertEqual(packet.chart_source_id.state, "validated")
        self.assertEqual(packet.chart_source_id.source_kind, "accountant_approved")
        self.assertGreaterEqual(packet.chart_source_id.row_count, 90)
        self.assertEqual(packet.chart_source_id.missing_required_count, 0)
        self.assertEqual(packet.account_account_count_delta, 0)
        self.assertEqual(packet.account_tax_count_delta, 0)
        self.assertFalse(packet.journal_posting_attempted)
        self.assertEqual(Account.search_count([]), before_accounts)
        self.assertEqual(Tax.search_count([]), before_taxes)
