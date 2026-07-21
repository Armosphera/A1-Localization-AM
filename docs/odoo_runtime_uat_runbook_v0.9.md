# Odoo Runtime UAT Runbook v0.9

## Purpose

Run A1 modules in a disposable Odoo 19 Community runtime, collect install/test evidence, and block release when registry, XML, security or import-only finance controls fail.

## Pre-flight

```bash
make odoo-static
python3 scripts/check_no_secrets.py .
python3 scripts/run_odoo_runtime_uat.py --mode dry-run --evidence-dir /tmp/a1_runtime_dry_run
```

## Runtime UAT with Docker

Run only on a developer or UAT host, never on production:

```bash
python3 scripts/run_odoo_runtime_uat.py --mode docker --evidence-dir data/evidence/runtime/$(date +%Y%m%d_%H%M%S)
```

The Docker profile uses a disposable PostgreSQL volume and `odoo:19`. It mounts only A1/OCA addon folders and runtime UAT config.

The compose file installs in two passes, following the production cutover
runbook's controlled install order: a seed service installs
`a1_suite_accounting_lockdown` first, which creates the module-policy
guard (trigger plus `auto_install` sweep) on the virgin database; the main
service then installs the full module set under that guard. A single-pass
install would mark Odoo's auto-install closure before any A1 guard exists
and bring up policy-disabled bridges such as `mrp_account`,
`project_account`, and `project_stock_account`.

## Evidence review

Required files:

```text
docker-compose.full.log
runtime_log_parse.json
runtime_evidence_manifest.json
```

Validate:

```bash
python3 scripts/parse_odoo_runtime_logs.py data/evidence/runtime/<run>/docker-compose.full.log --json-out data/evidence/runtime/<run>/runtime_log_parse.json
python3 scripts/validate_runtime_evidence.py data/evidence/runtime/<run>/runtime_evidence_manifest.json
```

## Pass/fail rules

Pass requires:

- all eight A1 modules seen in logs;
- no traceback or Odoo ERROR line;
- post-install test output seen;
- evidence manifest has no live legacy connection, no real credentials and no accounting write enablement;
- all Docker volumes removed after test unless explicitly kept for debugging.

## Failure triage

Use `data/governance/odoo_runtime_error_triage_v0.9.json` to categorize failures:

- missing dependency;
- manifest/XML/view error;
- registry load error;
- ACL/security error;
- expected accounting guard behavior.
