# A1 Suite, built on Odoo Community 19 — Production Cutover Runbook v1.0.0

## Conclusion

v1.0.0 production pilot GO is recorded with runtime UAT, restore-drill evidence, and six-role signoffs attached. Cutover remains a controlled pilot: official accounting stays outside Odoo/A1; do not treat pilot enablement as a silent replacement of the existing ERP/accounting landscape.

## Cutover phases

### Phase 1 — Preparation

- Confirm approved release artifact and SHA-256.
- Confirm no real secrets are stored in the repository.
- Confirm target environment profile: CPU, RAM, disk, PostgreSQL version, backup location, network exposure.
- Confirm Odoo database name and admin access policy.
- Confirm legacy ERP MCP remains read-only.
- Confirm finance module remains import-only/read-only.

### Phase 2 — Dry run

- Deploy to a disposable UAT database.
- Install A1 modules in the controlled order.
- Run post-install tests.
- Run finance import fixtures.
- Run JSON-2 mock contract tests.
- Validate Legal RAG fixture responses and citation refusal behavior.

### Phase 3 — Restore drill

- Create a backup.
- Restore the actual site backup to a separate database/server on the native
  Linux target with `make a1-linux-site-certify`; a synthetic engineering
  restore cannot satisfy this gate.
- Confirm Odoo starts after restore.
- Confirm filestore consistency.
- Confirm MCP services remain disabled unless intentionally started.
- Attach the owner-only restore evidence and native-Linux receipt hashes to the
  H4 gate report.

### Phase 4 — Pilot launch

- Enable only approved users.
- Import only approved test or pilot journal exports.
- Keep accounting source of truth outside Odoo.
- Monitor logs, import quarantine, and user access changes daily.

### Phase 5 — Rollback

Rollback must be possible without affecting legal accounting because A1/Odoo does not own official accounting postings. Rollback actions:

1. stop Odoo service;
2. preserve logs and evidence;
3. restore previous Odoo DB snapshot if needed;
4. disable MCP service units;
5. communicate pilot pause to users;
6. record root cause and corrective action.

## Hard blockers

- Runtime registry error.
- Restore drill failure.
- Accounting write path enabled.
- Real credentials committed.
- Legacy ERP destructive operation present.
- Public MCP exposure without security review.
