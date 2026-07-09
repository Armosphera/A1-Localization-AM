# Legacy ERP MCP Connector

> **Status:** Phase 6 of master plan v2. **Module path:** `mcp/a1-legacy-erp-mcp/`
> **Audience:** DevOps engineers, security reviewers, and operators
> supervising the LAN probe.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).

---

## What it does

The Legacy ERP MCP is a **read-only discovery connector** to an existing
Armenian legacy ERP — most commonly an ASP.NET WebForms application such
as SPAYKACRM running at `http://172.16.10.111/SPAYKACRM/main.aspx`. It
exposes a stable, MCP-compliant tool surface that the rest of A1 Suite
(including the Odoo copilot facade) can call to:

- **Discover** what entities the legacy ERP exposes (partners, products,
  stock, sales orders, shipments, invoices).
- **Read** specific records (e.g., `legacy.get_partner`, `legacy.get_product`,
  `legacy.get_invoices_readonly`).
- **Export** a table snapshot via the highest-feasible adapter.

It is **not** a sync engine. Phase 1 (and the only phase shipped in v1.0)
is strictly read-only. Bidirectional sync to Odoo is **out of scope** for
v1.0 — see master plan v2 §6 risk "MCP discovery probe accidentally
writes to legacy ERP".

---

## Adapter priority

The connector ships with five priority-ordered adapters. Only the
highest-feasible path is implemented per target. The priority is:

| Priority | Adapter | When to use |
|---|---|---|
| 1 | `ApiAdapter` | Vendor publishes a documented REST/JSON API. **First choice.** |
| 2 | `DatabaseAdapter` | Direct DB access via a read-only credential. Fast and reliable; needs DBA + firewall approval. |
| 3 | `ExportFileAdapter` | The vendor can export to CSV/Excel; we parse the file. **Most common path for Armenian systems today.** |
| 4 | `HttpFormAdapter` | The vendor has no API but exposes a documented HTTP form (ASP.NET WebForms postbacks, classic ASP, etc.). Slow; needs careful session management. |
| 5 | `BrowserAdapter` (Playwright) | **Last resort.** Browser automation. Only enabled with explicit operator approval. Default off. |

The default posture is to **stop at Priority 3**. Priority 4 + 5 require
operator signoff per session.

---

## Security model

### 1. Read-only by construction

The tool surface contains zero destructive tools. The grep gate
(`grep -nE 'legacy\.(update|delete|post|create|patch)' mcp/a1-legacy-erp-mcp/src/tools/`)
must return zero matches. CI enforces this.

### 2. LAN isolation

The connector reaches the legacy ERP over the operator's private
network. In production this is a **WireGuard or Tailscale tunnel** between
the A1 Suite host and the legacy ERP host. The connector never opens a
public port.

In dev, the connector is bound to `127.0.0.1` only (`A1_MCP_BIND_HOST=127.0.0.1`).
HTTP transport on `0.0.0.0` is rejected at startup.

### 3. Credentials

- Service account `a1mcp_ro` (read-only) on the legacy ERP.
- Password rotated on a 90-day schedule (see [`docs/security.md`](docs/security.md)).
- Password is in `.env` only; never in code, never in chat, never in
  committed files.
- The MCP redacts the password from every log line and every audit-log
  payload. Tests assert this (e.g.,
  `login_check never logs password`).

### 4. Audit log

Every MCP call is recorded in `logs/legacy-erp-mcp/audit.log` as JSON
Lines:

```json
{
  "ts": "2026-07-09T12:34:56.789Z",
  "user": "a1mcp_ro",
  "tool": "legacy.get_partner",
  "args": {"partner_id": 5781982},
  "adapter": "ExportFileAdapter",
  "duration_ms": 412,
  "result_shape": "object",
  "result_size_bytes": 1024,
  "error": null
}
```

Fields with sensitive content (passwords, session cookies) are
**never** logged. Tests assert the absence of any field matching
`password|token|cookie|secret`.

### 5. Feature flags

| Flag | Default | Effect |
|---|---|---|
| `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED` | `false` | Disables `BrowserAdapter` entirely. |
| `LEGACY_ERP_LAN_PROBE_ENABLED` | `true` (dev) / `false` (prod) | Allows real-LAN probe; never on in prod. |
| `LEGACY_ERP_WRITE_TOOLS_ENABLED` | `false` | Reserved for v1.x bidirectional sync; must remain false in v1.0. |

---

## Tool surface (v1.0)

| Tool | Adapter priority | Notes |
|---|---|---|
| `legacy.health_check` | 1, 2, 3, 4 | Returns `{ok, latency_ms, adapter_used}`. Never logs credentials. |
| `legacy.login_check` | 1, 2, 3, 4 | Verifies credentials are valid; returns a sanitized session token. Never logs the password. |
| `legacy.discover_current_screen` | 4, 5 | For WebForms-style UIs; returns the current form's title and visible fields. |
| `legacy.get_record_by_fragment` | 4, 5 | URL fragment lookup (e.g., `#5781982`); returns the matching record. |
| `legacy.search_partner` | 1, 2, 3 | Search by name, tax ID, or fragment. |
| `legacy.get_partner` | 1, 2, 3 | Read a single partner record. |
| `legacy.search_product` | 1, 2, 3 | Search products by name or SKU. |
| `legacy.get_product` | 1, 2, 3 | Read a single product. |
| `legacy.get_stock_balance` | 1, 2, 3 | Current stock per warehouse. |
| `legacy.get_sales_orders` | 1, 2, 3 | List sales orders in a date range. |
| `legacy.get_shipments` | 1, 2, 3 | List shipments in a date range. |
| `legacy.get_invoices_readonly` | 1, 2, 3 | List invoices in a date range. |
| `legacy.export_table` | 3 | Trigger the legacy ERP's built-in export to CSV. |
| `legacy.delta_since` | 1, 2, 3 | Return rows modified since a given timestamp. |
| `legacy.map_preview` | 3, 4 | Preview a column mapping before a bulk export. |

Destructive operations (`update`, `delete`, `create`, `post`, `patch`)
are **not in the surface** in v1.0.

---

## Tests

The test suite ships with a **mock legacy ERP server** that simulates
SPAYKACRM-style WebForms + CSV export. The test contract is:

| Test | Asserts |
|---|---|
| `config loads` | All required env vars are read; missing vars fail safely. |
| `missing password fails safely` | If `LEGACY_ERP_PASSWORD` is unset, the server refuses to start and never logs an empty credential. |
| `health check against mock` | Returns `{ok: true, adapter_used: 'MockApiAdapter'}`. |
| `login check never logs password` | Reads the audit log, asserts no line contains the password substring. |
| `fragment lookup with #5781982` | `legacy.get_record_by_fragment({fragment: '5781982'})` returns the seeded partner. |
| `audit log records calls` | Every call appears in `audit.log` with the expected schema. |
| `destructive calls absent` | Grep gate: no `legacy.(update|delete|post|create|patch)` in `src/tools/`. |
| `HTTP transport binds 127.0.0.1 only` | Boot with `A1_MCP_BIND_HOST=0.0.0.0` exits non-zero. |
| `password redacted from all logs` | Inject a known password; assert it never appears in any captured log stream. |

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `EHOSTUNREACH` to `172.16.10.111` | Not on the LAN; VPN/tunnel down | Bring up WireGuard/Tailscale; verify route with `traceroute 172.16.10.111` |
| `401 Unauthorized` | Password rotated | Update `LEGACY_ERP_PASSWORD` in `.env`; restart MCP container |
| `BrowserAdapter disabled by config` | `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` | Confirm the operator has signed off; flip the flag; restart |
| Health check hangs > 30s | Adapter is timing out | Check the legacy ERP's HTTP response; check adapter logs; reduce timeout in `legacy.health_check` |
| Audit log missing entries | MCP crashed before flushing | Check `logs/legacy-erp-mcp/mcp.log`; restart container |
| `destructive call refused` from a tool that should be allowed | Tool doesn't exist in v1.0 surface | Confirm you're on v1.0 (no write tools); if v1.x with bidirectional sync, see the separate runbook |

---

## Where to read more

- **Master plan v2 §6 risk + Phase 6:** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md)
- **Security model:** [`docs/security.md`](docs/security.md)
- **MCP discovery spec template:** [`docs/mcp-discovery-spec-template.md`](docs/mcp-discovery-spec-template.md)
- **Operator runbook (when to enable browser automation, how to read the audit log):** [`A1_SUITE_OPERATIONS.md` §7](../A1_SUITE_OPERATIONS.md)
- **On-prem deployment (WireGuard/Tailscale):** [`docs/deployment.md`](docs/deployment.md)