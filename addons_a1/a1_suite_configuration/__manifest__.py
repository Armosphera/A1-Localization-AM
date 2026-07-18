{
    "name": "A1 Governed Configuration",
    "summary": "Owner-approved operational custom fields without arbitrary code or accounting access.",
    "version": "19.0.1.0.0",
    "category": "A1 Suite/Administration",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "a1_l10n_am",
        "a1_suite_approvals",
    ],
    "data": [
        "security/configuration_security.xml",
        "security/ir.model.access.csv",
        "views/configuration_views.xml",
    ],
    "installable": True,
    "application": True,
}
