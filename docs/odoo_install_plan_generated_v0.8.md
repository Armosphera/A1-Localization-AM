# A1 Suite, built on Odoo Community 19 - v0.8 install plan

## Install order

1. `a1_l10n_am`
2. `a1_base_branding`
3. `a1_hy_translation_pack`
4. `a1_l10n_am_coa_reference`
5. `a1_armsoft_import`
6. `a1_finance_reporting_readonly`
7. `a1_suite_budgeting`
8. `a1_suite_dynamic_cashflow`
9. `a1_legacy_bridge`
10. `a1_security_lockdown`
11. `a1_suite_accounting_lockdown`
12. `a1_suite_stock_account_lockdown`
13. `a1_suite_armsoft_trace`
14. `a1_suite_pack_core_operations`
15. `a1_suite_pack_sales_procurement_warehouse`
16. `a1_suite_pack_manufacturing`
17. `a1_suite_pack_project_service`

## Default test mode

`static` — static/offline checks first; Docker Odoo registry install is optional and must run only on a disposable DB.

## Optional Docker runtime

- Odoo image: `odoo:19@sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5`
- PostgreSQL image: `postgres:16.14@sha256:17e67d7b9890c99b055ba1e0d5c5be4ec27c9d3a72bda32db24a5e5d8a85af0c`
- Compose file: `packaging/odoo_install_test/docker-compose.install-test.yml`

## Blocked accounting targets

- `account.move`
- `account.move.line`
- `account.account`
- `account.journal`
- `account.tax`
- `account.payment`
- `account.bank.statement`
- `account.bank.statement.line`
- `account.full.reconcile`
- `account.partial.reconcile`
- `account.reconcile.model`
- `account.reconcile.model.line`
- `payment.token`
- `payment.transaction`

## Acceptance criteria

- Every A1 addon manifest parses with ast.literal_eval and declares license, version, depends, data and installable flag.
- Every manifest data file exists and all XML files are well-formed.
- A1 addon dependency graph has no cycles and install_order satisfies internal dependencies.
- Security CSV files reference models declared in Python _name fields or TransientModel classes.
- No legacy staging payload or JSON-2 contract target uses blocked accounting models.
- Accounting menus are inactive and create, write, delete, posting, payment, reconciliation and reversal operations remain blocked even for the superuser.
- Blocked accounting attempts create immutable value-free audit evidence that survives the rejected transaction rollback.
- A clean full-suite install contains zero native accounts, journals, moves, payments and reconciliation records.
- mrp_account remains uninstalled; purchase_stock, sale_stock and stock_account are admitted only through a1_suite_stock_account_lockdown and cannot be re-enabled for auto-install.
- The default Sales/Procurement/Warehouse pack keeps order-to-picking and quantity flows while every native stock valuation, accounting, analytic and cost-revaluation write remains disabled.
- The installer applies the external-finance foundation before the guarded operations phase and leaves zero product.value or valued stock.move rows.
- The explicit optional operations profile contains only individually reviewed prerelease modules and passes with the stock-accounting guard active, zero product.value rows, and all uncertified workflow dependencies held.
- The default Manufacturing pack completes Community manufacturing orders, maintenance and repairs while mrp_account stays uninstalled and native finance, analytic and valuation row counts stay unchanged.
- The optional Quality profile installs only the reviewed Beta quality_control_oca module, keeps auto-install disabled, and completes inspections without native finance or valuation rows.
- The default Project and Service pack completes project, helpdesk and field-service workflows while native finance and valuation row counts stay unchanged.
- The optional Project and Service profile installs only individually reviewed prerelease modules; fieldservice_portal and fieldservice_recurring remain held until their separate privacy and scheduler certifications pass.
- The optional Barcode profile installs only the two reviewed Beta OCA product-barcode modules, generates deterministic EAN-13 values without native finance or valuation writes, and does not claim mobile warehouse-scanner parity.
- Optional Docker harness can run Odoo 19 Community with PostgreSQL and install the full A1 suite on a disposable test DB.
