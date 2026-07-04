# Armenia Tax Reports

Status: **0.1.1 (Phase 5) — DRAFT / audit-only**

Three Armenian tax return wizards + their corresponding PDF reports:

- **VAT return** (monthly / quarterly)
- **Profit tax return** (annual)
- **Employee income tax withholding declaration** (monthly)

> ⚠️ **DRAFT — NOT FOR FILING.** Tax rates, account-tag references, and
> PDF layouts are DRAFT pending CPA review. Every page of every PDF
> report carries a "DRAFT — NOT FOR FILING" stamp, including internally
> reviewed reports. The module never contacts SRC; there is no
> submitter. Audit-only.

What it does:

- Period-bound wizard that aggregates from ``account.move.line``
  (VAT/profit) or ``hr.payslip`` (employee withholding) and persists
  the result as a single ``l10n_am.tax.return`` record with line items.
- State machine: ``draft`` → ``computed`` → ``reviewed``. There is no
  filed state in this module.
- PDF reports for each return type via QWeb (no submitted filing).
- Every return record carries read-only certification/submission safety
  fields. ``action_mark_filed`` is intentionally blocked and raises a
  user-facing error if called by server action, RPC, or test code.
- The generated `docs/odoo-armenia-tax-einvoice-review-package-latest.md`
  handoff consolidates the draft tax mappings, audit-only return posture,
  local-only e-invoice posture, CPA/SRC answer gaps, and production blockers.

DRAFT rates (subject to CPA verification):

- **VAT**: 20% (reduced / 0% for exports/EAEU trade).
- **Profit tax**: 18% (corporate).
- **Employee income tax withholding**: 21.4% (flat-rate approximation;
  Armenian Tax Code may use graduated brackets or a different flat
  rate — verify before filing).

Implementation modules:

- ``models/tax_return.py``: return + return-line records.
- ``models/tax_computation.py``: DRAFT aggregations.
- ``reports/tax_return_report.py``: report dispatch helper.
- ``reports/tax_return_report_views.xml``: three PDF report actions.
- ``reports/templates/tax_return_templates.xml``: three always-watermarked
  QWeb templates.
- ``wizard/*``: VAT, profit-tax, and employee-withholding wizard records
  and views.
- ``views/tax_return_views.xml``: list/form/menu surfaces.
- ``security/ir.model.access.csv``: accounting-user access rules.
- ``tests/*``: post-install smoke and safety tests.

Test coverage: 9 tests across three files; all pass in the focused
post-install suite.

Out of scope for v0.1.1:

- Tag-driven account selection (the DRAFT version uses AR/AP and
  income/expense account-type heuristics; the operator is expected to
  review every line before marking the return reviewed).
- Direct SRC submission (would require a partner adapter and legal/CPA
  certification; not in this phase and intentionally blocked).
- XML export matching SRC schema (planned for v0.2.0 once the DRAFT
  rates are CPA-confirmed).
- Withholding graduated brackets (the flat 21.4% rate is a placeholder).
- Penalties, interest, and prior-period adjustments.
- Cross-period NOL (net operating loss) carry-forward.
