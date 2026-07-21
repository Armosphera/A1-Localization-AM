# Backup and Restore Runbook v0.6

## Conclusion

Backups are not considered valid until the canonical verifier and an isolated restore rehearsal pass. `scripts/backup_restore.py` is the fail-closed implementation; `scripts/backup.sh` and `scripts/restore_test.sh` are operator wrappers.

## Backup components

1. PostgreSQL dump.
2. Odoo filestore archive.
3. Secret-free deployed configuration snapshot.
4. Exact signed A1 release artifact, including its release tuple and manifest.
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

Every component is SHA-256 bound in `manifest.json`; `CHECKSUMS.sha256` must cover the exact declared payload set. Files are owner-only, symlinks and special files are rejected, and the storage layer must already provide encryption at rest.

## Restore rehearsal

1. Provision isolated test host or VM.
2. Restore PostgreSQL dump to a new database name.
3. Restore filestore to isolated path.
4. Restore configuration and enabled service exports as inactive artifacts; inject test-only secrets separately.
5. Start Odoo without sending external emails or live integrations.
6. Run smoke tests.
7. Verify finance reports against saved control totals.
8. Verify Legal RAG source counts and citation search.
9. Record the canonical restore receipt and sign the drill decision.

The production helper intentionally does not drop a partially restored database after failure. Keep it isolated for diagnosis, then remove it through the database operator's approved cleanup procedure before retrying with a new target name.

## Failure handling

If restore fails, block go-live and upgrades. Open a corrective action record with root cause, affected component, fix, retest date, and owner.
