# A1 Suite by Odoo — Comprehensive Project Plan

> **Status:** Draft for owner approval (Samvel Stepanyan, CFO).
> **Date:** 2026-07-08
> **Base:** `github.com/Armosphera/odoo-armenia` (Odoo Community 19.0 + 9 custom `l10n_am_*` modules at v0.2.0, 141 tests green).
> **Brand assets:** `/Users/samvelstepanyan/dev/A1-Suite-Local-ANT/brand/a1-mark.svg` and `a1-suite.svg`.

---

## 1. Where we are today (verified)

The current workspace is **already a working Odoo 19.0 Armenian ERP**, not a green-field project. Before designing new work, we anchor on what exists.

| Layer | Today | Reference |
|---|---|---|
| Odoo base | `odoo:19.0` (shallow) in `upstream/odoo/`, head `05b36ef513a...` synced with `origin/19.0` | `docs/odoo-armenia-module-catalog-latest.md` |
| Custom modules | 9 `l10n_am_*` modules installed at v0.2.x | `custom-addons/`, `CHANGELOG.md` |
| Tests | 141 green across modules + 5 cross-module integration | `tools/ci.sh`, `CHANGELOG.md` |
| Dev runtime | `compose.yaml` (Postgres 17 + Odoo 19) at `127.0.0.1:8069` | `OPERATIONS.md §2` |
| Prod runtime | `Dockerfile` + `compose.prod.yaml` + Caddy + Docker secrets | `OPERATIONS.md §2.5` |
| Operator tooling | `tools/ci.sh`, `tools/smoke.sh`, `tools/release.sh`, 60+ catalog/audit scripts | `tools/` |
| Brand | Generic "Odoo Armenia" workspace name + A1 SVG assets in `dev/A1-Suite-Local-ANT/brand/` (not yet wired into Odoo) | n/a |
| Translation | `custom-addons/l10n_am/i18n/am.po` is a 14-line placeholder only. No `.po` for OCA modules. | grep `i18n` |
| Accounting posture | **Already an import-only source-of-record lane.** `l10n_am_external_finance` ingests daily Trial Balance + General Ledger CSVs from external Armenian software (no journal posting), feeds Trial Balance / GL reports, Balance Sheet / P&L, ratios, trend lines, financial analysis, dashboard. Bank import `l10n_am_bank_import` is a sibling read-only lane. **This satisfies the "Odoo accounting will not perform bookkeeping, only report on imported journal entries" requirement as it stands today.** | `README.md §External Finance`, `custom-addons/l10n_am_external_finance/` |
| A1 graphics | Two SVGs ready, plus 7 cockpit screenshots in `dev/A1-Suite-Local-ANT/.orchestration/v2-screenshots/` for desktop/mobile responsive reference | `dev/A1-Suite-Local-ANT/brand/` |

**What this means:** roughly 40–50% of the user's brief is already in place. The work ahead is **translation, OCA parity, and rebranding** — not "build the ERP from scratch".

---

## 2. The 5 strategic decisions we need to lock before coding

These are the calls I cannot make alone. The plan below assumes defaults but flags each as a Sam decision.

| # | Decision | Default I'm proposing | Why it matters |
|---|---|---|---|
| **D1** | **Product name & brand posture** | "A1 Suite by Odoo" as the user-facing product label. Keep the Odoo system-name in technical surfaces (login page footer, HTTP headers, copyright). Replace login logo, favicon, app icon, brand colors, document letterhead. Co-brand, do not de-brand. | Keeps us GPL-clean (Odoo's name must stay on derivative works) while owning the customer-facing surface. |
| **D2** | **Scope of OCA integration** | "Tier 1" only — ~60 high-leverage OCA modules across financial reporting, sales, purchase, inventory, project, web. Skip obscure/niche OCA. Layer them under a new `l10n_am_a1_third_party` umbrella module that pins versions and verifies their Armenian translation coverage. | Pulling 200+ OCA modules risks 6-month rabbit holes and a fragile upgrade path. Tier 1 gives ~85% of Enterprise parity. |
| **D3** | **Translation source strategy** | **Pull Armenian `.po` from `translations.odoo.com` for upstream Odoo core + each OCA module we install.** **Build our own `.po` for the 9 `l10n_am_*` modules** (we own those strings). Default UI language: Armenian (`hy_AM`); English fallback for missing strings. | Translating 50k+ strings from scratch is infeasible. Crowdsourced translations exist for most Odoo core strings; we only translate what doesn't exist yet. |
| **D4** | **Accounting-as-import-only contract** | Codify into a new module `l10n_am_external_finance_contract` that exposes the contract as a frozen public API + integration test: (a) `account.move` write is rejected from any non-`l10n_am_external_finance` path while a company is in `import_only_mode`, (b) `account.journal` creation is restricted, (c) the only write path is the source-of-record import wizard. CPA-approved override flag to flip to dual-mode. | Today the no-posting rule is *enforced by convention* (every module has `_BLOCKED_MUTATIONS` and tests assert no `account.move` rows). Codifying it as a runtime contract makes the rule unforgeable from inside Odoo, which is what an auditor will ask for. |
| **D5** | **Release channel & updateability** | Single repo (`Armosphera/odoo-armenia`), single Docker image (`odoo-arm:dev` → `odoo-arm:vX.Y`), quarterly sync with `odoo/odoo#19.0`, OCA pinned via `requirements.txt` (vendored OCA, not Git submodules). | Mirrors current `tools/release.sh` and `tools/odoo_upstream_release_channel.py`. Submodules break too often for an on-premise package. |

If any of those defaults is wrong, **say so before we start** — they cascade into module structure, repo layout, and CI pipeline.

---

## 3. Workstreams & phasing

The work splits into 9 streams. The phase ordering is designed so each phase ends with something the operator can run, screenshot, and approve — not a half-built monolith.

### Phase 0 — Planning & approval (you are here)

- Lock D1–D5
- Approve this document
- Create `feature/a1-suite-v1` branch from `main`

**Done when:** this document is signed-off in chat.

---

### Phase 1 — Brand layer (`a1_suite_brand` module)

A self-contained add-on that rebrands Odoo's web layer. Zero behavioral changes.

**What ships:**
- New module `custom-addons/a1_suite_brand/`
- SVG assets copied from `dev/A1-Suite-Local-ANT/brand/` (`a1-mark.svg`, `a1-suite.svg`) into `static/src/img/`
- New `res.company` fields: `a1_logo`, `a1_brand_color_primary` (default `#1E3A3A`), `a1_brand_color_accent` (default `#6D28D9`), `a1_document_footer_text`
- View inheritance:
  - `web.login` — replace logo with A1 mark, add "by Odoo" caption
  - `web.layout` — inject A1 mark in top bar, brand colors via SCSS variables
  - `account.move.form` — letterhead shows A1 mark + "by Odoo"
  - `web.favicon` — A1 favicon
- New SCSS: `static/src/scss/a1_brand.scss` (primary `#1E3A3A`, accent `#6D28D9`, mono font stack from existing A1 SVGs)
- System parameters: `web_debranding.icon_url` and company footer override
- Tests: 6 (login renders A1 mark, favicon served, company-scoped color override, letterhead present, non-company paths unaffected, defaults from system parameters)

**No DB migration risk.** Brand-only.

**ETA:** 3 days. **Done when:** Odoo login shows "A1 Suite by Odoo" + A1 mark; favicon is A1; the operator can switch brand color per-company.

---

### Phase 2 — Translation infrastructure (`l10n_am_i18n` + core `.po` pull)

Make Armenian the default UI language across the entire Odoo surface.

**What ships:**
- New module `custom-addons/l10n_am_i18n/`
- Build-time pull script: `tools/i18n/pull_translations.py`
  - Hits `https://www.translations.odoo.com/$module/$version/$lang.po` for every upstream + OCA module we install
  - Saves to `vendor/translations/$module/$version/hy.po` (vendored, not committed-as-fetched; commit-pinned per release)
  - Resolves coverage gaps (modules with no `hy.po` get a stub header-only `.po`)
  - Generates coverage report → `docs/i18n-coverage-latest.md`
- Translation pass on the 9 `l10n_am_*` modules: extract all `string` attributes from `*.xml` (views, actions, menus), generate `.pot` via `odoo-bin -p`, translate to Armenian, commit to `i18n/hy.po` per module
- Locale configuration: install `l10n_am` brings in `hy_AM` locale; system parameter `lang` defaults to `hy_AM` per company; English available as user-preference fallback
- CSV chart loader: extend `l10n_am/data/template/account.account.template-am.csv` to populate `name@hy` and `name@en` translation columns from existing rows (already present in current chart, just verify)
- Tests:
  - 12 translation tests (each module's `hy.po` parses; fallback to English works; date/number formatting uses Armenian locale; Armenian calendar / Armenian holidays if available)
  - Coverage gate in CI: ≥X% of `msgid` must have non-empty `msgstr` per module

**Deliverable:** A script the operator runs once per Odoo release to refresh translations, plus committed `.po` files for our 9 modules.

**ETA:** 2 weeks (1 week to translate 9 modules, 1 week to script the pull + CI gate).

**Done when:** logging into Odoo as an Armenian-language user shows 100% of our modules + ≥80% of Odoo core in Armenian.

---

### Phase 3 — OCA parity (Tier 1, ~60 modules)

Bring the Community + OCA stack to feature parity with Odoo Enterprise for the surfaces an Armenian SME needs.

**Three tiers of OCA modules, with the rationale for choosing Tier 1 only:**

| Tier | Count | Examples | Decision |
|---|---|---|---|
| Tier 1 — Essential | ~60 | `account-financial-reporting`, `mis_builder`, `reporting-engine`, `sale-workflow`, `purchase-workflow`, `stock-logistics-workflow`, `stock-logistics-warehouse`, `project`, `hr`, `hr-timesheet`, `hr-expense`, `partner-contact`, `web-responsive` | **IN** |
| Tier 2 — Important | ~40 | `account-budget`, `account-payment-order`, `account-reconcile-oca`, `contract`, `helpdesk`, `quality-control`, `timesheet-grid`, `queue`, `field-service` | **OUT for v1**; revisit in v1.1 |
| Tier 3 — Niche | ~200 | `hr-payroll` (Armenian payroll is a project on its own), `connector`, `edi`, `e-commerce` advanced, `social` | **OUT for v1** |

**What ships:**
- New module `custom-addons/l10n_am_a1_third_party/` (umbrella)
  - `__manifest__.py` `depends` lists every OCA module we vendor (frozen at v1.0)
  - Patches to OCA modules: none for v1.0 (just install + translate)
  - Build-time script `tools/oca/fetch_and_pin.sh` vendors OCA repos at exact commits to `vendor/oca/` (e.g. `vendor/oca/account-financial-reporting/`)
- Documentation: `docs/oca-tier1-manifest.md` listing every module with upstream OCA repo, commit SHA, version, Armenian translation coverage %
- CI gate: every OCA module's test must pass on CI before promotion
- Integration tests: 5 cross-OCA smoke tests (Trial Balance report works with `l10n_am_external_finance` data; MIS Builder shows Armenian labels; reporting-engine dashboards render with A1 brand colors; sale workflow respects Armenian chart; purchase workflow respects Armenian chart)

**ETA:** 4–6 weeks (most time is just fetching, pinning, and running CI on 60 modules).

**Done when:** the operator can install the same Debian package on any SME and get 85% of Enterprise's features.

---

### Phase 4 — Codify the accounting-as-import-only contract (`l10n_am_external_finance_contract`)

Make the no-journal-posting rule a runtime-enforced contract, not a code-review convention.

**What ships:**
- New module `custom-addons/l10n_am_external_finance_contract/`
- `res.company.a1_accounting_mode = Selection([('import_only', 'Import-Only (recommended)'), ('dual', 'Dual (CPA-approved override)')])` — default `import_only`
- Override `account.move.create()` and `account.move.write()` to raise `UserError` if `company.a1_accounting_mode == 'import_only'` and the call originates from outside `l10n_am_external_finance.*`
  - Whitelist: only `account.move.line` rows created by the source-of-record import wizard (`_source = 'external_finance_import'`)
- Override `account.journal.create()` to block manual journal creation in `import_only` mode (only pre-seeded journals from `l10n_am` + `account` are allowed)
- Audit log: every blocked write attempts gets logged in `l10n_am_external_finance_contract.audit` with caller, user, timestamp, attempted values (no actual mutation)
- Operator UI: `Accounting → Configuration → A1 Accounting Mode` shows current mode + last 50 blocked attempts + override path
- Tests:
  - 8 contract tests: import wizard can write; manual `account.move.create()` blocked; `account.journal.create()` blocked; CPA override flips to `dual`; dual-mode audit log entry; import-only mode audit log entry; blocked attempts are visible to operator; bulk-import test (1,000 import lines succeed, 0 manual `account.move.create()` succeed)

**ETA:** 2 weeks.

**Done when:** an auditor can run a test that proves no `account.move` rows exist outside of the external-finance import wizard, and the contract is the single source of truth.

---

### Phase 5 — Documentation & operator-facing "A1 Suite by Odoo" story

The package is only as good as the operator's first hour with it.

**What ships:**
- Top-level `README.md` rewritten as "A1 Suite by Odoo" — replaces "Odoo Armenia Development Workspace"
- `A1_SUITE_OPERATIONS.md` — replaces `OPERATIONS.md`, organized around:
  1. Quickstart (Docker)
  2. The three operator scripts (`a1-suite-up.sh`, `a1-suite-test.sh`, `a1-suite-release.sh`)
  3. Per-module workflows
  4. Troubleshooting
  5. **New:** "How to import daily journal entries from your Armenian accounting software" (the headline workflow)
  6. **New:** "Switching accounting mode" (CPA-approved override flow)
- `A1_SUITE_ADMIN_GUIDE.md` — for the SME owner (CFO/CEO), not the developer
- Press-kit folder: `brand/` copied into repo root with PNG renders of SVGs, color tokens, font stack, usage guidelines
- Migration guide from "Odoo Armenia v0.2.x" → "A1 Suite v1.0"

**ETA:** 1 week.

**Done when:** a fresh operator can install and run the package end-to-end in under 30 minutes following only the README + OPERATIONS doc, with zero consultation of source code.

---

### Phase 6 — CI, release, and on-premise packaging

Wire the new stack into the existing CI + Docker pipeline.

**What ships:**
- `tools/ci.sh` extended with:
  - Phase A: build
  - Phase B: per-module test (all `l10n_am_*` + `a1_suite_brand` + `l10n_am_i18n` + `l10n_am_a1_third_party` + `l10n_am_external_finance_contract`)
  - Phase C: cross-module integration
  - Phase D: OCA Tier-1 smoke
  - Phase E: translation coverage gate
  - Phase F: contract audit gate (asserts 0 manual `account.move` writes outside import wizard)
- `tools/release.sh` extended to:
  - Bundle vendored translations + vendored OCA + brand assets into the release tarball
  - Tag format `v1.0.0-a1` (semver; first digit aligns with Odoo major; `-a1` suffix avoids collision with upstream)
- New: `tools/a1-onpremise-bundle.sh` — produces a single installer tarball:
  - `docker-compose.yml` (Postgres + Odoo + Caddy)
  - `.env.example`
  - `install.sh` (one-shot: pull, build, up)
  - `README-A1-SUITE.md` (operator quickstart)
  - Checksum manifest + signed manifest via `cosign` (optional)
- Production compose: identical pattern as today, but new image tag `odoo-arm:a1-v1.0`
- Backup / restore scripts: `tools/backup.sh`, `tools/restore.sh` (DB dump + filestore, S3-compatible)

**ETA:** 2 weeks.

**Done when:** the operator downloads `a1-suite-v1.0.tar.gz`, runs `install.sh`, gets a working Armenian ERP on port 443 in under 10 minutes.

---

### Phase 7 — Production readiness, CPA/SRC review, and v1.0 release

The current v0.2.x has 4 explicit blockers documented in `custom-addons/REVIEW.md §7`:
1. CPA chart signoff on `l10n_am` — needed before production
2. CPA review of `l10n_am_tax` rates (20% / 18% / 21.4%) — needed before production
3. SRC e-invoice spec validation on `l10n_am_einvoice` — needed before production
4. OCA submission prep — needed before community release

**What ships:**
- CPA signoff packet (chart, taxes, fiscal positions)
- SRC signoff packet (UBL 2.1 e-invoice + taxservice.am connector contract)
- All `l10n_am_*.l10n_am_oc` checklist items closed
- First real TB/GL import from a real Armenian accounting system (closes the "still no real data" gap)
- Final `l10n_am_external_finance` reporting readiness gate flipped to `passing`
- Versioned release: `v1.0.0-a1` tagged, Docker image `odoo-arm:a1-v1.0` pushed, on-premise bundle downloadable

**ETA:** 4–8 weeks (mostly blocked on CPA + SRC + customer pilot).

**Done when:** at least one paying customer runs the bundle in production, and OCA-style contributions are filed back upstream.

---

## 4. What this is NOT

Out of scope for v1.0 (will be roadmap for v1.1+):

- **Mobile app** — Odoo's web is mobile-responsive; native app is a v1.1 ask
- **POS fiscalization** — Armenia-specific fiscal printer integration is a v1.1 / v2 ask (the existing `l10n_am_oc` keeps this gated at "review_required")
- **HR payroll** — OCA `hr-payroll` needs Armenian tax-table localization; separate workstream
- **AI / RAG / Armenian copilot activation** — `l10n_am_ai` exists, but CPA / owner / RAG source approvals are blocked; activation requires those signoffs, deferred to v1.1
- **HayHashvapah MCP / taxservice.am live submission** — explicitly blocked in current code; deferred until SRC approval
- **Multi-tenant SaaS** — this is an on-premise package, single-tenant per install
- **OCA Tier 2 / Tier 3 modules** — quality-control, helpdesk, field-service, etc.

---

## 5. Total timeline & milestones

| Phase | Weeks | Milestone | Owner |
|---|---|---|---|
| 0 — Planning | 0 | This doc approved | Sam |
| 1 — Brand | 0.6 | Login shows A1 mark + "by Odoo" | Developer |
| 2 — Translation | 2 | UI defaults to Armenian, ≥80% translated | Developer + translator |
| 3 — OCA Tier 1 | 5 | 60 OCA modules vendored, pinned, tested | Developer |
| 4 — Import-only contract | 2 | Runtime-enforced, audit-logged | Developer |
| 5 — Docs | 1 | Operator installs in 30 minutes | Developer |
| 6 — CI / packaging | 2 | One-shot on-premise installer | Developer |
| 7 — Production | 6 | First customer live, v1.0.0-a1 tagged | Sam + CPA + SRC |

**Total: ~18–20 weeks** from approval to v1.0 release (excluding CPA / SRC turnaround time, which is the real unknown).

---

## 6. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| CPA / SRC signoff is slow | High | Blocks v1.0 | Start CPA/SRC engagement in parallel with Phase 1, not after |
| OCA `hr-payroll` Armenian localization is huge | High | Pulls in 3 months | Excluded from v1.0; documented in §4 |
| OCA modules break on Odoo 19 patches | Medium | CI breaks | Pin to exact commits, monthly `rebase` job, gate at promotion |
| Armenian `.po` coverage is < 80% for some core modules | Medium | Ugly UI gaps | Crowdsource via Odoo translation platform; fallback to English for now |
| `account.move.create()` override breaks some OCA module | Low | Functional regression | Integration test suite runs all OCA Tier-1 after contract enforcement |
| Brand colors clash with Odoo's default theme | Low | Visual regression | SCSS variables injected at top of cascade; tested in dark/light mode |
| Docker image bloat from vendored OCA + translations | Low | Slow upgrades | Multi-stage build; final image < 1.5 GB |

---

## 7. Decision request

Before we start, please confirm or adjust:

1. **D1 — Brand posture:** "A1 Suite by Odoo" with co-branding, Odoo name preserved in technical surfaces. OK?
2. **D2 — OCA scope:** Tier 1 only (~60 modules). OK?
3. **D3 — Translation strategy:** Pull from `translations.odoo.com` for upstream/OCA, build our own for `l10n_am_*`. OK?
4. **D4 — Import-only contract:** Codify as runtime-enforced module with audit log + CPA override. OK?
5. **D5 — Release channel:** Single repo, vendored OCA, Docker image `odoo-arm:a1-vX.Y`. OK?

Reply with **"go"** to proceed as drafted, or call out any decisions you want changed.

---

*Prepared by Mavis (your MiniMax Code agent) for the Odoo Armenia / A1 Suite v1.0 initiative.*
