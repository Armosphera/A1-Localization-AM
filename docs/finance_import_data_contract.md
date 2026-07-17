# Finance Import Data Contract v0.4

## Boundary

A1 Suite, built on Odoo Community 19 receives daily journal entries only for reporting and analysis. The official accounting package remains the source of truth. Odoo must not become the legal posting engine.

## Supported file formats

v0.4 supports the same normalized journal contract through three adapters:

1. **CSV** — UTF-8 or UTF-8 BOM, recommended for first UAT.
2. **XML** — generic line-element parser with field aliases; production should lock this to the real Armenian Software/Armsoft XML export schema after sample review.
3. **XLSX** — first-sheet/header-row parser; production should lock sheet name and header profile after sample review.

The canonical normalized fields are the same for every format.

## Required canonical fields

| Column | Type | Required | Notes |
|---|---:|---:|---|
| `account_debit` | string | yes | Source-system debit account code. |
| `account_credit` | string | yes | Source-system credit account code. |
| `debit_amount` | decimal | yes | Non-negative. |
| `credit_amount` | decimal | yes | Non-negative. |

`source_row_no` is recommended but optional. If absent, A1 assigns the logical row number during staging.

## Recommended canonical fields

| Column | Type | Notes |
|---|---:|---|
| `source_row_no` | integer | Original row number from source file. |
| `journal_code` | string | Source journal identifier. |
| `document_no` | string | Source document/reference number. |
| `document_date` | date | `YYYY-MM-DD`, `DD.MM.YYYY`, `DD/MM/YYYY`, `DD-MM-YYYY`, `YYYY/MM/DD`, or ISO datetime. |
| `currency` | string | Defaults to AMD. |
| `fx_rate` | decimal | Defaults to 1. Must be positive. |
| `partner_code` | string | Optional reporting dimension. |
| `cost_center` | string | Optional reporting dimension. |
| `department` | string | Optional reporting dimension. |
| `project` | string | Optional reporting dimension. |
| `memo` | string | Human-readable description. |

## Header aliases

The validator accepts common Armenian Software / Armsoft / Excel aliases such as:

```text
account_debit: account_debit, debit_account, debet_account, dt_account, debit, դեբետ
account_credit: account_credit, credit_account, kt_account, credit, կրեդիտ
debit_amount: debit_amount, amount_debit, debit_value, dt_amount, debit_sum, դեբետ_գումար
credit_amount: credit_amount, amount_credit, credit_value, kt_amount, credit_sum, կրեդիտ_գումար
```

## Validation rules

- File hash must not already exist in imported/staged file hashes.
- Batch must contain at least one line.
- Total debit must equal total credit at 0.01 precision.
- Debit and credit account codes must exist in approved account mapping.
- Currency must be approved.
- FX rate must be positive.
- Negative amounts are blocked.
- Both debit and credit zero is blocked.
- Import result is either `validated` or `quarantined`.

## CLI examples

CSV:

```bash
PYTHONPATH=libs/a1_finance_import \
python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.csv \
  --format csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07
```

XML:

```bash
PYTHONPATH=libs/a1_finance_import \
python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --format xml \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07
```

Ledger projection:

```bash
PYTHONPATH=libs/a1_finance_import \
python3 scripts/project_journal_file_to_ledger.py \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --output /tmp/a1_ledger_from_xml.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07
```

## Odoo behavior

The Odoo wizard now stages CSV/XML/XLSX files into `a1.armsoft.import.batch` and `a1.armsoft.import.line.raw`. Users must then validate the batch. Only validated batches can be imported into the read-only reporting ledger.

Each paired source journal row becomes **two immutable reporting ledger sides**:

```text
source row: debit account + credit account
→ debit ledger side
→ credit ledger side
```

Imported ledger lines are immutable. Corrections must be handled through reversal/reimport workflow, not manual edits.
