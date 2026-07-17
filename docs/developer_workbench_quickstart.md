# Developer Workbench Quickstart v0.7

## Conclusion

Use this workbench to implement A1 Suite, built on Odoo Community 19 in small, testable steps. The default workflow is offline-safe and exercises mock services, fixtures, validators, and governance gates before any local LAN discovery is attempted.

## First setup

```bash
cp .env.example .env
make doctor
make test
make contract-test
make sprint-board
```

## Main commands

| Command | Purpose |
|---|---|
| `make doctor` | Check required local commands and repository structure. |
| `make test` | Run the offline validation suite. |
| `make pytest` | Run Python unit tests. |
| `make contract-test` | Run Odoo JSON-2 mock contract tests. |
| `make sprint-board` | Generate implementation sprint board from governance epics. |
| `make translation-report` | Generate Armenian translation coverage report. |
| `make no-secrets` | Scan repository for obvious committed secrets. |
| `make clean` | Remove local cache files. |

## Safe defaults

The default profile avoids:

- real legacy ERP access;
- browser automation;
- real credentials;
- accounting write targets;
- automatic staging apply;
- public network exposure.

## When moving to LAN discovery later

Do not reuse this offline workbench as a permission to connect to the real ERP. For LAN discovery, follow `docs/local_discovery_runbook_v0.5.md`, use explicit environment flags, run only approved tools, and rotate the discovery service account after the first prototype.
