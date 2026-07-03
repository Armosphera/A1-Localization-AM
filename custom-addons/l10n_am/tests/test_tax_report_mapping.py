import csv
from pathlib import Path

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am")
class TestArmeniaTaxReportMapping(TransactionCase):
    """Verify the tax-report mapping catalog is review metadata only."""

    def test_tax_report_mapping_catalog_coverage(self):
        Mapping = self.env["l10n_am.tax.report.mapping"]
        mappings = Mapping.search([("active", "=", True)])

        self.assertGreaterEqual(len(mappings), 11)
        self.assertEqual(
            set(mappings.mapped("report_kind")),
            {"vat", "profit_tax", "employee_income_tax"},
        )
        self.assertGreaterEqual(len(mappings.filtered(lambda row: row.report_kind == "vat")), 6)
        self.assertGreaterEqual(len(mappings.filtered(lambda row: row.report_kind == "profit_tax")), 4)
        self.assertGreaterEqual(
            len(mappings.filtered(lambda row: row.report_kind == "employee_income_tax")),
            1,
        )
        self.assertTrue(all(row.review_status == "needs_cpa_review" for row in mappings))
        self.assertTrue(all(row.implementation_state == "metadata_only" for row in mappings))
        self.assertTrue(all(row.blocks_production for row in mappings))

    def test_tax_report_mapping_references_existing_draft_taxes(self):
        tax_path = Path(get_module_path("l10n_am")) / "data" / "template" / "account.tax-am.csv"
        with open(tax_path, newline="", encoding="utf-8") as handle:
            taxes = {row["id"]: row for row in csv.DictReader(handle)}

        self.assertEqual(float(taxes["am_vat_20_sale"]["amount"]), 20.0)
        self.assertEqual(float(taxes["am_vat_20_purchase"]["amount"]), 20.0)
        self.assertEqual(float(taxes["am_vat_0_export"]["amount"]), 0.0)
        self.assertEqual(float(taxes["am_profit_tax_18"]["amount"]), 18.0)

        mapped_tax_template_ids = "\n".join(
            value
            for value in self.env["l10n_am.tax.report.mapping"].search([]).mapped("mapped_tax_template_ids")
            if value
        )
        for xmlid in (
            "am_vat_20_sale",
            "am_vat_20_purchase",
            "am_vat_0_export",
            "am_profit_tax_18",
        ):
            self.assertIn(xmlid, mapped_tax_template_ids)

    def test_tax_report_mapping_does_not_create_account_report(self):
        account_report_data = self.env["ir.model.data"].search([
            ("module", "=", "l10n_am"),
            ("model", "in", ("account.report", "account.report.line", "account.report.expression")),
        ])

        self.assertFalse(
            account_report_data,
            "Tax mapping catalog must not create native Odoo account.report records before CPA approval.",
        )
