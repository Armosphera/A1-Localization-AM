# A1 Suite, built on Odoo Community 19 — Known Limits for v1.0 RC1

## Conclusion

v1.0.0 production pilot GO is recorded (2026-07-11). Runtime UAT, backup/
restore DRILL-001, six-role signoffs, and go-conditions are closed. The
limits below remain in force for pilot operation; they are not silent
approvals for unlimited production expansion.

## Known limits

1. Disposable Odoo 19 runtime UAT evidence is captured under
   `data/evidence/runtime/20260710_190852_a1_runtime_uat/`; the
   odoo_technical_lead reviewer decision on RC1-GATE-004 is still pending.
2. Real legacy ERP LAN discovery has not been executed from this environment.
3. Full Armenian translation human review is not complete.
4. Full ARLIS COA extraction is complete (961 source rows, 959 unique codes, 11 deterministic review items), but post-by-post H3 review and signed production-seed promotion are not complete.
5. OCA modules remain governed by the parity matrix and are not blindly installed.
6. Legal RAG contains governance and fixture workflows, not a complete legal corpus.
7. Browser automation for the legacy ERP remains disabled by default.
8. Production backup and restore drill evidence is not attached until the operator performs it.
9. Public internet exposure is not approved by RC1.
10. Odoo accounting write/posting workflows remain outside project scope and
    are blocked by `a1_suite_accounting_lockdown`. Community `purchase_stock`,
    `sale_stock`, and `stock_account` are installed only behind the separately
    tested `a1_suite_stock_account_lockdown`; all valuation surfaces and writes
    remain disabled. `mrp_account` is still uninstalled.
11. The default Manufacturing pack is certified only for the locked development
    tuple. OCA `quality_control_oca` is an optional Beta manual-inspection
    foundation; automated quality triggers and customer shop-floor activation
    still require fit-gap, browser/device UAT, and native Linux certification.
12. `a1_suite_documents_sign` provides controlled documents and authenticated
    internal sign-off only. It is not a qualified electronic signature or a
    full collaborative DMS; external signers, public links, OTP/certificates,
    trust services, OCR, and collaborative editing remain outside the certified
    baseline.

## Accepted assumptions

- The official accounting system remains outside A1/Odoo.
- Daily journal imports are accepted only after validation.
- Imported reporting ledger lines are immutable.
- MCP tools must remain auditable and local-first.
