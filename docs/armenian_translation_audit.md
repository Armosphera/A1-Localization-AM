# Armenian Translation Audit

## Current Finding

The official Odoo 19 runtime inspected for this project did not include an active Armenian language record. `a1_l10n_am` now creates and activates a release-controlled `hy_AM` locale before dependent modules install. Odoo then loads each module's canonical `i18n/hy.po` catalog because that locale uses ISO code `hy`.

Odoo's documented module layout is `i18n/<module>.pot` plus `i18n/<language>.po`, and its CLI supports per-module POT export. The implemented workflow follows those boundaries rather than the earlier aggregate translation-pack placeholder.

## Verified A1-Owned Baseline

| Check | Result |
|---|---|
| Odoo locale | `hy_AM`, active, LTR |
| Gettext catalog | `hy.po` |
| Module catalogs | 6 |
| Catalog entries | 285 |
| Unique source terms | 217 |
| Empty/fuzzy terms | 0 / 0 |
| Placeholder QA | Passing |
| Disposable Odoo runtime assertions | Implemented; rerun required after every catalog change |

The generated coverage report is `docs/translation_coverage_report_generated_v0.7.md`.

## Upstream Audit Policy

For every Odoo core area or approved OCA add-on, record repository/module, exact 19.0 ref, upstream language code, translated and reviewed percentages, last update, PO location, license, risk, and A1 action. Partial upstream content may seed translation memory but is not release-ready without local QA and reviewer acceptance.

The current 100% figure covers A1-owned terms only. Full Odoo Community and the future OCA install graph remain separate workstreams.

## Controlled Files

```text
addons_a1/a1_l10n_am/models/res_lang.py
addons_a1/a1_l10n_am/data/res_lang_data.xml
addons_a1/<owning_module>/i18n/<owning_module>.pot
addons_a1/<owning_module>/i18n/hy.po
addons_a1/a1_hy_translation_pack/glossary/a1_hy_translation_memory.json
scripts/update_translations.sh
scripts/sync_a1_hy_catalogs.py
scripts/validate_translations.py
```

## Remaining Manual Acceptance

1. Armenian accountant review of chart, debit/credit, import, quarantine, reversal, and ledger terminology.
2. Armenian UI smoke at desktop and mobile widths after the operational frontend exists.
3. Separate Odoo core and approved OCA Weblate audits.
4. Upstream contribution of reusable translations where project licensing and contributor approval allow it.

## References

- Odoo 19 developer documentation: translating modules.
- Odoo 19 developer documentation: `odoo i18n export` CLI.
- OCA Weblate for the exact selected repository and 19.0 branch.
