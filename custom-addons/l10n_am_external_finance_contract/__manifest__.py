{
    "name": "Armenia - External Finance Contract",
    "version": "0.1.0",
    "category": "Accounting/Localizations",
    "summary": "Runtime-enforced import-only contract: forbids account.move/account.journal writes from any caller outside l10n_am_external_finance.* while a company's a1_accounting_mode == 'import_only'. CPA-approved override available.",
    "description": """
Armenia - External Finance Contract
===================================

Codifies the existing "no posting outside the import wizard" invariant
as a runtime-enforced contract on Odoo's ``account.move`` and
``account.journal`` models.

Modes
-----

- ``import_only`` (recommended, default): any
  ``account.move.create()`` / ``account.move.write()`` /
  ``account.journal.create()`` whose caller is **not** in
  ``odoo.addons.l10n_am_external_finance.*`` raises ``UserError`` and
  is logged to ``a1.accounting.audit.log``.
- ``dual`` (CPA-approved override): any caller may post.

Caller detection
----------------

The contract walks ``sys._getframe`` from the ORM ``create``/``write``
override until it finds a frame whose ``f_globals['__name__']`` starts
with ``odoo.addons.l10n_am_external_finance``. If no such frame is
found, the call is rejected. This is intentional belt-and-suspenders
with the source-of-truth module — we do not modify the import wizard.

Audit log
---------

Every blocked attempt persists one row to
``a1.accounting.audit.log`` with caller module, attempted operation,
user, timestamp, and a redacted JSON payload. The operator UI on
``res.company`` surfaces the last 50 entries.

See ``docs/a1-suite-by-odoo-plan-20260709-v2.md`` §4 (Phase 4) for
the plan-level rationale.
""",
    "depends": [
        "l10n_am",
        "l10n_am_external_finance",
        "account",
    ],
    "data": [
        "security/a1_finance_groups.xml",
        "security/ir.model.access.csv",
        "views/account_mode_views.xml",
        "data/default_mode.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}