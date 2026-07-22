# OCA Enterprise-Parity Candidate Matrix — Odoo 19 Community

## Conclusion

A1 Suite must not blindly install all OCA repositories. The correct strategy is **module-by-module parity**, where each OCA candidate is pinned, tested on Odoo 19 Community, reviewed for license compatibility, translated, and accepted only after a smoke test. Odoo Enterprise code is never used.

The separate [Odoo Apps marketplace admission registry](odoo_apps_marketplace_admission.md)
now binds four popular free OCA apps to their existing exact pins: default
`web_responsive` and `report_xlsx`, plus optional `auditlog` and
`stock_no_negative`. It also records explicit rejections for 21 high-visibility
free Odoo 19 candidates. Popularity remains discovery evidence and never
overrides licensing, security, Armenian translation, upgrade, rollback, or
import-only finance controls.

## Status vocabulary

```text
APPROVE-LATER  Candidate looks relevant but requires explicit implementation approval.
WATCH          Active migration/issue activity exists; do not use in MVP until stabilized.
CUSTOM-A1      Build a narrow A1 module instead of depending on a large or unstable module set.
IMPLEMENTED    Installed A1 module with clean Odoo 19 runtime and invariant tests.
PINNED-CORE    Exact Odoo 19 source lock and default profile exist; release gates remain visible.
OPTIONAL       Exact source is available but excluded from the default profile.
HELD           Exact source is reviewable but blocked from every install profile.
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
| Responsive backend UX | Odoo web client | OCA `web_responsive`; other web helpers remain separate candidates | `web_responsive` 19.0.1.0.2 is exact-pinned in the core profile. | Low | PINNED-CORE; install/upgrade and Armenian installed-graph evidence remain release gates. |
| Audit logging | Basic Odoo logs | OCA `auditlog` | 19.0.1.0.1 is exact-pinned but declares Beta maturity. | Medium | OPTIONAL; excluded from the default profile. Any future rule must exclude raw Armsoft/external-finance values. |
| Authentication hardening | Odoo auth, passkeys, and TOTP | A1 password policy plus OCA `auth_session_timeout` | A1 enforces Unicode-aware 15-character minimum passphrases, a hash-locked common-password blocklist, account-context rejection, and configurable bounded length. Production/Stable `auth_session_timeout` 19.0.1.0.0 is exact-pinned with a 7,200-second inactivity default. Nginx rate-limits login, authentication, and reset endpoints. | Low | IMPLEMENTED in the default graph. Forced composition/rotation are intentionally absent; case-insensitive login migration remains DEFERRED because it rewrites existing identifiers. |
| Async/background jobs | Odoo cron | OCA `queue_job` | Mature 19.0.2.0.2 is exact-pinned in the core profile. | Medium | PINNED-CORE; daily-job workload and retry evidence remain required before production activation. |
| XLSX reports | Odoo reports | OCA `report_xlsx` | Mature 19.0.1.0.2 is exact-pinned in the core profile. | Low | PINNED-CORE; exports must remain projections of reconciled external-finance data. |
| Address/location foundation | Odoo partner addresses | OCA `base_location` | Mature 19.0.1.0.1 is exact-pinned in the core profile. | Low | PINNED-CORE. |
| Reusable approval foundation | Odoo activities | OCA `base_tier_validation` | Mature 19.0.1.0.3 is exact-pinned in the core profile. | Medium | PINNED-CORE; domain packs must define their own owner/RBAC rules. |
| Reusable exception foundation | Ad hoc validation errors | OCA `base_exception` | Mature 19.0.1.0.0 is exact-pinned in the core profile. | Low | PINNED-CORE. |
| Management financial dashboards | A1 read-only ledger | OCA `mis_builder`, `mis_template_financial_report` | Useful conceptually, but 19.0 readiness must be verified. | High | CUSTOM-A1 primary; MIS optional. |
| Budgeting, rolling forecasts, and variance analysis | No governed Community planning model | A1 `a1_suite_budgeting`; OCA `mis_builder_budget` considered | A1 scenarios, versions, immutable revisions, tier review, owner approval, and accepted-external-ledger variance tests pass on clean install and clone-upgrade. | Low | IMPLEMENTED. `mis_builder_budget` is not the source of actuals because its accounting-oriented path conflicts with import-only finance. |
| Dynamic cash-flow and treasury forecast | No reconciled Community treasury forecast | A1 `a1_suite_dynamic_cashflow` | 13/26/52-week and 12/18/24-month forecasts, creditor/loan workbook intake, immutable bank evidence, signed normalized API projection intake, correction history, reconciliation gates, and no-native-accounting invariants pass on clean install and clone-upgrade. A deny-by-default explicit sandbox runner is packaged for exact OAuth/mTLS certification. | Medium | IMPLEMENTED for certified file and signed offline projection intake. Ameriabank live read-only API stays HOLD pending the private bank contract, exact schema/sandbox tie-out, customer-native execution on both Linux architectures, IP allowlist, secret-store evidence, reconciliation, and signed provider activation. |
| Native accounting and stock-valuation safety boundary | Odoo `account` and stock bridges may exist as dependencies | A1 `a1_suite_accounting_lockdown` + `a1_suite_stock_account_lockdown` | Two-phase Odoo 19 install and clone-upgrade pass. `purchase_stock`, `sale_stock`, and `stock_account` are guarded and non-auto-installable; order/picking/quantity flows create zero native finance, analytic, or valuation rows. | Low | IMPLEMENTED. `mrp_account` remains uninstalled. |
| Financial statements | A1 custom reports | OCA `account_financial_report` | 19.0 activity exists but bugs/PRs are visible. | High | REJECT-MVP as dependency; use A1 reports. |
| Import/export helpers | Odoo import | Selected OCA import/export tools + A1 parser | Needs module selection. | Medium | CUSTOM-A1 Armsoft import is primary. |
| Sales workflow | Odoo Community Sales | Guarded Community `sale_stock`; selected OCA Beta modules in explicit optional profile | Sale confirmation creates pickings with zero native finance/valuation rows; optional profile installs and tests cleanly. | Medium | IMPLEMENTED baseline; optional Beta workflows require customer fit-gap before activation. |
| Purchase workflow | Odoo Community Purchase | OCA `purchase_security`; guarded Community `purchase_stock`; selected OCA Beta modules optional | `purchase_security` 19.0.1.0.0 is exact-pinned; purchase confirmation creates pickings with zero native finance/valuation rows. | Medium | PINNED-CORE baseline; optional workflows remain explicit. |
| Inventory workflow | Odoo Community Inventory | OCA `stock_warehouse_calendar`; guarded Community `stock_account`; selected OCA modules optional | `stock_warehouse_calendar` 19.0.1.0.0 is exact-pinned; supplier receipt changes quantity while `product.value`, move value, analytic, and account rows remain zero. | Medium | PINNED-CORE baseline; optional profile certified but not enabled by default. |
| Barcode/warehouse mobility | Odoo Community inventory | OCA `barcodes_generator_abstract` + `barcodes_generator_product`; future scanner/mobile pack | Exact-pinned Beta modules generate deterministic product EAN-13 values and pass upstream plus A1 finance-neutrality tests. OCA 19.0 currently provides no certified scanner workflow in the reviewed `wms` or `stock-logistics-shopfloor` branches. | Medium | OPTIONAL generation pack certified; mobile scanning, device support, offline workflows, and warehouse hardware UAT remain DEFERRED. |
| Manufacturing | Odoo Community `mrp` | Stable OCA `mrp_bom_tracking`, `mrp_warehouse_calendar`; guarded Community bridges | Default profile completes manufacturing orders and audits BOM changes on a clean 100-module graph and cloned upgrade while `mrp_account` remains uninstalled and native finance/valuation counts remain unchanged. | Medium | IMPLEMENTED baseline; customer routes, work centers, lot/serial, scrap, subcontracting, and shop-floor UAT remain activation gates. |
| Quality | No Community quality app | OCA `quality_control_oca` | 19.0.1.0.0 is exact-pinned and passes manual-inspection/runtime invariants, but has no upstream development-status marker and is classified Beta. | Medium | OPTIONAL; explicit profile only. Automated MRP/stock triggers require separate review. |
| Maintenance and repair | Community `maintenance`, `repair` | Future OCA extensions only after review | Community modules install in the default Manufacturing profile; no unreviewed extension is admitted. | Medium | IMPLEMENTED baseline; asset policy and customer fit-gap remain open. |
| Helpdesk | Community gap | OCA `helpdesk_mgmt`; optional `helpdesk_product`, `helpdesk_type` | Stable `helpdesk_mgmt` is exact-pinned in the default Project/Service profile. Product and type extensions are Beta and explicit optional only. | Medium | PINNED-CORE baseline; customer SLA, channel, escalation, and notification fit-gap remain activation gates. |
| Field service | Community gap | OCA `base_territory`, `fieldservice`; optional calendar and kanban extensions | Stable foundation is exact-pinned in the default Project/Service profile. Portal and recurrence remain held for separate privacy and scheduler reviews. | Medium | PINNED-CORE baseline; dispatch, mobile, offline, route, and customer-access UAT remain activation gates. |
| Documents/DMS | Community attachments | A1 `a1_suite_documents_sign`; OCA DMS only if a future installable source passes review | The A1 default graph now provides company-scoped folders/categories, immutable hash-bound file versions, separate latest/published identities, owner publication, retention-by-design, and hash-chained audit evidence. The reviewed OCA `dms` 19.0 branch head `8a7e8569dac0d5bdbab423d3e019d7938226cc98` still has no installable module manifest. | Medium | IMPLEMENTED controlled-document baseline. OCR, collaborative editing, check-in/check-out, public requests, and external sharing remain explicitly deferred; no full collaborative-DMS parity claim is made. |
| Document acknowledgement / electronic signature | Community attachments and portal | A1 authenticated internal sign-off; held OCA `sign_oca` only as review source | A1 binds each internal acknowledgement to an immutable published version, enforces exact company/signer identity, explicit consent, expiry, supersession, unique pending identity, and immutable decision/audit hashes. The OCA review still shows authenticated document IDOR, over-broad mutation ACLs, reusable plaintext tokens, company-unscoped logs, incomplete PDF evidence, and unfinished OTP/certificate semantics. | High | IMPLEMENTED for authenticated internal sign-off. It is not a qualified electronic signature. External/portal signers, OTP, certificates, timestamp authorities, and trust-service integration remain HELD; `sign_oca` stays outside every graph. |
| Approvals | Community activities | A1 `a1_suite_approvals` on exact-pinned OCA `base_tier_validation` | Company-scoped request categories, typed fields, ordered reviewer groups, final-owner approval, exclusive actors, bounded delegation, immutable evidence/audit, and content/policy hashes are implemented without Enterprise source or arbitrary server actions. | Medium | IMPLEMENTED; clean install, clone-upgrade, exact-graph translation, and signed release tuple remain distribution gates. See [A1 Governed Approvals](a1_governed_approvals.md). |
| AI assistant and Armenian accounting/tax RAG | No Community copilot | Optional A1 `a1_suite_copilot`, local `a1_copilot_gateway`, legal RAG, exact-locked ATE-2-large semantic retrieval, and curated Armsoft tools | The Community-native implementation is model-optional, requires citations for legal answers, stores immutable message/result hashes, and exposes only company/user-scoped, owner-gated Armsoft projections. Its exact-hash corpus activation, source precedence, temporal status, conflict and refusal controls run without a model. ATE-2 can only propose hash-bound candidates; all authority and refusal controls run afterwards. It contains no Enterprise source or imitation code. | Medium | ATE-2 RETRIEVAL CANDIDATE + CONTRACT + SYNTHETIC EVALUATION PASS. Exact model weights are not bundled. Production corpus, native Linux ATE-2 runtime, full Armenian accounting/tax semantic evaluation, exact corpus review, customer policy, and signed provider tuple remain HOLD. No Enterprise AI parity claim is made. |
| Telegram copilot and multilingual voice channel | No governed Community channel bridge | A1 DM-only long-poll bridge, deterministic operational agent, Armenian-first local STT, multilingual fallback, transcript guard, and local TTS | Every chat binds to one existing A1 actor/company/role; groups are rejected; financial values remain deterministic; the bridge opens no listener and stores only customer-keyed chat/message HMACs plus bounded outcomes in owner-only state. | High | PRIVACY-HARDENED 0.2.0 optional candidate; disabled until customer bot registration, token custody, reviewed sender/privacy policy, native Linux/egress and voice-sidecar certification, exact model tuples, and signed owner activation. |
| WhatsApp Cloud API copilot channel | No governed Community channel bridge | A1 raw-HMAC webhook receiver, immutable retention-bounded inbox, separate model-off worker, pinned Graph API v25.0 sender, and Ed25519 activation | Exact WABA, phone, contact, sender, actor, company, role, registry, contract, version, and Unix reverse-proxy UID are bound. Replay is idempotent; conflicts fail; uncertain delivery never retries automatically. | High | IMPLEMENTED development candidate, provider disabled. Customer WABA/phone registration, sender/privacy review, native Linux/TLS/egress evidence, exact release tuple, private credentials, and signed production activation remain mandatory. |
| Studio and low-code customization | Standard Community configuration and developer modules | A1 `a1_suite_configuration` plus governed approvals and domain-specific report definitions | Owner-approved, hash-bound revisions now create real company-dependent scalar fields on ten exact operational models and one fixed multilingual form section. Generated identities persist across revisions; type changes, choice removal, user code/XML, finance/identity targets, and client-context approval bypasses fail closed. | Medium | IMPLEMENTED GOVERNED BASELINE; generic model/view/workflow builder remains deferred. No Enterprise source or generic Studio parity claim. See [A1 Governed Configuration](a1_governed_configuration.md). |
| Dashboards | Odoo views | A1 custom dashboards + optional MIS | A1 custom required. | Medium | CUSTOM-A1. |

## MVP OCA set

Start with a small technical set:

```text
base_exception
auth_session_timeout
base_location
base_tier_validation
queue_job
report_xlsx
web_responsive
auditlog (optional Beta profile only)
selected stock-logistics modules only after warehouse fit-gap
purchase_security
stock_warehouse_calendar
mrp_bom_tracking
mrp_warehouse_calendar
selected Beta sales/purchase/stock modules (explicit optional profile only)
quality_control_oca (explicit optional Beta profile only)
helpdesk_mgmt
base_territory
fieldservice
selected Beta project/helpdesk/field-service modules (explicit optional profile only)
barcodes_generator_abstract (explicit optional Beta profile only)
barcodes_generator_product (explicit optional Beta profile only)
sign_oca (exact-pinned held security-review source only; never install in a product profile)
A1 a1_suite_documents_sign (default controlled-document and internal sign-off profile)
A1 a1_suite_configuration (default owner-governed scalar configuration profile)
```

## Modules explicitly excluded from MVP

```text
Enterprise accounting replacements
Enterprise Studio replacement as a generic no-code builder
unverified OCA accounting modules
unmaintained Odoo Apps marketplace modules
marketplace modules without an explicit offline admission decision
modules without clean Odoo 19 path
modules whose license conflicts with packaging/distribution policy
```

## A1-specific parity principle

For finance, parity does not mean duplicating Odoo Enterprise accounting. A1 Suite finance is intentionally different: it is a read-only analytical layer fed by official external accounting software. That design is a product constraint, not a missing feature.

## Pinning file

`addons_oca/pins.yml` is the active exact source lock. Run `make oca-fetch`
after cloning and `make oca-check` before install or upgrade. The historical
`pins.yml.example` remains only for old documentation links.

See `docs/oca_core_operations_certification.md` for the current core-profile
evidence. See `docs/oca_sales_procurement_warehouse_certification.md` for the
guarded commercial/warehouse profile. See
`docs/oca_manufacturing_quality_certification.md` for the Manufacturing default
profile, optional Quality profile, and their remaining activation gates. See
`docs/oca_project_service_certification.md` for the Project/Service default and
optional profiles. See `docs/oca_barcode_certification.md` for the exact-pinned
optional Barcode generation profile and its scanner/mobile limitations. See
`docs/oca_documents_sign_security_hold.md` for the held Sign review and the
empty OCA 19 DMS finding.
