# Local Legacy ERP Discovery Runbook v0.4

## Conclusion

v0.4 is ready for a supervised **local-only discovery rehearsal**, but not for uncontrolled production sync. The real internal ERP at `172.16.10.111` must be touched only from a LAN host during an approved window, with `.env` secrets stored locally and logs reviewed for redaction.

## Preparation

1. Rotate or confirm the service-account password before the session.
2. Copy `.env.example` to `.env` on the LAN host only.
3. Keep `LEGACY_ERP_ADAPTER=mock` for the first MCP startup.
4. Verify `legacy.config_redacted` and `legacy.discovery_status`.
5. Switch to the approved adapter only inside the local discovery window.
6. Keep `LEGACY_ERP_WRITE_TOOLS_ENABLED=false`.
7. Keep `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` unless separately approved.
8. Keep `ODOO_STAGING_ENABLED=false` until Odoo staging UAT starts.

## Discovery order

```text
1. legacy.config_redacted
2. legacy.discovery_status
3. legacy.health_check
4. legacy.login_check
5. legacy.get_record_by_fragment with #5781982
6. legacy.export_table against a safe fixture/approved read-only table
7. odoo.stage_records_preview with anonymized sample payload
8. odoo.stage_records only after ODOO_STAGING_ENABLED=true and Odoo service key is prepared
```

## Record mapping target

For screen/fragment `#5781982`, collect only read-only metadata first:

```text
legacy page title
record type
record id/key
available tabs
visible fields
hidden ASP.NET fields names only, not values
export buttons/options
related record links
candidate Odoo target model
required anonymization rules
```

## Stop conditions

Stop immediately if:

- a tool attempts write/update/delete;
- login requires elevated user permissions;
- browser automation is needed without approval;
- sensitive data appears in logs;
- legacy ERP performance is affected;
- session cookies, password, ViewState values, or personal data appear in exported diagnostics.

## Evidence to save

Save only redacted artifacts:

```text
docs/discovery/YYYY-MM-DD/notes.md
docs/discovery/YYYY-MM-DD/field_map.redacted.json
docs/discovery/YYYY-MM-DD/mcp_audit.redacted.log
```

Do not commit `.env`, raw HTML with secrets, session cookies, or screenshots with sensitive data.
