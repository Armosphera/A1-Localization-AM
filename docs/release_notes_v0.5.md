# Release Notes — A1 Suite, built on Odoo Community 19 v0.5

## Added

- Supervised LAN discovery probe for ASP.NET WebForms-style legacy ERP pages.
- Strict redaction for hidden fields, tokens, PII and sample values.
- Field mapping template generator.
- Field map validator with accounting target blocklist.
- Non-accounting Odoo staging payload builder.
- Odoo staging payload validator.
- Legacy MCP adapter factory and safer ASP.NET adapter completion.
- v0.5 local discovery and Odoo staging UAT runbooks.

## Still blocked

- No live LAN connection from this build environment.
- No browser automation by default.
- No destructive legacy ERP tools.
- No official accounting in Odoo.
- No automatic business-object apply from staging.

## Intended next step

Run the v0.5 discovery probe inside the LAN, review the generated field map, and perform the first Odoo staging UAT on a test database.
