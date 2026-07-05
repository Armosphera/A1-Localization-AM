{
    "name": "Armenia - Accounting",
    "icon": "/account/static/description/l10n.png",
    "countries": ["am"],
    "version": "0.2.6",
    "category": "Accounting/Localizations/Account Charts",
    "summary": "Armenian numbered chart of accounts, taxes, fiscal positions.",
    "description": """
Armenia accounting localization (DRAFT).

This module provides an Armenia-localized chart of accounts, tax records,
tax groups, fiscal positions, and account-grouping hierarchy targeted at
Odoo Community 19.0.

Status
======

The included chart, taxes, and fiscal positions are a working DEVELOPMENT
DRAFT. The account codes, account names, and tax rates are derived from
publicly described Armenian accounting practice but **must be signed off
by an Armenian CPA before production use**. See ``README.md`` and
``CHANGELOG.md`` for the validation checklist.

The existing ``chart_source`` review-lane model is preserved for
accountant-supplied chart CSVs and remains the authoritative entry point
for chart upgrades.

Why the module is separate from upstream
========================================

Odoo Community 19.0 does not ship an ``l10n_am`` localization. This
module registers a country-localization via Odoo's standard
``account.chart.template`` mechanism (using the @template decorator on
``account.chart.template`` abstract model) so:

* Armenian companies get the Armenia chart automatically when created.
* Odoo upstream stays untouched and point-release-safe.

Related modules
===============

* ``l10n_am_ai``                - Armenian-aware AI/RAG copilot.
* ``l10n_am_external_finance``  - Optional importer for Armenian TB/GL.
""",
    "depends": [
        "account",
    ],
    "auto_install": ["account"],
    "data": [
        "data/account_data.xml",
        "data/tax_report_mappings.xml",
        "data/chart_approval_packets.xml",
        "data/identity_validation_rules.xml",
        "security/ir.model.access.csv",
        "views/chart_source_views.xml",
        "views/identity_validation_views.xml",
        "wizard/chart_source_import_wizard_views.xml",
    ],
    "demo": [],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
