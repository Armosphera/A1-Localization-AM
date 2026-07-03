{
    "name": "Armenia - Tax Reports",
    "version": "0.1.1",
    "category": "Accounting/Localizations",
    "summary": "Armenian VAT, profit tax, and employee income withholding declarations (DRAFT).",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "reports/templates/tax_return_templates.xml",
        "reports/tax_return_report_views.xml",
        "views/tax_return_views.xml",
        "wizard/vat_return_wizard_views.xml",
        "wizard/profit_tax_wizard_views.xml",
        "wizard/employee_withholding_wizard_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
