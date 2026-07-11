# A1 Suite — Security Model (v0.6)

**Status:** Active baseline for the v0.6 release. Supersedes the security sections
of `docs/security.md` and `docs/mcp_security_threat_model.md` (v0.3 draft).

**Scope:** the two MCP servers in this repo — `a1-legacy-erp-mcp` and
`a1-legal-rag-mcp` — and the Odoo-side staging path that the Legacy ERP MCP
drives. Production-readiness, OCA governance, CI, backup rotation, and Legal RAG
source governance are intentionally **out of scope here** and ship in separate
v0.6+ documents.

---

## 1. Posture — local studio first, network exposure is opt-in

Default mode is **local studio**: the agent runs on the operator's workstation,
the MCP servers run as child processes over **stdio**, the agent has access to
local fixtures or an approved local network only. No MCP server is reachable
from the LAN or the internet unless the operator explicitly opts in.

This is enforced in code (see `mcp/*/src/security/config.ts` and
`mcp/*/src/transport.ts`) and in `.env.example`. The CI smoke
(`scripts/test.sh`) runs the security invariants as a Python smoke that
asserts the source-level invariants even when `vitest` is not installed.

## 2. Default-deny tool access

Every MCP tool is registered behind three gates, in this order:

1. **Transport gate** — stdio by default; any network-exposed transport
   (Streamable HTTP over TCP) requires an explicit `A1_MCP_NETWORK_EXPOSED=true`
   flag **and** `A1_MCP_BIND_HOST` in `127.0.0.1` or a private RFC1918 range.
2. **Role gate** — the caller's role (`A1_ROLE` env var) must be in the tool's
   allowlist for that MCP. Default role is `viewer`. Unknown role → deny.
3. **Approval gate** — destructive / real-write tools require a separate
   `LEGACY_ERP_*` or `ODOO_*` approval flag. Missing flag → deny.

The role gate is **default deny**. Adding a tool to a role's allowlist is an
explicit allowlist edit in `src/security/allowlist.ts`; there is no "permit
all" back door. See `docs/v0.6/TOOL-ALLOWLIST.md` for the matrix.

## 3. Audited every call

Every tool call — successful, errored, or blocked — emits an audit event with
the schema in `docs/v0.6/AUDIT-LOG-SCHEMA.md`. The minimum is:

- `tool` — the registered tool name (e.g. `legacy.search_partner`)
- `role` — the caller's declared role
- `inputHash` — SHA-256 of the canonicalised input (raw input is never logged)
- `status` — `started` | `success` | `error` | `blocked`
- `decisionReason` — for `blocked` events, why (e.g. `write_tool_blocked`,
  `role_not_allowed`, `staging_disabled`)
- `timestamp` — ISO-8601 with milliseconds

Audit events go to **stderr** as a single line of JSON (`[audit] {...}`). The
local agent is expected to capture stderr into a rolling log file
(`data/audit/<mcp>-<YYYY-MM-DD>.jsonl`). The CI smoke asserts the audit
emission shape.

## 4. Secret hygiene

Three rules, enforced at three layers:

1. **Inputs are hashed, not stored.** Audit and the diagnostics tool
   (`legacy.config_redacted`, `legal.config_redacted`) never see raw secrets.
2. **Outputs are redacted.** Strings matching the patterns in
   `docs/v0.6/SECRETS-REDACTION.md` are replaced with `***REDACTED***` before
   they leave the MCP boundary (response payload, audit message, error
   string).
3. **Config dumps are redacted.** The dedicated `*.config_redacted` tools are
   the only way to surface MCP config to the agent; passwords, API keys,
   cookies, ViewState, EventValidation, and Authorization headers are
   replaced with `***REDACTED***` at the source.

Plaintext secrets never cross the MCP boundary unless the caller is the
operator manually reading a vault export — never as a tool result.

## 5. Transport — stdio is the default, network exposure is opt-in

The MCP spec allows stdio, Streamable HTTP, and SSE. A1 ships **stdio only**
as the default because:

- stdio is a per-process pipe; there is no port, no host, no attack surface.
- stdio is the only transport that runs end-to-end in the offline CI smoke.
- Streamable HTTP requires a separate process model, an HTTP server, a port,
  and TLS termination if exposed past `localhost`.

If a future deployment needs the MCP reachable over the LAN (e.g. shared
staging server accessed from multiple operators), the operator must:

1. Set `A1_MCP_NETWORK_EXPOSED=true`.
2. Keep `A1_MCP_BIND_HOST` at `127.0.0.1` or a private RFC1918 address.
3. Put a reverse proxy (nginx / Caddy) in front that terminates TLS and
   authenticates callers.
4. Run a separate runbook (`docs/v0.6/RUNBOOK-network-exposure.md`) — not in
   v0.6, defer to production-readiness pack.

Without `A1_MCP_NETWORK_EXPOSED=true`, the MCP startup throws and the agent
sees a clear error.

## 6. Browser automation — disabled by default

Browser automation (Playwright, Puppeteer) is **disabled** in the Legacy ERP
MCP by default. ASP.NET WebForms pages need it for ViewState / EventValidation
flows, but it adds:

- A real browser process with credentials in memory.
- Screenshots and DOM dumps that can leak secrets (HTML viewstate, hidden
  fields, error pages with stack traces).
- A second network egress channel past the legacy ERP allowlist.

If a real discovery needs browser automation, the operator sets
`LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=true` **and** keeps
`A1_DISCOVERY_REDACTION_STRICT=true`. The runbook in
`docs/local_discovery_runbook_v0.5.md` covers the operator steps.

## 7. Real-write tools — separate approval

"Real-write" tools are those that change state outside the MCP process:

- Odoo staging (`odoo.stage_records`, `odoo.preview_batch`, `odoo.apply_batch`).
- Any future `*.apply_*`, `*.update_*`, `*.delete_*`, `*.write_*` tool.

These tools are registered in the code but **always blocked** unless:

- `LEGACY_ERP_WRITE_TOOLS_ENABLED=true` (legacy MCP), **or**
- `ODOO_STAGING_ENABLED=true` (Odoo staging path) **and**
  `ODOO_API_KEY` is set to a non-`change_me` value.

Both flags default to `false`. The CI smoke asserts the loaded config throws
when either is enabled without the matching key/value pair.

## 8. Data exfiltration controls

The Legacy ERP MCP talks to:

- The legacy ERP URL (configurable, must be a single host in the operator's
  approved allowlist).
- The Odoo JSON-2 endpoint (configurable, must be a single host).

The Legal RAG MCP reads from a local fixture store or an approved RAG backend
(configurable). No outbound network calls are made by the Legal RAG MCP in
fixture mode (the default).

The "approved allowlist" is the operator's documented decision in their local
discovery runbook, not a code list. The MCP only enforces:

- Single-host URLs (no path traversal, no redirect chains).
- HTTP and HTTPS schemes only (`javascript:` and `file:` URLs are rejected).
- No raw socket / no `child_process` / no `fs` reads outside the approved
  discovery artifact directory.

## 9. Local fixtures only — no real credentials

The v0.6 offline smoke (`scripts/test.sh`) runs without any real ERP
credentials, any real Odoo instance, or any real legal source. All fixtures
are committed under `tests/fixtures/`, `mcp/*/tests/fixtures/`, and
`rag/fixtures/`. A CI run that requires a real network call to be green is
not a valid CI run.

## 10. What v0.6 does NOT cover

These are tracked for later v0.6.x or v0.7 documents:

- Production deployment checklist, backup/restore playbook, DR plan, system
  sizing template, `.env.production.example`, systemd/Nginx hardening,
  PostgreSQL backup rotation, restore-test scenario, upgrade/rollback
  procedure, offline installer checklist. → v0.6 Production Readiness Pack.
- CI hardening and offline CI runner for the on-prem box. → v0.6 CI Pack.
- Backup / change-freeze reservation process. → v0.6 Reservation Pack.
- OCA dependency set and translation governance. → v0.6 OCA Pack.
- Legal RAG source version pinning, refresh cadence, jurisdiction scope. →
  v0.6 Legal RAG Governance Pack.
- Detailed UAT scenarios per user role. → v0.6 UAT Pack.

This document only covers the Security & MCP Threat Model slice.
