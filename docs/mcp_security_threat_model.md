# Legacy ERP MCP Security Threat Model

## Protected assets

- Legacy ERP credentials.
- ASP.NET session cookies, ViewState and EventValidation values.
- Internal ERP records and reports.
- Odoo staging and reporting data.
- Legal RAG sources and answer logs.

## Main threats

| Threat | Risk | Control in v0.3 |
|---|---|---|
| Accidental real ERP access during development | High | Mock adapter default; real discovery flag required. |
| Credential leakage to logs | High | Redacted config tool; audit stores input hash, not raw input. |
| Destructive tool invocation | High | Write/update/delete tools blocked and absent. |
| Browser automation exposing screenshots/secrets | High | Browser automation disabled by default. |
| MCP local HTTP exposed to LAN/public | High | Bind host must remain localhost in this phase. |
| Prompt/tool injection via legacy data | Medium | Tool results are treated as untrusted data; staging is preview-only. |
| Duplicate/import replay | Medium | File hash and staging payload hashes. |

## Required before real discovery

1. Rotate the Finance service-account password.
2. Store credentials in local `.env` or vault only.
3. Use a read-only service account if legacy ERP supports it.
4. Capture a short discovery window with operator present.
5. Save audit logs.
6. Keep `LEGACY_ERP_WRITE_TOOLS_ENABLED=false`.
7. Keep HTTP transport bound to `127.0.0.1`.

## Discovery flags

```env
LEGACY_ERP_ADAPTER=aspnet_webforms
LEGACY_ERP_REAL_DISCOVERY_APPROVED=true
LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false
LEGACY_ERP_WRITE_TOOLS_ENABLED=false
```

The above should only be used inside the local network during an approved session.
