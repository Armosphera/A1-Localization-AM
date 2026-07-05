# Armenia Accounting Localization (`l10n_am`)

Odoo Community 19.0 module. Country-localizes the chart of accounts,
taxes, tax groups, fiscal positions, and account-grouping hierarchy for
Armenia.

This module is **part of the Odoo Arm project** at
`/Users/samvelstepanyan/Documents/Odoo Arm/`. The bigger picture lives in
the design doc at
`~/.agent_vault/outputs/odoo-armenia-deep-design-and-research-20260703.md`.

## Status (DRAFT)

The included chart, taxes, fiscal positions, and translations are a
**working development DRAFT**. Each item must be reviewed by an
Armenian CPA before being relied on for production filings.

The existing `chart_source` review-lane model
(`Armenia Chart Review > Import Chart Source`) remains the official
entry point for accountant-supplied chart CSVs. The seeded
`Chart Approval Packets` review gate records accountant approval, CPA
review, tax-mapping review, source references, template evidence, and
zero-side-effect counters before an accountant-approved source
candidate can be created. Once you have a CPA-approved chart, use:

1. **Import** the accountant CSV through `l10n_am_chart_source`.
2. **Validate** — validator checks codes, account types, family coverage.
3. **Replace** — once validated, the production chart CSV at
   `data/template/account.account-am.csv` should be regenerated
   (Sam-managed).

The read-only `Chart Replacement Checklist` combines the latest
chart-load proof and approval packet. In the current development state
it proves the `am` template loads as Armenia's replacement chart, while
production replacement stays blocked until accountant, CPA, tax-mapping,
and source-reference approvals are supplied.

## Chart-template payload

| Element | Count | Status |
|---|---|---|
| `account.chart.template` (the `am` template) | 1 | wired via `@template('am')` decorator |
| `account.account-am.csv` | 92 | DRAFT - CPA review needed |
| `account.group-am.csv` | 24 | DRAFT |
| `account.tax-am.csv` | 4 | DRAFT (VAT 20% sale/purchase, VAT 0% export, profit tax) |
| `account.tax.group-am.csv` | 4 | DRAFT |
| `account.fiscal.position-am.csv` | 2 | DRAFT (Domestic, Foreign) |
| `l10n_am.tax.report.mapping` | 11 | DRAFT metadata-only VAT/profit/withholding mapping catalog |
| `l10n_am.identity.validation.rule` | 5 | DRAFT metadata-only HVHH/phone validation candidates |

The account, account-group, tax-group, and tax-description rows include
draft Armenian labels in Odoo chart-loader translation columns
(`name@hy` / `description@hy`). These labels improve development UX and
review-package completeness, but they are still blocked from production
use until CPA review.

These CSV files are intentionally **not** listed in `__manifest__.py`
as ordinary module data. Odoo's chart loader reads them from
`data/template/` when it loads chart `am` for an Armenia company,
then creates real `account.account`, `account.tax`, `account.group`,
and fiscal-position records scoped to that company.

## Country-localization behavior

* Module declares `countries: ['am']`, `auto_install: ['account']` so
  any Armenian-flagged company auto-installs this module when
  Accounting is enabled.
* The chart template is registered via the abstract
  `account.chart.template` model — `l10n_am/models/template_am.py`
  declares the `@template('am')` overrides including
  `property_account_receivable_id`, `property_account_payable_id`,
  `bank_account_code_prefix`, `cash_account_code_prefix`, and default
  sale/purchase taxes.

## File layout

```
l10n_am/
├── __init__.py
├── __manifest__.py
├── README.md                     (this file)
├── data/
│   ├── account_data.xml          (sets country VAT label)
│   ├── chart_approval_packets.xml (seeded review-only approval packet)
│   ├── identity_validation_rules.xml (metadata-only HVHH/phone candidates)
│   ├── tax_report_mappings.xml   (metadata-only tax report mapping candidates)
│   └── template/
│       ├── account.account-am.csv
│       ├── account.group-am.csv
│       ├── account.tax-am.csv
│       ├── account.tax.group-am.csv
│       └── account.fiscal.position-am.csv
├── models/
│   ├── __init__.py
│   ├── chart_approval_packet.py  (accountant approval gate)
│   ├── chart_load_proof.py       (rollback-only chart-loader proof)
│   ├── chart_replacement_checklist.py (read-only replacement evidence)
│   ├── chart_source.py           (preserved review-lane validator)
│   ├── identity_validation_rule.py (review-only HVHH/phone candidate catalog)
│   ├── tax_report_mapping.py     (CPA-reviewable tax report mapping catalog)
│   └── template_am.py            (chart template registration)
├── wizard/
│   ├── __init__.py
│   ├── chart_source_import_wizard.py
│   └── chart_source_import_wizard_views.xml
├── views/
│   ├── chart_source_views.xml
│   └── identity_validation_views.xml
├── security/
│   └── ir.model.access.csv
└── tests/
    ├── __init__.py
    ├── test_chart_replacement_checklist.py
    ├── test_identity_validation_rule.py
    └── test_chart_template.py
```

## Install / upgrade

```bash
cd "/Users/samvelstepanyan/Documents/Odoo Arm"
docker compose exec -T odoo odoo \
  -d odoo_armenia_dev \
  -u l10n_am \
  --stop-after-init \
  --no-http
```

Verify state:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "
  SELECT name, state, latest_version
  FROM ir_module_module
  WHERE name = 'l10n_am'
  ORDER BY name;
"

./tools/odoo_armenia_sync_check.py \
  --json-out docs/odoo-armenia-sync-check-latest.json \
  --markdown-out docs/odoo-armenia-sync-check-latest.md
```

UI-backed rollback-only chart-load proof:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
import json
proof = env['l10n_am.chart.load.proof'].create({'name': 'Manual rollback chart-load proof'})
proof.action_run_rollback_proof()
env.cr.commit()
print(json.dumps({
    'id': proof.id,
    'state': proof.state,
    'chart_template_code': proof.chart_template_code,
    'account_count': proof.account_count,
    'tax_count': proof.tax_count,
    'missing_required_code_count': proof.missing_required_code_count,
    'pos_receivable_code': proof.pos_receivable_code,
    'rollback_confirmed': proof.rollback_confirmed,
    'journal_posting_attempted': proof.journal_posting_attempted,
}, sort_keys=True))
PY
```

The same proof can be run from Accounting configuration:
`Armenia Chart Review > Run Chart Load Proof`. Saved proof rows are
visible under `Armenia Chart Review > Chart Load Proofs`.

Review-only chart approval packet:

```bash
docker compose exec -T odoo odoo shell -d odoo_armenia_dev --no-http <<'PY'
packet = env.ref('l10n_am.chart_approval_packet_am_draft')
packet.action_evaluate_packet()
env.cr.commit()
print(packet.chart_template_code, packet.state, packet.account_template_rows, packet.tax_template_rows, packet.missing_required_code_count, packet.account_account_count_delta, packet.account_tax_count_delta, packet.journal_posting_attempted)
PY
```

The same packet is visible under
`Armenia Chart Review > Chart Approval Packets`.

Read-only chart replacement checklist:

```bash
docker compose exec -T db psql -U odoo -d odoo_armenia_dev -c "
  SELECT chart_template_code, proof_state, packet_state,
         development_replacement_proven, production_replacement_ready,
         account_count, tax_count, pos_receivable_code,
         rollback_confirmed, next_action
  FROM l10n_am_chart_replacement_checklist_line;
"
```

The same checklist is visible under
`Armenia Chart Review > Chart Replacement Checklist`.

Expected after upgrade:

* `l10n_am` row in `ir_module_module` shows version `0.2.6`, state
  `installed`, `latest_version` matches.
* Sync checker reports 92 accounts, 24 groups, 4 tax groups, 4 taxes,
  and 2 fiscal positions in `data/template/`.
* Chart-load proof reports chart template `am`, country/fiscal country
  `AM`, required codes present, POS receivable `1310`, default sale
  and purchase VAT, rollback confirmed, and no journal posting attempted.
* Chart approval packet reports 92 account template rows, 4 tax
  template rows, 0 missing required codes, 0 account/tax deltas, and
  no journal posting attempted while remaining blocked until approvals
  and source references are supplied.
* Chart replacement checklist reports 1 row, development replacement
  proven, production replacement not ready, 101 proof-loaded accounts,
  4 taxes, POS receivable `1310`, rollback confirmed, zero accounting
  deltas, and next action `accountant_approval`.
* Tax report mapping catalog shows 11 metadata-only rows across VAT,
  profit tax, and employee income-tax withholding. All rows remain
  `needs_cpa_review`, `metadata_only`, and block production.
* Identity validation rule catalog shows 5 read-only candidate rows for
  HVHH/taxpayer ID, Armenia +374 phone format, Yerevan fixed-line codes,
  regional fixed-line codes, and common mobile-prefix review. All rows
  remain `metadata_only`, `candidate_needs_owner_review`, enforcement
  blocked, and store no real identifiers or phone values.

## Owner follow-ups

1. Confirm VAT rate (currently 20%; verify with current Armenian Tax
   Code).
2. Confirm profit-tax rate (currently 18%; was 20% historically,
   dropped to 18% in 2026 budget — verify).
3. Confirm employee income-tax withheld rate (currently omitted; needs
   flat-rate or graduated decision).
4. Approve or replace the draft VAT/profit/withholding box mappings
   before promoting them into native Odoo `account.report` records.
4. CPA review of account codes against real Armenian practice.
5. CPA review of Armenian account-name translations (`name@hy`).
6. Decide on social-security / military-levy handling (currently
   minimal; modeled as separate payable accounts).

## Related modules

* `l10n_am_ai` — Armenian-aware AI/RAG copilot.
* `l10n_am_external_finance` — Source-of-record importer.
* `l10n_am_tax`, `l10n_am_einvoice`, `l10n_am_bank_import` —
  installed draft/review lanes for tax, e-invoicing, and bank import.
