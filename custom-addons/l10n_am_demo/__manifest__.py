{
    "name": "Armenia - End-to-End Demo",
    "version": "0.1.0",
    "category": "Accounting/Localizations",
    "summary": "Sample Armenian data + cross-module end-to-end demo run.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "l10n_am_ai",
        "l10n_am_bank_import",
        "l10n_am_tax",
        "l10n_am_einvoice",
        "l10n_am_release",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/demo_run_views.xml",
        "wizard/run_demo_wizard_views.xml",
    ],
    "assets": {
        "demo_fixtures": [
            "data/sample_camt_052.xml",
            "data/sample_trial_balance.csv",
            "data/sample_mt940.txt",
            "data/sample_invoice_data.json",
        ],
    },
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
