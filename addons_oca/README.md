# Pinned OCA modules

OCA modules are vendored at the exact commits recorded in `pins.yml`. Module
directories are intentionally Git-ignored: the lock, source hashes, and fetch
tool are the reproducible source of truth.

Run `make oca-fetch` after cloning and `make oca-check` before an install or
upgrade. Existing directories are verified and are never replaced unless an
operator explicitly runs `scripts/fetch_oca.py --replace`.

## Core operations pack

The current core-operations certification slice contains:

- default: `auth_session_timeout`, `base_exception`, `base_location`,
  `base_tier_validation`, `queue_job`, `report_xlsx`, `web_responsive`;
- optional Beta: `auditlog`.

`auth_session_timeout` is exact-pinned at Production/Stable maturity and uses
its upstream 7,200-second inactivity default. A1 supplies password controls in
`a1_security_lockdown`; it does not patch the OCA source.

Beta/Alpha modules never enter the default profile. `auditlog` is available for
a separately reviewed optional profile, and no rule may capture raw Armsoft or
external-finance payload values.

Each locked module must have a real Odoo 19 manifest, exact Git tree identity,
deterministic content SHA-256, accepted license, recorded maturity, clean
install/upgrade evidence, Armenian extraction coverage, and finance-lockdown
proof where an accounting dependency exists.

## Barcode pack

The optional Barcode profile contains OCA `barcodes_generator_abstract` and
`barcodes_generator_product` from one exact Odoo 19 commit. Both modules are
officially Beta, so they remain outside the default profile and cannot
auto-install. The required `python-barcode` 0.16.1 wheel, source archive, MIT
license, and hashes are vendored and verified offline.

This profile generates deterministic product EAN-13 values. It is not a mobile
warehouse-scanning application; OCA's Odoo 19 shop-floor and WMS repositories
do not currently publish an installable scanner module. Scanner parity remains
separately deferred rather than being overstated by this pack.

## Documents and Sign review

OCA `sign_oca` is exact-pinned as held review source. It is not a product pack,
cannot enter the default or optional install profiles, and is never fetched by
an install graph. Its isolated review harness proves Odoo 19 compatibility but
also preserves six security/legal blockers: document IDOR, over-broad mutation
ACLs, reusable plaintext access tokens in logs, company-unscoped log reads,
SHA-1/incomplete PDF evidence, and unfinished OTP/certificate semantics.

The reviewed OCA `dms` 19.0 branch contains no installable module. A1 therefore
makes no Documents/DMS or electronic-signature parity claim. See
`docs/oca_documents_sign_security_hold.md` for identities and admission gates.

## Sales, procurement, and warehouse pack

The default profile adds stable `purchase_security` and
`stock_warehouse_calendar`. Pre-release sales, purchase, and inventory helpers
are confined to the explicit optional profile. Pins classified `held` remain
vendored for reproducibility but cannot enter a profile and must carry an exact
reason in both the source lock and module policy. `base_revision` is held after
its own test failed on the pinned Odoo 19 runtime; `sale_order_revision` is held
with it because it has a direct dependency on `base_revision`. Community
stock-account bridges enter only behind `a1_suite_stock_account_lockdown` and
create no native valuation or accounting rows.

## Manufacturing and quality pack

The default Manufacturing profile adds stable `mrp_bom_tracking` and
`mrp_warehouse_calendar` to Community `mrp`, `maintenance`, and `repair`.
`quality_control_oca` is classified as Beta and is available only through the
explicit optional Quality profile. `mrp_account` remains uninstalled, and clean
install plus clone-upgrade tests prove that manufacturing completion and quality
inspection create no native finance, analytic, or valuation rows.

See `docs/oca_manufacturing_quality_certification.md` for exact identities,
runtime evidence, and the remaining activation gates.

## Project and service pack

The default profile combines Community `project` and `hr_timesheet` with stable
OCA `helpdesk_mgmt`, `base_territory`, and `fieldservice`. Nine modules without
stable upstream maturity are confined to the explicit optional profile.
`fieldservice_portal` is held for a separate tenant-privacy and record-rule
review; `fieldservice_recurring` is held for idempotency, ownership, and
scheduler certification. Project, helpdesk, and field-service workflows must
leave native accounting and valuation row counts unchanged.

See `docs/oca_project_service_certification.md` for exact source identities,
profile boundaries, runtime evidence, and remaining activation gates.
