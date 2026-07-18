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

The exact 2026-07-18 capture is retained as immutable Agent Vault raw evidence:

```text
HTML: ~/.agent_vault/raw/arlis-222875-20260718.html
HTML SHA-256: 6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3
HTTP headers: ~/.agent_vault/raw/arlis-222875-20260718.headers.txt
Headers SHA-256: 8651ac1d42f7fb8b1e24a4575420e83794232458cd43d595e3f3152fc2a3f195
HTTP Date: Sat, 18 Jul 2026 01:08:49 GMT
```

ARLIS metadata in that exact response confirms adoption on 19.03.2026, signature on
20.03.2026, official publication on 24.03.2026, and effectiveness from 25.03.2026.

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
1. Save the unmodified ARLIS response and headers into ~/.agent_vault/raw/.
2. Calculate SHA-256 source hash.
3. Select the one HTML table whose header and nine class headings match the COA contract.
4. Preserve class, group/range, first-order, and second-order rows with source locators and row hashes.
5. Normalize only whitespace and visibly separated code fragments; retain raw code/name evidence.
6. Validate parent-child hierarchy from the table columns and current source context.
7. Preserve duplicate or ambiguous rows and emit deterministic issue fingerprints.
8. Export a hash-bound candidate CSV/JSON, review-items CSV, and extraction manifest.
9. Require a clean finance review workbook, validator receipt, and exact H3 signature.
10. Generate the Odoo seed only through scripts/promote_arlis_coa.py.
```

## Parser command

```bash
python3 scripts/extract_arlis_coa.py \
  --input ~/.agent_vault/raw/arlis-222875-20260718.html \
  --capture-headers ~/.agent_vault/raw/arlis-222875-20260718.headers.txt \
  --csv data/processed/arlis_39n_coa_candidate.csv \
  --json data/processed/arlis_39n_coa_candidate.json \
  --rejected data/processed/arlis_39n_coa_rejected_rows.csv \
  --manifest data/processed/arlis_39n_coa_candidate_manifest.json
```

## Target CSV schema

```csv
source_act_number,source_url,version_code,valid_from,account_code,parent_code,level,class_code,class_name_hy,account_name_hy,account_name_ru,account_name_en,normal_balance,statement_section,instruction_ref,review_status,notes,account_kind,source_document_sha256,source_locator,source_row_sha256,source_account_code_raw,source_name_raw,candidate_row_id,extraction_issues
```

## Complete extraction checkpoint

The parser v2 output from the exact capture is complete at the source-table level:

| Measure | Result |
|---|---:|
| Source table | 4 |
| Source table rows | 1,258 |
| Candidate COA rows | 961 |
| Unique account codes | 959 |
| Classes | 9 of 9 |
| Deterministic review items | 11 |

The 11 review rows are source anomalies, not guessed corrections:

- `6222` appears twice with different Armenian account names.
- `719` appears once as a first-order account and once in the second-order column; the latter is also self-parenting by code.
- `1361`, `1362`, and `1364` appear under the source context for first-order account `137`.
- `951`, `952`, `953`, and `959` appear under source group `94` although their numeric prefix is `95`.

The candidate therefore remains blocked. A finance reviewer must preserve the raw fields,
resolve each anomaly in the reviewed fields, and explain every resolution in `notes`.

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
3. Every second-order account has a valid first-order parent.
4. Every first-order account belongs to an explicit group or official group range.
5. Source URL and source hash exist for every extraction run.
6. No duplicate account_code in the same COA version.
7. Re-import of the same source hash is idempotent.
8. Mappings cannot be overwritten without approval/audit.
9. Ambiguous rows are retained in the candidate and also exported to the review-items CSV.
10. Every candidate row carries a source-document hash, source-row hash, locator, and candidate-row ID.
11. Human finance review and an exact hash-bound signature are required before production seed generation.
12. The promotion receipt explicitly keeps native Odoo accounting unauthorized.
```

## Output artifacts

```text
~/.agent_vault/raw/arlis-222875-20260718.html
~/.agent_vault/raw/arlis-222875-20260718.headers.txt
data/processed/arlis_39n_coa_candidate.csv
data/processed/arlis_39n_coa_candidate.json
data/processed/arlis_39n_coa_rejected_rows.csv
data/processed/arlis_39n_coa_candidate_manifest.json
data/processed/arlis_39n_coa_candidate_validation.json
data/review/arlis_39n_coa_signoff_template.json
```

## Implementation files

```text
scripts/extract_arlis_coa.py
scripts/review_arlis_coa.py
scripts/promote_arlis_coa.py
addons_a1/a1_l10n_am_coa_reference/migrations/19.0.1.3.0/post-migrate.py
tests/fixtures/arlis_coa_39n_excerpt.txt
tests/test_extract_arlis_coa.py
tests/test_coa_review.py
tests/test_promote_arlis_coa.py
tests/test_arlis_coa_full_candidate.py
```

The parser remains intentionally offline-first. It never performs live retrieval, and the
promotion tool cannot write a release seed without a clean review receipt and matching H3
signature. The currently installed Odoo seed remains the nine reviewed class records until
that gate is complete.

Existing installations upgrade from addon version `19.0.1.2.0` through the versioned
`19.0.1.3.0` post-migration. It accepts only the historical placeholder, an empty legacy
value, or the exact current source hash; any unknown hash aborts the upgrade for operator
review. The migration changes source metadata only and never promotes candidate accounts.
