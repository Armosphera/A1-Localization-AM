# OCA Enterprise-Parity Candidate Matrix — Odoo 19 Community

## Conclusion

A1 Suite must not blindly install all OCA repositories. The correct strategy is **module-by-module parity**, where each OCA candidate is pinned, tested on Odoo 19 Community, reviewed for license compatibility, translated, and accepted only after a smoke test. Odoo Enterprise code is never used.

## Status vocabulary

```text
APPROVE-LATER  Candidate looks relevant but requires explicit implementation approval.
WATCH          Active migration/issue activity exists; do not use in MVP until stabilized.
CUSTOM-A1      Build a narrow A1 module instead of depending on a large or unstable module set.
DEFER          Useful but not MVP-critical.
REJECT-MVP     Do not include in MVP.
```

## Installation gate for every OCA module

No module may enter the production bundle unless this gate is passed:

```text
[ ] Exact OCA repository identified
[ ] Exact 19.0 branch or PyPI 19.0 package identified
[ ] Commit or package version pinned
[ ] License checked: AGPL/LGPL compatibility accepted by product policy
[ ] Dependencies listed
[ ] Odoo 19 install test passed
[ ] Upgrade test passed
[ ] Armenian translation extraction test passed
[ ] Security/access rules reviewed
[ ] Performance impact reviewed
[ ] Rollback path documented
```

## Initial parity matrix

| Enterprise/paid area | Community baseline | OCA/custom candidate | Current status | Risk | A1 decision |
|---|---|---|---|---|---|
| Responsive backend UX | Odoo web client | OCA `web_responsive`, `web_dialog_size`, `web_refresher`, `web_search_with_and` | OCA/web has 19.0 migration activity. | Medium | APPROVE-LATER in dev only. |
| Audit logging | Basic Odoo logs | OCA `auditlog` | OCA/server-tools has 19.0 migration and fix activity. | Medium | APPROVE-LATER for security pilot. |
| Password policy | Odoo auth | OCA `password_security` or custom A1 policy | Needs 19.0 verification. | Medium | CUSTOM-A1 fallback if OCA path is not clean. |
| Async/background jobs | Odoo cron | OCA `queue_job` | 19.0 migration issue is open/work-in-progress. | High | WATCH; not production until import workload tests pass. |
| XLSX reports | Odoo reports | OCA `report_xlsx` | OCA/reporting-engine has 19.0 migration/issue activity. | Medium | APPROVE-LATER after install test. |
| Management financial dashboards | A1 read-only ledger | OCA `mis_builder`, `mis_template_financial_report` | Useful conceptually, but 19.0 readiness must be verified. | High | CUSTOM-A1 primary; MIS optional. |
| Financial statements | A1 custom reports | OCA `account_financial_report` | 19.0 activity exists but bugs/PRs are visible. | High | REJECT-MVP as dependency; use A1 reports. |
| Import/export helpers | Odoo import | Selected OCA import/export tools + A1 parser | Needs module selection. | Medium | CUSTOM-A1 Armsoft import is primary. |
| Sales workflow | Odoo Sales | OCA `sale-workflow` selected modules | Needs 19.0 module-by-module check. | Medium | APPROVE-LATER after business fit-gap. |
| Purchase workflow | Odoo Purchase | OCA `purchase-workflow` selected modules | Needs 19.0 module-by-module check. | Medium | APPROVE-LATER after procurement fit-gap. |
| Inventory workflow | Odoo Inventory | OCA `stock-logistics-workflow` / stock-logistics ecosystem | Candidate only after warehouse fit-gap. | Medium | APPROVE-LATER, narrow selection only. |
| Barcode/warehouse mobility | Odoo Community inventory | OCA/mobile/custom A1 | Needs UX choice and hardware testing. | High | CUSTOM-A1 likely. |
| Manufacturing | Odoo MRP | OCA `manufacture`, `quality-control` | Candidate; requires 19.0 smoke test. | Medium | APPROVE-LATER for production clients. |
| Maintenance | Odoo maintenance | OCA maintenance extensions | Needs 19.0 check. | Medium | DEFER until asset model approved. |
| Helpdesk | Community gap | OCA/helpdesk custom or A1 simple ticketing | Needs module selection/custom build. | Medium | CUSTOM-A1 minimal service desk if needed. |
| Field service | Community gap | OCA field-service ecosystem | Needs 19.0 verification. | High | DEFER. |
| Documents/DMS | Community attachments | OCA document/dms modules or A1 DMS | Requires legal/security review. | High | DEFER with Legal RAG integration. |
| Approvals | Community activities | OCA approval/workflow modules or A1 approval engine | Needs module selection. | Medium | CUSTOM-A1 approval engine likely. |
| Dashboards | Odoo views | A1 custom dashboards + optional MIS | A1 custom required. | Medium | CUSTOM-A1. |

## MVP OCA set

Start with a small technical set:

```text
web_responsive or UI equivalent
auditlog
queue_job only after import workload tests
report_xlsx only after 19.0 install test
selected stock-logistics modules only after warehouse fit-gap
```

## Modules explicitly excluded from MVP

```text
Enterprise accounting replacements
Enterprise Studio replacement as a generic no-code builder
unverified OCA accounting modules
unmaintained Odoo Apps marketplace modules
modules without clean Odoo 19 path
modules whose license conflicts with packaging/distribution policy
```

## A1-specific parity principle

For finance, parity does not mean duplicating Odoo Enterprise accounting. A1 Suite finance is intentionally different: it is a read-only analytical layer fed by official external accounting software. That design is a product constraint, not a missing feature.

## Pinning file

Use `addons_oca/pins.yml.example` as the template. Rename to `addons_oca/pins.yml` only after a module passes the gate.
