# A1 Suite by Odoo — Known Limits for v1.0 RC1

## Conclusion

RC1 is ready for controlled developer/UAT execution, not production go-live.

## Known limits

1. Real Odoo runtime UAT must still be executed on a Docker-enabled dev/UAT machine.
2. Real legacy ERP LAN discovery has not been executed from this environment.
3. Full Armenian translation human review is not complete.
4. Full ARLIS COA post-by-post production seed review is not complete.
5. OCA modules remain governed by the parity matrix and are not blindly installed.
6. Legal RAG contains governance and fixture workflows, not a complete legal corpus.
7. Browser automation for the legacy ERP remains disabled by default.
8. Production backup and restore drill evidence is not attached until the operator performs it.
9. Public internet exposure is not approved by RC1.
10. Odoo accounting write/posting workflows remain outside project scope.

## Accepted assumptions

- The official accounting system remains outside A1/Odoo.
- Daily journal imports are accepted only after validation.
- Imported reporting ledger lines are immutable.
- MCP tools must remain auditable and local-first.
