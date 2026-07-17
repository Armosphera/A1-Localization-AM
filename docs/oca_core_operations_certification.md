# OCA Core Operations Certification

> Whole-graph counts and runtime results below are refreshed for the
> authentication-hardened, governed-approvals default graph. The current
> release-wide translation evidence is the 127-module, 31,489-identity
> structural PASS in
> `translation_coverage_exact_graph_generated.md`; the pack-specific source and
> test results remain independently reproducible.

## Scope

This current-repository slice establishes a reproducible Odoo 19 Community
core profile. It does not claim that the full Enterprise-parity graph is
complete.

Default profile:

| Module | Version | License | Maturity | Purpose |
|---|---:|---|---|---|
| `auth_session_timeout` | 19.0.1.0.0 | AGPL-3 | Production/Stable | Inactive-session expiry |
| `base_exception` | 19.0.1.0.0 | AGPL-3 | Mature | Reusable exception rules |
| `base_location` | 19.0.1.0.1 | AGPL-3 | Mature | Structured location foundation |
| `base_tier_validation` | 19.0.1.0.3 | AGPL-3 | Mature | Tiered approval foundation |
| `queue_job` | 19.0.2.0.2 | LGPL-3 | Mature | Deterministic background jobs |
| `report_xlsx` | 19.0.1.0.2 | AGPL-3 | Mature | XLSX report framework |
| `web_responsive` | 19.0.1.0.2 | LGPL-3 | Production/Stable | Responsive Community backend |

Optional profile only:

| Module | Version | License | Maturity | Restriction |
|---|---:|---|---|---|
| `auditlog` | 19.0.1.0.1 | AGPL-3 | Beta | Never default; rules may not capture raw Armsoft or external-finance values |

## Reproducibility

- `addons_oca/pins.yml` records exact repository commit, module tree, content
  SHA-256, manifest version, license, maturity, distribution tier, and
  corresponding-source obligation.
- `scripts/fetch_oca.py` fetches only approved OCA HTTPS repositories, checks
  the exact commit and tree before extraction, rejects symlinks, and verifies a
  deterministic content hash before publication into `addons_oca/`.
- Materialized upstream directories are Git-ignored. Release source bundles
  must run `make oca-fetch`, `make oca-check`, and include every AGPL module as
  corresponding source.
- `a1_suite_pack_core_operations` is a thin A1 profile. Its tests prove the seven
  stable modules and runtime models are installed, `auditlog` remains absent,
  and accounting mutation ACLs remain closed.

## Upstream review

Official OCA 19.0 repository heads were reviewed on 2026-07-16:
[web](https://github.com/OCA/web/tree/19.0),
[server-tools](https://github.com/OCA/server-tools/tree/19.0),
[queue](https://github.com/OCA/queue/tree/19.0),
[tier-validation](https://github.com/OCA/tier-validation/tree/19.0),
[partner-contact](https://github.com/OCA/partner-contact/tree/19.0), and
[reporting-engine](https://github.com/OCA/reporting-engine/tree/19.0). The
authentication extension additionally reviewed
[server-auth](https://github.com/OCA/server-auth/tree/19.0) and locked
`auth_session_timeout` at commit
`58213a5b4eef5f2b8e6ff4e6c46e4b928ad833ba`, tree
`329e92763b9890dc67f41391beed01e2ed6db1fd`, and content SHA-256
`38bf06c05e4dbd810cfeca72227c72fe877672ed8aec9ce5d41b9fba08469b54`.

The tested commit is retained when later branch-head changes do not alter the
selected module's executable behavior. On this review, selected-module drift
was limited to a Slovenian `base_location` catalog; the other moved repository
heads did not change selected-module files.

## Release gates

The exact lock and profile are development inputs until all rows below are
green for the same compatibility tuple:

| Gate | State |
|---|---|
| Exact pin-policy validation | PASS - 45 classified OCA module locks plus exact runtime dependency hashes |
| Materialized content/tree verification | PASS - pinned module trees and deterministic content hashes |
| Offline A1 static install graph | PASS - 22 A1 addons lint clean; 18 A1 addons are required by the exact default graph |
| Clean Odoo 19 registry install and profile invariants | PASS - 127 resolved modules; 18 required A1 and 14 default OCA modules; no optional, held, unpinned, disabled-auto-install, or forbidden-finance module |
| Selected upstream OCA tests | PASS - 250 tests, zero failures/errors; `auth_session_timeout` contributes 18 |
| Upgrade-from-clone | PASS - 67 integrated post-tests, zero failures/errors after database and filestore clone/update |
| Full offline host gate | PASS - 336 tests; policy, mock E2E, source-lock, license, SBOM, product identity, and secrets checks passed |
| Odoo image identity | TECHNICAL PASS - runtime resolved `odoo:19` to digest `sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5`; signed release tuple remains OPEN |
| Full Armenian extraction/translation of installed Odoo/OCA graph | STRUCTURAL PASS - 31,489/31,489 terms and runtime round trip on the exact 127-module graph |
| Native Armenian H2 review of affected UI | HOLD - 11,619 candidates remain review-pending; 19,870 owner-reviewed reference decisions are preserved |
| AGPL corresponding-source release bundle | OPEN |

No open gate may be represented as production certification.

## Current verification evidence

The 2026-07-17 checkpoint ran against the disposable Docker install harness.
It proved three separate paths:

1. A clean phased integrated install resolved 127 modules and passed the
   release-profile validator: all 18 required A1 addons and 14 default OCA
   modules were present, while optional/held/unpinned modules and forbidden
   finance auto-installs were absent.
2. An isolated selected-upstream run passed 250 OCA tests for all 14 exact
   default modules. `auth_session_timeout` passed all 18 of its tests.
3. The harness cloned the installed PostgreSQL database and filestore, updated
   the integrated graph on the clone, and passed 67 A1 post-install tests.
   The governed approvals application contributed nine tests, including final
   owner, delegation, immutability, record-rule, and zero-accounting-row checks.

The exact Armenian layer was then built from database-backed exports, imported
into the same 127-module disposable graph, and exported again. All 31,489
identities compared exactly; 3,435 Python and 8,824 JavaScript lookups passed.
This closes structural translation coverage only. The H2 linguistic decision
set and signed production tuple remain release holds.

All three paths reported zero failures and zero errors. Authentication policy,
session timeout, and accounting lockdown tests remained green, and optional
Beta `auditlog` remained uninstalled. The tested Odoo image reported version
`19.0-20260630`. `queue_job` receives the exact-hashed vendored
`openupgradelib==3.13.5` wheel through a read-only container mount.
