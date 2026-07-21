# Deployment Hardening Checklist

Conclusion: A1 Suite, built on Odoo Community 19 must be deployed as a private on-premise system with explicit network boundaries, hardened secrets handling, reverse proxy controls, backup encryption, and local-only MCP defaults.

## Network

- Bind Odoo behind Nginx/Traefik; do not expose the raw Odoo port to the internet.
- Bind MCP services to `127.0.0.1` by default.
- Use VPN/private tunnel for remote administration.
- Maintain a source IP allowlist for administrative endpoints.
- Deny public access to PostgreSQL, filestore, backup storage and MCP ports.
- Keep PostgreSQL and initialization on the internal backend network only.
- Bind the Odoo frontend to loopback and apply the locked `DOCKER-USER` egress rules before Odoo starts.
- Revalidate the egress rules after every host or Docker restart.

## Reverse proxy

- Terminate TLS at reverse proxy.
- Forward only required headers.
- Enable upload-size limits appropriate for journal import files.
- Enable request logging without leaking cookies or secrets.
- Configure security headers where compatible with Odoo.

## Odoo process

- Run Odoo as a dedicated low-privilege service user.
- Keep `addons_a1` and `addons_oca` read-only for runtime user where possible.
- Keep `data_dir` on persistent storage.
- Configure worker count only after sizing tests.
- Disable demo data in production.

## PostgreSQL

- Use dedicated database user.
- Restrict database listener to private interfaces.
- Enable regular logical or physical backups.
- Monitor database size and long-running transactions.
- Test restore into an isolated environment.

## Secrets

- Real secrets must live in owner-only Docker secret files, a vault, or an equivalent secret manager.
- `.env` must not be committed.
- Keep the generated credential-bearing Odoo configuration only in container tmpfs at mode `0600`.
- Rotate the initial legacy service account secret after discovery prototype.
- Do not log bearer API keys, cookies, ASP.NET session IDs, `__VIEWSTATE`, or hidden token values.

## MCP

- Use stdio for local Codex/agent integration where possible.
- Use HTTP only with localhost/private network binding and explicit authorization design.
- Keep write-like tools disabled by default.
- Keep browser automation behind feature flag.
- Preserve audit logs for tool calls.

## Finance

- Disable manual accounting posting for normal users.
- Keep daily journal import batches immutable after import.
- Require reversal workflow for correction.
- Deny accounting target models in staging payloads.
- Keep import files, hashes and validation reports for audit.
