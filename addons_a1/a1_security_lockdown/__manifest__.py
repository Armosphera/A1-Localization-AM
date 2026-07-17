{
    "name": "A1 Security Lockdown",
    "summary": "Groups, password policy, access rules, and safety defaults for A1 Suite",
    "version": "19.0.1.2.0",
    "category": "A1 Suite",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": ["base", "mail", "a1_armsoft_import", "a1_finance_reporting_readonly"],
    "data": [
        "data/security_defaults.xml",
        "security/a1_groups.xml",
        "security/ir.model.access.csv",
    ],
    "installable": True,
    "application": False,
}
