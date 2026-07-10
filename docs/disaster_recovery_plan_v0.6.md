# Disaster Recovery Plan v0.6

## Conclusion

The target recovery posture for the first pilot is conservative: restore from encrypted backups to a clean host, verify accounting import totals, and resume ERP operations only after integrity checks pass.

## Recovery objectives

| Environment | RPO target | RTO target | Notes |
|---|---:|---:|---|
| Pilot | 24 hours | 8 hours | Acceptable for first controlled deployment |
| Production standard | 4 hours | 4 hours | Requires offsite automation |
| High availability | 1 hour | 1 hour | Future architecture, not v0.6 |

## DR scenarios

1. Application server loss.
2. PostgreSQL corruption.
3. Filestore corruption.
4. Accidental data import.
5. Compromised MCP credential.
6. Legal RAG stale or corrupted index.
7. Failed upgrade.

## Recovery order

1. Isolate affected host.
2. Preserve logs and manifests.
3. Select last known good backup.
4. Restore to clean environment.
5. Run smoke tests and finance tie-out.
6. Rotate affected credentials.
7. Re-enable only required integrations.
8. Document incident and corrective action.

## Special finance rule

If an imported daily journal batch is wrong, do not edit imported ledger lines. Use reversal/reimport workflow so that immutable hash history remains intact.
