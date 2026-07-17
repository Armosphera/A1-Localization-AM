# Manufacturing and Quality Certification

> Whole-graph counts and runtime results below record this pack's original
> 100-module admission baseline. The current release-wide translation evidence
> is the 126-module, 31,249-identity structural PASS in
> `translation_coverage_exact_graph_generated.md`; the pack-specific source and
> test results remain historical evidence.

## Decision

The default Manufacturing profile is certified for the locked Odoo Community
19 development tuple with native manufacturing accounting and stock valuation
disabled. The OCA Quality foundation is available only through a separate
optional profile because its 19.0 manifest has no development-status marker and
is therefore treated as Beta by A1 policy.

This certification does not authorize Odoo accounting, stock valuation,
automated quality triggers, customer production activation, or a production
Linux release.

## Locked source

All selected modules come from `OCA/manufacture` branch `19.0`, commit
`260eef6819baf15f95d396ff68479b59a9024304`.

| Module | Version | Tree | Content SHA-256 | License | A1 tier |
|---|---|---|---|---|---|
| `mrp_bom_tracking` | 19.0.1.1.0 | `10e55f0fd68c8786ca2cb6abecc82218db0aac30` | `243f95f9aa7946cb447d5010b9514c48f6c1a1a2fcc9055bfcf0447481b9c04e` | LGPL-3 | default |
| `mrp_warehouse_calendar` | 19.0.1.0.0 | `299063371b7734735fd343bb6aa1d09fe9d13f34` | `2c41ab2c3f4aeb1380808844049a54b4c2829f4fad0a7bf641567c5cc7762e73` | LGPL-3 | default |
| `quality_control_oca` | 19.0.1.0.0 | `72f56bd9b2a8823e11e747f00fc510fc83747f21` | `482c9cdd8ae641f1247984f08087aa8ed104e2ef2df71127dee1c85e95cf83b5` | AGPL-3 | optional Beta |

The reproducible lock is `addons_oca/pins.yml`; `scripts/fetch_oca.py` verifies
both the Git tree and deterministic module-content digest.

## Profile boundary

| Layer | Modules |
|---|---|
| Community operations | `maintenance`, `mrp`, `repair` |
| Stable OCA defaults | `mrp_bom_tracking`, `mrp_warehouse_calendar` |
| Default A1 profile | `a1_suite_pack_manufacturing` |
| Optional quality profile | `a1_suite_pack_manufacturing_quality_optional` |
| Finance guards | `a1_suite_accounting_lockdown`, `a1_suite_stock_account_lockdown` |

- `mrp_account` remains uninstalled and cannot auto-install.
- Manufacturing completion may consume components and increase finished-product
  quantity, but it must not create `product.value`, valued stock moves,
  accounting moves, accounting lines, or analytic lines.
- Bill-of-material changes are tracked by chatter without creating native
  finance rows.
- The optional Quality profile provides explicit test templates and manual
  inspections. It does not claim automated MRP/stock quality-trigger parity.
- A successful inspection must not create native finance or valuation rows.
- The AGPL corresponding source for `quality_control_oca` is a required release
  artifact whenever that optional profile is distributed.

## Runtime evidence

Certification run: 2026-07-16.

| Gate | Result |
|---|---|
| Static addon lint | 16 addons, PASS |
| Default phased clean install | 100 modules loaded; 3 Manufacturing post-tests, 0 failures/errors |
| Explicit optional profile | 111 modules loaded; 4 optional-profile post-tests, 0 failures/errors |
| Isolated optional OCA graph | 251 tests, including 12 `quality_control_oca` tests, 0 failures/errors |
| Database and filestore clone upgrade | 43 post-tests, 0 failures/errors |
| Exact OCA source lock | 3 selected Manufacturing/Quality modules, PASS |
| A1 Armenian/Russian catalog QA | 14 module catalogs, 336 unique terms, 0 integrity issues |
| Exact default-graph Armenian layer | 100 modules and 27,465/27,465 structurally valid Armenian terms; 27,465 H2 decisions pending |
| Disposable Armenian runtime | 2,932 Python and 8,487 JavaScript lookups plus 27,465-entry post-import round trip, PASS |

## Remaining gates

- Native Armenian review of the default graph's exact H2 decision set. The
  optional Quality profile requires a separately exported and reviewed exact
  graph before customer distribution.
- Customer-specific manufacturing routes, work centers, lot/serial, scrap,
  subcontracting, maintenance, and repair fit-gap.
- Automated quality-trigger modules require a separate source/maturity review.
- Browser, barcode-device, printer, and shop-floor UAT.
- Native Linux tuple, backup/restore, performance, and signed release evidence.
- The optional Quality profile remains disabled unless explicitly selected and
  accepted for a customer deployment.
- The isolated optional graph excludes held `base_revision` and its dependent
  `sale_order_revision`; A1 does not hide their incompatibility by omitting
  tests while still installing them.
