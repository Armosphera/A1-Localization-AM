# A1 Suite, built on Odoo Community 19 v0.8 — Odoo module install test harness

## Вывод

v0.8 добавляет контролируемый install-test слой для A1 Odoo modules. Основные режимы:

1. `static` — полностью офлайн, без Odoo runtime и без Docker.
2. `docker` — опциональный реальный Odoo 19 Community registry install на disposable PostgreSQL DB.
3. `docker-upgrade` — клон БД и filestore с последующим upgrade полного locked graph.
4. `docker-optional` — отдельная проверка явно подключаемого OCA operations profile.

По умолчанию используется только `static`, чтобы исключить случайное подключение к legacy ERP, production DB или внешним сервисам.

## Цели

- Проверить, что все A1 addon manifests парсятся и имеют корректные зависимости.
- Проверить, что все XML/CSV data files существуют и синтаксически валидны.
- Проверить install order для `addons_a1`.
- Подготовить docker-compose harness для реального Odoo 19 Community install test.
- Добавить Odoo `post_install` tests для COA seed, import quarantine, read-only ledger и JSON-2 staging.

## Static режим

```bash
python3 scripts/run_odoo_install_harness.py --mode static
```

Эквивалентно:

```bash
python3 scripts/static_odoo_addon_lint.py --root .
```

Static режим не импортирует Odoo Python modules. Он анализирует файлы проекта как packaging contract.

## Docker режим

Docker режим запускается только вручную на dev host, где доступен Docker:

```bash
python3 scripts/run_odoo_install_harness.py --mode docker
```

Он использует:

```text
packaging/odoo_install_test/docker-compose.install-test.yml
packaging/odoo_install_test/odoo-install-test.conf
```

Docker режим создает disposable services:

```text
postgres:16.14 (exact digest)
odoo:19.0-20260630 (exact digest)
```

и выполняет двухфазную установку. Сначала external-finance foundation:

```text
a1_base_branding,
a1_l10n_am,
a1_hy_translation_pack,
a1_l10n_am_coa_reference,
a1_armsoft_import,
a1_finance_reporting_readonly,
a1_legacy_bridge,
a1_security_lockdown,
a1_suite_accounting_lockdown
```

Затем guarded operations:

```text
a1_suite_stock_account_lockdown,
a1_suite_armsoft_trace,
a1_suite_pack_core_operations,
a1_suite_pack_sales_procurement_warehouse
```

## Безопасность

Docker harness не подключается к `172.16.10.111`, не читает реальные credentials и не выполняет MCP discovery. Он предназначен только для Odoo registry/install checks.

## Accounting guard

Staging и JSON-2 bridge остаются non-accounting. Следующие модели заблокированы для legacy staging:

```text
account.move
account.move.line
account.account
account.journal
account.tax
account.payment
account.bank.statement
account.bank.statement.line
account.full.reconcile
account.partial.reconcile
account.reconcile.model
account.reconcile.model.line
payment.token
payment.transaction
```

Финансовый ledger создается только через import context `a1_importer=True`. Ручное создание ledger line обычным пользователем должно приводить к `AccessError`.
`a1_suite_accounting_lockdown` скрывает Accounting menu, блокирует ORM
mutations даже для superuser и сохраняет value-free audit независимо от
rollback. Во второй фазе `a1_suite_stock_account_lockdown` допускает
`purchase_stock`, `sale_stock` и `stock_account` только как guarded technical
dependencies: auto-install выключен, valuation cron/views/ACL отключены,
`product.value`, valued moves, analytic и account rows не создаются.
`mrp_account` остается неустановленным.

## Acceptance criteria

- `scripts/static_odoo_addon_lint.py` проходит без ошибок.
- `data/governance/odoo_install_matrix_v0.8.json` содержит все installable A1 modules.
- Docker compose использует Community image `odoo:19`, а не Enterprise source.
- Odoo test tags `a1_install` присутствуют в ключевых модулях.
- Odoo full suite install order соответствует dependency graph.
- Clean-source post-tests: 19/19; clone-upgrade target: 40/40.
- Optional operations profile: 2/2; zero `product.value` rows.
- Purchase/sale confirmation и supplier receipt сохраняют operational quantity
  flows без native finance/valuation rows.
