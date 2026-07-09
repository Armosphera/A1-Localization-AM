# A1 Armsoft / Armenian Software daily journal import format

**Conclusion:** the first supported import format is CSV because it is easy to validate offline. XML and XLSX adapters should map into this canonical row schema before Odoo staging.

## Required columns

| Column | Meaning | Required |
|---|---:|---:|
| `source_row_no` | Source row number | yes |
| `journal_code` | Source journal code | yes |
| `document_no` | Source document/reference number | yes |
| `document_date` | Accounting document date, `YYYY-MM-DD` | yes |
| `account_debit` | Debit account code from Armsoft/source mapping | yes |
| `account_credit` | Credit account code from Armsoft/source mapping | yes |
| `debit_amount` | Debit amount in row currency | yes |
| `credit_amount` | Credit amount in row currency | yes |
| `currency` | ISO code, normally `AMD` | yes |
| `partner_code` | Optional partner/customer/supplier code | no |
| `cost_center` | Optional cost center | no |
| `department` | Optional department | no |
| `project` | Optional project/crop/site dimension | no |
| `memo` | Source memo | no |

## Validation rules

1. Required columns must exist.
2. Debit and credit totals must match to two decimals.
3. Amounts cannot be negative.
4. A row cannot have both debit and credit equal to zero.
5. Dates must be ISO format.
6. Account codes must be numeric and start with 1-9.
7. If a COA/mapping CSV is supplied, unknown accounts are warnings by default and blocking when `--strict-accounts` is used.
8. A file hash can be imported only once.

## Example commands

```bash
python3 scripts/validate_armsoft_journal.py tests/fixtures/armsoft_balanced_journal.csv
python3 scripts/project_journal_to_ledger.py tests/fixtures/armsoft_balanced_journal.csv /tmp/a1_ledger.csv
```
