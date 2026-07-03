# Armenia End-to-End Demo

Sample Armenian data + cross-module exercise runner. Validates that
the Armenia localization add-on suite composes end-to-end.

What it does:

- Bundles 4 sample fixture files:
  - `data/sample_camt_052.xml` - ISO 20022 bank statement (2 entries: one credit, one debit)
  - `data/sample_trial_balance.csv` - 10-line Armenian trial balance in AMD
  - `data/sample_mt940.txt` - SWIFT-format statement (same 2 entries)
  - `data/sample_invoice_data.json` - sample customer invoice payload
- Provides `l10n_am.demo.run` - record that captures one complete
  cross-module exercise (chart load, TB import, bank statement, tax
  return, e-invoice, AI provider default-blocking).
- Provides `l10n_am.demo.run.wizard` - transient that triggers the
  exercise and persists the result.

The wizard flow:

1. Load bundled fixtures; record SHA-256 checksum.
2. Verify Armenian chart is loaded (skips with a clear message if not).
3. Parse the sample CAMT.052 into bank.statement lines.
4. Read the sample trial balance.
5. Trigger the VAT return wizard for June 2026.
6. Verify the UBL 2.1 generator can produce a sample invoice.
7. Verify the AI provider facade returns `blocked_by_policy` on default flags.
8. Finalize the run record with `succeeded` or `partial` based on the 6 flags.

State machine: `draft` -> `in_progress` -> `succeeded` / `partial` /
`failed`. The full step trail is in `step_results_json` (jsonb).

Module layout:

::

    l10n_am_demo/
    |-- __init__.py
    |-- __manifest__.py
    |-- data/
    |   |-- sample_camt_052.xml
    |   |-- sample_trial_balance.csv
    |   |-- sample_mt940.txt
    |   `-- sample_invoice_data.json
    |-- models/
    |   `-- demo_run.py                       (state machine + step trail)
    |-- wizard/
    |   `-- run_demo_wizard.py                (cross-module exercise)
    |-- views/demo_run_views.xml
    |-- wizard/run_demo_wizard_views.xml
    |-- security/ir.model.access.csv
    `-- tests/
        |-- __init__.py
        `-- test_demo_run.py

Test coverage: 4 tests. All pass.

What the demo run does NOT do:

- It does NOT post journal entries.
- It does NOT mutate `account.move` or `account.account` tables outside
  the demo-run record.
- It does NOT call any third-party API.
- It does NOT require network access (all 6 module functions are local).

Out of scope (deferred to v0.2.0):

- A scheduled daily demo (cron) that would auto-run the exercise and
  notify on partial/failed status.
- A real `account.move` creation as part of the sample invoice
  step (today the e-invoice step only validates the sample JSON
  structure and the UBL generator's importability; the actual
  `l10n_am.einvoice.ubl.generate()` call requires a posted move and is
  exercised in `l10n_am_einvoice` tests).
- Cross-period variance comparison (compare demo run #N with
  demo run #N-1).
