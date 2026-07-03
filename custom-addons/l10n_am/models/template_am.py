# Part of l10n_am. See LICENSE for copyright/license details.
#
# Chart-template registration for the Armenia localization.
#
# In Odoo 19.0, country-localization modules register a chart template by
# inheriting the abstract ``account.chart.template`` model and decorating
# methods with ``@template('am')``. The decorator tells Odoo's chart
# loader to apply the returned data when it loads our chart on a new
# Armenia-flagged company.
#
# Reference: ``odoo/odoo/addons/account/models/chart_template.py`` and the
# closest peer in core ``l10n_tr/models/template_tr.py``.

from odoo import _, models
from odoo.addons.account.models.chart_template import template


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template("am")
    def _get_am_template_data(self):
        return {
            # The default receivable / payable accounts when a company
            # selects the Armenian chart during setup.
            "property_account_receivable_id": "am_account_1310",
            "property_account_payable_id": "am_account_3110",
            # Armenian chart uses 4-digit numeric account codes.
            "code_digits": "4",
            # Default sale/purchase tax when the company uses the chart
            # wizard.
            "property_account_income_categ_id": "am_account_6110",
            "property_account_expense_categ_id": "am_account_7110",
        }

    @template("am", "res.company")
    def _get_am_res_company(self):
        return {
            self.env.company.id: {
                # Country the chart is rooted in.
                "account_fiscal_country_id": "base.am",
                # Auto-generated default-account prefixes for journals.
                "bank_account_code_prefix": "1210",
                "cash_account_code_prefix": "1110",
                "transfer_account_code_prefix": "1120",
                # Default receivable/payable for POS.
                "account_default_pos_receivable_account_id": "am_account_1310",
                "account_default_pos_payable_account_id": "am_account_3110",
                # Foreign-currency revaluation accounts.
                "income_currency_exchange_account_id": "am_account_6310",
                "expense_currency_exchange_account_id": "am_account_7310",
                # Inter-journal suspense account (transient).
                "account_journal_suspense_account_id": "am_account_1630",
                # Default sales/purchase taxes.
                "account_sale_tax_id": "am_vat_20_sale",
                "account_purchase_tax_id": "am_vat_20_purchase",
                # Statutory default tax-calculation rounding (Armenian
                # legal practice: round per line, then aggregate).
                "tax_calculation_rounding_method": "round_per_line",
            },
        }

    @template("am", "account.journal")
    def _get_am_account_journal(self):
        return {
            "cash": {
                "name": _("Cash"),
                "type": "cash",
                "show_on_dashboard": True,
            },
        }
