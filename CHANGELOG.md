# Changelog

## v0.7 — Developer workbench, CI, supply-chain & offline mock E2E pack

This release bundles the v0.6 governance layer with a developer workbench, CI gates, supply-chain controls, and an offline mock Odoo JSON-2 E2E pipeline. MCP security (v0.6) and finance / accounting import-only invariants are preserved.

- Added `Makefile`, `pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, and `scripts/run_v07_offline_checks.py` as the canonical developer workbench entry points.
- Added `scripts/run_mock_odoo_json2_server.py` and `scripts/e2e_mock_legacy_to_odoo_staging.py` for an offline mock JSON-2 E2E pipeline (legacy fixture → approved field map → non-accounting staging payload → mock Odoo JSON-2 server → `a1.legacy.bridge/json2_stage_records` → E2E report).
- Added `tests/test_v07_tool_policy_and_e2e.py` covering the offline E2E flow.
- Added `data/governance/tool_policy_v0.7.json` and `data/governance/accounting_blocklist.json` enforcing: default-deny write, stdio/local-first for legacy MCP, localhost-only HTTP MCP unless explicitly approved, `odoo.apply_batch` disabled by default, `legal.answer` citations required, accounting models blocked.
- Added `data/governance/codex_sprint_backlog_v0.7.json`, `scripts/generate_codex_sprint_prompts.py`, `prompts/codex/`, and `docs/codex_sprint_prompts_v0.7.md` for the first 4 sprint prompts (repository hardening, finance import fixtures, legacy ERP discovery + Odoo staging UAT, Legal RAG citation governance).
- Added ADRs under `docs/adr/` covering JSON-2 for new Odoo integrations, import-only finance, MCP local-first transport, Weblate-first Armenian translation, and Legal RAG citations required.
- Added supply-chain / release-evidence layer: `scripts/generate_cyclonedx_sbom.py`, `validate_sbom.py`, `validate_license_policy.py`, `validate_ci_workflows.py`, `validate_source_pins.py`, `generate_release_evidence.py`, `validate_release_evidence.py`, `bom/cyclonedx-sbom.generated.json`, and `docs/release_evidence_generated.md`.
- Layered in v0.6 governance (`packaging/{nginx,systemd,backup,postgres}`, `data/governance/*`, `data/uat/*`, `data/backup/*`, `validate_control_pack.py`, `validate_env_profile.py`, `validate_governance_gates.py`, `validate_uat_scenarios.py`, `backup_manifest.py`, `generate_codex_task_plan.py`, `render_release_gate_report.py`).
- Manual-merged `.env.example`, `scripts/test.sh`, and CI workflow to preserve v0.6 MCP-security env vars + run all v0.5/v0.6/v0.7 validators + tests.
- Kept v0.6 MCP code (legal-rag parity + role-allowlist + transport enforcement) over sibling v0.6/v0.7 MCP code which was at v0.5/v0.3 — security model is strictly ahead.
- Updated `tests/test.sh` to gate `pytest` behind `A1_RUN_PYTEST=1` and run all v0.7 + v0.6 governance + v0.6 MCP-security validations in offline mode by default.

No live call to the local legacy ERP is performed. No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.6 — production governance pack

This release ships the production-side governance layer that pairs with v0.6 MCP security.

- Added `docs/acceptance_gate_matrix.md`, `docs/backup_restore_dr_runbook.md`, `docs/backup_restore_runbook_v0.6.md`, `docs/deployment_hardening_checklist.md`, `docs/disaster_recovery_plan_v0.6.md`, `docs/environment_matrix.md`, `docs/environment_profile_v0.6.md`, `docs/finance_import_governance.md` (+ `_v0.6.md`), `docs/legal_rag_governance.md` (+ `_v0.6.md`), `docs/odoo_json2_contract.md` (+ `_v0.6.md`), `docs/production_readiness_checklist.md` (+ `_v0.6.md`), `docs/release_gate_report_template_v0.6.md`, `docs/release_notes_v0.6.md`, `docs/release_upgrade_governance.md`, `docs/sources_v0.6.md`, `docs/system_sizing_template_v0.6.md`, `docs/translation_governance.md` (+ `_v0.6.md`), `docs/uat_scenarios_v0.6.md`, `docs/upgrade_rollback_runbook_v0.6.md`, `docs/uat/`, `docs/codex_task_plan_generated.md`, `docs/codex_work_breakdown_v0.6.md`, `docs/implementation_backlog_epics.md`, and `docs/deliverable_006_*`.
- Added `data/governance/`, `data/uat/`, and `data/backup/` JSON / YAML control files.
- Added `packaging/{backup,checklists,nginx,postgres,profiles,systemd}` templates including `packaging/profiles/.env.production.example`.
- Added scripts: `backup_manifest.py`, `generate_codex_task_plan.py`, `render_release_gate_report.py`, `validate_control_pack.py`, `validate_env_profile.py`, `validate_governance_gates.py`, `validate_uat_scenarios.py`.
- Added tests: `tests/test_v06_backup_manifest.py`, `tests/test_v06_env_and_governance.py`.

No live call to the local legacy ERP is performed. No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.6 — MCP security & threat-model pack

This release hardens both MCP servers under a single security model and ships
the threat documentation that defines it.

- Added `docs/v0.6/SECURITY-MODEL.md`, `docs/v0.6/MCP-THREAT-MODEL.md`,
  `docs/v0.6/AUDIT-LOG-SCHEMA.md`, `docs/v0.6/TOOL-ALLOWLIST.md`, and
  `docs/v0.6/SECRETS-REDACTION.md`. The v0.3 threat draft
  (`docs/mcp_security_threat_model.md`) is superseded by the STRIDE expansion
  in `MCP-THREAT-MODEL.md`.
- Added audit, redaction, config, and role-allowlist modules to the Legal RAG
  MCP, achieving parity with the Legacy ERP MCP.
- Added role-based tool allowlist (default deny) to both MCPs. Three roles:
  `viewer`, `operator`, `admin`. Set via `A1_ROLE`.
- Added transport enforcement helper. stdio is the default; `streamable_http`
  requires explicit `A1_MCP_NETWORK_EXPOSED=true`, and bind host must stay
  `127.0.0.1` or `localhost` when network exposure is off.
- Added local-studio-mode flag (`A1_LOCAL_STUDIO_MODE=true` by default) and
  free-form `A1_CALLER` identity on every audit event.
- Added `tests/test_mcp_security.py` (offline smoke) and
  `mcp/*/tests/security.test.ts` (vitest, runs after `npm install`).
- Added audit fixture at `tests/fixtures/audit/sample_audit.jsonl`.
- Bumped both MCP packages to `0.6.0`.
- Updated `.env.example` with the new env vars.

No real connection to the local legacy ERP is performed from this environment.
No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.5 — Supervised LAN discovery and Odoo staging UAT pack

This release prepares the first local operator-run discovery cycle and the first non-accounting Odoo staging UAT.

- Added `libs/a1_legacy_discovery` with strict redaction and HTML structure discovery.
- Added `scripts/run_legacy_discovery_probe.py` for fixture or approved local LAN discovery.
- Added `scripts/generate_legacy_field_map.py` and `scripts/validate_legacy_field_map.py`.
- Added `scripts/build_odoo_staging_payload.py` and `scripts/validate_odoo_staging_payload.py`.
- Added fixtures for legacy ASP.NET WebForms page structure, local records, and approved mapping.
- Completed safer ASP.NET WebForms adapter implementation and MCP adapter factory selection.
- Added v0.5 runbooks for supervised LAN discovery, field mapping, and Odoo staging UAT.
- Updated validation tests to cover discovery redaction and non-accounting staging payload generation.

No real connection to the local legacy ERP is performed from this environment. No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.4 — Multi-format import and staging bridge pack

This release adds the first controlled multi-format finance import pipeline and Odoo JSON-2 staging path.

- Added CSV/XML/XLSX parser adapters in `libs/a1_finance_import`.
- Added `scripts/validate_armsoft_file.py` and `scripts/project_journal_file_to_ledger.py`.
- Added XML import fixture and XLSX parser test fixture generation.
- Updated the Odoo import wizard to stage daily journal files in CSV/XML/XLSX.
- Fixed reporting ledger projection to create two immutable ledger sides per paired source journal row.
- Added `entry_side` and `immutable_hash` to the read-only ledger model.
- Added JSON-2 staging methods to `a1_legacy_bridge`.
- Added MCP Odoo staging tools gated by `ODOO_STAGING_ENABLED`.
- Added ARLIS COA review validator and review workflow docs.
- Updated local discovery runbook for the first supervised LAN discovery rehearsal.

No real connection to the local legacy ERP is performed. No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.3 — Prototype implementation pack

This release converts the v0.2 research/specification package into an implementation prototype.

- Added standalone `libs/a1_finance_import` validator package with CLI.
- Added account-mapping fixture and tests for balanced, unbalanced and duplicate-hash journal imports.
- Added Odoo daily journal CSV staging wizard under `a1_armsoft_import`.
- Added legacy staging batch/record models under `a1_legacy_bridge`.
- Hardened Legacy ERP MCP defaults: mock adapter by default, explicit real-discovery approval, write tools blocked, localhost guard, input hashing and redaction.
- Added offline Legal RAG fixture engine with SQLite FTS5, citation-first answers and refusal behavior for ungrounded questions.
- Added Odoo JSON-2 client tests.
- Added v0.3 docs: finance data contract, MCP threat model, UAT plan, v0.4 local discovery runbook and release notes.
- Updated `scripts/test.sh` to run all prototype smoke tests.

No real connection to the local legacy ERP is performed. No real credentials are committed. Odoo accounting remains import-only/read-only.

## v0.2 — Research and implementation specification pack

- Odoo/OCA Armenian translation audit and fallback strategy.
- OCA Enterprise-parity candidate matrix for Odoo 19 Community.
- ARLIS N 39-Ն official Armenian chart of accounts extraction specification.
- Legacy ERP MCP discovery checklist and local-only integration rules.
- Legal RAG MCP source model and answer contract refinements.
- Offline-first ARLIS COA parser skeleton and tests.
- Expanded Codex implementation prompt.

## v0.1 — Approved starter foundation

- Odoo custom module skeletons.
- Import-only finance models.
- COA reference seed classes.
- Translation pack skeleton.
- Legacy ERP MCP mock server.
- Legal RAG MCP mock server.
- Deployment, security, and source docs.
