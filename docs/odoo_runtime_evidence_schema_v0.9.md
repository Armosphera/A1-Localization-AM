# Runtime Evidence Schema v0.9

`runtime_evidence_manifest.json` must contain:

```json
{
  "schema_version": "0.9",
  "product": "A1 Suite, built on Odoo Community 19",
  "release": "v0.9",
  "run_mode": "docker|dry-run|sample",
  "odoo_image": "odoo:19",
  "postgres_image": "postgres:15",
  "database": "a1_runtime_uat",
  "legacy_live_connection": false,
  "real_credentials_present": false,
  "accounting_write_enabled": false,
  "enterprise_code_present": false,
  "exit_code": 0,
  "artifacts": [
    {"path": "docker-compose.full.log", "kind": "log"},
    {"path": "runtime_log_parse.json", "kind": "json"}
  ],
  "checks": {
    "runtime_log_parse_ok": true,
    "all_a1_modules_seen": true,
    "post_install_tests_seen": true,
    "no_blocked_runtime_behaviors": true
  }
}
```

Any `true` value for `legacy_live_connection`, `real_credentials_present`, `accounting_write_enabled` or `enterprise_code_present` fails the evidence gate.
