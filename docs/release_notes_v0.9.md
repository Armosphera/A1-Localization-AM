# Release notes v0.9

## Theme

Odoo Runtime/UAT Pack.

## Added

- Disposable Odoo 19 Community runtime UAT Docker Compose profile.
- Runtime UAT wrapper script.
- Odoo runtime log parser.
- Runtime evidence manifest writer and validator.
- Sample runtime evidence for offline CI.
- Runtime UAT matrix and UAT acceptance matrix.
- Registry troubleshooting runbook.
- Makefile targets for dry-run and runtime UAT.

## Still blocked

- No live legacy ERP connection.
- No real credentials.
- No Odoo Enterprise source code.
- No official accounting workflow in Odoo.
- No accounting write targets from legacy staging.

## Next

v1.0 candidate should run the runtime UAT on a real developer host, attach evidence, fix any Odoo registry errors and produce the first release-candidate gate report.
