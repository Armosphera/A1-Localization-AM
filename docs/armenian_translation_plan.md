# Armenian translation implementation plan

**Conclusion:** ship Armenian localization as a controlled A1 translation package while continuously reconciling against Odoo/OCA Weblate.

## Steps

1. Determine actual Odoo 19 language code for Armenian.
2. Try `hy` first, then `hy_AM` if Odoo requires localized language records.
3. Export `.pot` from Odoo core, installed OCA modules and A1 modules.
4. Pull any Weblate Armenian baseline if available.
5. Merge with A1 glossary and translation memory.
6. Run automated QA.
7. Run UI review with Armenian-speaking reviewers.
8. Add regression check for untranslated critical strings.

## Critical glossary domains

- finance and chart of accounts;
- inventory and warehouse;
- agriculture and production;
- sales, procurement and logistics;
- HR and payroll terms;
- legal/export documentation.

## Acceptance criteria

- No critical finance/reporting menus in English.
- No placeholder errors.
- No broken QWeb reports due to translation tags.
- All A1 modules have Armenian PO coverage.
