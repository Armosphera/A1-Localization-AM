# A1 Suite by Odoo v0.8 — Odoo module install test harness

## Вывод

v0.8 добавляет первый контролируемый install-test слой для A1 Odoo modules. Он состоит из двух режимов:

1. `static` — полностью офлайн, без Odoo runtime и без Docker.
2. `docker` — опциональный реальный Odoo 19 Community registry install на disposable PostgreSQL DB.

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
postgres:15
odoo:19
```

и выполняет установку:

```text
a1_base_branding,
a1_l10n_am,
a1_hy_translation_pack,
a1_l10n_am_coa_reference,
a1_armsoft_import,
a1_finance_reporting_readonly,
a1_legacy_bridge,
a1_security_lockdown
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
```

Финансовый ledger создается только через import context `a1_importer=True`. Ручное создание ledger line обычным пользователем должно приводить к `AccessError`.

## Acceptance criteria

- `scripts/static_odoo_addon_lint.py` проходит без ошибок.
- `data/governance/odoo_install_matrix_v0.8.json` содержит все installable A1 modules.
- Docker compose использует Community image `odoo:19`, а не Enterprise source.
- Odoo test tags `a1_install` присутствуют в ключевых модулях.
- Odoo full suite install order соответствует dependency graph.
