# Deployment Guide — A1 Suite by Odoo (On-Prem)

> **Audience:** DevOps engineers deploying A1 Suite to a production server.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).

---

## TL;DR

A1 Suite by Odoo ships as a **Docker image** (`odoo-arm:a1-vX.Y`)
backed by **Postgres 17**, fronted by **Caddy** for HTTPS, with secrets
mounted via **Docker secrets**. The MCPs (when they ship in v1.0) live
on the same host, reachable only over a **WireGuard or Tailscale**
private tunnel.

The one-shot on-prem installer is planned for Phase 8 of master plan v2
(`tools/a1-onpremise-bundle.sh`). Until then, the procedure below is
manual but identical.

---

## 1. Pre-requisites

| Requirement | Minimum | Recommended |
|---|---|---|
| OS | Linux x86_64 (Ubuntu 22.04 LTS or later) | Ubuntu 24.04 LTS |
| CPU | 2 cores | 4 cores |
| RAM | 4 GB | 8 GB |
| Disk | 50 GB SSD | 100 GB SSD (with backups) |
| Docker | 24.0+ | 26.0+ |
| Docker Compose | v2 (plugin) | latest |
| Outbound HTTPS | Yes (for translation pulls, RAG refresh) | Same |
| Inbound HTTPS | Port 443 (or 80 if fronted by another reverse proxy) | 443 |

### 1.1 Network access

| From | To | Purpose |
|---|---|---|
| A1 Suite host | ARLIS, SRC, Ministry of Economy, etc. | Legal RAG refresh |
| A1 Suite host | `translations.odoo.com` (Weblate mirror) | Translation pull |
| A1 Suite host | WireGuard/Tailscale tunnel | Legacy ERP access |
| Operator browser | A1 Suite host:443 | HTTPS UI |
| CPA / auditor browser | A1 Suite host:443 | HTTPS UI (read-only role) |

The legacy ERP must **not** be reachable from the public internet. It
must sit behind a WireGuard/Tailscale tunnel or another private network
link.

---

## 2. One-shot install (current procedure)

### 2.1 Clone the repo

```bash
git clone <repo> a1-suite
cd a1-suite
```

### 2.2 Generate secrets

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/db_password.txt
openssl rand -hex 32 > secrets/odoo_admin_password.txt
chmod 600 secrets/*.txt
```

### 2.3 Configure `.env`

Copy `.env.example` to `.env` and fill in the values:

```bash
cp .env.example .env
$EDITOR .env
```

At minimum, set:

- `ODOO_DB=a1suite`
- `ODOO_USER=admin@example.local`
- `LEGACY_ERP_URL=http://172.16.10.111/SPAYKACRM/main.aspx`
- `LEGACY_ERP_USER=a1mcp_ro`
- `LEGACY_ERP_PASSWORD=<from your secrets vault>`
- `A1_MCP_BIND_HOST=127.0.0.1`
- `A1_MCP_LEGACY_PORT=7411`
- `A1_MCP_LEGAL_PORT=7412`
- `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false`
- `LEGACY_ERP_LAN_PROBE_ENABLED=false`  # prod must be false

### 2.4 Generate Caddy config

```bash
mkdir -p tools/caddy
cat > tools/caddy/Caddyfile <<'EOF'
finance.yourcompany.local {
    reverse_proxy odoo:8069
    encode gzip zstd
    tls <your-email@example.com>
}
EOF
```

For a self-signed dev cert, omit the `tls` line and Caddy will use its
built-in internal CA (browsers will warn; OK for staging).

### 2.5 Build the image

```bash
docker build -t odoo-arm:a1-v1.0.0 -f Dockerfile .
```

### 2.6 Bring up the stack

```bash
docker compose -f compose.prod.yaml up -d
```

This brings up:

- `db` (Postgres 17, no public port)
- `odoo` (custom Odoo 19.0 + 9 `l10n_am_*` modules)
- `caddy` (reverse proxy on `:80`/`:443`)

### 2.7 Wait for Odoo to be ready

```bash
for i in $(seq 1 60); do
    if docker compose -f compose.prod.yaml exec -T odoo \
        curl -fs http://localhost:8069/web/health >/dev/null 2>&1; then
        echo "Odoo ready after ${i}s"
        break
    fi
    sleep 1
    [ "$i" = "60" ] && { echo "FAIL: Odoo not ready after 60s"; exit 1; }
done
```

### 2.8 Install the 9 modules

```bash
docker compose -f compose.prod.yaml run --rm odoo odoo -d a1suite \
    -i l10n_am,l10n_am_external_finance,l10n_am_ai,l10n_am_bank_import,\
l10n_am_tax,l10n_am_einvoice,l10n_am_release,l10n_am_demo,l10n_am_oc \
    --stop-after-init --no-http
```

### 2.9 First login

1. Open `https://finance.yourcompany.local`.
2. Log in as `admin@example.local` with the password in
   `secrets/odoo_admin_password.txt`.
3. **Change the admin password immediately** under the user menu.
4. Create the operator and CPA accounts (no admin rights for CPA).
5. Set the company language to Armenian under **Settings → Companies →
   Languages**.

---

## 3. Caddy + Docker secrets

### 3.1 Docker secrets

The compose file mounts `secrets/` as Docker secrets, not environment
variables. This means the passwords never appear in `docker inspect`
output or in process listings.

```yaml
# compose.prod.yaml (excerpt)
services:
  odoo:
    image: odoo-arm:a1-v1.0.0
    secrets:
      - db_password
      - odoo_admin_password
    environment:
      - PGPASSWORD_FILE=/run/secrets/db_password
      - ODOO_ADMIN_PASSWORD_FILE=/run/secrets/odoo_admin_password

secrets:
  db_password:
    file: ./secrets/db_password.txt
  odoo_admin_password:
    file: ./secrets/odoo_admin_password.txt
```

### 3.2 Caddy

Caddy auto-requests and renews Let's Encrypt certs (or uses your own
internal CA). It also handles HTTP/2, gzip, and basic rate limiting.

For an internal CA (recommended for fully-on-prem), drop the CA cert +
key into `secrets/caddy_tls_cert.pem` and `secrets/caddy_tls_key.pem`,
and configure Caddy to use them.

---

## 4. WireGuard / Tailscale for MCP

The Legacy ERP MCP needs to reach `172.16.10.111` (or wherever the
legacy ERP lives). Do **not** expose the legacy ERP to the public
internet. Instead, set up a private tunnel.

### 4.1 WireGuard (recommended for fully-on-prem)

On the A1 Suite host:

```bash
# Install WireGuard
sudo apt install -y wireguard

# Generate keys
wg genkey | tee /etc/wireguard/private.key | wg pubkey > /etc/wireguard/public.key
chmod 600 /etc/wireguard/private.key

# /etc/wireguard/wg0.conf
[Interface]
Address = 10.0.0.1/24
PrivateKey = <contents of /etc/wireguard/private.key>

[Peer]
PublicKey = <legacy-erp-host-public-key>
Endpoint = <legacy-erp-host-public-ip>:51820
AllowedIPs = 172.16.10.111/32
PersistentKeepalive = 25

# Bring up
sudo systemctl enable --now wg-quick@wg0
```

On the legacy ERP host, the mirror config (peer is the A1 Suite host,
allowed IPs include the WireGuard subnet).

### 4.2 Tailscale (recommended for hybrid)

If the legacy ERP is at a co-managed site, Tailscale is simpler:

```bash
# On both hosts
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up
```

Tailscale assigns a stable IP (e.g., `100.x.y.z`) for the legacy ERP
host. Update `LEGACY_ERP_URL` to use that IP.

---

## 5. Backup and restore

Until `tools/backup.sh` and `tools/restore.sh` ship in Phase 8, use the
manual procedure. See [`A1_SUITE_OPERATIONS.md` §10](../A1_SUITE_OPERATIONS.md)
for the exact commands.

### 5.1 Backup schedule

- **Daily:** Postgres dump + filestore tarball.
- **Weekly:** full system snapshot (Postgres + filestore + config +
  `.env` + Caddyfile).
- **Quarterly:** full restore test in a staging environment.

### 5.2 Backup retention

- Daily: keep 7 days.
- Weekly: keep 4 weeks.
- Quarterly restore test artifacts: keep 1 year.

---

## 6. Production deploy URL

After successful install:

- **UI:** `https://finance.yourcompany.local`
- **MCPs (legacy + legal):** `http://127.0.0.1:7411/` and
  `http://127.0.0.1:7412/` — reachable only from the A1 Suite host or
  via the WireGuard/Tailscale tunnel.
- **Postgres:** `localhost:5432` from inside the Docker network, not
  exposed.

---

## 7. Operating the prod stack

| Action | Command |
|---|---|
| Tail Odoo logs | `docker compose -f compose.prod.yaml logs -f odoo` |
| Tail Caddy logs | `docker compose -f compose.prod.yaml logs -f caddy` |
| Tear down (preserve data) | `tools/deploy.sh --down` |
| Tear down (DESTRUCTIVE — delete volumes) | `tools/deploy.sh --clean` |
| Upgrade modules | `docker compose -f compose.prod.yaml run --rm odoo odoo -d a1suite -u l10n_am,... --stop-after-init --no-http` |
| Restart Odoo | `docker compose -f compose.prod.yaml restart odoo` |
| Backup now | See [`A1_SUITE_OPERATIONS.md` §10](../A1_SUITE_OPERATIONS.md) |

---

## 8. Hardening checklist (before going live)

- [ ] All `*.txt` files in `secrets/` are `chmod 600`.
- [ ] `.env` is `chmod 600` and gitignored.
- [ ] Postgres port 5432 is not exposed on the host.
- [ ] Caddy is configured with your real domain + TLS cert.
- [ ] WireGuard or Tailscale tunnel is up; `ping 172.16.10.111` works.
- [ ] `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false`.
- [ ] `LEGACY_ERP_LAN_PROBE_ENABLED=false`.
- [ ] `LEGACY_ERP_WRITE_TOOLS_ENABLED=false`.
- [ ] MCP audit log retention is configured (`A1_MCP_AUDIT_RETENTION_DAYS=90`).
- [ ] Daily backup cron is enabled and verified.
- [ ] Restore test ran successfully in staging within the last 90 days.
- [ ] CPA chart signoff recorded in operator checklist.
- [ ] OCA Tier-1 modules (Phase 3, when shipped) pinned at exact commits.
- [ ] `gitleaks` (or equivalent) gate is wired in CI.

---

## 9. Where to read more

- **Operator runbook (deploy/down/upgrade):** [`A1_SUITE_OPERATIONS.md` §2](../A1_SUITE_OPERATIONS.md)
- **Security model:** [`docs/security.md`](security.md)
- **Legacy ERP MCP:** [`docs/legacy_erp_mcp.md`](legacy_erp_mcp.md)
- **Legal RAG:** [`docs/legal_rag_mcp.md`](legal_rag_mcp.md)
- **Master plan v2 Phase 8 (on-prem packaging):** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](a1-suite-by-odoo-plan-20260709-v2.md)