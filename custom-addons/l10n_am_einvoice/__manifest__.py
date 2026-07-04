{
    "name": "Armenia - E-Invoice (UBL 2.1)",
    "version": "0.1.11",
    "category": "Accounting/Localizations",
    "summary": "DRAFT UBL 2.1 e-invoice generator for Armenian compliance.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/hayhashvapah_mcp_profile.xml",
        "reports/einvoice_report_views.xml",
        "views/einvoice_views.xml",
        "wizard/einvoice_generate_wizard_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
