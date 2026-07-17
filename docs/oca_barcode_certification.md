# OCA Barcode Generation Certification

Date: 2026-07-17

## Decision

A1 Suite provides product barcode generation as an explicit optional profile.
It does not enter the default graph and does not auto-install. The profile is
limited to deterministic EAN-13 generation for product templates and variants;
it is not a warehouse scanner, mobile picking, GS1 label, or offline handheld
workflow.

The selected modules are Beta under OCA policy. Customer activation therefore
requires an explicit fit-gap decision even after the release gates below pass.

## Exact Source Lock

| Component | Exact identity | License | Tier |
|---|---|---|---|
| `barcodes_generator_abstract` | commit `a5abceb0109caff512ac421d1570d29f340cfffa`, tree `66b27c292f17c610e3af400441238be8e686e163`, content SHA-256 `f07efc2f785c4a13f3b94b6baaf91273ff8bfd021cfe074bf53874946b701105` | AGPL-3 | optional Beta |
| `barcodes_generator_product` | commit `a5abceb0109caff512ac421d1570d29f340cfffa`, tree `ebdd6eeebe34316f67b178f28a4c0ecc007f1d4e`, content SHA-256 `feefc519002161f08a7936866f448b8c8efdf9cfe7b43c0b97fda0be6e372072` | AGPL-3 | optional Beta |
| `python-barcode` | version 0.16.1, wheel SHA-256 `5776567478c9a0dae473374bb86631ba0b5ea99aaf302763b364e367ac51f367`, source SHA-256 `665ed09516b0088b5593061c5ac8662caa0b08d56bdad328388b1cab39939ac5` | MIT | vendored runtime dependency |

The 2026-07-17 upstream branch head was reviewed first and rejected because its
own Odoo 19 test model declared a relation without a comodel, causing the
module suite to fail. The exact immediately preceding commit above passes and
is retained until a newer head passes the same gate. No upstream file is edited.

Primary source references:

- <https://github.com/OCA/stock-logistics-barcode/tree/19.0>
- <https://github.com/OCA/wms/tree/19.0>
- <https://github.com/OCA/stock-logistics-shopfloor/tree/19.0>
- <https://pypi.org/project/python-barcode/0.16.1/>

## Verification

| Gate | Result |
|---|---|
| Exact source, tree, content, version, maturity, license, wheel, source, and license hashes | PASS: 45 OCA module locks and two runtime dependencies validate offline |
| Selected upstream module tests | PASS: 10/10 Barcode tests; zero failures or errors |
| Full optional OCA aggregate | PARTIAL: 382/384 pass; two unrelated `fieldservice_kanban_info` time-format tests crossed midnight and failed their single-date regular expressions |
| A1 optional profile clean install | PASS: 153 modules installed in a disposable Odoo 19 database |
| A1 optional profile tests | PASS: 8/8; Barcode contributes deterministic generation and explicit-install invariants |
| Optional clone-upgrade | PASS: database and filestore clone followed by explicit A1/OCA optional-module upgrade; 63/63 A1 post-upgrade tests pass, including all four Barcode assertions |
| Finance/valuation neutrality | PASS: generating `2054321000001` leaves `account.move`, `account.move.line`, `account.analytic.line`, and `product.value` counts unchanged |
| Armenian PO structural checks | PASS: A1 pack plus both OCA overlays validate with no empty, placeholder, or markup issue |
| Armenian optional-graph runtime round trip | HOLD: optional overlays are not part of the certified 126-module default graph |
| Native Armenian H2 review | HOLD: optional Barcode translations remain machine draft |

The aggregate optional-suite failure is not waived or rewritten. It is recorded
as upstream time-dependent test flakiness in a different optional module. The
Barcode suites and the A1 profile run independently pass.

## Activation Boundary

The profile may be included in a development/UAT optional graph. It is not
approved for the default production profile until the optional Armenian graph
is built and round-trip certified. Customer activation additionally requires
barcode allocation policy, label/printer design, collision controls, and a
fit-gap review.

Mobile scanning remains deferred. The reviewed OCA 19 branches do not currently
provide a certified scanner application suitable for this release, so no claim
of Enterprise Barcode parity is made. Future scanner work must add device,
camera, handheld, offline, GS1, warehouse-route, access-control, and performance
UAT without weakening the import-only finance boundary.
