# ARLIS COA Review Workflow v0.5

## Purpose

The ARLIS N 39-Ն chart of accounts must enter A1 Suite as a reviewed reference dataset, not as unverified scrape output.

## Workflow

```text
1. Capture the exact ARLIS HTML and HTTP headers under immutable Agent Vault raw storage.
2. Run scripts/extract_arlis_coa.py against that exact source.
3. Verify the generated candidate, review-items CSV, JSON, and manifest hashes.
4. Copy the candidate CSV to data/review/arlis_39n_coa_reviewed.csv.
5. Finance reviewer validates all 961 rows: code, name, hierarchy, normal balance, statement section, and source evidence.
6. Resolve all 11 current source anomalies without changing immutable `source_*` or `candidate_row_id` fields.
7. Set each reviewed row to approved/reviewed; explain every source-anomaly resolution in `notes`.
8. Run scripts/review_arlis_coa.py with every production flag and retain the exact JSON receipt.
9. Bind the reviewed workbook, receipt, source manifest, and source document hashes in the H3 signature.
10. Run scripts/promote_arlis_coa.py; only that command may generate the installed Odoo seed.
```

## Review command

```bash
python3 scripts/review_arlis_coa.py \
  --input data/review/arlis_39n_coa_reviewed.csv \
  --require-approved \
  --require-provenance \
  --require-review-fields \
  --output private/release_evidence/arlis_39n_coa_h3_validator_receipt.json
```

Fill `data/review/arlis_39n_coa_signoff_template.json` as private release evidence,
then generate the production reference seed:

```bash
python3 scripts/promote_arlis_coa.py \
  --reviewed-csv data/review/arlis_39n_coa_reviewed.csv \
  --review-report private/release_evidence/arlis_39n_coa_h3_validator_receipt.json \
  --candidate-manifest data/processed/arlis_39n_coa_candidate_manifest.json \
  --signature private/release_evidence/arlis_39n_coa_h3_signature.json \
  --output addons_a1/a1_l10n_am_coa_reference/data/a1.coa.account.csv \
  --receipt private/release_evidence/arlis_39n_coa_h3_promotion_receipt.json
```

## Acceptance criteria

- Classes 1 through 9 are present.
- Account code matches class code.
- No duplicate account codes exist.
- Parent hierarchy is reviewed.
- All 11 current source anomalies have explicit, evidence-bound dispositions.
- Official source metadata is preserved.
- `review_status` is approved/reviewed/class_seed before production seed generation.
- `normal_balance` and `statement_section` are reviewed for every row.
- All source hashes, candidate IDs, workbook hashes, and receipt hashes match.
- Promotion leaves native Odoo accounting unauthorized.

## Current state

Extraction is complete; finance review is not. The current candidate validator correctly
returns `needs_fix`, and the installed seed intentionally remains class-only. This is a
continuous H3 hold, not an extraction or engineering failure.
