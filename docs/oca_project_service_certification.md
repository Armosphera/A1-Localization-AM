# Project and Service Certification

## Decision

The default Project and Service profile is admitted to the locked Odoo
Community 19 development graph. It combines Community Project and Timesheets
with stable OCA Helpdesk, Territory, and Field Service modules. Modules that do
not declare stable upstream maturity are available only through an explicit
optional profile. Portal access and recurring service automation remain held.

This certification does not authorize Odoo accounting, customer portal access,
unattended recurring work orders, production activation, or a signed Linux
release.

## Locked source

| Repository | Exact 19.0 commit |
|---|---|
| `OCA/helpdesk` | `0f879df8ecc3482eef116f332b3212278530bbd9` |
| `OCA/field-service` | `0e84081391a155a3870fd7f4402dc0e61ea8b1b4` |
| `OCA/project` | `7f451fedbd773500abfe6033b3330ee8eb76ff95` |

| Module | Version | Content SHA-256 | License | A1 tier |
|---|---|---|---|---|
| `helpdesk_mgmt` | 19.0.1.1.1 | `ceed35eb2e5079a3df501f2b600bcdc466a8c0038f2f61fb6a198459a1e20cbf` | AGPL-3 | default stable |
| `base_territory` | 19.0.1.0.0 | `4061d46a1eaf77addd22a4b5159f30895fd61a9ddf78e4ea3e62c2427fd1f495` | AGPL-3 | default stable |
| `fieldservice` | 19.0.1.0.0 | `689b21a22db0a1f598c4bf3fa015488a0b1133d214225c30bd239b788b837fb6` | AGPL-3 | default stable |
| `helpdesk_product` | 19.0.1.1.0 | `b0b7c6f3b9668bb83826ba4dc89656b3c9cb89b612614089a649d4445777c4e0` | AGPL-3 | optional Beta |
| `helpdesk_type` | 19.0.1.0.0 | `8f9d5fb9d31de25e57d0e5692380961ea27a902336541faef8238804fe7cb5ba` | AGPL-3 | optional Beta |
| `fieldservice_calendar` | 19.0.1.0.0 | `87791ba810402a7b2780fdf1119181b9857b8ca0c75bbf196ce47d5188828858` | AGPL-3 | optional Beta |
| `fieldservice_kanban_info` | 19.0.1.0.0 | `a92665eebcfbca0b705421e1473cb3c5a64c096350f5293d321d21d4e6a1a452` | AGPL-3 | optional Beta |
| `project_key` | 19.0.1.0.0 | `74134d710e0cb9f7c5782243782dd658fc0e32a4266b71ce7bfa428e2910af2c` | LGPL-3 | optional Beta |
| `project_milestone_status` | 19.0.1.0.0 | `028a680e18a87be26d6449f9d6f67ce6d7ed69b99bbffd7efc0c2b043210776e` | AGPL-3 | optional Beta |
| `project_pivot` | 19.0.1.0.0 | `ac585e3656d17e74d016f0491904efd5675001d21a9a5993943185658eb0618a` | AGPL-3 | optional Beta |
| `project_task_code` | 19.0.1.0.0 | `3bc1df1bf4f0ab0f7d3028a92a2dcb08f60adb5f3cd0cfcfb5ecd09f1d623125` | AGPL-3 | optional Beta |
| `project_task_description_template` | 19.0.1.0.2 | `8cd81f59317d46e23a17473d218d86f5920f7357f8fa09db98a174b6e469e0ef` | LGPL-3 | optional Beta |
| `fieldservice_portal` | 19.0.1.0.0 | `84aa080b67a24073d9eb7a3064da9da5c81bb2f605e724ea9654ff80db4d5bf4` | AGPL-3 | held |
| `fieldservice_recurring` | 19.0.1.0.0 | `62feca10f872602b20c7604d0d76760ae52ee37f27c177644501c6ef44c804f4` | AGPL-3 | held |

The reproducible lock is `addons_oca/pins.yml`. The fetch validator verifies
each Git tree and deterministic module-content digest.

## Profile boundary

| Layer | Modules |
|---|---|
| Community operations | `project`, `hr_timesheet` |
| Stable OCA defaults | `helpdesk_mgmt`, `base_territory`, `fieldservice` |
| Default A1 profile | `a1_suite_pack_project_service` |
| Optional extensions | `a1_suite_pack_project_service_optional` and its nine explicit dependencies |
| Held | `fieldservice_portal`, `fieldservice_recurring` |
| Finance guards | `a1_suite_accounting_lockdown`, `a1_suite_stock_account_lockdown` |

- Project tasks, helpdesk tickets, and field-service orders must not create or
  mutate native accounting, payment, analytic, or stock-valuation records.
- The optional profile cannot enter the default install graph through
  `auto_install`; its modules are frozen by the A1 runtime guard.
- Portal exposure requires tenant isolation, record-rule, attachment, and PII
  review before it can leave held status.
- Recurring orders require deterministic ownership, duplicate prevention,
  retry behavior, and scheduler evidence before they can leave held status.
- AGPL corresponding source is a required release artifact for every
  distributed AGPL module.

## Evidence

Certification run: 2026-07-16.

| Gate | Result |
|---|---|
| Exact source lock | PASS - 14 Project/Service modules verified |
| Tier and runtime-guard policy | PASS - 3 default, 9 optional, 2 held |
| Static A1 addon lint | PASS - 21 addons |
| Focused host policy tests | PASS |
| Default phased clean install | PASS - exact default graph resolved and loaded all 126 modules |
| Explicit optional profile | PENDING runtime certification |
| Isolated OCA graph | PENDING runtime certification |
| Database and filestore clone upgrade | PENDING runtime certification |
| Exact Armenian translation graph | STRUCTURAL/RUNTIME PASS - 31,249/31,249 identities round-tripped with zero drift; H2 review pending |

## Remaining gates

- Optional-profile install, isolated OCA tests, and clone-upgrade must pass on
  the pinned disposable runtime.
- Complete Armenian H2 review for the exact installed source identities.
- Customer-specific project stages, SLAs, ticket channels, escalation,
  territories, dispatch, mobile/offline, travel, signatures, and timesheet
  policy require fit-gap and UAT.
- Browser, mobile, attachment, printer, notification, and performance UAT.
- Native Linux tuple, backup/restore, rollback, SBOM, source offer, and signed
  release evidence.
