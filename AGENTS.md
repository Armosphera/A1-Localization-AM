# AGENTS.md

A1 Suite, built on Odoo Community 19 - Armenian on-premise ERP distribution
with OCA-compatible extensions, A1 custom modules, Armenian
localization, import-only finance reporting, a local legacy-ERP MCP bridge,
and a separate Armenian legal RAG MCP. See `README.md` for the full
non-negotiable constraints (no Odoo Enterprise, finance is import-only, real
secrets never committed, MCP services stay local, etc.).

## Setup commands

- Copy env template:        `cp .env.example .env`
- Install Python deps:      `pip install -r requirements.txt` (and `pip install -e .` for the libs in `libs/`)
- Smoke / governance tests: `make test`   (runs `bash scripts/test.sh` + `make policy` + `make e2e`)
- Python unit tests:        `make pytest` (also run by `scripts/test.sh` when pytest is installed)
- Release-candidate gate:   `make rc1-validate`
- Build local release zip:  `make package`
- Bring up local stack:     `docker compose up -d` (Odoo 19 + Postgres 15; dev only)

## Project layout

- `addons_a1/`     — A1 custom Odoo 19 modules (l10n_am, finance reporting, legacy bridge, security lockdown, translation pack, Armsoft import, base branding, COA reference).
- `addons_oca/`    — pinned OCA repositories; do not add unpinned OCA code.
- `libs/`          — standalone Python libraries (`a1_finance_import`, `a1_legacy_discovery`) consumed by scripts and addons.
- `connectors/`    — independently versioned source connectors; Armsoft mirror access stays read-only and customer-profile-bound.
- `mcp/`           — local MCP services: `a1-legacy-erp-mcp`, `a1-legal-rag-mcp` (default transport `stdio`, bind `127.0.0.1`).
- `services/`      — optional owner-only local service planes, including the Armsoft mirror MCP/Unix gateway.
- `rag/`           — Armenian legal RAG schemas, ingestion, fixtures, sources.
- `scripts/`       — build, test, validation, governance, import, SBOM, and E2E helpers (one file per concern).
- `tests/`         — pytest fixtures and offline acceptance tests.
- `data/`          — governance matrices, UAT scenarios, evidence samples, intake templates; never live customer data.
- `docs/`          — architecture, ADRs, runbooks, sprint plans, RC1 signoff and gate reports.
- `packaging/`     — deployment templates (nginx, systemd, backup, postgres, Odoo runtime UAT).
- `bom/`, `tools/`, `prompts/`, `council/`, `clients/`, `integrations/`, `secrets/`, `private/` — supporting scaffolding.
- `RELEASE_MANIFEST.json`, `CHANGELOG.md`, `VERSION`, `Makefile`, `pyproject.toml`, `.pre-commit-config.yaml` — repo-level governance.

## Code style

- Python 3.10+ (`pyproject.toml` `requires-python = ">=3.10"`).
- Ruff: `line-length = 120`, target `py310`, rules `E, F, I, UP, B, SIM` (E501 ignored). Excludes `odoo`, `addons_oca`, `node_modules`, `dist`.
- Mypy: `python_version = "3.10"`, `ignore_missing_imports = true`.
- Odoo module layout: `__manifest__.py`, `__init__.py`, `models/`, `views/`, `security/`, `i18n/`, `tests/`.
- Never hand-edit generated artifacts under `data/evidence/`, `bom/`, or `docs/*_generated.*` — regenerate via the matching script.
- Odoo Enterprise source code, AGPL-Enterprise features, and any non-Community code are forbidden.

## Testing instructions

- Default gate: `make test` (smoke + policy + offline mock E2E). Runs entirely offline.
- Heavy gates: `make rc1-validate`, `make odoo-static`, `make odoo-runtime-uat` (Docker), `make e2e` (mock JSON-2).
- Python unit tests: `make pytest` or `pytest -q` from the repo root. Pytest config sets `pythonpath` to `libs/a1_finance_import` and `libs/a1_legacy_discovery`.
- Add unit tests under `tests/` for any new Python behavior; add Odoo post-install tests under the relevant `addons_a1/<module>/tests/`.
- `scripts/test.sh` runs its focused pytest list whenever pytest is installed; `make pytest` runs the complete test suite explicitly.
- No live legacy ERP, real Armenian accounting data, or production deployment in any test path. `LEGACY_ERP_ADAPTER=mock`, `LEGACY_ERP_REAL_DISCOVERY_APPROVED=false`, `A1_FINANCE_IMPORT_APPROVED=false` are the default posture.

## PR & commit conventions

- Default branch: `main`. Feature branches: `feature/<scope>` (current example: `feature/rc1-handoff-gap-closure`).
- Commit style follows existing log: `feat(...):`, `fix(...):`, `docs(...):`, `chore(...):`, `refactor(...):`. Mirror the wording of recent commits in `git log --oneline`.
- Every release layer (v0.5 → v0.6 → v0.7 → v0.8 → v0.9 → v1.0 RC1) gets its own section in `CHANGELOG.md` plus a tag and matching `RELEASE_MANIFEST.json` regenerator run.
- Release manifest is rebuilt via `make package`; checksum manifest via `make rc1-checksums`. Both MUST be regenerated from the tagged commit, not the working tree.
- Do not push directly to `main`; open a PR. CI runs `.github/workflows/ci.yml` (ruff / pytest / policy / RC1 validate).
- Pre-commit (`pre-commit run --all-files`) must pass before push.

## Security

- Never commit real secrets. `.env` is in `.gitignore`; `.env.example` only contains `change_me` placeholders. `make secrets` (or `python3 scripts/check_no_secrets.py .`) MUST stay green.
- MCP services default to `MCP_TRANSPORT=stdio` and `A1_MCP_BIND_HOST=127.0.0.1`. `A1_MCP_NETWORK_EXPOSED=false` is the only safe default. Setting it to `true` requires a written operator approval recorded in the audit log.
- `A1_ROLE=viewer` is the only safe default for MCP. `operator` unlocks staging tools but is still gated by `ODOO_STAGING_ENABLED`, `A1_STAGING_APPLY_APPROVED`, and `A1_FINANCE_IMPORT_APPROVED`.
- Armenian accounting is **never** mirrored into Odoo accounting models — finance imports are quarantined, not posted. The accounting blocklist lives in `data/governance/accounting_blocklist.json` and is enforced by `scripts/validate_tool_policy.py`.
- Legacy ERP discovery is read-only by default; `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` and `LEGACY_ERP_WRITE_TOOLS_ENABLED=false` must hold unless an explicit operator approval note exists.
- Armsoft mirror publication is reconciliation-gated. Never update/delete raw or entity versions, advance a cursor after a failed run, or connect a P&L projection to quarantined data.
- Public network exposure of any local service is forbidden; production deployment requires TLS, reverse proxy, backups, and the `docs/production_cutover_runbook_v1.0.md` checklist.

## Layout reminders

- This file (`AGENTS.md`) is for every AI coding agent that opens the repo (OpenCode, Codex, Cursor, Aider, Devin, Gemini CLI, Mavis, …). Do not inject vendor-specific sections.
- The Mavis multi-agent team lives in `.harness/` (orchestrator at `.harness/agent.md`, reins under `.harness/reins/`). It is one consumer of `AGENTS.md`, not the only one.

## Cross-repo context (added 2026-07-20, informational only)

`~/A1\ Sol\ by\ Odoo\ F` is a SEPARATE, unrelated local git repository — no shared
commit history with this repo, no remote — where a different agent has spent
the last several days on the same product concept (Armenian on-premise ERP,
Odoo 19, import-only finance from Armsoft). None of the following has been
applied here; nothing in this repo's code or tests currently reflects it. It
is left here as read-only reference in case any of it is worth porting
deliberately. The two repos have not been reconciled and that is being left
alone for now, not decided here.

Findings that looked reusable enough to note:

- **Ledger evidence should be immutable, but batches still need a retraction
  path.** If finance reporting rows can never be deleted (correct — do not
  weaken this), a corrected re-import of the same source still needs a way to
  stop being the reporting truth. The pattern that worked: a terminal
  `superseded` state that deletes nothing, moves the batch out of whatever set
  blocks dedup against future imports, and withdraws its lines from reporting
  via a boolean flag that every downstream report/analytic query already
  filters on — never an unlink.
- **A per-counterparty balance is a common miscalculation in a debit/credit
  correspondence model.** If every source line becomes two ledger rows (one
  debit, one credit) and both carry the same partner, summing "this partner's
  whole ledger" always nets to exactly zero — a confident, wrong answer, not
  an error. It has to be scoped to receivable/payable accounts only. Tax
  accounts need excluding on both sides too (a VAT payable tagged with a
  supplier's name is owed to the tax authority, not the supplier) — this
  inflated one real balance by 3x before being caught by cross-checking
  against a raw SQL aggregate, not by unit tests, which had all been green.
- **A local Ollama model may not honor a `tools=` payload at all** — it can
  silently ignore it and answer from its own imagination instead of calling
  anything. Verified with `armenian-cfo:latest` vs `qwen3.6-35b`: same
  request, one emits a tool call, the other free-text hallucinates a specific
  number. Any tool-routed path needs to either confirm the model supports
  tool calling, or discard prose returned instead of a tool call rather than
  shipping it — a routed data question answered as prose from a
  non-tool-calling model is exactly how a fabricated figure reaches a user.

Full detail, code, and commit history for all of this is in
`~/A1\ Sol\ by\ Odoo\ F` if useful; nothing there is expected to apply directly
given the two codebases have already drifted.
