# ARLIS COA Review Workflow v0.4

## Purpose

The ARLIS N 39-Ն chart of accounts must enter A1 Suite as a reviewed reference dataset, not as unverified scrape output.

## Workflow

```text
1. Save ARLIS source document locally.
2. Run scripts/extract_arlis_coa.py against the saved source.
3. Produce data/processed/*.csv and *.json.
4. Copy candidate CSV to data/review/.
5. Finance reviewer validates account names, hierarchy, normal balance, statement section, and notes.
6. Run scripts/review_arlis_coa.py.
7. Only approved/reviewed rows can become production seed data.
```

## Review command

```bash
python3 scripts/review_arlis_coa.py \
  --input data/review/arlis_39n_coa_review_template.csv \
  --output /tmp/a1_coa_review_report.json
```

For production seed:

```bash
python3 scripts/review_arlis_coa.py \
  --input data/review/arlis_39n_coa_reviewed.csv \
  --require-approved
```

## Acceptance criteria

- Classes 1 through 9 are present.
- Account code matches class code.
- No duplicate account codes exist.
- Parent hierarchy is reviewed.
- Official source metadata is preserved.
- `review_status` is approved/reviewed/class_seed before production seed generation.
