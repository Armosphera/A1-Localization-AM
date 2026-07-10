# Armenian Translation Governance

Conclusion: Armenian localization must be reviewed as product content, not treated as a one-time machine translation. Odoo/OCA Weblate should be checked first, and A1 fallback translations should cover missing or incomplete Armenian strings.

## Source order

1. Check Odoo Weblate for Armenian entries and Odoo 19 coverage.
2. Check OCA Weblate for selected OCA modules.
3. Use existing Armenian strings as translation memory where quality is acceptable.
4. Generate A1 fallback `hy` or `hy_AM` `.po` files for missing strings.
5. Run QA and human review.

## Language code decision

Do not hardcode the final language code before checking Odoo 19 language registry. The expected candidates are:

```text
hy
hy_AM
```

The final decision must be recorded in the release gate evidence.

## Reviewer roles

- Product reviewer: menu and workflow clarity.
- Finance reviewer: accounting/reporting terminology.
- Legal reviewer: legal/export terminology.
- Technical reviewer: placeholders, XML/HTML tags and module loading.

## QA checklist

- [ ] `msgfmt --check` passes where available.
- [ ] Placeholders are preserved.
- [ ] XML/HTML tags are preserved.
- [ ] Critical menus are not empty.
- [ ] Financial terms match glossary.
- [ ] Legal/export terms match glossary.
- [ ] Armenian UI smoke test passes.

## Glossary governance

The glossary must track Armenian, Russian and English variants for core ERP terms. Any change to a critical term must be reviewed because the same term may appear in UI labels, reports, imports, legal docs and training materials.
