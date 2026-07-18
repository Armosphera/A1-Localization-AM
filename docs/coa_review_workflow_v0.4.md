# ARLIS COA Review Workflow v0.5

## Purpose

The ARLIS N 39-Ն chart of accounts must enter A1 Suite as a reviewed reference dataset, not as unverified scrape output.

## Workflow

```text
1. Capture the exact ARLIS HTML and HTTP headers under immutable Agent Vault raw storage.
2. Run scripts/extract_arlis_coa.py against that exact source.
3. Verify the generated candidate, review-items CSV, JSON, and manifest hashes.
4. Build the owner-only pre-review packet from the exact captured HTML. The builder proposes only source-corroborated structural corrections and balance classifications; it cannot approve H3.
5. Finance reviewer validates all 961 rows: code, name, hierarchy, normal balance, statement section, and source evidence, then records a decision for every row.
6. Resolve all 11 current source anomalies without changing immutable `source_*` or `candidate_row_id` fields.
7. Set each reviewed row to approved/reviewed; explain every source-anomaly resolution in `notes`.
8. Run scripts/review_arlis_coa.py with every production flag and retain the exact JSON receipt.
9. Bind the reviewed workbook, receipt, source manifest, and source document hashes in the H3 signature.
10. Run scripts/promote_arlis_coa.py; only that command may generate the installed Odoo seed.
```

## Pre-review command

```bash
python3 scripts/build_arlis_coa_h3_packet.py \
  --source-html ~/.agent_vault/raw/arlis-222875-20260718.html \
  --output-csv private/release_evidence/arlis_39n_coa_h3_pre_review.csv \
  --receipt private/release_evidence/arlis_39n_coa_h3_pre_review_receipt.json
```

The packet retains every immutable source field and candidate ID. It currently proposes 19 source-corroborated structural changes, produces 961 unique codes, and deliberately leaves all 961 rows in `pending_h3_review`. Balance values are review suggestions, not accounting approval.

## Accountant workbook

Build the protected Armenian reviewer surface from the exact private packet:

```bash
python3 scripts/arlis_coa_h3_review_workbook.py build \
  --pre-review-csv private/release_evidence/arlis_39n_coa_h3_pre_review_v2_2026-07-18.csv \
  --pre-review-receipt private/release_evidence/arlis_39n_coa_h3_pre_review_receipt_v2_2026-07-18.json \
  --workbook private/release_evidence/arlis_39n_coa_h3_accountant_review.xlsx \
  --manifest private/release_evidence/arlis_39n_coa_h3_accountant_review_manifest.json
```

Only the purple columns on the `Վերանայում` sheet are editable. Final values are prefilled from the source-corroborated proposal. The reviewer filters by `review_tier`: P0 contains source anomalies or structural corrections, P1 contains policy/classification judgments, P2 contains inherited balance suggestions, and P3 contains direct official-instruction evidence. Every row still needs `APPROVE`, `CORRECT`, or `REJECT`; grouped fill-down is an Excel convenience, not automatic approval.

The workbook password only prevents accidental edits. The exporter is the security boundary: it rejects formulas, active/external content, changed static cells, missing decisions, unexplained corrections, rejected rows, invalid hierarchy, and any mismatch with the exact CSV, receipt, or workbook manifest.

Keep the completed workbook in the owner-only review directory with mode `0600`. If the spreadsheet application broadens its file mode while saving, restore it with `chmod 600 <workbook>` before inspection or export; the exporter fails closed on broader permissions.

After the accountant finishes, export the reviewed CSV, validator receipt, and bound schema-v2 signoff template:

```bash
python3 scripts/arlis_coa_h3_review_workbook.py export \
  --pre-review-csv private/release_evidence/arlis_39n_coa_h3_pre_review_v2_2026-07-18.csv \
  --pre-review-receipt private/release_evidence/arlis_39n_coa_h3_pre_review_receipt_v2_2026-07-18.json \
  --manifest private/release_evidence/arlis_39n_coa_h3_accountant_review_manifest.json \
  --reviewed-workbook private/release_evidence/arlis_39n_coa_h3_accountant_review.xlsx \
  --reviewed-csv private/release_evidence/arlis_39n_coa_h3_reviewed.csv \
  --validator-receipt private/release_evidence/arlis_39n_coa_h3_validator_receipt.json \
  --signoff-template private/release_evidence/arlis_39n_coa_h3_signature.json
```

Export means ready for accountable signature, not promoted. The reviewer must complete the generated signoff JSON; the unsigned workbook, AI suggestions, and tool-generated files never satisfy H3.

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
  --candidate-csv data/processed/arlis_39n_coa_candidate.csv \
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
- The reviewed workbook has the exact candidate row order and cannot alter immutable source fields.
- The H3 signature is a schema-v2, owner-only mode-0600 file that records reviewer identity, qualification, scope, provenance, and `ai_generated_accounting_approval: false`.
- Promotion leaves native Odoo accounting unauthorized.

## Current state

Extraction and deterministic pre-review engineering are complete; accountable finance review is not. The source-corroborated packet is structurally valid but its promotion probe returns exactly 961 `not_approved` decisions. The installed seed intentionally remains class-only. This is a continuous H3 hold, not an extraction failure.
