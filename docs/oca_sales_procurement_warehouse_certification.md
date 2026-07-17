# Sales, Procurement, and Warehouse Certification

> Whole-graph counts and runtime results below record this pack's original
> 100-module admission baseline. The current release-wide translation evidence
> is the 126-module, 31,249-identity structural PASS in
> `translation_coverage_exact_graph_generated.md`; the pack-specific source and
> test results remain historical evidence.

## Decision

The default commercial and warehouse profile is certified for the locked
Odoo Community 19 development tuple with **native stock valuation disabled**.
This certification does not authorize Odoo accounting, valuation, invoicing,
payments, or customer production activation.

## Locked profile

| Layer | Modules |
|---|---|
| Stable OCA defaults | `purchase_security`, `stock_warehouse_calendar` |
| Guarded Community bridges | `purchase_stock`, `sale_stock`, `stock_account` |
| A1 guards | `a1_suite_accounting_lockdown`, `a1_suite_stock_account_lockdown` |
| Default profile | `a1_suite_pack_sales_procurement_warehouse` |
| Explicit optional profile | `a1_suite_pack_sales_procurement_warehouse_optional` |

The lock currently classifies 2 modules as default, 8 as optional, and 7 as
held. Held pins remain source-verifiable but cannot enter either profile.
`base_revision` is held because its upstream test calls the unavailable
`formatted_read_group` method on the pinned Odoo 19 runtime.
`sale_order_revision` is held by dependency closure because it directly
depends on `base_revision`. A1 does not patch either upstream module.

The native bridges are not direct dependencies of an operations pack and
cannot auto-install. They enter only through `a1_suite_stock_account_lockdown`
after the external-finance foundation is installed.

## Enforced boundary

- Purchase and sale confirmation may create operational pickings.
- Supplier receipts may change on-hand quantities.
- `product.value`, valued `stock.move`, `account.move`, `account.move.line`,
  `account.payment`, and `account.analytic.line` counts must not increase.
- Standard-cost writes, manual valuation, stock-close valuation, and valuation
  adjustment actions are blocked and audited without attempted values.
- Valuation cron, server-action binding, valuation settings/views, and mutation
  ACLs are disabled.
- `mrp_account` remains uninstalled.
- Stock-account bootstrap rows are removable only during the guard's own
  install transaction, only when every row matches the exact upstream initial
  cost shape, and are bound into an immutable SHA-256 receipt.

## Runtime evidence

Certification run: 2026-07-16.

| Gate | Result |
|---|---|
| Static lint | 16 addons, PASS |
| Default phased clean source | 19 post-tests, 0 failures/errors |
| Database + filestore clone upgrade | 40 post-tests, 0 failures/errors |
| Isolated optional OCA graph | 251 tests, 0 failures/errors; held `base_revision` and `sale_order_revision` absent |
| Explicit guarded A1 optional profile | 111 modules loaded; 4 post-tests, 0 failures/errors |
| Full offline host suite | PASS; 271 tests collected, 270 passed, 1 intentional skip |
| Armenian A1 catalogs | 14 catalogs, 336 unique terms, 0 integrity issues |
| Exact default-graph Armenian layer | 100 modules, 27,465/27,465 structurally valid terms, and exact runtime round trip; H2 review remains pending |

The clone-upgrade gate also caught and closed a late `sale` method-resolution
override: `account.move.unlink()` is now re-guarded by the module loaded after
`sale_stock`, and the regression is exercised on both source and clone.

## Remaining gates

- Customer-specific fit-gap and role/approval configuration.
- Native Armenian review of the exact installed graph.
- Browser and hardware UAT for warehouse/barcode workflows.
- Production Linux tuple, backup/restore, and signed release evidence.
- Optional Beta modules remain disabled until explicitly selected for a client.
- `base_revision` and `sale_order_revision` require a compatible upstream fix
  and a new exact-pin certification before either can leave HOLD.
