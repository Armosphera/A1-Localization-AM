{
    "name": "A1 Dynamic Cash Flow",
    "summary": "Reconciled rolling cash forecasts from external finance, creditor schedules, loans, and bank evidence.",
    "version": "19.0.1.1.0",
    "category": "A1 Suite/Planning",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "a1_suite_budgeting",
    ],
    "external_dependencies": {"python": ["cryptography", "openpyxl"]},
    "data": [
        "security/cashflow_security.xml",
        "security/ir.model.access.csv",
        "data/tier_definition.xml",
        "wizards/import_wizard_views.xml",
        "views/cashflow_views.xml",
        "views/bank_views.xml",
    ],
    "installable": True,
    "application": True,
}
