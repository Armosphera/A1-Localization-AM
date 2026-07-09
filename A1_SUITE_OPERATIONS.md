# A1 Suite by Odoo — Operations Runbook

> **Audience:** Operators and DevOps staff running A1 Suite by Odoo in
> development or on a production server.
> **Replaces:** the older `OPERATIONS.md`. If you landed here from a
> search, that file is deprecated — use this one.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).

This runbook is the single entry point for someone picking up the
project. It covers dev quickstart, the operator scripts, per-module
workflows, the MCP/RAG pillars, troubleshooting, and backup/restore.

For per-module "what it does" + tests + DRAFT markers, see each module's
`README.md` under `custom-addons/<module>/`. For the project's safety
story, see [`custom-addons/REVIEW.md`](custom-addons/REVIEW.md). For the
CFO-facing workflow, see [`A1_SUITE_ADMIN_GUIDE.md`](A1_SUITE_ADMIN_GUIDE.md).

---

## 1. Project layout

```text
Odoo Arm/
├── upstream/odoo/                  # Odoo 19.0 community source (shallow clone, gitignored)
├── custom-addons/                  # the 9 l10n_am_* modules
│   ├── l10n_am/                    # chart + taxes + fiscal positions (DRAFT, CPA-pending)
│   ├── l10n_am_external_finance/   # TB/GL importer (read-only)
│   ├── l10n_am_ai/                 # provider facade + Armenian LLM candidates
│   ├── l10n_am_bank_import/        # CAMT.052 / MT940 / Armenian CSV
│   ├── l10n_am_tax/                # VAT / profit / withholding PDFs (DRAFT)
│   ├── l10n_am_einvoice/           # UBL 2.1 generator (DRAFT)
│   ├── l10n_am_release/            # release manifest + health rollup
│   ├── l10n_am_demo/               # end-to-end cross-module demo
│   └── l10n_am_oc/                 # operator checklist tracker
├── mcp/                            # NEW v2 pillar (Phase 6 + 7) — TypeScript MCP servers
│   ├── a1-legacy-erp-mcp/          # read-only connector to SPAYKACRM (Phase 6)
│   └── a1-legal-rag-mcp/           # legal answer engine (Phase 7)
├── rag/                            # NEW v2 pillar — corpus layer for legal RAG
├── tools/
│   ├── ci.sh                       # full build-and-test pipeline (Phases A–H)
│   ├── smoke.sh                    # post-upgrade verify
│   ├── release.sh                  # release automation
│   ├── deploy.sh                   # production deploy via compose.prod.yaml
│   └── odoo_armenia_sync_check.py  # repo-vs-disk sync check
├── docs/                           # 190+ documents including master plan v2
├── compose.yaml                    # Postgres 17 + Odoo 19.0 dev stack
├── compose.prod.yaml               # production compose with Caddy + secrets
├── Dockerfile                      # custom Odoo image with all 9 modules baked in
├── CHANGELOG.md                    # per-module versions + test counts
├── REVIEW.md                       # cross-module safety review
├── README.md                       # workspace overview (A1 Suite by Odoo intro)
└── A1_SUITE_OPERATIONS.md          # this file
```

---

## 2. Quickstart (one-shot dev setup)

Assumes macOS 14+ or Linux with Docker. Tested on Docker Desktop.

```bash
# 1. Clone (shallow — Odoo source is ~1.3 GB)
git clone <repo> a1-suite
cd a1-suite

# 2. Bring up the dev stack
docker compose up -d

# 3. Verify Odoo is responsive
open http://127.0.0.1:8069
# default admin password: admin (set in compose.yaml)

# 4. Install the 9 l10n_am_* modules
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -i l10n_am,l10n_am_external_finance,l10n_am_ai,l10n_am_bank_import,\
l10n_am_tax,l10n_am_einvoice,l10n_am_release,l10n_am_demo,l10n_am_oc \
    --stop-after-init --no-http
```

After step 4, log in and verify "Armenia - Accounting", "External Finance",
"AI Copilot", "Bank Statements", "Tax Returns", "E-Invoice",
"Release & Health", "Demo", and "Operator Checklist" all appear under
**Settings → Apps → Apps** as installed.

For production deployment, jump to [`docs/deployment.md`](docs/deployment.md).

---

## 3. The three operator scripts

### 3.1 `tools/ci.sh` — full CI pipeline

```
boot compose stack
  → cross-module upgrade of all 9 l10n_am_* modules   (Phase A)
  → per-module tests (--test-tags=/<module>)          (Phase B)
  → cross-module integration tests                   (Phase C)
  → full cross-module smoke                          (Phase D)
  → MCP smoke (Phase H — added v2)
  → Legal RAG smoke (Phase H — added v2)
```

Use for full CI / pre-merge validation. Exit codes map to failure stages
(0 = pass, 1–7 = fail).

```bash
tools/ci.sh                  # full pipeline
tools/ci.sh --module X       # one module only
tools/ci.sh --skip-smoke     # no full smoke
```

**Phase H** is new in v2 and is conditional: it only runs `npm install`
and `npm test` if the corresponding `mcp/` directory exists. This means
the pipeline is forward-compatible — it passes today (no `mcp/` yet) and
will pass tomorrow (Phase 6 + 7 land) without anyone touching this file.

### 3.2 `tools/smoke.sh` — post-upgrade verify

```
pre-release smoke only
  → if --module X, only that module
  → if --quick, just one module
  → otherwise, full cross-module smoke
```

Use for the operator's "I just upgraded; is everything still green?"
check. Fast, no per-module detail.

```bash
tools/smoke.sh                 # full cross-module smoke
tools/smoke.sh --module X      # one module
tools/smoke.sh --quick         # upgrade + 1 module
```

### 3.3 `tools/release.sh` — release automation

```
working tree clean check
  → pre-release smoke (the cross-module upgrade + tests)
  → read latest l10n_am.release snapshot record
  → optional git tag
```

Use for cutting a real version. The Odoo step reads the most recent
release record so the operator can confirm "yes, this is the snapshot I
want to release" before tagging.

```bash
tools/release.sh                  # dry-run preview
tools/release.sh --tag            # also create git tag
tools/release.sh --version v0.2.0 # explicit version
```

---

## 4. Per-module workflows

Each module ships a `README.md` under `custom-addons/<module>/` with full
details. The summary below is the cheat sheet for daily operations.

### 4.1 `l10n_am` — Armenia chart of accounts

**What it does:** Numbered Armenian chart of accounts (9 classes per ARLIS
N 39-Ն reference), tax records, fiscal positions, account grouping.

**When to use:** Once at install. The chart is CPA-pending — do not edit
account codes without CPA signoff.

**Common gotchas:**
- Account codes are 4-digit numbers; codes 0000–0999 are reserved for
  system accounts.
- Editing a code in the UI is reversible only via `l10n_am.oc.checklist`
  action item + CPA confirmation log.

### 4.2 `l10n_am_external_finance` — TB/GL importer

**What it does:** Read-only Trial Balance and General Ledger import from
external Armenian accounting systems (Armenian Software, Armsoft, 1C,
or any CSV emitter). The source of truth stays in the originating system;
A1 reads the CSVs and rebuilds dashboards.

**When to use:** Daily, after the accounting system closes the day.

**Common gotchas:**
- The TB and GL CSVs must be exported from the same period — they are
  paired by a `period_key` field.
- The header preflight wizard refuses to import if the source-system
  header doesn't match a known adapter profile. Run the wizard, see the
  diff, then either fix the export template or extend the adapter.
- See [`docs/armsoft_import_only_finance.md`](docs/armsoft_import_only_finance.md)
  for the daily import workflow and the import-only contract.

### 4.3 `l10n_am_ai` — AI copilot facade

**What it does:** Provider facade for Armenian accounting/tax assistance
via RAG. The provider refuses to call any backend with
`model_calls_allowed=False` or `network_allowed=False`. Default seed
backends are placeholders.

**When to use:** Only after a backend candidate is explicitly approved by
the operator.

**Common gotchas:**
- First call returns `blocked_by_policy` — expected. Mark the backend
  candidate `approved` + `model_calls_allowed=True` to enable.
- Responses carry source references. If a response lacks a source, treat
  it as policy-blocked, not as a model failure.

### 4.4 `l10n_am_bank_import` — bank statement import

**What it does:** Read-only CAMT.052 (XML), MT940 (text), and Armenian
CSV bank statement import. The CAMT.052 parser is XXE-safe.

**When to use:** Whenever the bank delivers a new statement file.

**Common gotchas:**
- `account.move` is **never** mutated by this module. Statements land in
  `l10n_am.bank.statement` only — review, then explicitly post if your
  workflow requires it (most A1 Suite installations do not post from
  bank imports).
- CAMT.052 parser uses `defusedxml` if available; stdlib fallback
  explicitly forbids DTD + external entities.

### 4.5 `l10n_am_tax` — VAT / profit / withholding PDFs

**What it does:** Audit-only tax return PDF generator for VAT (20%),
profit (18%), and employee withholding (21.4%).

**When to use:** Monthly / quarterly, for internal review only.

**Common gotchas:**
- **DRAFT rates.** Verify against the current Armenian Tax Code before
  filing. The PDFs carry a "DRAFT — NOT FOR FILING" watermark on every
  page until state = `reviewed`, and the watermark stays even after review.
- This module **does not submit to taxservice.am**. Submission is out of
  scope until SRC liaison approves.

### 4.6 `l10n_am_einvoice` — UBL 2.1 generator

**What it does:** Generates UBL 2.1 XML for posted customer invoices.
Does **not** sign, contact SRC, or upload.

**When to use:** When a posted invoice needs to be sent via your
commercial e-invoice service provider.

**Common gotchas:**
- The generator only accepts posted moves (`state=posted`). Drafts
  raise `UserError`.
- Operators sign externally (qualified e-Signature from a commercial CA)
  and upload through their chosen service provider.

### 4.7 `l10n_am_release` — release manifest

**What it does:** Records per-module version manifest, file counts, test
counts, and project health rollup.

**When to use:** Before each release (see `tools/release.sh`).

### 4.8 `l10n_am_demo` — end-to-end demo

**What it does:** Bundled sample Armenian data + a 6-step cross-module
demo runner.

**When to use:** After install to verify the whole stack works end-to-end
without needing real data.

### 4.9 `l10n_am_oc` — operator checklist

**What it does:** Runtime tracker for CPA/SRC action items across the
project. Each item has owner, status, due date, and verification command.

**When to use:** Anytime — the dashboard under **Accounting → A1
Operator Checklist** is the operator's primary action item view.

---

## 5. Translation workflow

A1 Suite uses **Weblate-first** for translations (per master plan v2
Decision D3 — Odoo translations moved from `translations.odoo.com` to
Weblate in August 2025).

### 5.1 Add a new string

1. Find the source string in the appropriate `.py`, `.xml`, or
   `.js` file under `custom-addons/<module>/`.
2. Wrap it in Odoo's standard translation marker:
   - Python: `_("Your string")` (make sure `from odoo import _` is imported).
   - XML: `<span t-translation="off">literal</span>` or use the
     `t-field` attribute with a translated field.
3. Run `tools/i18n/update_pot.sh <module>` to refresh the `.pot` template
   (Track 1 ships this script).
4. Commit the new `.pot`.

### 5.2 Pull Armenian translations

```bash
tools/i18n/pull_weblate.sh                    # pull all hy.po files
tools/i18n/pull_weblate.sh l10n_am_external_finance   # one module
```

The script fetches:
- Odoo Community `hy.po` per module/version from the Weblate mirror at
  `translations.odoo.com/<repo>/19.0/<module>/hy.po`.
- OCA `hy.po` per vendored module from each OCA repo's Weblate page.
- Our own hand-built `custom-addons/l10n_am*/i18n/hy.po` (committed to
  the repo, not pulled).

Output lands in `vendor/translations/<source>/<version>/<module>/hy.po`.

### 5.3 Update `custom-addons/l10n_am*/i18n/hy.po`

> **Note:** the v0.2.x repo has a placeholder file at
> `custom-addons/l10n_am/i18n/am.po` (wrong filename; should be `hy.po`).
> Phase 2 of the master plan renames it and adds real Armenian
> translations.

Until Phase 2 lands, do this manually:
1. Open `custom-addons/<module>/i18n/hy.po` in POEdit (or any `.po`
   editor).
2. Translate missing `msgstr` entries.
3. Save. CI runs `msgfmt -c` on every `hy.po` — a syntax error fails the
   build.

---

## 6. ARLIS COA workflow

The ARLIS N 39-Ն reference chart ships as a separate module
(`l10n_am_arlis_coa_reference`, Phase 5) and is **reference-only**. The
authoritative chart for your installation is the operator's CPA-approved
`l10n_am` chart.

### 6.1 CPA approval flow

1. CPA reviews `custom-addons/l10n_am/data/account.account.template.csv`
   against your operating reality.
2. CPA returns signed approval with any deviations.
3. Operator edits the CSV (or opens the chart in Odoo and edits directly
   — both routes are supported).
4. Operator opens `Accounting → Configuration → A1 Operator Checklist`
   and creates a new action item "CPA chart signoff" with the approval
   date + reviewer name.

### 6.2 ARLIS mapping updates

When ARLIS publishes a new chart version:
1. Update the curated CSV fixture in
   `custom-addons/l10n_am_arlis_coa_reference/data/` (Phase 5 module).
2. Record the new SHA-256 in the source metadata XML.
3. Run `tools/coa/coverage.py` to regenerate
   `docs/armenian-coa-coverage-latest.md`.
4. Open a PR; CI re-runs the coverage gate.

---

## 7. MCP operational notes

The two MCP servers (`mcp/a1-legacy-erp-mcp/` and
`mcp/a1-legal-rag-mcp/`) are NEW v2 pillars and live under `mcp/` at
repo root, NOT under `custom-addons/`. They are TypeScript, not Odoo
modules.

### 7.1 When to enable browser automation

**Default: `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false`.**

Browser automation (Priority 5 adapter via Playwright) is only enabled
when:
1. All higher-priority adapters (API, DB, export, HTTP form) have been
   proven unworkable against the target legacy ERP.
2. The operator has reviewed and signed off on the LAN probe results.
3. The audit log retention is configured to capture every browser action.

To enable:

```bash
# 1. Edit .env (never commit)
echo "LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=true" >> .env

# 2. Restart the legacy MCP
docker compose restart a1-legacy-erp-mcp

# 3. Confirm the audit log is wired
tail -f logs/legacy-erp-mcp/audit.log
```

### 7.2 Reading the MCP audit log

Every MCP call is logged with caller, user, timestamp, tool, args (with
secrets redacted), response shape, and duration. The log is JSON Lines
under `logs/legacy-erp-mcp/audit.log` and `logs/legal-rag-mcp/audit.log`.

```bash
# Recent activity
tail -n 50 logs/legacy-erp-mcp/audit.log | jq .

# All calls in the last hour
find logs/ -name 'audit.log' -mmin -60 -exec cat {} + | jq -c '{ts, tool, user}'
```

---

## 8. Legal RAG operational notes

### 8.1 Add a fixture

1. Drop the source PDF or HTML into
   `rag/fixtures/<source>/<document-slug>.pdf`.
2. Update `rag/fixtures/<source>/manifest.json` with metadata
   (title, source URL, publication date, status).
3. Run the local ingestor:
   ```bash
   cd mcp/a1-legal-rag-mcp
   npm run ingest:fixture -- --source arlis --path ../../rag/fixtures/arlis/<slug>.pdf
   ```
4. Open a PR; CI runs the citation validator.

### 8.2 Trigger a refresh

The legal RAG refreshes its sources on a cron (default daily at 03:00
local). To trigger manually:

```bash
docker compose exec a1-legal-rag-mcp \
  npm run refresh:source -- --source src_tax
```

Available sources: `arlis`, `src_tax`, `src_customs`, `ministry_economy`,
`food_safety_export`, `national_single_window`.

### 8.3 Inspect the answer audit log

Every `legal.answer` call is logged with the question, retrieved chunks,
cited document IDs, the disclaimer presence flag, and the answer text.

```bash
# Last 10 answers
tail -n 10 logs/legal-rag-mcp/answer.log | jq .

# Find answers that cited an expired act (should be zero)
grep '"expired_act": true' logs/legal-rag-mcp/answer.log | jq -c '{ts, question, cited_act}'
```

---

## 9. Troubleshooting

### 9.1 Odoo won't start

| Symptom | Cause | Fix |
|---|---|---|
| `bind: address already in use` on `:8069` | Another process is bound | `lsof -i :8069` → kill or change Odoo's `xmlrpc_port` |
| `connection refused` from Odoo to DB | DB container not ready | `docker compose logs db`; wait for `pg_isready` |
| `Module l10n_am_external_finance not found` | Addons path wrong | Check `addons_path` in `compose.yaml` |
| `werkzeug debugger PIN` in logs | Dev mode active in prod | Remove `--dev=reload` from `compose.prod.yaml` |

### 9.2 MCP won't connect

| Symptom | Cause | Fix |
|---|---|---|
| `EHOSTUNREACH` to `172.16.10.111` | Not on the LAN / VPN not up | Confirm WireGuard/Tailscale tunnel is up |
| `401 Unauthorized` from legacy ERP | Password rotated | Rotate `LEGACY_ERP_PASSWORD` in `.env`, restart MCP |
| MCP HTTP transport bound to `0.0.0.0` | Misconfigured `A1_MCP_BIND_HOST` | Set to `127.0.0.1` in `.env` |

### 9.3 RAG refuses all answers

If every `legal.answer` returns "insufficient citation":

1. Check the corpus is indexed:
   ```bash
   docker compose exec a1-legal-rag-mcp npm run corpus:stats
   ```
2. If zero docs: run `npm run ingest:all` once to seed the corpus.
3. If docs are present but citations fail: check the freshness validator
   — expired acts are flagged and excluded by default. Run
   `npm run sources:list -- --include-expired` to see what's filtered.

### 9.4 Bank import fails with `XMLSyntaxError`

CAMT.052 parser detected malformed XML or an XXE attempt. The parser
rejects DTDs and external entities explicitly. Fix the export at the
bank portal; do NOT relax the parser.

### 9.5 CI gate fails on Phase H

Phase H (MCP + RAG smoke) only runs if the `mcp/` directory exists. If
you see "Phase H: SKIPPED", the gates are forward-compatible — they
will activate the moment Phase 6 + 7 ship the MCP servers. If Phase H
fails with a real test error, see the per-server README under
`mcp/<server>/README.md`.

---

## 10. Backup and restore

Backups are handled by `tools/backup.sh` (planned Phase 8) and
`tools/restore.sh` (planned Phase 8). Until those scripts land in v1.0,
use the manual procedure below.

### 10.1 Manual backup (current state)

```bash
# 1. Snapshot the Postgres volume
docker compose exec db pg_dump -U odoo odoo_armenia_dev \
    | gzip > backups/odoo_armenia_dev-$(date +%Y%m%d-%H%M%S).sql.gz

# 2. Snapshot the Odoo filestore (attachments, etc.)
docker run --rm -v odoo_armenia_web-data:/data \
    -v $(pwd)/backups:/backup alpine \
    tar czf /backup/odoo_filestore-$(date +%Y%m%d-%H%M%S).tar.gz -C /data .
```

### 10.2 Manual restore

```bash
# 1. Stop Odoo (writes are not allowed during restore)
docker compose stop odoo

# 2. Drop + recreate the DB
docker compose exec db dropdb -U odoo odoo_armenia_dev
docker compose exec db createdb -U odoo odoo_armenia_dev

# 3. Restore the SQL
gunzip -c backups/odoo_armenia_dev-20260709-120000.sql.gz \
    | docker compose exec -T db psql -U odoo -d odoo_armenia_dev

# 4. Restore the filestore
docker run --rm -v odoo_armenia_web-data:/data \
    -v $(pwd)/backups:/backup alpine \
    tar xzf /backup/odoo_filestore-20260709-120000.tar.gz -C /data

# 5. Restart Odoo and upgrade
docker compose up -d odoo
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -u l10n_am,l10n_am_external_finance,l10n_am_ai,l10n_am_bank_import,\
l10n_am_tax,l10n_am_einvoice,l10n_am_release,l10n_am_demo,l10n_am_oc \
    --stop-after-init --no-http
```

---

## 11. When to use which script

| Goal | Script |
|---|---|
| Full pipeline (boots, upgrade, per-module tests, integration tests, smoke, MCP smoke, RAG smoke) | `tools/ci.sh` |
| Verify everything is still green after an upgrade | `tools/smoke.sh` |
| Cut a real version (operator signs off, then `git tag v0.2.0`) | `tools/release.sh --tag --version v0.2.0` |
| Periodic sync check (read-only) | `python3 tools/odoo_armenia_sync_check.py` |
| Production deploy | `tools/deploy.sh` (see [`docs/deployment.md`](docs/deployment.md)) |
| One module only | any of the above with `--module X` |
| Quick sanity (one module, no upgrade) | `tools/smoke.sh --quick` |

---

## 12. Where to read more

- [`A1_SUITE_ADMIN_GUIDE.md`](A1_SUITE_ADMIN_GUIDE.md) — CFO/CEO workflow.
- [`docs/deployment.md`](docs/deployment.md) — production deploy.
- [`docs/security.md`](docs/security.md) — threat model + audit logs.
- [`docs/armenian_coa.md`](docs/armenian_coa.md) — ARLIS reference + mapping.
- [`docs/armsoft_import_only_finance.md`](docs/armsoft_import_only_finance.md) — daily TB/GL import.
- [`docs/legacy_erp_mcp.md`](docs/legacy_erp_mcp.md) — local MCP connector.
- [`docs/legal_rag_mcp.md`](docs/legal_rag_mcp.md) — legal answer engine.
- [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md) — master plan v2.
- `custom-addons/REVIEW.md` — cross-module AI-first engineering review (the "why" of each module's design).
- `custom-addons/<module>/README.md` — per-module "what it does" + tests + DRAFT markers.
- `CHANGELOG.md` — per-module versions + the most accurate test counts.