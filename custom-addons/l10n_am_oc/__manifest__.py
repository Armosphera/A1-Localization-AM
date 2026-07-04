{
    "name": "Armenia - Operator Checklist",
    "version": "0.19.0",
    "category": "Accounting/Localizations",
    "summary": "Runtime tracker for owner-action items across the Odoo Arm project.",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "l10n_am_ai",
        "l10n_am_tax",
        "l10n_am_einvoice",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/operator_checklist_items.xml",
        "data/recommended_answer_evidence.xml",
        "views/operator_checklist_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
