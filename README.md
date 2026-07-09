# A1 Suite by Odoo

> Reporting, dashboards, and analysis on top of your Armenian accounting system.
> Built on Odoo Community 19.0. Co-branded with Odoo S.A.

---

## What is A1 Suite by Odoo?

**A1 Suite by Odoo** is an Armenian-language reporting, dashboarding, and
analysis layer that sits on top of an existing Armenian accounting system
(Armenian Software, Armsoft, 1C, or any system that can export CSV). It is
**not** a replacement for your accounting software — your CPA-signed chart
of accounts and journal postings stay where they are. A1 Suite reads the
daily Trial Balance and General Ledger, then gives you the dashboards, TB
review, P&L, Balance Sheet, ratio analysis, and trend reporting that the
underlying system doesn't surface natively.

The product is delivered as a co-branded bundle: **A1 Suite** is the
customer-facing brand, **Odoo Community** is the technical substrate. This
preserves Odoo's LGPL-3 license and GPL compliance while letting the
operator own the customer-facing surface.

---

## What's in v0.2.x (today)

Nine Odoo modules, **141 tests** green, all under `custom-addons/l10n_am_*`:

| Module | Version | Role |
|---|---|---|
| `l10n_am` | 0.2.6 | Armenian chart of accounts (CPA-pending), taxes, fiscal positions |
| `l10n_am_external_finance` | 0.46.3 | Read-only TB/GL import from Armenian accounting systems |
| `l10n_am_ai` | 0.9.2 | Multi-provider AI copilot facade (provider-approved only) |
| `l10n_am_bank_import` | 0.1.1 | CAMT.052 / MT940 / Armenian CSV bank statement import |
| `l10n_am_tax` | 0.1.1 | VAT / profit / withholding declaration PDFs (DRAFT) |
| `l10n_am_einvoice` | 0.1.16 | UBL 2.1 e-invoice generator (DRAFT) |
| `l10n_am_release` | 0.1.0 | Release manifest + per-module health rollup |
| `l10n_am_demo` | 0.1.0 | End-to-end cross-module demo runner |
| `l10n_am_oc` | 0.40.9 | Operator checklist tracker (CPA/SRC action items) |

The posture today is **import-only accounting**: A1 Suite ingests TB/GL data,
but does not post journal entries. This is enforced by convention + tests
on the import lane; Phase 4 of the v2 plan converts it to a runtime
contract.

---

## What's planned for v1.0

Per the master plan (`docs/a1-suite-by-odoo-plan-20260709-v2.md`), v1.0 is
the operator-ready release with CPA + SRC signoff, two new MCP pillars
(Local Legacy ERP connector + Legal RAG), brand layer, Armenian
translation, and OCA Tier-1 parity.

| Phase | What | ETA |
|---|---|---|
| 1 — Brand layer | `a1_suite_brand` add-on, A1 logo + colors, "by Odoo" co-mark | 3 days |
| 2 — Translation | Armenian UI default (Weblate-first), ≥80% coverage | 2 weeks |
| 3 — OCA Tier-1 | ~25 OCA modules vendored at pinned commits | 4 weeks |
| 4 — Import-only contract | Runtime-enforced no-posting rule + audit log | 2 weeks |
| 5 — ARLIS COA reference | Reference chart + mapping layer (N 39-Ն) | 1.5 weeks |
| 6 — Legacy ERP MCP | Read-only connector to SPAYKACRM (phase 1) | 4 weeks |
| 7 — Legal RAG MCP | Citation-bounded legal answer engine | 4 weeks |
| 8 — Docs + packaging | Top-level README + operator + admin guides, on-prem bundle | 2 weeks |
| 9 — Production readiness | CPA/SRC review, first customer live, v1.0.0-a1 tag | 6–8 weeks |

Total: ~29 weeks from approval to v1.0 release (excluding CPA/SRC turnaround).

---

## Quickstart

```bash
# 1. Clone (shallow — Odoo source is ~1.3 GB)
git clone <repo> a1-suite
cd a1-suite

# 2. Bring up the dev stack (Postgres 17 + Odoo 19.0)
docker compose up -d

# 3. Open Odoo
open http://127.0.0.1:8069
# default admin password: admin (set in compose.yaml)

# 4. Install the 9 l10n_am_* modules
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -i l10n_am,l10n_am_external_finance,l10n_am_ai,l10n_am_bank_import,\
l10n_am_tax,l10n_am_einvoice,l10n_am_release,l10n_am_demo,l10n_am_oc \
    --stop-after-init --no-http
```

After step 4, log in and verify all 9 modules appear as installed under
**Settings → Apps → Apps**.

For production deployment, see [`docs/deployment.md`](docs/deployment.md).

---

## Module manifest

| Module | Depends | License | Status |
|---|---|---|---|
| `l10n_am` | `account` | LGPL-3 | DRAFT (CPA-pending) |
| `l10n_am_external_finance` | `l10n_am`, `account` | LGPL-3 | Stable |
| `l10n_am_ai` | `l10n_am` | LGPL-3 | DRAFT (provider-approved only) |
| `l10n_am_bank_import` | `l10n_am`, `account` | LGPL-3 | Stable |
| `l10n_am_tax` | `l10n_am`, `account` | LGPL-3 | DRAFT (CPA review pending) |
| `l10n_am_einvoice` | `l10n_am`, `account` | LGPL-3 | DRAFT (SRC spec pending) |
| `l10n_am_release` | `l10n_am` | LGPL-3 | Stable |
| `l10n_am_demo` | `l10n_am_*` | LGPL-3 | Stable |
| `l10n_am_oc` | `l10n_am` | LGPL-3 | Stable |

All modules are licensed under **LGPL-3** (same as Odoo Community).

---

## Documentation index

| Doc | Audience | Purpose |
|---|---|---|
| `README.md` (this file) | Everyone | Project intro + quickstart |
| [`A1_SUITE_OPERATIONS.md`](A1_SUITE_OPERATIONS.md) | Operators / DevOps | Day-to-day operations, troubleshooting |
| [`A1_SUITE_ADMIN_GUIDE.md`](A1_SUITE_ADMIN_GUIDE.md) | CFO / CEO | Daily/monthly workflow, CPA interaction |
| [`docs/deployment.md`](docs/deployment.md) | DevOps | On-prem install, Caddy, secrets, backups |
| [`docs/security.md`](docs/security.md) | Security review | Threat model, audit logs, password rotation |
| [`docs/armenian_coa.md`](docs/armenian_coa.md) | CFO / CPA | ARLIS N 39-Ն reference + mapping layer |
| [`docs/armsoft_import_only_finance.md`](docs/armsoft_import_only_finance.md) | Operator | Daily TB/GL import workflow |
| [`docs/legacy_erp_mcp.md`](docs/legacy_erp_mcp.md) | DevOps / Security | Local MCP connector to legacy ERP |
| [`docs/legal_rag_mcp.md`](docs/legal_rag_mcp.md) | Legal review | Citation-bounded legal answer engine |
| [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md) | Project owner | Master plan v2 (authoritative) |
| [`docs/arlis-coa-extraction-spec.md`](docs/arlis-coa-extraction-spec.md) | Developer | ARLIS N 39-Ն extraction spec |
| [`docs/oca-parity-matrix.md`](docs/oca-parity-matrix.md) | Developer | OCA Tier-1 scope decision |
| [`docs/armenian-translation-audit.md`](docs/armenian-translation-audit.md) | Developer | Translation strategy + Weblate plan |
| `custom-addons/<module>/README.md` | Developer | Per-module "what it does" + tests + DRAFT markers |
| `custom-addons/REVIEW.md` | Security review | Cross-module AI-first engineering review |
| `CHANGELOG.md` | Everyone | Per-module versions + test counts |

---

## Architecture (high level)

```text
┌──────────────────────────────────────────────────────────────────────┐
│  Operator browser                                                    │
│      │                                                               │
│      ▼  HTTPS (Caddy)                                                │
│  ┌──────────────────────┐     ┌──────────────────────────────────┐   │
│  │ Odoo Community 19.0  │     │   MCP servers (Phase 6 + 7)      │   │
│  │  + 9 l10n_am_* mods  │     │   ┌──────────────────────────┐   │   │
│  │  ┌────────────────┐  │     │   │ a1-legacy-erp-mcp        │   │   │
│  │  │ brand layer    │  │     │   │  (read-only connector)   │   │   │
│  │  │ (v1.0 only)    │  │     │   └──────────────────────────┘   │   │
│  │  └────────────────┘  │     │   ┌──────────────────────────┐   │   │
│  │  ┌────────────────┐  │     │   │ a1-legal-rag-mcp         │   │   │
│  │  │ TB/GL importer │◀─┼─────┼───┤  (legal answer engine)   │   │   │
│  │  │ (read-only)    │  │     │   └──────────────────────────┘   │   │
│  │  └────────────────┘  │     └──────────────────────────────────┘   │
│  └──────────┬───────────┘                                             │
│             │                                                        │
│             ▼                                                        │
│  ┌──────────────────────┐                                             │
│  │ Postgres 17          │                                             │
│  │  (a1suite db)        │                                             │
│  └──────────────────────┘                                             │
└──────────────────────────────────────────────────────────────────────┘
            ▲                                       ▲
            │ daily TB/GL CSV                       │ read-only via private tunnel
            │                                       │
   ┌────────┴────────┐                    ┌─────────┴────────┐
   │ Armenian        │                    │ Legacy ERP       │
   │ accounting      │                    │ (SPAYKACRM)      │
   │ (Armsoft, 1C…)  │                    │ 172.16.10.111    │
   └─────────────────┘                    └──────────────────┘
```

The accounting system stays the source of truth for journal postings. A1
Suite reads daily TB/GL and rebuilds dashboards without ever posting back.
See [`docs/armenian_coa.md`](docs/armenian_coa.md) and
[`docs/armsoft_import_only_finance.md`](docs/armsoft_import_only_finance.md)
for the data flow in detail.

---

## License

A1 Suite by Odoo is distributed under the **GNU Lesser General Public
License v3.0 (LGPL-3)** — the same license as Odoo Community.

- The 9 `l10n_am_*` Odoo modules are licensed under **LGPL-3**, as
  required by Odoo's contributor agreement.
- The new `a1_suite_brand` layer (Phase 1) is also **LGPL-3** to keep the
  bundle GPL-clean.
- Future OCA Tier-1 modules shipped in the on-prem bundle are licensed
  under **AGPL-3** by their respective OCA authors; they are documented
  as separate components in the bundle manifest, not bundled into the
  A1 Suite codebase.
- TypeScript MCP servers (`mcp/a1-legacy-erp-mcp/`, `mcp/a1-legal-rag-mcp/`)
  will ship under **Apache-2.0** because they are not Odoo addons and do
  not link Odoo GPL code.

See [`LICENSE`](LICENSE) for the full text. SPDX-License-Identifier:
`LGPL-3.0-or-later`.

---

## Brand attribution

> **"Odoo" is a registered trademark of Odoo S.A.**
> A1 Suite by Odoo is an independent product built on Odoo Community
> (LGPL-3) and OCA Community modules (AGPL-3). A1 Suite is not affiliated
> with, endorsed by, or sponsored by Odoo S.A. The "by Odoo" co-mark is
> used under the Odoo Community trademark policy for non-de-branded
> derivative works.

A1 Suite does **not** de-brand Odoo. The Odoo system name is preserved in
all technical surfaces (HTTP server header, login footer, copyright
string, About dialog). The A1 mark is layered on top via
`a1_suite_brand` for customer-facing surfaces only (login screen,
letterhead, dashboard header).

---

## Where to read more

- For day-to-day operations: [`A1_SUITE_OPERATIONS.md`](A1_SUITE_OPERATIONS.md)
- For CFO/CEO workflow: [`A1_SUITE_ADMIN_GUIDE.md`](A1_SUITE_ADMIN_GUIDE.md)
- For the full project plan: [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md)
- For per-module details: `custom-addons/<module>/README.md`
- For the cross-module safety review: [`custom-addons/REVIEW.md`](custom-addons/REVIEW.md)