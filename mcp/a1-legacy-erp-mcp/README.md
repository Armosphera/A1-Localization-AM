# A1 Suite Legacy ERP MCP Server

Read-only Model Context Protocol (MCP) server providing **discovery
connectors** for the SPAYKACRM legacy Armenian accounting system.

> **Status:** v0.1 — discovery phase only. No destructive operations.
> Production LAN access requires explicit operator approval per probe
> session (see `docs/mcp-discovery-spec-template.md`).

## What this server does

Exposes a JSON-RPC interface over stdio (default) or HTTP
(`A1_MCP_TRANSPORT=http`, bound to `127.0.0.1` only) with these tools:

| Tool | Purpose |
| --- | --- |
| `legacy.health_check` | Ping the legacy ERP, return server status. |
| `legacy.login_check` | Verify stored credentials are accepted. NEVER returns or logs the password. |
| `legacy.discover_current_screen` | Detect what screen/section the operator is on. |
| `legacy.get_record_by_fragment` | Resolve a record by URL fragment (e.g. `#5781982`). |
| `legacy.search_partner` | Search counterparties. |
| `legacy.get_partner` | Fetch a single partner by id. |
| `legacy.search_product` | Search items / SKUs. |
| `legacy.get_product` | Fetch a single product. |
| `legacy.get_stock_balance` | Read stock on hand. |
| `legacy.get_sales_orders` | Read sales orders. |
| `legacy.get_shipments` | Read shipments / delivery notes. |
| `legacy.get_invoices_readonly` | Read invoices (read-only). |
| `legacy.export_table` | Export a list/table to CSV/JSON. |
| `legacy.delta_since` | Compute delta since a checkpoint timestamp. |
| `legacy.map_preview` | Preview column mapping for export. |
| `odoo.stage_records` | Stage records for Odoo import (NO live Odoo call). |
| `odoo.preview_batch` | Preview a staged batch payload. |
| `odoo.apply_batch` | Apply a staged batch (stub; requires operator approval). |

All tool calls are appended to the JSONL audit log
(`A1_AUDIT_LOG_PATH`, default `./audit.log`). Passwords, session
tokens, and cookie values are **never** written to logs.

## Install

```bash
cd mcp/a1-legacy-erp-mcp
npm install
```

## Run

```bash
# stdio transport (default — used by Claude Desktop, Cursor, etc.)
node dist/index.js

# HTTP transport (local only; binds to 127.0.0.1 by default)
A1_MCP_TRANSPORT=http node dist/index.js
```

## Test

```bash
npm test
```

## Security model

- **Credentials live in `.env`**, never in code or chat.
- `config.ts` validates env via `zod`; missing `LEGACY_ERP_PASSWORD`
  is rejected at startup, never logged.
- `util/redactor.ts` strips the password, session tokens, and cookie
  values from any string before logging or auditing.
- HTTP transport binds to `127.0.0.1` only; binding to `0.0.0.0` is
  refused with a clear error.
- **No destructive tools.** `tools/` is grep-checked at test time:
  no tool name may contain `delete`, `drop`, `truncate`, `post_journal`,
  or `create_invoice`.

## Adapter priority order

`adapters/adapter-priority.ts` selects one of the following adapter
implementations in priority order. All non-mock adapters are
currently stubs that throw `"<name> adapter not yet configured"`. The
operator must explicitly opt into a real adapter.

1. `LEGACY_ERP_ADAPTER=mock` → **MockAdapter** (default for tests)
2. `LEGACY_ERP_ADAPTER=api` → **ApiAdapter** (stub; vendor docs needed)
3. `LEGACY_ERP_ADAPTER=database` → **DatabaseAdapter** (stub)
4. `LEGACY_ERP_ADAPTER=export` → **ExportFileAdapter** (stub)
5. `LEGACY_ERP_ADAPTER=form` → **HttpFormAdapter** (stub; ships
   `HtmlFormParser` utility for ASP.NET WebForms payloads)
6. `LEGACY_ERP_ADAPTER=browser` → **BrowserAdapter** (refuses unless
   `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=true` AND operator
   approval flag is set)
7. Default: **MockAdapter** with a warning if `NODE_ENV=production`.

## Files

```
src/
  index.ts                     entry; reads A1_MCP_TRANSPORT env,
                               dispatches to transports/
  config.ts                    zod env validation; password is never logged
  audit.ts                     append-only JSONL audit log
  util/redactor.ts             strips password / tokens / cookies from logs
  transports/
    stdio.ts                   stdio JSON-RPC transport
    http.ts                    HTTP transport (127.0.0.1 only)
  adapters/
    types.ts                   LegacyAdapter interface
    adapter-priority.ts        selects the right adapter
    ApiAdapter.ts              stub
    DatabaseAdapter.ts         stub
    ExportFileAdapter.ts       stub
    HttpFormAdapter.ts         stub + HtmlFormParser utility
    BrowserAdapter.ts          refuses unless approved
    MockAdapter.ts             in-memory fixture for tests
  tools/
    index.ts                   registerTools(server, adapter)
    health.ts, login.ts, discovery.ts, partners.ts, products.ts,
    stock.ts, sales.ts, exporter.ts, odooStage.ts
tests/
  mock-legacy-server.ts        MockAdapter + sample fixtures
  helpers.ts                   test helpers
  test-config.ts, test-health.ts, test-login.ts, test-discovery.ts,
  test-audit.ts, test-destructive-absent.ts, test-redactor.ts,
  test-transport-http.ts
```

## Out of scope (v0.1)

- Bidirectional sync (writes back to legacy ERP). Read-only by design.
- Browser automation via Playwright. `BrowserAdapter` throws unless
  explicitly enabled.
- Direct database access. `DatabaseAdapter` is a stub.