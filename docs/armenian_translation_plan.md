# Armenian Translation Implementation Plan

## Decision

A1 Suite uses `hy_AM` as the Odoo user locale and `hy.po` as the canonical gettext catalog. The locale record has ISO code `hy`, so `hy_AM.po` is intentionally unsupported. Each add-on owns its translations under `module/i18n/`; the translation-pack module holds the shared Armenian terminology memory and does not try to translate other modules from one aggregate PO file.

## Implemented Baseline

The current A1-owned surface contains 285 catalog entries across six modules and 217 unique source terms. All are translated, non-fuzzy, and placeholder-safe. The locale bootstrap, database labels, action labels, security labels, and a Python-raised Armenian validation error are covered by disposable Odoo 19 tests.

This is 100% coverage of current A1-owned strings only. It is not a claim that Odoo Community core or future OCA modules are fully translated.

## Update Workflow

1. Mark Python UI text with `self.env._(...)`; keep XML labels as literal translatable strings.
2. Run `bash scripts/update_translations.sh` to install the exact A1 graph in disposable Odoo 19 and export each module POT.
3. Add any newly reported source terms to `addons_a1/a1_hy_translation_pack/glossary/a1_hy_translation_memory.json`.
4. Run `python3 scripts/sync_a1_hy_catalogs.py --write` to regenerate module-owned `hy.po` files.
5. Run strict PO QA and the disposable Odoo runtime UAT.
6. For Odoo core and each approved OCA module, audit its own Odoo/OCA Weblate coverage, import reviewed upstream Armenian where available, and maintain an A1-controlled gap catalog in that module boundary.

## Review Priorities

- Armenian chart of accounts and account classifications.
- Daily journal import, quarantine, reversal, and reporting-ledger wording.
- Security roles and warnings.
- Legal, tax, payroll, export, inventory, manufacturing, sales, and procurement terms as those modules enter the approved install graph.

## Acceptance Criteria

- `scripts/sync_a1_hy_catalogs.py` reports no missing, stale, aggregate, or locale-variant catalogs.
- `scripts/validate_translations.py addons_a1 --strict-empty` reports zero blocking issues.
- Critical A1 labels and Python messages resolve in a fresh Odoo database under `lang=hy_AM`.
- An Armenian-speaking accountant approves finance terminology before production sign-off.
- Core/OCA coverage is reported separately and never inferred from A1-owned coverage.
