# Production Readiness Checklist v0.6

## Conclusion

A1 Suite, built on Odoo Community 19 can move from prototype to controlled pilot only after every mandatory gate below is evidenced. This checklist is designed for an on-premise deployment where Odoo, PostgreSQL, MCP services, Legal RAG storage, backups, and audit logs are operated inside a private network.

## Infrastructure

| Check | Required evidence | Status |
|---|---|---|
| Server OS selected and patched | OS version, kernel, patch date | Pending |
| PostgreSQL version approved | Version and configuration snapshot | Pending |
| Python/Odoo runtime requirements verified | Runtime report | Pending |
| Filestore path mounted on persistent storage | Mount report | Pending |
| Reverse proxy configured | Nginx/Traefik config | Pending |
| TLS enabled for user access | Certificate metadata | Pending |
| Odoo workers sized | Sizing worksheet | Pending |
| Log rotation configured | logrotate/systemd config | Pending |
| Timezone set to Asia/Yerevan unless client overrides | timedatectl output | Pending |

## Application

| Check | Required evidence | Status |
|---|---|---|
| Odoo 19 Community source pinned | Commit/tag and checksum | Pending |
| OCA modules pinned | `addons_oca/pins.yml` | Pending |
| A1 modules versioned | Release manifest | Pending |
| Armenian translations loaded | Language install report | Pending |
| A1 finance import modules installed | Odoo app list | Pending |
| Official accounting workflows disabled for A1 finance users | Access test report | Pending |
| Legal RAG MCP citations enforced | RAG test report | Pending |
| Legacy ERP MCP in read-only mode | Config report | Pending |

## Data protection

| Check | Required evidence | Status |
|---|---|---|
| Secrets outside Git | Secret storage description | Pending |
| Database backup encrypted | Backup manifest | Pending |
| Filestore backup encrypted | Backup manifest | Pending |
| Restore rehearsal completed | Restore log | Pending |
| Audit logs retained | Retention policy | Pending |
| PII redaction verified in discovery artifacts | Discovery artifact review | Pending |

## Go-live decision

Go-live is blocked until all mandatory release gates in `data/governance/release_gates.yml` are satisfied and signed by the project owner.
