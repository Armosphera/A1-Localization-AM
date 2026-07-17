# Backup and Restore Runbook v0.6

## Conclusion

Backups are not considered valid until a restore rehearsal succeeds on an isolated test environment. A1 Suite, built on Odoo Community 19 must back up PostgreSQL, Odoo filestore, configuration snapshots, release manifests, selected Legal RAG indexes, and audit logs.

## Backup components

1. PostgreSQL dump.
2. Odoo filestore archive.
3. Odoo and A1 configuration snapshot.
4. A1 custom modules release manifest.
5. Legal RAG document store and vector/full-text index metadata.
6. MCP audit logs.
7. COA source/review artifacts.
8. Finance import batch files and immutable hash manifest.

## Backup schedule

| Frequency | Retention | Required |
|---|---:|---|
| Daily | 14 copies | Yes |
| Weekly | 8 copies | Yes |
| Monthly | 12 copies | Yes |
| Pre-upgrade | Until next stable release | Yes |
| Pre-import bulk batch | Until batch signed off | Yes |

## Restore rehearsal

1. Provision isolated test host or VM.
2. Restore PostgreSQL dump to a new database name.
3. Restore filestore to isolated path.
4. Restore configuration using test-only secrets.
5. Start Odoo without sending external emails or live integrations.
6. Run smoke tests.
7. Verify finance reports against saved control totals.
8. Verify Legal RAG source counts and citation search.
9. Record checksums and sign the restore log.

## Failure handling

If restore fails, block go-live and upgrades. Open a corrective action record with root cause, affected component, fix, retest date, and owner.
