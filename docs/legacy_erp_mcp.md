# Legacy ERP MCP — Local Server Discovery and Integration Plan

## Conclusion

The legacy ERP MCP is a **local-only, read-only-first integration bridge** between A1 Suite and the existing internal ERP/CRM system. It must run inside the customer's LAN, because private addresses such as `172.16.10.111` are not reachable from the outside. The first real connection phase is discovery only; no destructive or accounting-posting tools are allowed.

## Security rule for credentials

The service account credentials are never stored in code, docs, commits, logs, screenshots, test fixtures, or prompt files.

Use only environment variables:

```env
LEGACY_ERP_URL=http://172.16.10.111/SPAYKACRM/main.aspx
LEGACY_ERP_USER=Finance
LEGACY_ERP_PASSWORD=change_me_do_not_commit
LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false
```

After the first discovery prototype, rotate the password used during planning.

## MCP transport policy

Default transport:

```text
stdio
```

Optional local HTTP transport:

```text
bind host: 127.0.0.1 only
authentication: required
origin validation: required
no 0.0.0.0 binding
```

## Adapter selection order

```text
1. Official API, if available
2. Read-only database view/replica, if approved
3. Scheduled XML/XLSX/CSV exports
4. HTTP form/session adapter
5. Playwright/browser automation only as last resort and behind feature flag
```

## Phase 1 — Local discovery checklist

Run only from a workstation/server inside the same LAN as the legacy ERP.

```text
[ ] Confirm DNS/IP reachability from MCP host.
[ ] Confirm `legacy.health_check` returns HTTP status without credentials.
[ ] Confirm login page technology: ASP.NET WebForms, MVC, custom JS, etc.
[ ] Confirm whether fragment `#5781982` is client-side route or server record ID.
[ ] Use browser devtools/network tab to detect API endpoints, form posts, viewstate, cookies.
[ ] Identify session timeout and CSRF tokens.
[ ] Identify export buttons or report URLs.
[ ] Confirm whether read-only role can access partners/products/stock/orders/invoices.
[ ] Confirm whether database read-only access is possible and approved.
[ ] Capture field mapping screenshots only after redaction.
[ ] Do not run write/update/delete actions.
```

## Phase 2 — MCP read-only tools

```text
legacy.health_check
legacy.login_check
legacy.discover_current_screen
legacy.get_record_by_fragment
legacy.search_partner
legacy.get_partner
legacy.search_product
legacy.get_product
legacy.get_stock_balance
legacy.get_sales_orders
legacy.get_shipments
legacy.get_invoices_readonly
legacy.export_table
legacy.delta_since
legacy.map_preview
```

## Phase 3 — A1/Odoo staging tools

```text
odoo.stage_records
odoo.preview_batch
odoo.apply_batch_non_accounting
odoo.import_daily_journal_batch
odoo.reconcile_import_totals
```

`odoo.apply_batch_non_accounting` must reject accounting/journal write attempts. Finance entries must go through `a1_armsoft_import` or another approved import-only source pipeline.

## Fragment `#5781982` discovery

The URL fragment must be resolved safely:

```text
1. Load the base URL after login.
2. Navigate to fragment #5781982.
3. Observe whether it triggers a network request.
4. Capture record type, primary key, visible title, tabs, and related records.
5. Save a normalized read-only JSON fixture.
6. Add a mock fixture test before enabling real adapter use.
```

Expected fixture shape:

```json
{
  "source": "legacy_spaykacrm",
  "fragment": "#5781982",
  "record_type": "unknown_until_discovery",
  "record_id": "5781982",
  "display_name": "redacted",
  "fields": {},
  "links": [],
  "captured_at": "ISO_TIMESTAMP",
  "adapter": "mock|http_form|database|browser"
}
```

## Forbidden tools in MVP

```text
legacy.create_*
legacy.update_*
legacy.delete_*
legacy.post_journal
legacy.approve_payment
legacy.close_period
legacy.modify_invoice
legacy.modify_stock
```

## Audit log requirements

Each MCP call records:

```text
timestamp
tool name
redacted arguments
operator or process identity
adapter name
status
elapsed ms
record count
error code if any
```

Never record:

```text
password
session cookie
CSRF token
raw HTML with credentials
unredacted screenshots
```

## Odoo integration route

Use Odoo 19 JSON-2 for new Odoo integration code. Avoid new XML-RPC/JSON-RPC code unless an explicitly approved temporary fallback is required.

## Acceptance criteria for first LAN discovery

```text
[ ] MCP starts locally with mock adapter.
[ ] MCP starts locally with real URL configured but no password logs.
[ ] `legacy.health_check` succeeds inside LAN.
[ ] `legacy.login_check` confirms login without printing secrets.
[ ] Fragment #5781982 is classified.
[ ] At least one read-only entity mapping is created.
[ ] No write endpoints are called.
[ ] Audit log exists and is redacted.
[ ] Findings are converted into adapter implementation tasks.
```
