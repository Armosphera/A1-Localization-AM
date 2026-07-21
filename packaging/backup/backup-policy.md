# Backup Policy Template

Conclusion: production backup is approved only after canonical verification and an isolated restore drill pass.

## Items

- PostgreSQL database.
- Odoo filestore.
- Exact signed A1/OCA release artifact and manifest.
- Secret-free deployed configuration snapshot.
- MCP audit export and Legal RAG document/metadata export when enabled.

`scripts/backup.sh` requires an explicit quiesce assertion and encrypted-at-rest storage assertion. `scripts/backup_restore.py` creates owner-only immutable evidence, rejects unsafe archive paths and undeclared payloads, and never overwrites a backup or restore target.

## Retention

Pilot default: daily backups retained for 30 days and monthly archive retained according to company policy.

## Restore

Run the restore drill described in `docs/backup_restore_dr_runbook.md` before production pilot, after every major upgrade, and at the retention policy's scheduled interval. Optional component artifacts are restored inactive and require their own service checks before activation.
