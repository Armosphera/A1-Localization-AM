{
    "name": "A1 Budgeting and Variance Analysis",
    "summary": "Versioned budgets, rolling forecasts, owner approvals, and external-ledger variance analysis.",
    "version": "19.0.1.0.0",
    "category": "A1 Suite/Planning",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "base_tier_validation",
        "a1_finance_reporting_readonly",
    ],
    "data": [
        "security/budget_security.xml",
        "security/ir.model.access.csv",
        "data/tier_definition.xml",
        "views/budget_views.xml",
    ],
    "installable": True,
    "application": True,
}
