# Backup, Restore and Disaster Recovery Runbook

Conclusion: a backup is not accepted until `scripts/backup_restore.py verify` passes and an isolated restore proves that the database, matching filestore, exact release artifact, deployed configuration, and enabled service exports are recoverable together.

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

For the hardened on-prem Compose profile, use the native-Linux acquisition
command. It resolves the exact `db` and `odoo` containers by Compose labels,
requires PostgreSQL to be healthy, stops Odoo when it was running, verifies the
stopped state, streams `pg_dump` inside the private database container, copies
the database-specific filestore from the named volume through the stopped Odoo
container, seals the canonical backup, and returns Odoo to its prior state.
Database payloads never cross a published PostgreSQL port or enter command
output.

```bash
A1_ONPREM_ENV_FILE=/etc/a1-suite/onprem.env \
A1_ONPREM_PROJECT=a1-suite-onprem \
A1_BACKUP_DIR=/var/backups/a1-suite \
A1_BACKUP_STORAGE_ENCRYPTED=true \
A1_RELEASE_ARTIFACT=/opt/a1-suite/releases/a1-suite-release.zip \
A1_CONFIGURATION_SNAPSHOT=/var/lib/a1-suite-backup-input/site-configuration.tar \
A1_SITE=customer-site-id \
A1_OPERATOR=operator-id \
make a1-onprem-compose-backup
```

The environment and configuration snapshot must be owner-only mode `0600`;
the backup root must be owner-only mode `0700`. The command rejects unknown
release holds, non-native hosts, containers used as the runner, an unhealthy
database, an ambiguous Compose identity, unsafe environment expansion,
filestore links, partial acquisition, and failure to restore the prior Odoo
service state. `A1_BACKUP_STORAGE_ENCRYPTED=true` is an operator assertion and
must be set only after checking the real host storage.

For a non-Compose deployment with a host-visible PostgreSQL endpoint and
filestore, the lower-level procedure remains available:

1. Enter a maintenance window and stop writes to Odoo and its import workers.
2. Prepare a secret-free deployed-configuration archive. Export Legal RAG and MCP audit stores when those services are enabled.
3. Put PostgreSQL credentials in an owner-only `PGPASSFILE` with mode `0600`.
4. Copy `packaging/backup/backup.env.example` outside Git, set the real paths, and confirm encrypted-at-rest storage.
5. Run `bash scripts/backup.sh`.
6. Run `python3 scripts/backup_restore.py verify --backup-dir <new-backup-directory>`.

The command creates a new owner-only directory and refuses overwrite. Its canonical manifest binds:

- database dump filename and checksum;
- filestore archive checksum;
- release artifact checksum;
- timestamp;
- operator;
- source database, site, operator, and quiesce assertion;
- secret-free deployed configuration and any enabled Legal RAG/MCP audit exports;
- an exact component inventory with no undeclared files.

## Restore drill procedure

1. Provision an isolated host or VM with no live channel, bank, email, or Armsoft credentials.
2. Choose a new database name and empty filestore/component roots. Restoring over the source is forbidden.
3. Set the `A1_RESTORE_*` values from the environment template and run `bash scripts/restore_test.sh`.
4. Inspect the generated receipt. Optional component artifacts are `RESTORED_NOT_ACTIVATED`; activate them only after their own integrity and service tests pass.
5. Start the exact release artifact, run ERP/finance/Legal RAG smoke checks, and record control totals.
6. Run `make test`. Preserve the receipt and backup manifest as private release evidence.

For the release engineering gate, run the destructive disposable drill from the extracted source directory of the same archive:

```bash
A1_RESTORE_RELEASE_ARTIFACT=/secure-release/a1-suite-source-candidate.zip \
A1_RESTORE_BACKUP_OUTPUT=/secure-evidence/exact-backup \
A1_RESTORE_EVIDENCE_OUTPUT=/secure-evidence/restore-rollback.json \
make odoo-restore-rollback-docker
```

The harness validates the archive's embedded Ed25519 tuple, proves the extracted source manifest matches it, installs the graph, backs up DB and filestore, simulates a failed upgrade, destroys both Docker volumes, restores to a new database, and reruns the post-restore Odoo invariants. A current-checkout run against a different archive fails before Docker starts.

## Native Linux production-site certification

The synthetic exact-candidate drill above is necessary but does not satisfy the
production-site gate. Before go-live, create an actual quiesced site backup and
run the native-Linux certifier from the extracted directory of the same signed
artifact:

```bash
make a1-linux-production-certify \
  A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup
```

This is the preferred production command. The actual backup directory is its
only required input. The certifier derives a value-free target database and a
mode-0700 sibling evidence directory from the backup manifest hash, then emits
mode-0600 restore evidence and receipt files. It never uses a customer, site,
operator, or source-database name in those derived identifiers. Revalidation
uses the same single input:

```bash
make a1-linux-production-receipt-validate \
  A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup
```

Use the lower-level form only for explicit output locations or UAT:

```bash
A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup \
A1_LINUX_RESTORE_EVIDENCE=/secure/a1-evidence/site-restore.json \
A1_LINUX_SITE_RECEIPT=/secure/a1-evidence/linux-site-receipt.json \
A1_LINUX_TARGET_DATABASE=a1_restore_validation \
A1_LINUX_SITE_CLASS=production \
make a1-linux-site-certify
```

The certifier fails off native Linux, requires the Docker architecture to match
the host, rejects WSL and a runner launched inside Docker, Podman, Kubernetes,
or LXC even when that runner can reach the host Docker socket, validates the
exact signed release embedded in the backup, restores
the actual database and filestore into fresh disposable volumes, keeps all
external integrations absent, and runs the base graph's post-restore tests.
The validation network is internal-only and publishes no host ports. A PASS is
written only after the temporary database and filestore volumes have been
destroyed. The final mode-0600 receipt contains only runtime identities and
SHA-256 site and operator bindings. Its hash enters the private H4 packet; it
never enters Git and does not itself approve production GO.

## Disaster recovery decision points

- If the database is lost but filestore is intact, restore latest database backup and verify attachment references.
- If filestore is lost but database is intact, restore matching filestore backup; unmatched attachments must be reported.
- If upgrade fails, stop services, restore pre-upgrade database/filestore, redeploy previous artifact and rerun smoke tests.
- If legal source store is stale, disable legal-answer production mode until reindex and citation validation are complete.

## Evidence template

The machine-readable evidence is the canonical restore receipt plus the backup `manifest.json` and `CHECKSUMS.sha256`. Record the drill ID, target identity, finance control totals, Legal RAG citation sample when enabled, operator decision, and reviewer sign-off alongside those hashes. Never commit the private evidence.
