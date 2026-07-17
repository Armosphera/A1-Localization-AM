# Armenian Translation Audit

## Current Finding

The official Odoo 19 runtime inspected for this project did not include an active Armenian language record. `a1_l10n_am` now creates and activates a release-controlled `hy_AM` locale before dependent modules install. Odoo then loads each module's canonical `i18n/hy.po` catalog because that locale uses ISO code `hy`.

Odoo's documented module layout is `i18n/<module>.pot` plus `i18n/<language>.po`, and its CLI supports per-module POT export. The implemented workflow follows those boundaries rather than the earlier aggregate translation-pack placeholder.

## Verified Exact Installed Graph

| Check | Result |
|---|---|
| Odoo locale | `hy_AM`, active, LTR |
| Gettext catalog | `hy.po` |
| Installed modules | 126 (17 A1, 14 OCA, 95 Odoo Community) |
| Exact source identities | 31,249 |
| Structurally valid Armenian candidates | 31,249 (100%) |
| Empty/fuzzy terms | 0 / 0 |
| Python/JavaScript runtime lookups | 3,383 / 8,824, passing |
| Post-import round trip | 31,249 identities, passing |
| Human-review pending | 31,249 |
| Production release state | HOLD until pending review decisions are approved |

The exact-graph report is `docs/translation_coverage_exact_graph_generated.md`.
Its evidence is bound to graph
`363c4c09a431e1891f92cccc534fb18a9a41a9abbf53955d77a871cb4e60283f`
and installed-module list
`c90fb55c12e1c57b583a99e0dbbb695164acec33b311cd7f02ce7e0f650dcbb5`.

Review-state inventory: 29,261 machine drafts, 828 existing unreviewed
candidates, 1,157 automated-QA-only candidates, and 3 upstream-unreviewed
candidates. None is silently promoted to a human-approved state by reuse or a
rebuild.

## Upstream Audit Policy

For every Odoo core area or approved OCA add-on, record repository/module, exact 19.0 ref, upstream language code, translated and reviewed percentages, last update, PO location, license, risk, and A1 action. Partial upstream content may seed translation memory but is not release-ready without local QA and reviewer acceptance.

The current structural 100% figure covers the exact locked 126-module default graph. It does not
claim linguistic approval for the 31,249 review-pending candidates, and it does not cover
modules outside that installed graph.

## Controlled Files

```text
addons_a1/a1_l10n_am/models/res_lang.py
addons_a1/a1_l10n_am/data/res_lang_data.xml
addons_a1/<owning_module>/i18n/<owning_module>.pot
addons_a1/<owning_module>/i18n/hy.po
addons_a1/a1_hy_translation_pack/glossary/a1_hy_translation_memory.json
scripts/update_translations.sh
scripts/assemble_default_addons.py
scripts/exact_translation_graph.py
scripts/translate_graph_ollama.py
scripts/install_translation_overlays.py
scripts/certify_translation_runtime.sh
scripts/validate_translation_roundtrip.py
scripts/verify_odoo_code_translations.py
scripts/sync_a1_hy_catalogs.py
scripts/validate_translations.py
i18n/exact_pot/<module>.pot
i18n/overlays/<module>/hy.po
i18n/review/*_automated_qa_overrides.json
```

## Remaining Manual Acceptance

1. Armenian accountant review of chart, debit/credit, import, quarantine, reversal, and ledger terminology.
2. Armenian UI smoke at desktop and mobile widths after the operational frontend exists.
3. Review and sign the exact 31,249-item H2 decision set without treating
   machine output as approved merely because structural QA passed.
4. Upstream contribution of reusable translations where project licensing and contributor approval allow it.

## References

- Odoo 19 developer documentation: translating modules.
- Odoo 19 developer documentation: `odoo i18n export` CLI.
- OCA Weblate for the exact selected repository and 19.0 branch.
