# Armenian COA Coverage — A1 DRAFT ↔ ARLIS N 39-Ն

_Schema: `odoo_armenia_arlis_coa_coverage.v1`_  
_Generated at: `2026-07-09T16:55:54.025550+00:00`_  
_Repo root: `/Users/samvelstepanyan/Documents/Odoo Arm`_

## ARLIS Source

- Act number: `N 39-Ն`
- Source name: `ARLIS N 39-Ն`
- URL: `https://www.arlis.am/hy/acts/222875`
- Adopted: `2026-03-19`
- Effective: `2026-03-20`
- Document SHA-256: `6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3`

## Totals

| Side | Total Accounts |
| --- | ---: |
| A1 DRAFT (`l10n_am`) | `92` |
| ARLIS N 39-Ն reference (this module) | `39` |

## A1 DRAFT → ARLIS Best-Effort Mapping

| Bucket | Count | % of DRAFT |
| --- | ---: | ---: |
| Exact code match | `0` | `0.0%` |
| 4-digit parent overlaps a 3-digit ARLIS code | `18` | `19.6%` |
| No automated match | `74` | `80.4%` |
| **Total** | **`92`** | `100.0%` |

## ARLIS Reference Coverage (Mappings)

- ARLIS reference accounts referenced by `a1.coa.mapping`: `0` / `39` (0.0%)
- Pending mapping review: `39`

> No `a1.coa.mapping` rows ship in v0.1.0 — CPA approval is the gate. Until seeded, every ARLIS reference account is *pending review*.

## Per-Class Coverage

| Class | A1 DRAFT | ARLIS | A1 Exact | A1 Parent | A1 Unmapped |
| --- | ---: | ---: | ---: | ---: | ---: |
| `1` | `22` | `5` | `0` | `4` | `18` |
| `2` | `15` | `4` | `0` | `0` | `15` |
| `3` | `11` | `5` | `0` | `5` | `6` |
| `4` | `4` | `4` | `0` | `2` | `2` |
| `5` | `6` | `5` | `0` | `0` | `6` |
| `6` | `9` | `4` | `0` | `2` | `7` |
| `7` | `21` | `4` | `0` | `3` | `18` |
| `8` | `0` | `4` | `0` | `0` | `0` |
| `9` | `4` | `4` | `0` | `2` | `2` |

## Samples (Bounded)

- Exact-match codes (first 20): `none`
- Parent-match codes (first 20): `1110, 1111, 1120, 1220, 3110, 3120, 3130, 3140, 3150, 4110, 4120, 6110, 6210, 7110, 7210, 7310, 9110, 9120`
- Unmapped codes (first 20): `1210, 1211, 1310, 1311, 1312, 1320, 1410, 1420, 1430, 1440, 1510, 1520, 1530, 1540, 1610, 1620, 1630, 1910, 2110, 2120`

## How to read this

- **A1 DRAFT → ARLIS Best-Effort Mapping**: A heuristic — it is NOT a substitute for CPA-reviewed `a1.coa.mapping` rows.
- **ARLIS Reference Coverage**: Pending until `a1.coa.mapping` rows are seeded (requires `approved_by`).
- **Per-Class Coverage**: Highlights which ARLIS classes need operator attention.

## Safety

- Read-only with respect to the Odoo database.
- Reads the curated XML fixture for the ARLIS chart and the CSV chart template for `l10n_am`.
- Does not import Odoo, post journals, create accounts, call AI models, or contact external systems.
