# Deployment plan

**Conclusion:** production deployment uses the locked profile under
`packaging/onprem/`, on a native Linux host or ordinary Linux VM. The root
Compose file is development-only.

## Environments

1. Local developer environment.
2. Internal staging server.
3. Production on-premise server.

## Production checklist

- Validate `packaging/onprem/lock.json` before deployment.
- Use the exact Odoo 19 and PostgreSQL 16.14 image digests in the profile.
- Keep both credential files owner-only and outside the repository.
- Initialize the graph through the one-shot `odoo-init` profile.
- Start PostgreSQL first, apply `packaging/onprem/apply-egress-firewall.sh`, then start Odoo.
- Confirm PostgreSQL has no host binding and Odoo is bound only to `127.0.0.1`.
- Install the locked Nginx site, certificate, and private key; pass `nginx -t` before reload.
- Configure Odoo workers and PostgreSQL resources from measured site sizing.
- Bind MCP services to local interfaces/private tunnel only.
- Configure encrypted backups.
- Run restore test monthly.
- Separate admin/import/reporting roles.
- Monitor logs and disk usage.
- Run the actual-backup native-Linux site certifier before H4 production GO.
- Run `make customer-readiness` to verify every bounded engineering candidate
  and obtain the exact remaining external gate and next action for each
  customer connector, channel, Copilot, and voice component. An engineering
  pass remains a production HOLD until the existing component certifier
  validates its signed customer/provider receipt; see
  `docs/runbooks/customer_certification_readiness.md`.

The frontend bridge exists only so host Nginx can reach Odoo. Its
`DOCKER-USER` rules accept established replies and reject every new outbound
connection from that bridge. Reapply and check the rules after any host or
Docker restart before starting Odoo.
