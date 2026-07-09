# Legacy ERP/CRM MCP Discovery Checklist

## Conclusion

The existing local ERP/CRM must be integrated through a **LAN-only, read-only-first MCP**. The MCP must run on a host that can reach the private server. No production credentials are committed, logged, printed, or embedded in prompts. The first technical milestone is discovery, not synchronization.

## Local target

```text
System family: existing SPAYKACRM / local ERP/CRM
Network: private LAN only
Initial mode: read-only discovery
Credentials: .env or vault only
Browser automation: disabled by default
```

## Adapter priority

```text
1. Official API, if available
2. Direct database read-only replica or read-only SQL account, if approved
3. Scheduled export files: XML/XLSX/CSV
4. HTTP session/form adapter for read-only screens
5. Browser automation through Playwright as last resort
```

## Discovery questions

```text
1. What database engine backs the existing ERP/CRM?
2. Does the system expose official export endpoints?
3. Is there an audit-safe read-only user?
4. Can we obtain a sample partner/product/order/inventory/journal export?
5. Does the fragment id in the URL represent a record id, menu id, or UI route?
6. Are there existing report pages for daily accounting journals?
7. What character encoding is used for Armenian/Russian fields?
8. Which entities must be synchronized to A1/Odoo?
9. Which entities must remain source-system-only?
10. What are the legal/accounting data boundaries?
```

## Phase 1 MCP tools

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

## Phase 1 restrictions

```text
No create/update/delete in legacy ERP.
No mass sync.
No accounting posting.
No screen automation unless enabled by explicit feature flag.
No session cookies returned to the caller.
No password in logs.
No screenshots containing secrets.
No public network exposure.
```

## First local runbook

```bash
cd mcp/a1-legacy-erp-mcp
cp ../../.env.example .env.local
# Fill only local credentials in .env.local; do not commit it.
npm install
npm test
npm run build
npm run start:stdio
```

Then run these manual checks from inside the LAN:

```text
1. legacy.health_check
2. legacy.login_check
3. legacy.get_record_by_fragment with a known harmless record/screen id
4. legacy.export_table against a non-sensitive reference table
5. verify audit log
```

## Acceptance criteria

```text
1. MCP starts with mock adapter.
2. Production credentials are absent from repo.
3. Real target is contacted only from LAN and only after operator approval.
4. All tool calls are audit logged.
5. No destructive tool is available in Phase 1.
6. Discovery report identifies the safest integration adapter.
```
