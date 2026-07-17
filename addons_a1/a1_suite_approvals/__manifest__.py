{
    "name": "A1 Governed Approvals",
    "summary": "Company-scoped, immutable approval requests with ordered review and owner finalization.",
    "version": "19.0.1.0.0",
    "category": "A1 Suite/Operations",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "mail",
        "base_tier_validation",
    ],
    "data": [
        "security/approval_security.xml",
        "security/ir.model.access.csv",
        "data/approval_sequence.xml",
        "data/approval_defaults.xml",
        "data/approval_cron.xml",
        "views/approval_views.xml",
    ],
    "installable": True,
    "application": True,
}

