# A1 Suite Native-Linux Site Certification

This gate proves that an actual A1 backup set can be restored into fresh
Docker volumes on the exact native Linux deployment host. It wraps the common
backup/restore engine and never treats the synthetic release-engineering drill
as production-site evidence.

The certifier:

- runs only when both the host and Docker server are Linux;
- rejects Docker/Podman/Kubernetes/LXC runner containers and WSL while
  permitting ordinary Linux virtual machines and physical hosts;
- supports exact `linux/amd64` and `linux/arm64` platform identities;
- requires the backup's embedded signed release artifact to match the current
  extracted source and pinned Odoo/PostgreSQL images;
- rejects public host ports, host networking, privileged containers, symbolic
  evidence, non-canonical JSON, overwrite, and non-0600 private receipts;
- restores a real backup into fresh disposable volumes, with all external
  integrations absent from the certification Compose profile;
- runs the exact installed A1 graph's post-restore invariant suite;
- destroys the temporary database and filestore volumes before writing PASS;
- hashes site and operator bindings instead of copying their values into the
  final receipt;
- leaves H3, optional-profile certification, and owner H4 GO approval open.

The production workflow has one required operator input. Run it from the
extracted directory of the exact signed source artifact:

```bash
make a1-linux-production-certify \
  A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup
```

For the hardened on-prem Compose profile, create that actual backup first with
`make a1-onprem-compose-backup`. The Linux certification lock binds the Compose
acquisition implementation as well as the restore engine, so an unreviewed
backup-path change invalidates certification before Docker restoration starts.

The command derives a value-free target database and a sibling owner-only
evidence directory from the backup manifest hash. It never derives names from
the customer, site, operator, or source database. Revalidate the same receipt
with the same single input:

```bash
make a1-linux-production-receipt-validate \
  A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup
```

The lower-level interface remains available when an operator needs explicit
output paths or is certifying UAT:

```bash
A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup \
A1_LINUX_RESTORE_EVIDENCE=/secure/a1-evidence/site-restore.json \
A1_LINUX_SITE_RECEIPT=/secure/a1-evidence/linux-site-receipt.json \
A1_LINUX_TARGET_DATABASE=a1_restore_validation \
A1_LINUX_SITE_CLASS=production \
make a1-linux-site-certify
```

Revalidate explicit private artifact paths before attaching their hashes to H4:

```bash
make a1-linux-site-receipt-validate \
  A1_LINUX_BACKUP_DIR=/secure/a1-backups/site-backup \
  A1_LINUX_RESTORE_EVIDENCE=/secure/a1-evidence/site-restore.json \
  A1_LINUX_SITE_RECEIPT=/secure/a1-evidence/linux-site-receipt.json
```

The command is destructive only to the dedicated disposable Compose volumes.
It refuses to restore over the source database. Preserve the backup manifest,
restore evidence, receipt, and their SHA-256 identities in the private H4
packet. No raw customer value enters Git.

After an intentional change to a hash-bound support file, regenerate and then
validate the lock; never edit either lock file by hand:

```bash
python3 scripts/run_a1_linux_release_certification.py build-lock
python3 scripts/run_a1_linux_release_certification.py validate-lock
```
