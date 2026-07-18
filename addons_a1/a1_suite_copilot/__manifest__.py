# ruff: noqa: B018
{
    "name": "A1 Suite Community Copilot",
    "summary": "Local citation-first copilot with governed Armsoft tasks and channel boundaries.",
    "version": "19.0.0.2.0",
    "category": "A1 Suite/Productivity",
    "author": "A1 Suite",
    "website": "https://example.local/a1-suite",
    "license": "LGPL-3",
    "depends": [
        "a1_security_lockdown",
        "a1_suite_armsoft_trace",
        "web",
    ],
    "data": [
        "security/copilot_security.xml",
        "security/ir.model.access.csv",
        "views/copilot_views.xml",
        "views/voice_receptionist_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "a1_suite_copilot/static/src/copilot/copilot.js",
            "a1_suite_copilot/static/src/copilot/copilot.xml",
            "a1_suite_copilot/static/src/copilot/copilot.scss",
        ],
    },
    "installable": True,
    "application": True,
    "auto_install": False,
}
