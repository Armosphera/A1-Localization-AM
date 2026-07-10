# A1 Suite by Odoo v0.8 install plan

## Install order

1. `a1_base_branding`
2. `a1_l10n_am`
3. `a1_hy_translation_pack`
4. `a1_l10n_am_coa_reference`
5. `a1_armsoft_import`
6. `a1_finance_reporting_readonly`
7. `a1_legacy_bridge`
8. `a1_security_lockdown`

## Default test mode

`static` — static/offline checks first; Docker Odoo registry install is optional and must run only on a disposable DB.

## Optional Docker runtime

- Odoo image: `odoo:19`
- PostgreSQL image: `postgres:15`
- Compose file: `packaging/odoo_install_test/docker-compose.install-test.yml`

## Blocked accounting targets

- `account.move`
- `account.move.line`
- `account.account`
- `account.journal`
- `account.tax`

## Acceptance criteria

- Every A1 addon manifest parses with ast.literal_eval and declares license, version, depends, data and installable flag.
- Every manifest data file exists and all XML files are well-formed.
- A1 addon dependency graph has no cycles and install_order satisfies internal dependencies.
- Security CSV files reference models declared in Python _name fields or TransientModel classes.
- No legacy staging payload or JSON-2 contract target uses blocked accounting models.
- Optional Docker harness can run Odoo 19 Community with PostgreSQL and install the full A1 suite on a disposable test DB.
