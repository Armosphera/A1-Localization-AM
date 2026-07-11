# Restore drill evidence — 20260711_a1_restore_drill

Procedure (from docs/backup_restore_dr_runbook.md §Restore drill procedure):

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

## Evidence captured

- Date/time: 2026-07-11T17:41:03Z
- Operator: Samvel Stepanyan
- Target host: a1-suite-dev-db-1/a1_v1_restore_drill
- Source manifest: /Users/samvelstepanyan/Documents/Odoo Arm/data/evidence/backup/DRILL-001_20260711-174011/backup_manifest.json
- Database restored (psql/pg_restore exit code): 0
- Filestore restored (checksum match): yes
- Odoo startup log: /Users/samvelstepanyan/Documents/Odoo Arm/data/evidence/runtime/20260711_a1_restore_drill/odoo_startup.txt
- Finance tie-out sample: /Users/samvelstepanyan/Documents/Odoo Arm/data/evidence/backup/finance_tie_out_v1.txt
- Legal RAG citation sample: /Users/samvelstepanyan/Documents/Odoo Arm/data/evidence/backup/legal_rag_citation_v1.txt
- scripts/test.sh result: pass
- Reviewer: Samvel Stepanyan
- Decision: passed
