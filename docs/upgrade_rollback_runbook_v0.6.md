# Upgrade and Rollback Runbook v0.6

## Conclusion

Every A1 Suite upgrade must be reversible. No upgrade is allowed without a pre-upgrade backup, a restore rehearsal, a release manifest, and a signed UAT result.

## Upgrade sequence

1. Freeze new customizations.
2. Export release manifest and current module list.
3. Quiesce writes and create a verified pre-upgrade database, filestore, exact-artifact, configuration, and enabled-service backup.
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
3. Restore the pre-upgrade database and filestore to the approved rollback target.
4. Restore the previous exact release artifact and configuration; keep optional service exports inactive until checked.
5. Start services.
6. Run smoke tests.
7. Confirm finance import totals and report access.
8. Verify the backup manifest and restore receipt hashes, then document the rollback root cause.

The release candidate must also pass `make odoo-restore-rollback-docker` from its extracted archive source. That gate destroys disposable source volumes after a simulated mutation, restores into fresh volumes, and reruns all `a1_install` tests. It never targets production.

## Blockers

- Unreviewed OCA migration.
- Unreviewed COA seed change.
- Uncited Legal RAG answer after upgrade.
- Failed restore rehearsal.
- Secrets found in release artifact.
