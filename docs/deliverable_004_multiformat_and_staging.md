# Deliverable 004 — Multi-format import and staging bridge

## Conclusion

v0.4 upgrades the A1 Suite prototype from CSV-only finance validation to a multi-format import pipeline and adds a controlled JSON-2 staging bridge for the local ERP MCP. Accounting remains import-only/read-only and the legacy ERP remains untouched unless a local discovery window is explicitly opened.

## Added in v0.4

1. CSV/XML/XLSX adapters under `libs/a1_finance_import`.
2. Generic `scripts/validate_armsoft_file.py` wrapper.
3. `scripts/project_journal_file_to_ledger.py` for two-sided ledger projection from any supported format.
4. Odoo import wizard support for CSV/XML/XLSX.
5. Immutable two-sided reporting ledger lines with `entry_side` and `immutable_hash`.
6. JSON-2 model methods in `a1_legacy_bridge` for staging legacy records.
7. MCP tools `odoo.stage_records`, `odoo.preview_batch`, and guarded `odoo.apply_batch`.
8. ARLIS COA review workflow and validator.
9. Local discovery runbook update.
10. Expanded tests for XML/XLSX parsing and COA review.

## Still intentionally blocked

- No live call to `172.16.10.111`.
- No real credentials in the repository.
- No Odoo official accounting/posting workflow.
- No destructive legacy ERP tools.
- No automatic ARLIS scraping.
- No production COA seed from unreviewed extraction output.
