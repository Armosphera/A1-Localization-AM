# Hardened on-premise profile

This profile is the production deployment baseline for **A1 Suite, built on Odoo Community 19**. The root `docker-compose.yml` remains a developer starter and is not a production artifact.

## Security boundary

- Odoo 19 and PostgreSQL 16.14 use exact OCI digests from the release lock.
- PostgreSQL has no published host port; PostgreSQL and the initializer stay on an internal-only backend network.
- The long-running Odoo service also joins a loopback-bound frontend so the host Nginx/TLS proxy can reach it. A fail-closed `DOCKER-USER` rule permits established replies and rejects new outbound connections from that bridge.
- Database and Odoo master credentials enter only through Docker secret files. The host files are readable only by root and a dedicated, non-login secret-reader group; the credential-bearing Odoo configuration exists only in container tmpfs with mode `0600`.
- Startup validates every mounted addon and vendor path as the unprivileged Odoo user, then explicitly overrides the official image's `ODOO_RC` with the rendered tmpfs configuration before Odoo imports its configuration module. This is required because an inaccessible addon directory can make Odoo 19 abandon later file options and silently fall back to its local database defaults.
- Containers use read-only root filesystems, bounded resources, dropped Odoo capabilities, `no-new-privileges`, log rotation, and persistent named volumes only for PostgreSQL and the Odoo filestore.
- Armsoft, bank, Telegram, WhatsApp, mail, Copilot, MCP, and other outbound integrations are absent from this profile. Add them only through their separately certified customer profiles.

## Host preparation

Use a native Linux host or ordinary Linux VM with Docker Engine and Compose v2. Keep the deployment directory and backup location on encrypted storage.

```bash
getent group a1-suite-secrets >/dev/null || sudo groupadd --system --gid 47001 a1-suite-secrets
sudo install -d -m 0700 /etc/a1-suite/secrets /etc/a1-suite/tls
umask 077
sudo install -o root -g a1-suite-secrets -m 0640 /dev/null /etc/a1-suite/secrets/postgres_password
sudo install -o root -g a1-suite-secrets -m 0640 /dev/null /etc/a1-suite/secrets/odoo_admin_password
openssl rand -hex 32 | sudo tee /etc/a1-suite/secrets/postgres_password >/dev/null
openssl rand -hex 32 | sudo tee /etc/a1-suite/secrets/odoo_admin_password >/dev/null
sudo chmod 0640 /etc/a1-suite/secrets/*
sudo install -m 0600 packaging/onprem/.env.example /etc/a1-suite/onprem.env
```

Confirm that `a1-suite-secrets` has no login users and that its numeric GID matches `A1_SECRET_GID` in `onprem.env`. Rootful Compose bind-mounts file-backed secrets with host ownership, so the dedicated supplementary group is required for the non-root Odoo process. Never add operators to this group.

Install the certificate and key at `/etc/a1-suite/tls/fullchain.pem` and `/etc/a1-suite/tls/privkey.pem`. Install `packaging/onprem/nginx-site.conf` as the host Nginx site, review the server name and allowlist, then run `nginx -t` before reload.

## Validate and initialize

```bash
python3 scripts/validate_onprem_deployment.py validate

docker compose \
  --env-file /etc/a1-suite/onprem.env \
  -f packaging/onprem/docker-compose.onprem.yml \
  --profile initialize run --rm odoo-init

docker compose \
  --env-file /etc/a1-suite/onprem.env \
  -f packaging/onprem/docker-compose.onprem.yml \
  up -d db

docker compose \
  --env-file /etc/a1-suite/onprem.env \
  -f packaging/onprem/docker-compose.onprem.yml \
  create odoo

sudo packaging/onprem/apply-egress-firewall.sh

docker compose \
  --env-file /etc/a1-suite/onprem.env \
  -f packaging/onprem/docker-compose.onprem.yml \
  start odoo
```

The initializer installs the exact versioned graph and runs the A1 installation invariants before the long-running service starts. `create odoo` creates the fixed frontend bridge without starting Odoo, allowing the host firewall to fail closed before `start odoo`. It is idempotent for the same locked graph; upgrades still require the normal clone-upgrade, backup, and rollback gates.

Extract the signed archive with modes that remain readable by uid 100 inside the container. The runtime mount preflight refuses inaccessible directories, unreadable files, symlinks, empty roots, and unbounded trees before Odoo starts. The initializer log must report the rendered path and the expected database host, not `default@default:default`; treat that fallback identity as a deployment failure even when the renderer itself reported PASS.

Reapply the firewall command after host or Docker restart before starting Odoo. Production startup is a HOLD if the two `DOCKER-USER` rules do not validate. Docker Desktop can exercise the container profile locally, but its hidden Linux VM does not satisfy this native-host firewall or release-certification gate.

## Backup and certification

Use `make a1-onprem-compose-backup` for this profile. The command quiesces the
running Odoo service itself, acquires PostgreSQL through `docker exec` without
publishing port 5432, snapshots the database-specific directory from the named
filestore volume, seals both with the exact signed distribution archive and
secret-free configuration snapshot, and restores the prior Odoo service state.
It must run on the native Linux host with owner-only configuration and
encrypted-at-rest backup storage; see `docs/backup_restore_dr_runbook.md` for
the exact environment variables.

Restore the resulting actual backup on the same native Linux target with
`make a1-linux-production-certify`. A UAT receipt proves this profile on the
reference VM; only an actual customer production-site receipt can close the
production-site gate, and that receipt never approves H4 go-live by itself.
