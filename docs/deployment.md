# Deployment plan

**Conclusion:** production deployment should be on-premise or private VM with PostgreSQL, Odoo, A1 modules, pinned OCA modules, reverse proxy, backups and restore tests.

## Environments

1. Local developer environment.
2. Internal staging server.
3. Production on-premise server.

## Production checklist

- Pin Docker image digests or source commits.
- Configure Odoo workers and PostgreSQL tuning.
- Enable reverse proxy and TLS.
- Bind MCP services to local interfaces/private tunnel only.
- Configure encrypted backups.
- Run restore test monthly.
- Separate admin/import/reporting roles.
- Monitor logs and disk usage.
