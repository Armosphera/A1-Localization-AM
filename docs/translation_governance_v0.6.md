# Armenian Translation Governance v0.6

## Conclusion

A1 Suite uses a Weblate-first, module-owned translation workflow. Reviewed Odoo/OCA Armenian translations remain the preferred upstream source; A1-controlled catalogs close product-specific gaps without modifying upstream source trees.

## Language Decision

| Concern | Decision |
|---|---|
| Odoo locale code | `hy_AM` |
| Gettext/ISO language | `hy` |
| Catalog filename | `i18n/hy.po` in the module that owns the source string |
| Direction | LTR |
| Date/time | `%d.%m.%Y`, `%H:%M:%S` |
| First weekday | Monday |
| Number format | grouping `[3,0]`, decimal comma, non-breaking-space thousands separator |

`hy_AM.po` is rejected by the catalog gate. The `a1_l10n_am` module creates or updates the Armenian locale before dependent A1 modules load their translations.

## Ownership and Synchronization

1. Odoo core translations stay independently updatable with Odoo.
2. Each approved OCA add-on keeps translations in its own module/repository boundary.
3. Each A1 add-on owns its generated POT and Armenian PO.
4. `a1_hy_translation_pack` stores shared terminology memory only; it does not carry cross-module `msgid` entries.
5. `scripts/update_translations.sh` derives module order from the approved install matrix, exports POT files in disposable Odoo 19, synchronizes `hy.po`, and runs strict QA.
6. New or removed source strings fail the synchronization gate until the controlled memory is updated.

## Automated Gates

- Unicode-safe and multiline-safe PO parsing.
- Exact POT/PO source-term parity.
- No empty or fuzzy A1 translations.
- Preservation of printf, brace, and HTML/XML placeholders.
- Runtime proof under `lang=hy_AM` for A1 labels and Python messages.
- Separate coverage reporting so A1 results cannot be mistaken for Odoo/OCA-wide coverage.

## Manual Gates

- Product reviewer: menu and workflow clarity.
- Armenian accountant: chart, import, ledger, and financial terminology.
- Legal/tax reviewer: legal and tax wording when those surfaces are implemented.
- Technical reviewer: module loading, upgrade behavior, UI smoke, and QWeb rendering.

Human review remains mandatory before production even when automated coverage is 100%.
