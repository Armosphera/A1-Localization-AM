# A1 integration flow v0.3

## Conclusion

A1 integration is intentionally staged. Files are validated offline first, then staged, then imported into a read-only reporting ledger. Live ERP discovery and legal RAG ingestion are isolated in separate MCP services.

## Finance flow

```text
Armenian Software / Armsoft export
  -> local file drop or manual upload
  -> scripts/validate_armsoft_journal.py
  -> quarantine or valid JSON report
  -> A1 Odoo import batch
  -> immutable raw lines
  -> read-only reporting ledger
  -> financial statements / analysis
```

## Legacy ERP flow

```text
Legacy ERP/CRM on LAN
  -> a1-legacy-erp-mcp
  -> mock adapter by default
  -> ASP.NET WebForms adapter only when explicitly enabled
  -> redacted discovery output
  -> A1 staging model
  -> Odoo JSON-2 client
```

## Legal RAG flow

```text
Official legal sources
  -> ingestion snapshot
  -> metadata + hash
  -> chunks + citations
  -> LegalStore / vector or FTS backend
  -> legal.answer with mandatory citations
```

## Security gates

- No secrets in Git.
- `LEGACY_ERP_REAL_DISCOVERY_ENABLED=false` by default.
- `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` by default.
- MCP HTTP transport, if later enabled, must bind to `127.0.0.1` or private LAN with allowlist.
- Destructive MCP tools are not present in v0.3.
- Accounting posting in Odoo remains blocked outside the approved importer context.
