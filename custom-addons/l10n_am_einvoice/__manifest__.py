{
    "name": "Armenia - E-Invoice (UBL 2.1)",
    "version": "0.1.1",
    "category": "Accounting/Localizations",
    "summary": "DRAFT UBL 2.1 e-invoice generator for Armenian compliance.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "reports/einvoice_report_views.xml",
        "views/einvoice_views.xml",
        "wizard/einvoice_generate_wizard_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
