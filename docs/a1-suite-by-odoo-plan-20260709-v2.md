# A1 Suite by Odoo — Master Plan v2

> **Status:** Draft for owner approval. **Supersedes** `docs/a1-suite-by-odoo-plan-20260708.md`.
> **Date:** 2026-07-09
> **Author:** Mavis
> **Owner:** Samvel Stepanyan, CFO
> **Base:** `github.com/Armosphera/odoo-armenia` (Odoo Community 19.0 + 9 `l10n_am_*` modules at v0.2.x, 141 tests green).
> **Brand assets:** `/Users/samvelstepanyan/dev/A1-Suite-Local-ANT/brand/a1-mark.svg` and `a1-suite.svg`.

---

## 0. Why this plan exists (and why it's v2, not v1)

The v1 plan (`docs/a1-suite-by-odoo-plan-20260708.md`) covered:
- Brand layer
- Translation infrastructure
- OCA Tier-1 parity
- Codified import-only accounting contract
- Docs + CI + on-prem packaging
- Production readiness (CPA + SRC)

The chat brief on 2026-07-09 added **two new pillars** not in v1:
1. **Local MCP integration** with legacy ERP at `http://172.16.10.111/SPAYKACRM/main.aspx` — read-only discovery connector, not in v1
2. **Separate Legal RAG MCP** for Armenian legislation (ARLIS + SRC + tax/customs + export) — not in v1

v2 reconciles both plans and locks the project structure. v1 still informs the in-Odoo work; this plan adds the new pillars and locks **where new code goes** so we don't fragment the repo.

---

## 1. Where we are today (verified 2026-07-09)

The workspace is a working Odoo 19.0 Armenian ERP, not a greenfield project.

| Layer | Today |
|---|---|
| Odoo base | `odoo:19.0` shallow in `upstream/odoo/`, head `05b36ef513a...` synced with `origin/19.0` |
| Custom modules | 9 `l10n_am_*` modules at v0.2.x (range `l10n_am` 0.2.6 → `l10n_am_external_finance` 0.46.3) |
| Tests | 141 green + 5 cross-module integration |
| Dev runtime | `compose.yaml` (Postgres 17 + Odoo 19) at `127.0.0.1:8069` |
| Prod runtime | `Dockerfile` + `compose.prod.yaml` + Caddy + Docker secrets |
| Operator tooling | `tools/ci.sh`, `tools/smoke.sh`, `tools/release.sh`, 60+ audit/decision scripts |
| Translation | `custom-addons/l10n_am/i18n/am.po` is a 14-line placeholder, **wrong filename** (should be `hy.po`) |
| Accounting posture | **Already import-only.** `l10n_am_external_finance` ingests daily TB/GL CSVs from external Armenian software, no journal posting, feeds Trial Balance / GL / BS / P&L / ratios / trend / dashboard. **This already satisfies the user's "import-only / read-only" requirement as it stands today.** |
| Bank import | `l10n_am_bank_import` reads CAMT.052 / MT940 / Armenian CSV, no `account.move` mutation (test-verified) |
| Brand | A1 SVGs exist in `dev/A1-Suite-Local-ANT/brand/`, not yet wired into Odoo |

**What this means:** the v1 plan's Phase 1 (brand) and Phase 4 (codified import-only contract) can be substantially shortened because the groundwork is laid.

---

## 2. The 7 strategic decisions (must lock before coding)

| # | Decision | Default | Why it matters |
|---|---|---|---|
| **D1** | **Product name & brand posture** | "A1 Suite by Odoo" externally; Odoo system-name in technical surfaces (login footer, HTTP headers, copyright). Co-brand, never de-brand (GPL compliance). | Keeps us GPL-clean while owning customer-facing surface. |
| **D2** | **OCA scope** | Tier 1 only — ~25 modules (revised down from v1's "~60"; see `docs/oca-parity-matrix.md`). Pin to exact commits via `tools/oca/fetch_and_pin.sh`. | Pulling 60+ risks 6-month rabbit holes; 25 gives ~85% of relevant Enterprise parity. |
| **D3** | **Translation source strategy** | **Weblate-first** (NOT `translations.odoo.com` which is dead since Aug 2025). Pull from `translations.odoo.com/<repo>/19.0/<module>/hy.po` (which proxies Weblate) for upstream + OCA. Build our own `.po` for the 9 `l10n_am_*` modules. | OCA/Odoo translations are on Weblate since Aug 2025. See `docs/armenian-translation-audit.md`. |
| **D4** | **Accounting import-only contract** | Codify into a NEW module `l10n_am_external_finance_contract` that exposes the existing import-only invariant as a frozen runtime contract: `account.move.write()` is rejected from any non-`l10n_am_external_finance.*` path while `import_only_mode=True` on the company. CPA-approved override flag. | Today the no-posting rule is enforced by convention + tests. v1.0 needs it to be unforgeable. |
| **D5** | **Release channel & updateability** | Single repo `Armosphera/odoo-armenia`, Docker image `odoo-arm:a1-vX.Y`, quarterly sync with `odoo/odoo#19.0`, OCA pinned via `vendor/oca/PINS` (not submodules). | Mirrors existing `tools/release.sh`. |
| **D6** | **New module directory layout (MCP/RAG)** | MCP servers live at repo root under `mcp/a1-legacy-erp-mcp/` and `mcp/a1-legal-rag-mcp/`. NOT under `custom-addons/` (those are Odoo addons). Legal RAG corpus under `rag/ingestors/<source>/` with schema in `rag/schemas/`. | MCP servers are TypeScript/Python services, not Odoo modules. Different lifecycle, different CI. |
| **D7** | **Legacy ERP MCP — phase 1 read-only** | MCP starts in **discovery mode only**. No destructive tools. Real LAN access requires explicit operator approval per probe session. Password rotated, stored in `.env`, never in code. | SPAYKACRM `.aspx` = ASP.NET WebForms; vendor has no documented API. Don't burn cycles on Priority 1–2 (API/DB) until Priority 3 (export) is exhausted. |

If any default is wrong, **say so before we start** — they cascade into module structure, repo layout, and CI pipeline.

---

## 3. Updated repository structure

```text
github.com/Armosphera/odoo-armenia  (existing repo, expanded)
├── custom-addons/                       (existing Odoo addons path)
│   ├── l10n_am/                         (existing — chart of accounts, DRAFT, CPA-pending)
│   ├── l10n_am_external_finance/        (existing — read-only TB/GL import, 49 tests)
│   ├── l10n_am_bank_import/             (existing — CAMT/MT940/CSV, 17 tests)
│   ├── l10n_am_ai/                      (existing — provider facade, 31 tests, DRAFT)
│   ├── l10n_am_tax/                     (existing — VAT/profit/withholding, DRAFT)
│   ├── l10n_am_einvoice/                (existing — UBL 2.1, DRAFT)
│   ├── l10n_am_oc/                      (existing — operator checklist, 26 tests)
│   ├── l10n_am_release/                 (existing — release manifest, 6 tests)
│   ├── l10n_am_demo/                    (existing — end-to-end demo, 4 tests)
│   ├── a1_suite_brand/                  (NEW v1 Phase 1 — rebrand layer)
│   ├── l10n_am_i18n/                    (NEW v1 Phase 2 — Armenian translation)
│   ├── l10n_am_arlis_coa_reference/     (NEW v2 — ARLIS N 39-Ն reference)
│   ├── l10n_am_external_finance_contract/ (NEW v1 Phase 4 — runtime contract)
│   └── l10n_am_a1_third_party/          (NEW v1 Phase 3 — OCA umbrella)
│
├── vendor/
│   ├── translations/                    (NEW — vendored Weblate hy.po per source/version/module)
│   └── oca/                             (NEW — vendored OCA repos at pinned commits + PINS file)
│
├── mcp/                                 (NEW v2 pillar)
│   ├── a1-legacy-erp-mcp/               (TypeScript — connector to SPAYKACRM, read-only phase 1)
│   │   ├── src/
│   │   │   ├── adapters/                (priority-ordered: API → DB → export → form → browser)
│   │   │   ├── tools/                   (legacy.health_check, legacy.search_partner, ...)
│   │   │   ├── transports/              (stdio + HTTP bound to 127.0.0.1)
│   │   │   ├── audit.ts                 (every MCP call logged)
│   │   │   └── index.ts
│   │   ├── tests/                       (mock legacy ERP server, fixture #5781982 etc.)
│   │   ├── package.json
│   │   ├── tsconfig.json
│   │   └── README.md
│   └── a1-legal-rag-mcp/                (NEW v2 pillar — separate from ERP MCP)
│       ├── src/
│       │   ├── ingestors/               (arlis, src_tax, src_customs, export_docs)
│       │   ├── normalizer/
│       │   ├── chunker/
│       │   ├── embedding/               (interface; pgvector + sqlite-vec fallback)
│       │   ├── citation/
│       │   ├── answer/
│       │   ├── mcp_server.ts
│       │   └── index.ts
│       ├── tests/                       (fixture legal documents; refusal-without-citations test)
│       ├── package.json
│       └── README.md
│
├── rag/                                 (NEW v2 pillar — corpus layer)
│   ├── ingestors/
│   │   ├── arlis/
│   │   ├── src_tax/
│   │   ├── src_customs/
│   │   ├── ministry_economy/
│   │   └── export_docs/
│   ├── schemas/                         (legal.document, legal.chunk, legal.answer_log)
│   └── fixtures/                        (small legal doc samples for tests)
│
├── packaging/                           (NEW v1 Phase 6 — on-prem bundle)
│   ├── systemd/
│   ├── nginx/
│   ├── caddy/
│   ├── backup/
│   ├── offline_bundle/
│   └── README.md
│
├── scripts/                             (NEW v1 Phase 6 — operator scripts)
│   ├── build.sh
│   ├── test.sh
│   ├── update_translations.sh
│   ├── import_armsoft_daily.sh
│   ├── backup.sh
│   └── restore_test.sh
│
├── tools/                               (existing — 60+ operator scripts)
│
├── tests/                               (existing + new cross-cutting)
│   ├── odoo/
│   ├── mcp/
│   ├── rag/
│   └── fixtures/
│
├── docs/                                (existing — 183 docs already; new additions below)
│   ├── a1-suite-by-odoo-plan-20260708.md       (v1 — superseded by this file)
│   ├── a1-suite-by-odoo-plan-20260709-v2.md    (THIS FILE — current)
│   ├── armenian-translation-audit.md           (NEW v2 — Phase 0 deliverable)
│   ├── oca-parity-matrix.md                   (NEW v2 — Phase 0 deliverable)
│   ├── mcp-discovery-spec-template.md         (NEW v2 — Phase 0 template, operator fills)
│   ├── arlis-coa-extraction-spec.md           (NEW v2 — Phase 0 deliverable)
│   ├── architecture.md                        (NEW v1 — overall)
│   ├── armenian_translation_plan.md           (NEW v1)
│   ├── armenian_coa.md                        (NEW v1, references v2 spec)
│   ├── armsoft_import_only_finance.md         (NEW v1, references existing module)
│   ├── legacy_erp_mcp.md                      (NEW v2)
│   ├── legal_rag_mcp.md                       (NEW v2)
│   ├── security.md                            (NEW v1)
│   └── deployment.md                          (NEW v1)
│
├── .env.example                         (revised — see §6)
├── docker-compose.yml                   (existing — Postgres 17 + Odoo 19)
├── Dockerfile                           (existing)
├── compose.prod.yaml                    (existing)
├── CHANGELOG.md                         (existing — add v2 entry)
└── README.md                            (existing, 95KB — rewrite as A1 Suite intro in v1 Phase 5)
```

---

## 4. Workstreams & phasing

Each phase ends with something the operator can run, screenshot, or audit. Total target: 14–18 weeks from approval to v1.0.

### Phase 0 — Planning & audit (you are here)

**Done when:**
- [ ] v2 plan signed off
- [ ] D1–D7 confirmed
- [ ] 4 Phase 0 deliverables produced:
  - `docs/armenian-translation-audit.md` ✅
  - `docs/oca-parity-matrix.md` ✅
  - `docs/mcp-discovery-spec-template.md` ✅
  - `docs/arlis-coa-extraction-spec.md` ✅
- [ ] Operator has filled `docs/mcp-discovery-legacy-erp-filled.md` (probe results from LAN)
- [ ] `feature/a1-suite-v2` branch cut from `main`

**ETA:** 1 week (mostly waiting for operator probe + approvals).

---

### Phase 1 — Brand layer (`a1_suite_brand`)

Self-contained Odoo add-on. Zero behavioral changes.

**What ships:**
- `custom-addons/a1_suite_brand/`
- A1 SVGs copied to `static/src/img/`
- `res.company` fields: `a1_logo`, `a1_brand_color_primary` (default `#1E3A3A`), `a1_brand_color_accent` (default `#6D28D9`), `a1_document_footer_text`
- View inheritance on `web.login`, `web.layout`, `account.move.form`, `web.favicon`
- SCSS `static/src/scss/a1_brand.scss`
- System parameters `web_debranding.icon_url` + company footer override
- 6 tests (login renders A1 mark, favicon served, brand color per-company, letterhead present, non-company paths unaffected, system-parameter defaults)

**ETA:** 3 days.

---

### Phase 2 — Translation infrastructure (`l10n_am_i18n`)

Make Armenian the default UI language.

**What ships:**
- `custom-addons/l10n_am_i18n/`
- `tools/i18n/pull_weblate.sh` — pulls Odoo + OCA `hy.po` to `vendor/translations/`
- `tools/i18n/coverage_report.py` — generates `docs/armenian-translation-coverage-latest.md`
- Translation pass on `l10n_am_oc` (priority 1) + `l10n_am_external_finance` (priority 2) + `l10n_am` chart labels (priority 3)
- Locale config: `hy_AM` locale registered; default `lang` per company
- CI gate: `msgfmt -c` on every `hy.po`
- 12 tests + coverage gate

**ETA:** 2 weeks.

---

### Phase 3 — OCA Tier-1 parity (~25 modules)

Per `docs/oca-parity-matrix.md` (revised down from v1's ~60).

**What ships:**
- `custom-addons/l10n_am_a1_third_party/` umbrella module
- `tools/oca/fetch_and_pin.sh` vendors each approved module at exact commit
- `docs/oca-tier1-manifest.md` lists repo + SHA + version + Armenian coverage %
- CI gate: per-OCA-module test must pass; no OCA module mutates `account.move` outside our import wizard
- 5 cross-OCA integration tests

**ETA:** 4 weeks.

---

### Phase 4 — Codify import-only contract (`l10n_am_external_finance_contract`)

Make the existing no-journal-posting rule unforgeable.

**What ships:**
- `custom-addons/l10n_am_external_finance_contract/`
- `res.company.a1_accounting_mode = Selection([('import_only', 'Import-Only (recommended)'), ('dual', 'Dual (CPA-approved override)')])` — default `import_only`
- Override `account.move.create()` and `account.move.write()` to raise `UserError` if `company.a1_accounting_mode == 'import_only'` and call originates outside `l10n_am_external_finance.*`
- Whitelist: only `account.move.line` rows with `_source = 'external_finance_import'`
- Override `account.journal.create()` to block manual creation in `import_only` mode
- Audit log: `l10n_am_external_finance_contract.audit` with caller, user, timestamp, attempted values
- Operator UI: `Accounting → Configuration → A1 Accounting Mode` shows current mode + last 50 blocked attempts
- 8 contract tests

**ETA:** 2 weeks.

---

### Phase 5 — ARLIS COA reference module (`l10n_am_arlis_coa_reference`)

Per `docs/arlis-coa-extraction-spec.md`. Reference + mapping layer; **does NOT replace** `l10n_am`.

**What ships:**
- `custom-addons/l10n_am_arlis_coa_reference/`
- Models: `a1.coa.source`, `a1.coa.version`, `a1.coa.account`, `a1.coa.mapping` (per spec §4.4)
- Curated CSV fixture from N 39-Ն
- Source metadata XML with SHA-256 of fetched ARLIS HTML
- `tools/coa/coverage.py` for coverage reports
- 8 tests (per spec §7)

**ETA:** 1.5 weeks.

---

### Phase 6 — Legacy ERP MCP (`a1-legacy-erp-mcp`)

NEW v2 pillar. Read-only discovery connector. Phase 1 = no destructive tools.

**What ships:**
- `mcp/a1-legacy-erp-mcp/` TypeScript MCP server
- `src/adapters/`: ApiAdapter, DatabaseAdapter, ExportFileAdapter, HttpFormAdapter, BrowserAdapter (priority-ordered; only the highest-feasible path is implemented)
- `src/tools/`: `legacy.health_check`, `legacy.login_check`, `legacy.discover_current_screen`, `legacy.get_record_by_fragment`, `legacy.search_partner`, `legacy.get_partner`, `legacy.search_product`, `legacy.get_product`, `legacy.get_stock_balance`, `legacy.get_sales_orders`, `legacy.get_shipments`, `legacy.get_invoices_readonly`, `legacy.export_table`, `legacy.delta_since`, `legacy.map_preview`
- Stdio + HTTP transports (HTTP bound to 127.0.0.1)
- `src/audit.ts` — every MCP call logged
- Mock legacy ERP server for tests
- `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` feature flag
- Tests: config loads, missing password fails safely, health check against mock, login check never logs password, fragment lookup with `#5781982`, audit log records calls, destructive calls absent
- WireGuard/Tailscale private tunnel for production LAN deployment

**ETA:** 4 weeks (most time on adapter discovery + real-LAN probe).

**Phase 6.5 (later)**: bidirectional sync to Odoo — only after Phase 1 read-only is stable AND operator signs off.

---

### Phase 7 — Legal RAG MCP (`a1-legal-rag-mcp`)

NEW v2 pillar. **Separate** from ERP MCP. Disclaimer-bounded answer engine.

**What ships:**
- `mcp/a1-legal-rag-mcp/` TypeScript MCP server
- `src/ingestors/`: arlis, src_tax, src_customs, ministry_economy, food_safety_export, national_single_window
- `src/normalizer/`, `src/chunker/`, `src/embedding/` (pgvector + sqlite-vec fallback)
- `rag/schemas/legal.{document,chunk,source,ingestion_run,answer_log}.json`
- `src/mcp_server.ts` exposes: `legal.search`, `legal.answer`, `legal.get_act`, `legal.compare_versions`, `legal.check_export_requirements`, `legal.list_sources`, `legal.refresh_source`, `legal.validate_citations`
- Answer shape: short conclusion + normative basis + practical checklist + risks + sources + "not legal advice" disclaimer
- Citation validator: every answer must reference a real document in `legal.document`
- Sources first batch: ARLIS, SRC tax, SRC customs, Ministry of Economy, Food Safety Inspection Body, National Single Window
- Tests: fixture ingestion, refusal without citations, citation validation, expired-act warning, disclaimer presence

**ETA:** 4 weeks.

---

### Phase 8 — Documentation, CI, on-prem packaging, brand

This is v1 Phase 5+6 condensed.

**What ships:**
- Top-level `README.md` rewritten as "A1 Suite by Odoo"
- `A1_SUITE_OPERATIONS.md` — operator quickstart
- `A1_SUITE_ADMIN_GUIDE.md` — CFO/CEO facing
- `tools/ci.sh` extended with translation coverage gate + OCA tier-1 smoke + contract audit gate + MCP smoke + RAG citation validation
- `tools/release.sh` extended to bundle vendored translations + OCA + brand
- `tools/a1-onpremise-bundle.sh` — single installer tarball with `install.sh`, `.env.example`, Caddy, Docker, checksums
- Backup/restore scripts (`tools/backup.sh`, `tools/restore.sh`)
- Production compose identical pattern as today, new image tag `odoo-arm:a1-vX.Y`

**ETA:** 2 weeks.

---

### Phase 9 — Production readiness, CPA/SRC review, v1.0 release

Mirrors v1 Phase 7 with one addition: **first MCP-driven data ingestion from a real Armenian accounting system**.

**What ships:**
- CPA chart signoff packet (`l10n_am` chart + ARLIS mappings)
- SRC e-invoice + taxservice.am connector contract review
- All `l10n_am_oc` checklist items closed
- First real TB/GL import from real Armenian accounting system (closes the "still no real data" gap)
- Final `l10n_am_external_finance` reporting readiness gate flipped to `passing`
- MCP reads from real legacy ERP at least once (operator-supervised)
- Legal RAG answers at least 5 operator test questions
- v1.0.0-a1 tagged, Docker image pushed, on-prem bundle downloadable

**ETA:** 6–8 weeks (mostly blocked on CPA + SRC + first customer pilot).

---

## 5. Total timeline & milestones

| Phase | Weeks | Milestone | Owner |
|---|---|---|---|
| 0 — Audit & approval | 1 | 4 deliverables produced, v2 plan signed off, MCP probe template filled | Sam + Mavis |
| 1 — Brand | 0.6 | Login shows A1 mark + "by Odoo" | Mavis |
| 2 — Translation | 2 | UI defaults to Armenian, ≥80% translated | Mavis + Sam |
| 3 — OCA Tier-1 | 4 | ~25 OCA modules vendored, pinned, tested | Mavis |
| 4 — Import-only contract | 2 | Runtime-enforced, audit-logged | Mavis |
| 5 — ARLIS COA reference | 1.5 | Reference chart + mapping installed | Mavis |
| 6 — Legacy ERP MCP | 4 | Phase 1 read-only connector working against mock + real LAN | Mavis + Sam (LAN probe) |
| 7 — Legal RAG MCP | 4 | Citations enforced, 6 sources indexed | Mavis |
| 8 — Docs + packaging | 2 | One-shot on-prem installer | Mavis |
| 9 — Production | 8 | First customer live, v1.0.0-a1 tagged | Sam + CPA + SRC |

**Total: ~29 weeks** from approval to v1.0 release, **excluding** CPA/SRC turnaround (the real unknown).

---

## 6. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| CPA/SRC signoff is slow | High | Blocks v1.0 | Start CPA/SRC engagement in parallel with Phase 1, not after |
| SPAYKACRM has no API and no export, only UI | High | Phase 6 stalls on adapter design | Fall back to Priority 5 (Playwright); flag and accept |
| ARLIS HTML structure changes | Low | Extraction script breaks | Curated fixture; one-time manual extraction; no live scrape |
| OCA Tier-1 module breaks on Odoo 19 patch | Medium | CI breaks | Pin to exact commits; monthly rebase job; gate at promotion |
| Armenian `.po` coverage < 80% for some core modules | Medium | Ugly UI gaps | Crowdsource via Weblate; fallback to English; document per module |
| `account.move.create()` override breaks some OCA module | Low | Functional regression | Integration test runs all OCA Tier-1 after contract enforcement |
| Brand colors clash with Odoo's default theme | Low | Visual regression | SCSS variables injected at top of cascade; test dark/light |
| Docker image bloat from vendored OCA + translations | Low | Slow upgrades | Multi-stage build; final image < 1.5 GB target |
| MCP over HTTP leaks credentials | Medium | Security breach | HTTP only on 127.0.0.1 in dev; private tunnel (WireGuard) in prod |
| Legacy ERP password leaks again | Low | Same as v1 incident | Service account with new password, .env only, never in chat |
| Legal RAG cites outdated/repealed law | Medium | Wrong answer | Per-document `status` field + freshness check on every answer |
| MCP discovery probe accidentally writes to legacy ERP | Low | Production data corruption | Probe is manual read-only; no automation; operator attestation required |

---

## 7. Environment variables (revised)

```env
# .env.example
ODOO_URL=http://127.0.0.1:8069
ODOO_DB=a1suite
ODOO_API_KEY=change_me
ODOO_USER=admin@example.local

# Legacy ERP — local LAN only. Password rotated, never commit.
LEGACY_ERP_URL=http://172.16.10.111/SPAYKACRM/main.aspx
LEGACY_ERP_USER=a1mcp_ro
LEGACY_ERP_PASSWORD=change_me_do_not_commit

# Legal RAG — separate from ERP MCP
A1_LEGAL_RAG_DB_URL=postgresql://a1:a1@localhost:5432/a1_legal_rag
A1_VECTOR_BACKEND=pgvector
A1_MCP_BIND_HOST=127.0.0.1
A1_MCP_LEGACY_PORT=7411
A1_MCP_LEGAL_PORT=7412

# Feature flags — all default false in production
LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false
LEGAL_RAG_LIVE_SUBMIT_ENABLED=false
```

**Never print LEGACY_ERP_PASSWORD in logs. Never commit .env.**

---

## 8. Decision request

Before we start, please confirm or adjust:

1. **D1 — Brand posture:** "A1 Suite by Odoo" with co-branding, Odoo name preserved in technical surfaces. OK?
2. **D2 — OCA scope:** Tier 1 only (~25 modules, revised down). OK?
3. **D3 — Translation strategy:** Weblate-first (Aug 2025 migration), build our own for `l10n_am_*`. OK?
4. **D4 — Import-only contract:** Codify as runtime-enforced module. OK?
5. **D5 — Release channel:** Single repo, vendored OCA, Docker image `odoo-arm:a1-vX.Y`. OK?
6. **D6 — MCP directory layout:** `mcp/a1-legacy-erp-mcp/` and `mcp/a1-legal-rag-mcp/` at repo root, NOT under `custom-addons/`. OK?
7. **D7 — Legacy ERP MCP phase 1:** read-only discovery only, no destructive tools, operator probe first. OK?

Reply with **"go"** to proceed as drafted, or call out any decisions you want changed.

---

## 9. What this plan is NOT

Out of scope for v1.0:
- Mobile native app (web is mobile-responsive)
- POS fiscalization (Armenian fiscal printer integration; gated in `l10n_am_oc`)
- HR payroll (`hr-payroll` is a separate workstream)
- AI / RAG production activation (`l10n_am_ai` exists; activation blocked on CPA + RAG source approvals)
- HayHashvapah / taxservice.am live submission (gated in code)
- Multi-tenant SaaS
- OCA Tier 2 / Tier 3
- Bidirectional sync to legacy ERP (only read-only phase 1)

---

## 10. References

- v1 plan (superseded): `docs/a1-suite-by-odoo-plan-20260708.md`
- Council transcript: `council/council-transcript-20260707-202144.md`
- Phase 0 deliverables:
  - `docs/armenian-translation-audit.md`
  - `docs/oca-parity-matrix.md`
  - `docs/mcp-discovery-spec-template.md`
  - `docs/arlis-coa-extraction-spec.md`
- Existing modules: `custom-addons/l10n_am*` (v0.2.x)
- Existing tooling: `tools/ci.sh`, `tools/smoke.sh`, `tools/release.sh`, `tools/patch_view_init.py`
- Existing CHANGELOG: `CHANGELOG.md`

---

*Prepared by Mavis for Samvel Stepanyan, CFO.*
*Supersedes v1 (2026-07-08). All v1 phases still inform the work but are reorganized under the v2 layout and v2 timeline.*