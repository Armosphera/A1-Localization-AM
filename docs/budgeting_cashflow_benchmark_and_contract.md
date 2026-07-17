# A1 Budgeting and Dynamic Cash-Flow Contract

Decision date: 2026-07-16

## Product decision

A1 Suite will provide two Community-owned modules over the immutable external-finance read model:

- `a1_suite_budgeting` for scenarios, versions, revisions, owner approvals, actual-versus-plan analysis, and rolling forecasts;
- `a1_suite_dynamic_cashflow` for a 13-week operating forecast, longer monthly outlook, creditor and loan schedules, and read-only bank evidence.

Neither module may create or alter `account.move`, `account.move.line`, payments, bank statements, reconciliation records, stock valuation, or any other native Odoo accounting record. Actuals come only from accepted external-finance evidence. Forecast and budget records are planning assumptions, never accounting entries.

## Benchmarks adopted

The design adopts the following currently documented planning patterns:

1. Scenario and version are independent dimensions. At minimum, the system supports Budget, Forecast, Stress, and Actual comparison views.
2. Approval paths are independent of the organization hierarchy and bind a planning unit to scenario, version, company, and optional analytical dimensions.
3. Approved plans are immutable. Changes are made as linked revisions so the original forecast remains available for forecast-bias analysis.
4. Rolling windows support 13, 26, or 52 weeks and 12, 18, or 24 months. The default operating-liquidity view is 13 weeks.
5. Variance evidence includes amount, percentage, favorable/unfavorable direction, source cutoff, source batch identity, and freshness.
6. Planning assumptions, reviewer comments, validation failures, state changes, and approval identity are auditable.
7. A cash forecast reconciles opening balance plus inflows minus outflows to closing balance for every bucket. Missing or unreconciled source evidence is visible and blocks publication.

Primary benchmark references:

- Oracle Planning application design: https://docs.oracle.com/en/cloud/saas/enterprise-performance-management-common/ebest/designing_your_application_design_walkthrough.html
- Oracle approval design: https://docs.oracle.com/en/cloud/saas/enterprise-performance-management-common/ebest/approvals_design_considerations.html
- Oracle rolling-forecast windows: https://docs.oracle.com/en/cloud/saas/planning-budgeting-cloud/epbca/common_enabling_rolling_forecast_100x99baeb9b.html

OCA `mis_builder_budget` has an Odoo 19 package, but its accounting-oriented actuals path is not admitted as A1's source of truth. A1 can later expose a read-only adapter after proving it never reads or writes native Odoo accounting data.

## Operator workbook compatibility

The supplied `Cash Flow template.xlsx` was inspected read-only as a design input. No workbook or client row is copied into the repository.

### Creditor calendar profile

The workbook's creditor sheet establishes these user expectations:

- sequence, source date, organization, purpose, note, currency, FX rate;
- debt, paid amount, remaining amount, payable amount, and due date;
- explicit daily allocations, weekly totals, later monthly allocations, and control differences;
- category/header rows mixed with transaction rows;
- formulas and external workbook references that may not be reproducible outside the originating desktop.

A1 normalizes every payable and each dated allocation. It accepts only header-resolved columns and evaluated numeric values. Missing cached formula results, unsupported external references, duplicate identities, mixed currencies without an approved FX rate, and allocation-to-payable differences are quarantined.

### Loan schedule profile

The workbook's loan sheet establishes these user expectations:

- lender, borrower, operation code, contract, rate, currency, issue date, maturity date, and original principal;
- repeating monthly payment-date, payment-amount, and closing-balance groups;
- annual future amounts and rates after the detailed monthly horizon;
- multiple facilities and leases in one sheet.

A1 stores the facility separately from immutable schedule installments. A change creates a new schedule version; it never rewrites an approved installment history.

The parser is header-driven and customer-neutral. Sheet names and Armenian/English/Russian aliases are profile configuration, not hard-coded customer identities.

## Budget data contract

The planning grain is:

```text
company + scenario + version + period + reporting account
+ optional department + project + partner + product + location + currency
```

Each line carries a semantic flow type:

- `income`: actual is credit minus debit;
- `expense`: actual is debit minus credit;
- `cash_in`: positive expected receipt;
- `cash_out`: positive expected payment;
- `balance`: period-end target, never inferred from a flow without a mapping rule.

Variance is `actual - budget`. Favorability is calculated from the flow type, not inferred from the sign alone. A percentage is omitted when the budget denominator is zero.

## Cash-flow source precedence

Sources are retained separately; one source never overwrites another:

1. reconciled bank transaction actuals;
2. accepted Armsoft/external-finance actuals and exact document obligations;
3. approved creditor and loan schedules;
4. approved budget/forecast assumptions;
5. owner-approved manual scenario adjustments.

Every normalized event records source type, immutable source identity, content hash, source date, expected date, currency, FX identity, counterparty/document references, and reconciliation state. Duplicate source identities with different content are quarantined as corrections and require a new version or source reversal.

## Ameriabank boundary

Ameriabank's official Internet Bank help documents account statements, transaction details, XML transaction export, and CBA-format statement download:

- https://online.ameriabank.am/InternetBank/Resources/Files/Help/hy-AM/AccountsList.htm

Ameriabank's current corporate tariff also lists an Internet Banking API for business, supplied through a private bank link and the client's own approved IP:

- https://ameriabank.am/Portals/0/files/Business/Corporate_tariffs_eng.pdf

No public account-data API schema, authentication contract, sandbox, or redistribution permission was found. Therefore:

- supported now: immutable XML/CBA/MT940 file intake through a deterministic parser profile;
- implemented preflight: a mode-0600 canonical onboarding receipt binds the exact schema and evidence hashes, GET-only paths, authentication method, egress/IP allowlist, secret-store reference, bounded runtime controls, overlap cursor, sandbox tie-out, signed launcher tuple, and owner approval without loading a credential;
- prepared but disabled: the outbound-only data client that will consume the exact bank-supplied contract after the preflight receipt passes;
- prohibited: screen scraping, credential capture, browser automation, payment initiation, write methods, or guessed endpoints;
- live API activation gate: customer agreement, bank entitlement, exact endpoint/schema, test tenant, IP allowlisting, credential custody, rate limits, retention, and signed read-only certification.

## Approval and RBAC

Roles are cumulative and company-scoped:

- Viewer: read approved plans, forecasts, variances, and source status.
- Planner: create and edit drafts and import staged schedules.
- Reviewer: validate, comment, submit, reject, and return drafts.
- Owner approver: approve, supersede, issue revisions, and authorize publication.

No role, including owner approver or superuser, can edit an approved planning version or accepted source evidence in place. State transitions append a value-minimized audit event.

## Publication gates

A budget or cash-flow publication must fail closed unless:

1. all dates, periods, currencies, mappings, and dimensions are valid;
2. duplicate and correction checks pass;
3. creditor allocations equal the payable amount within the configured tolerance;
4. loan installments reconcile to the facility schedule and residual balance;
5. bank opening balance plus movement equals closing balance;
6. the external-finance cutoff and accepted batch identities are recorded;
7. every bucket satisfies opening plus inflows minus outflows equals closing;
8. quarantine contains no blocking issue for the publication scope;
9. owner approval is current and bound to the published content hash.

Live Ameriabank synchronization and customer production enablement remain separate signed compatibility gates.
