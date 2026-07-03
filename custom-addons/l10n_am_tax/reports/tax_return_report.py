# Part of l10n_am_tax. See LICENSE for copyright/license details.
#
# QWeb report actions and (later) per-type record registrations.

from odoo import _, models


class ArmeniaTaxReturnReport(models.AbstractModel):
    _name = "l10n_am_tax.report"
    _description = "Armenia Tax Return Report Dispatch"

    def _get_report_name(self, o):
        if o.type == "vat":
            return "l10n_am_tax.report_tax_return_vat"
        if o.type == "profit":
            return "l10n_am_tax.report_tax_return_profit"
        if o.type == "employee_income":
            return "l10n_am_tax.report_tax_return_employee"
        raise ValueError("Unknown return type: %s" % o.type)
