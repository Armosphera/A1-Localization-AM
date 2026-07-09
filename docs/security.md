# Security plan

**Conclusion:** A1 Suite must default to local-only operation, strict secrets handling, immutable finance imports, and audited MCP calls.

## Controls

- `.env` not committed.
- Passwords redacted from logs.
- MCP stdio preferred for local agent use.
- HTTP transport binds to `127.0.0.1` unless explicitly approved.
- Reverse proxy terminates TLS in production.
- VPN/private tunnel for remote admin access.
- Import batches immutable after import.
- COA mapping overwrites require approval context.
- Backup and restore tests are mandatory.

## Immediate security action

Rotate the provided legacy ERP service-account password after the discovery prototype, because it was shared outside the target system.
