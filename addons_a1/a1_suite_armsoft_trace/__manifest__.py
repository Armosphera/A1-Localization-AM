{
    "name": "A1 Suite Armsoft Traceability",
    "summary": "Owner-only supplier, journal, document, invoice, and item trace cockpit",
    "version": "19.0.0.1.0",
    "license": "LGPL-3",
    "author": "A1 Suite",
    "category": "A1 Suite/Finance",
    "depends": ["a1_security_lockdown", "web"],
    "data": [
        "security/armsoft_trace_groups.xml",
        "views/armsoft_trace_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "a1_suite_armsoft_trace/static/src/trace/trace.js",
            "a1_suite_armsoft_trace/static/src/trace/trace.xml",
            "a1_suite_armsoft_trace/static/src/trace/trace.scss",
        ],
    },
    "application": True,
    "installable": True,
    "auto_install": False,
}
