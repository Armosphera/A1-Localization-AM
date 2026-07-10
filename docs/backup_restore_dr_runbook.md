# Backup, Restore and Disaster Recovery Runbook

Conclusion: a backup policy is not acceptable until a restore test proves that Odoo, PostgreSQL, filestore, A1 add-ons, MCP configuration and Legal RAG data can be recovered together into a working environment.

## Backup scope

The backup set must include:

1. PostgreSQL database dump or physical backup.
2. Odoo filestore.
3. `addons_a1` version or release artifact.
4. OCA pin file and exact commit references.
5. Odoo configuration excluding raw secrets where vault restore is used.
6. MCP configuration and audit logs according to retention policy.
7. Legal RAG document store and metadata store.
8. Release manifest.

## Recommended schedule for pilot

- Daily database and filestore backup.
- Weekly full backup retained for at least four weeks.
- Monthly archive backup retained according to company policy.
- Restore drill before every major release.

## Backup procedure

```bash
# Example placeholder only. Adapt paths before production.
export A1_BACKUP_DIR=/var/backups/a1-suite
bash scripts/backup.sh
python3 scripts/build_release_manifest.py --version 0.6
```

The production script must write a manifest containing:

- database dump filename and checksum;
- filestore archive checksum;
- release artifact checksum;
- timestamp;
- operator;
- source host;
- target retention class.

## Restore drill procedure

1. Provision isolated restore host or VM.
2. Install the same A1 release artifact.
3. Restore PostgreSQL database.
4. Restore filestore.
5. Restore Legal RAG store if used.
6. Start Odoo.
7. Open a sample ERP screen.
8. Open a sample imported finance report.
9. Run a Legal RAG fixture query.
10. Run `bash scripts/test.sh`.
11. Record evidence and sign the drill.

## Disaster recovery decision points

- If the database is lost but filestore is intact, restore latest database backup and verify attachment references.
- If filestore is lost but database is intact, restore matching filestore backup; unmatched attachments must be reported.
- If upgrade fails, stop services, restore pre-upgrade database/filestore, redeploy previous artifact and rerun smoke tests.
- If legal source store is stale, disable legal-answer production mode until reindex and citation validation are complete.

## Evidence template

```text
Drill ID:
Date/time:
Operator:
Source backup timestamp:
Target host:
Database checksum:
Filestore checksum:
Release artifact checksum:
Smoke test result:
Finance tie-out sample:
Legal RAG citation sample:
Decision: passed / failed
Reviewer:
```
