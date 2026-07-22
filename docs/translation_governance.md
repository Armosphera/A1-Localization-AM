# Armenian Translation Governance

Armenian localization is release-controlled product content. Use `hy_AM` for the Odoo locale and module-owned `i18n/hy.po` catalogs because the locale ISO code is `hy`.

The product also requires English and Russian as the next two active languages.
Their activation, ordering, A1-owned Russian completeness, and measured
upstream fallback policy are defined in
[`product_language_baseline.md`](product_language_baseline.md). This baseline
does not weaken the Armenian exact-graph H2 or runtime gate.

## Candidate Order

1. Reviewed Odoo Weblate translation for the exact Odoo 19 source term.
2. Reviewed OCA Weblate translation for the exact approved OCA module and branch.
3. A1-controlled translation memory for A1-owned source terms or verified gaps.
4. Machine drafts for otherwise uncovered exact identities, always marked
   `machine_draft` and never treated as approved merely because they pass
   structural checks.
5. Hash-bound automated terminology QA may produce `automated_qa_only`
   corrections supported by a separately pinned local reviewer model. This is
   evidence of a second machine pass, not human approval.
6. Human Armenian review for finance, legal, tax, payroll, and safety-critical wording.

## Rules

- Keep Odoo core untouched and independently updatable.
- Keep translations with the module that owns each source string.
- Do not use an aggregate PO to translate records owned by another module.
- Do not create `hy_AM.po`; the catalog gate rejects it.
- Do not count A1-owned coverage as Odoo core or OCA coverage.
- Preserve placeholders, markup, model identifiers, acronyms, and technical values.
- Preserve reStructuredText directives, roles, substitutions, hashes,
  delimiters, links, and line structure in generated module descriptions.
- Bind the exact module POT and Armenian PO together in the derived release image; Odoo
  merges PO entries against POT files at runtime.
- Never edit the Odoo/OCA checkout to deliver overlays. The derived image layer is the
  release boundary.
- Treat 100% structural coverage and production linguistic approval as separate gates.
- Install the release graph in the declared phases, then validate the resolved
  database graph before exporting terms. Unexpected optional, held, unpinned,
  disabled-auto-install, or forbidden-finance modules fail the build.
- Read all reference catalogs before replacing generated output. When both an
  older baseline and the current repository are supplied, the current exact
  module catalog is last and therefore survives a rebuild.
- Preserve each candidate's provenance and review state. Reference reuse must
  not promote `machine_draft`, `existing_unreviewed`, `automated_qa_only`, or
  `upstream_unreviewed` to an approved state.
- Hash-bound automated QA overrides may refine an existing machine draft. Long
  RST entries may use `translation_lines` plus an explicit trailing-newline
  flag so reviewers can inspect every line without weakening structural checks.

## Current Default Graph

The 2026-07-17 exact default graph resolves 127 modules: 18 A1, 14 OCA, and
95 Odoo Community. All 31,489 identities are structurally translated. The
expanded graph includes `a1_suite_budgeting` and `a1_suite_dynamic_cashflow`
plus `a1_suite_approvals` and exact-pinned `auth_session_timeout`, and passes
exact placeholder, markup, RST, provenance, and catalog validation. Translation
export stages only the 18 default A1 and 14 default OCA addon directories;
optional and held source can no longer leak terms into the release graph.

The disposable Odoo 19 runtime certification is bound to exact graph hash
`b9679be19872bafddbc89319089a4bb86909a9f67f962631add7695b073c5085`:
3,435 Python lookups, 8,824 JavaScript lookups, and all 31,489 imported
identities passed the post-import round trip with zero drift. Production
readiness remains HOLD on this translation track because 11,619 candidates are
H2 review-pending; 19,870 owner-reviewed reference decisions remain approved.
The review-pending image override is permitted only for an explicitly approved
disposable development/UAT certification and is not linguistic approval.

## Optional Barcode Profile

The optional Barcode profile is deliberately outside the exact default graph.
Its A1 catalog and Armenian overlays for `barcodes_generator_abstract` and
`barcodes_generator_product` are structurally complete and pass placeholder and
markup validation, but remain `machine_draft`. The normal optional install
harness proves module compatibility and finance neutrality; it does not mirror
release-image overlays into upstream module directories.

Activation in an Armenian production image therefore remains HOLD until a
separate optional-graph build imports those overlays into a disposable Odoo
database, exports them again without identity drift, and receives H2 review.
Default-graph evidence must not be used to claim optional-profile runtime
translation coverage.

## Commands

```bash
A1_TRANSLATION_REFERENCE_ROOT=/path/to/prior/a1-suite \
A1_TRANSLATION_ALLOW_INCOMPLETE=true \
A1_TRANSLATION_RUNTIME_CERTIFY=true \
A1_TRANSLATION_IMPORT_APPROVED=true \
A1_TRANSLATION_REVIEW_PENDING_APPROVED=true \
make translation-graph

make translation-report-exact
python3 scripts/exact_translation_graph.py validate --root . --allow-incomplete
python3 scripts/sync_a1_hy_catalogs.py
python3 scripts/validate_translations.py addons_a1 --strict-empty
python3 scripts/generate_translation_coverage_report.py \
  --root addons_a1 \
  --output docs/translation_coverage_report_generated_v0.7.md
```

`make translation-graph` can perform the complete install, exact export,
overlay build, derived-image verification, database import, and round trip in
one disposable database. `make translation-runtime-certify` remains available
for an already prepared disposable database. The release gate requires both
automated checks and Armenian reviewer sign-off; production image builds do
not accept the development/UAT review-pending override.
