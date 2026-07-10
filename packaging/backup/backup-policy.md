# Backup Policy Template

Conclusion: production backup is approved only after a restore drill passes.

## Items

- PostgreSQL database.
- Odoo filestore.
- A1/OCA release artifact and manifest.
- MCP configuration excluding raw secrets where managed by vault.
- Legal RAG document and metadata store.

## Retention

Pilot default: daily backups retained for 30 days and monthly archive retained according to company policy.

## Restore

Run the restore drill described in `docs/backup_restore_dr_runbook.md` before production pilot and after every major upgrade.
