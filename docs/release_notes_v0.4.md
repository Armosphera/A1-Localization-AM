# Release notes — v0.4

## Summary

v0.4 adds the first multi-format daily journal import layer and a controlled Odoo JSON-2 staging path for future local ERP discovery results.

## Highlights

- Multi-format finance import: CSV, XML, XLSX.
- Header alias normalization for Armenian/English accounting exports.
- Two-sided immutable reporting ledger projection.
- Odoo wizard can stage daily journal files, not only CSV.
- `a1_legacy_bridge` exposes JSON-2 staging methods.
- Legacy ERP MCP includes gated Odoo staging tools.
- COA review validator added for ARLIS N 39-Ն dataset governance.
- Local discovery runbook updated.

## Test command

```bash
bash scripts/test.sh
```

Expected result:

```text
[A1] v0.4 prototype validation tests OK
```
