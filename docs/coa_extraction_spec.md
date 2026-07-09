# ARLIS Official Armenian Chart of Accounts Extraction Specification

## Conclusion

A1 Suite must use the Armenian Ministry of Finance ARLIS act **N 39-Ն** as the primary reference source for the official/example Armenian chart of accounts. The extracted data is used for reference, mapping, reporting, and validation. It must not be treated as a decision to move legal accounting into Odoo.

## Source act

```text
Authority: Ministry of Finance of the Republic of Armenia
Act number: N 39-Ն
Adopted: 2026-03-19
Effective: 2026-03-25
Status: Գործում է / active
Subject: Example chart of accounts and application instruction for organizations' financial-economic accounting
Previous act repealed: Ministry of Finance N 353-Ն dated 2012-04-17
Primary source: ARLIS document id 222875
```

## Legal interpretation for A1 Suite

The act describes the chart as an **օրինակելի հաշվային պլան**. The text states that it is developed to support accounting and reporting under IFRS and is demonstrative/supporting in nature. Therefore A1 Suite must store it as a reference and mapping framework, while Armenian Software/Armsoft or another approved accounting package remains the legal accounting system of record.

## Nine COA classes

| Class | Armenian name | A1 statement section |
|---|---|---|
| 1 | Ոչ ընթացիկ ակտիվներ | balance_sheet_asset |
| 2 | Ընթացիկ ակտիվներ | balance_sheet_asset |
| 3 | Սեփական կապիտալ | balance_sheet_equity |
| 4 | Ոչ ընթացիկ պարտավորություններ | balance_sheet_liability |
| 5 | Ընթացիկ պարտավորություններ | balance_sheet_liability |
| 6 | Եկամուտներ | profit_or_loss_income |
| 7 | Ծախսեր | profit_or_loss_expense |
| 8 | Կառավարչական հաշվառման հաշիվներ | management_accounting |
| 9 | Արտահաշվեկշռային հաշիվներ | off_balance_sheet |

## Extraction pipeline

```text
1. Save ARLIS HTML/PDF/text snapshot into data/raw/.
2. Calculate SHA-256 source hash.
3. Parse metadata: act number, date, authority, effective date, status.
4. Extract class headings and account rows.
5. Normalize Armenian whitespace and punctuation.
6. Infer parent-child hierarchy by account code length.
7. Mark ambiguous rows as needs_review.
8. Export CSV/JSON.
9. Load curated output into a1_l10n_am_coa_reference fixtures.
10. Require human sign-off before production use.
```

## Parser command

```bash
python3 scripts/extract_arlis_coa.py \
  --input data/raw/arlis_222875.html \
  --csv data/processed/arlis_39n_coa_accounts.csv \
  --json data/processed/arlis_39n_coa_accounts.json
```

## Target CSV schema

```csv
source_act_number,source_url,version_code,valid_from,account_code,parent_code,level,class_code,class_name_hy,account_name_hy,account_name_ru,account_name_en,normal_balance,statement_section,instruction_ref,review_status,notes
```

## Odoo target models

```text
a1.coa.source
a1.coa.version
a1.coa.account
a1.coa.mapping
```

## QA rules

```text
1. Exactly 9 class records exist.
2. Every account has a class_code 1-9.
3. Every 4-digit account has a valid 3-digit parent if applicable.
4. Every 3-digit account belongs to a class/group.
5. Source URL and source hash exist for every extraction run.
6. No duplicate account_code in the same COA version.
7. Re-import of the same source hash is idempotent.
8. Mappings cannot be overwritten without approval/audit.
9. Ambiguous rows are exported to rejected_rows.csv.
10. Human reviewer signs off before production use.
```

## Output artifacts

```text
data/raw/arlis_222875.html
data/raw/arlis_222875.pdf.txt
data/processed/arlis_39n_coa_accounts.csv
data/processed/arlis_39n_coa_accounts.json
data/processed/arlis_39n_rejected_rows.csv
reports/coa_extraction_qa.md
```

## Implementation files added in v0.2

```text
scripts/extract_arlis_coa.py
tests/fixtures/arlis_coa_39n_excerpt.txt
tests/test_extract_arlis_coa.py
```

The parser is intentionally offline-first. The first implementation parses a saved HTML/text extract, not a live ARLIS request. Live retrieval can be added later under an explicit `--fetch` flag.
