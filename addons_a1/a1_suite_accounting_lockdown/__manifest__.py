{
    "name": "A1 Suite Accounting Lockdown",
    "summary": "Enforces the external-finance-only accounting boundary",
    "version": "19.0.1.0.2",
    "license": "LGPL-3",
    "author": "A1 Suite",
    "category": "A1 Suite/Security",
    "depends": ["a1_security_lockdown", "account_payment"],
    "data": [
        "security/ir.model.access.csv",
        "views/lockdown_audit_views.xml",
        "data/accounting_lockdown_data.xml",
    ],
    "application": False,
    "installable": True,
    "auto_install": False,
}
