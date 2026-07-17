# A1 Suite, built on Odoo Community 19 — Operator Quickstart v1.0 RC1

## Conclusion

Use this quickstart to validate the RC1 package on a dev/UAT machine. Do not connect to the real legacy ERP during this quickstart.

## Commands

```bash
unzip a1-suite-by-odoo-v1.0-rc1.zip
cd a1-suite-by-odoo

make secrets
make policy
make odoo-static
make contract-test
make runtime-evidence-sample
make rc1-validate
```

Optional Odoo runtime UAT on a Docker-enabled machine:

```bash
make odoo-runtime-uat
```

Generate the RC1 report:

```bash
make rc1-report
```

## What to collect

- `docker-compose.full.log`
- `runtime_log_parse.json`
- `runtime_evidence_manifest.json`
- `docs/release_gate_report_rc1.md`
- backup and restore drill evidence

## What not to do

- Do not commit real credentials.
- Do not enable accounting write targets.
- Do not enable destructive legacy ERP tools.
- Do not expose MCP HTTP services publicly.
- Do not run LAN discovery before explicit approval.
