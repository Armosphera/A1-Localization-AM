{
    "name": "Armenia - Bank Statement Import",
    "version": "0.1.1",
    "category": "Accounting/Localizations",
    "summary": "Read-only CAMT.052 / MT940 / Armenian bank CSV import lane for Armenian accounting.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "account",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/bank_statement_profiles.xml",
        "views/bank_statement_views.xml",
        "wizard/bank_statement_import_wizard_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
