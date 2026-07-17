# Release notes — A1 Suite, built on Odoo Community 19 v0.8

## Вывод

v0.8 добавляет Odoo module install-test harness: offline static addon lint, optional Docker-based Odoo 19 Community install test, install matrix, module-level Odoo tests and packaging hardening.

## Added

- `scripts/static_odoo_addon_lint.py`
- `scripts/run_odoo_install_harness.py`
- `scripts/generate_odoo_install_plan.py`
- `data/governance/odoo_install_matrix_v0.8.json`
- `packaging/odoo_install_test/docker-compose.install-test.yml`
- `packaging/odoo_install_test/odoo-install-test.conf`
- Odoo `post_install` tests in key A1 modules.
- Static tests for harness, compose profile and accounting blocklist.

## Changed

- `a1_security_lockdown` now defines its own A1 Suite module category instead of referencing an accounting category.
- `a1.finance.ledger.line` grants create permission to system users, but the model still blocks create unless context contains `a1_importer=True`.

## Not changed

- No live call to legacy ERP.
- No real credentials.
- No Odoo Enterprise code.
- No Odoo official accounting workflow.
- No accounting model targets in legacy staging.
