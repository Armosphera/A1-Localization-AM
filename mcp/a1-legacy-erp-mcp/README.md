# A1 Legacy ERP MCP

Local-only MCP bridge for the existing SPAYKACRM / ERP system. Phase 1 is read-only discovery.

## Safety defaults

- binds to stdio or 127.0.0.1 only;
- never logs credentials;
- no destructive tools in Phase 1;
- browser automation disabled unless explicitly enabled;
- production ERP calls are not executed during automated tests.
