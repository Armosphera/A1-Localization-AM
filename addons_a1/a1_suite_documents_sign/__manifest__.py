# ruff: noqa: B018

{
    "name": "A1 Controlled Documents and Sign-Off",
    "summary": "Immutable document versions and authenticated internal sign-off evidence.",
    "version": "19.0.1.0.0",
    "category": "A1 Suite/Documents",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "mail",
    ],
    "data": [
        "security/document_security.xml",
        "security/ir.model.access.csv",
        "data/document_sequence.xml",
        "data/document_cron.xml",
        "views/signature_wizard_views.xml",
        "views/document_views.xml",
    ],
    "installable": True,
    "application": True,
}
