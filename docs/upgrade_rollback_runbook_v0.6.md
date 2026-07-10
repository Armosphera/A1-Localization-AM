# Upgrade and Rollback Runbook v0.6

## Conclusion

Every A1 Suite upgrade must be reversible. No upgrade is allowed without a pre-upgrade backup, a restore rehearsal, a release manifest, and a signed UAT result.

## Upgrade sequence

1. Freeze new customizations.
2. Export release manifest and current module list.
3. Create pre-upgrade database and filestore backup.
4. Restore backup to staging.
5. Apply upgrade on staging.
6. Run automated tests.
7. Run UAT scenarios from `data/governance/uat_scenarios_v0.6.json`.
8. Review translation diff.
9. Review OCA module migration notes.
10. Apply to production during maintenance window.

## Rollback sequence

1. Stop Odoo and MCP services.
2. Preserve failed-upgrade logs.
3. Restore pre-upgrade database and filestore.
4. Restore previous configuration.
5. Start services.
6. Run smoke tests.
7. Confirm finance import totals and report access.
8. Document rollback root cause.

## Blockers

- Unreviewed OCA migration.
- Unreviewed COA seed change.
- Uncited Legal RAG answer after upgrade.
- Failed restore rehearsal.
- Secrets found in release artifact.
