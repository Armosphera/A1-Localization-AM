# Armenian Translation Governance v0.6

## Conclusion

A1 Suite uses a Weblate-first translation workflow and an A1 fallback pack for missing Armenian coverage. Partial Armenian entries may be reused as translation memory, but they are not accepted as complete without QA and review.

## Workflow

1. Check Odoo Weblate for Armenian language entries.
2. Check OCA Weblate for selected OCA modules.
3. Export `.pot` from installed Odoo, OCA, and A1 modules.
4. Merge existing Armenian `.po` entries where safe.
5. Apply A1 glossary.
6. Run placeholder/XML/HTML QA.
7. Human-review critical modules: finance import, reports, security, legal RAG labels, sales, stock, manufacturing.
8. Load language in Odoo test database.
9. Run untranslated critical string report.

## Language-code decision

Do not hardcode final language code until Odoo 19 language registry is checked. Support `hy` and `hy_AM` during build. Production uses the code accepted by Odoo language installation and reviewer sign-off.

## Critical terminology categories

- Finance import and reporting.
- Armenian COA and account classes.
- Inventory and logistics.
- Manufacturing.
- Agriculture and production planning.
- Sales and procurement.
- HR and approvals.
- Legal and export documentation.

## Acceptance criteria

- `scripts/check_po_quality.py` passes.
- Critical menus and actions have Armenian strings.
- Placeholder preservation is verified.
- Reviewer sign-off exists for finance and legal terminology.
