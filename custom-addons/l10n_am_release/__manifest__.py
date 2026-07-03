{
    "name": "Armenia - Release Manifest & Project Health",
    "version": "0.1.0",
    "category": "Accounting/Localizations",
    "summary": "Per-module version manifest, project health rollup, and release-tracking records for the Odoo Arm project.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "l10n_am_ai",
        "l10n_am_bank_import",
        "l10n_am_tax",
        "l10n_am_einvoice",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/release_views.xml",
        "wizard/release_snapshot_wizard_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
