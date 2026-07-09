{
    "name": "Armenia - ARLIS N 39-Ն COA Reference",
    "version": "0.1.0",
    "category": "Accounting/Localizations/Account Charts",
    "summary": "Official ARLIS N 39-Ն chart of accounts as reference + mapping layer. NOT authoritative for legal accounting; the existing l10n_am module remains the customer-facing chart.",
    "description": """
Armenia - ARLIS N 39-Ն Chart of Accounts Reference
======================================================

Stores the official ARLIS N 39-Ն (Ministry of Finance of Armenia,
adopted 19.03.2026, in force 20.03.2026, V. Hovhannisyan) chart as
**reference data + mapping layer**. The chart is exemplary per §2
of the act ("չնայած հաշվային պլանը պարտադիր բնույթ չի կրում" = "not mandatory
in nature"), so this module is a reference, not a constraint.

Coexistence
-----------

This module deliberately **does not** replace ``l10n_am``. The 92
DRAFT accounts in ``l10n_am`` remain the customer-facing chart. This
module adds:

- ``a1.coa.source`` — the ARLIS source metadata (act number, dates,
  document SHA-256).
- ``a1.coa.version`` — versioned reference snapshots of the chart.
- ``a1.coa.account`` — the 9 classes + curated accounts (seeding the
  full chart is a one-time curated extraction per spec §4.6).
- ``a1.coa.mapping`` — source-system-to-reference mappings; requires
  ``approved_by`` (CPA signoff gate).

Mapping strategy
----------------

A1 reporting (``l10n_am_external_finance``) presents data against the
``l10n_am`` chart. ARLIS N 39-Ն mappings enable cross-comparison
with peer Armenian companies using the official chart.

Mapping writes require ``approved_by``. This is enforced via
``models.Constraint``; the contract is unforgeable from the UI.

See ``docs/arlis-coa-extraction-spec.md`` §4 for the schema and
``docs/a1-suite-by-odoo-plan-20260709-v2.md`` Phase 5 for the
plan-level rationale.
""",
    "depends": [
        "l10n_am",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/arlis_source.xml",
        "data/arlis_chart_39n.xml",
        "views/arlis_coa_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}