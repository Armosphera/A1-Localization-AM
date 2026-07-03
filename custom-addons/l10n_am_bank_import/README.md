# Armenia Bank Statement Import

Read-only CAMT.052 / MT940 / Armenian-bank CSV import lane for Armenian accounting.

Status: **0.1.1 (Phase 4)** — three parsers, four models, wizard, auto-match, read-only audit, secured against XXE on the CAMT.052 path.

What it does:

- Accepts user-uploaded bank statements from any of:
  - **CAMT.052** (ISO 20022 Bank-to-Customer Statement, XML).
  - **MT940 / STA** (SWIFT text format).
  - **Generic CSV / Excel** with profile-specific header mapping.
  - **Armenian bank CSV** (same parser path; pre-seeded profile uses Armenian-language headers such as `Ամսաթիվ`, `Փաստաթուղթ`, and `Կոնտրագենտ`).
- Persists each parsed statement as ``l10n_am.bank.statement.run`` + ``l10n_am.bank.statement.line`` rows. The lane is **read-only by default** — the wizard and the auto-match logic NEVER write to ``account.move``, ``account.move.line``, ``account.payment``, or any other accounting model.
- Best-effort auto-match per line:
  - **IBAN** → ``res.partner.bank`` → proposed ``res.partner`` candidate with confidence `high`.
  - **Ref** + amount + currency → open ``account.move.line`` candidate with confidence `medium`.
- The accountant reviews matches via the run form (accept / reject) and uses their existing tool to post payments.

Security:

- The CAMT.052 parser uses `defusedxml` when available; the stdlib fallback explicitly disables DTD and external-entity resolution (forbidden by the ``forbid_dtd`` / ``forbid_external`` parser flags). Both paths reject external-entity expansion, mitigating XXE and billion-laughs payloads.
- The parser module raises ``ValueError`` when XML is malformed or contains a DTD / external entity.
- `test_camt_052_rejects_xxe_payload` confirms a classic XXE attempt against ``file:///etc/passwd`` is rejected.

Test coverage: 17 tests across three files (test_parsers.py, test_models.py, test_bank_statement_import.py). All tests pass; the wizard test asserts that ``account.move.search_count()`` is identical before and after import.

Out of scope for v0.1.1 (deferred to follow-ups):

- Posting bank-statement movements into ``account.bank.statement`` (would require explicit owner opt-in for journal posting).
- Live bank-API connectors (Ameriabank does not publish a public developer API; user-upload remains the realistic path).
- Scheduled / cron-driven imports (placeholders exist as ``run_type`` selection values `scheduled_placeholder` / `api_placeholder`; no cron runs them).

Phase 4 module layout:

- `data/bank_statement_profiles.xml` — three starter profiles.
- `models/bank_statement.py` — profile, run, line, and match models.
- `parsers/camt_052.py` — XML parser with defusedxml and safe stdlib fallback.
- `parsers/mt940.py` — SWIFT text parser.
- `parsers/generic_csv.py` — column-map-driven CSV parser.
- `wizard/bank_statement_import_wizard.py` — transient upload wizard.
- `views/bank_statement_views.xml` and `wizard/bank_statement_import_wizard_views.xml` — Odoo UI surfaces.
- `security/ir.model.access.csv` — read/write/create permissions for review tables, no unlink.
- `tests/` — parser, model, and import-wizard coverage.
