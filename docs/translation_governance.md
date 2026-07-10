# Armenian Translation Governance

Armenian localization is release-controlled product content. Use `hy_AM` for the Odoo locale and module-owned `i18n/hy.po` catalogs because the locale ISO code is `hy`.

## Source Order

1. Reviewed Odoo Weblate translation for the exact Odoo 19 source term.
2. Reviewed OCA Weblate translation for the exact approved OCA module and branch.
3. A1-controlled translation memory for A1-owned source terms or verified gaps.
4. Human Armenian review for finance, legal, tax, payroll, and safety-critical wording.

## Rules

- Keep Odoo core untouched and independently updatable.
- Keep translations with the module that owns each source string.
- Do not use an aggregate PO to translate records owned by another module.
- Do not create `hy_AM.po`; the catalog gate rejects it.
- Do not count A1-owned coverage as Odoo core or OCA coverage.
- Preserve placeholders, markup, model identifiers, acronyms, and technical values.

## Commands

```bash
bash scripts/update_translations.sh
python3 scripts/sync_a1_hy_catalogs.py
python3 scripts/validate_translations.py addons_a1 --strict-empty
python3 scripts/generate_translation_coverage_report.py \
  --root addons_a1 \
  --output docs/translation_coverage_report_generated_v0.7.md
```

The release gate requires both automated checks and Armenian reviewer sign-off.
