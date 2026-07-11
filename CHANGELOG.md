# Changelog

## Unreleased

- Hardened RC1 operator handoff tooling: exact-root path handling, deterministic runtime evidence selection, fail-closed backup/restore capture, strict six-role signoff parsing, and no go/no-go force bypass. Added focused regression coverage and captured a fresh disposable Odoo 19/PostgreSQL 15 runtime pass while leaving every human reviewer decision pending.
- Made all-files pre-commit reproducible by fixing generator whitespace/final-newline output and normalizing the historical files covered by the pinned hooks.
- Made release packages reproducible: manifest and ZIP timestamps now derive from `SOURCE_DATE_EPOCH` or the checked-out Git commit, ZIP metadata is canonical, and focused tests prove byte-identical archives across source-mtime changes.
- Added and runtime-tested the Armenian `hy_AM` locale, with canonical ISO/gettext code `hy`, Armenian date/number formats, and deterministic installation before dependent A1 modules.
- Replaced the ineffective aggregate translation placeholders with six module-owned `hy.po` catalogs generated from one controlled 217-term Armenian memory; 285 A1 catalog entries now pass exact POT parity, Unicode/multiline parsing, empty/fuzzy, and placeholder gates. Odoo core/OCA coverage and Armenian accountant review remain separate production requirements.
- Repaired the disposable Odoo 19 runtime UAT network, narrowed execution to the A1 post-install tag, hardened interrupt cleanup, and taught the evidence parser to recognize Odoo 19 module/test logs without treating upstream docutils noise as a registry failure.
- Fixed Odoo 19 install compatibility for the Armenian COA seed CSV, A1 security privileges, and model constraints; static add-on lint now rejects each obsolete pattern before Docker UAT.
- Made unbalanced or malformed Armenian accounting imports persist as quarantined batches with blocking evidence instead of rolling back the quarantine transaction, while keeping reporting-ledger import unavailable until validation succeeds.
- Attached a passing synthetic Odoo 19 runtime evidence set under `data/evidence/runtime/20260710_a1_module_baseline/` and surfaced it as an automated development/UAT pass in RC1 Gate 004 without setting reviewer or production decisions.

No live legacy ERP connection, private accounting data, Odoo Enterprise code, accounting posting, production deployment, staging, or commit was performed.

## v1.0 RC1 — Release Candidate Control Pack

This release bundles v0.8 install harness + v0.9 runtime/UAT + RC1 release gates on top of v0.7 workbench, v0.6 governance, and v0.6 MCP security. First formal release-candidate layer: GO/NO-GO decision record, blocker catalog, production cutover runbook, UAT signoff forms, operator quickstart, developer handoff, RC1 validation scripts.

- Added `scripts/static_odoo_addon_lint.py`, `scripts/run_odoo_install_harness.py`, `scripts/generate_odoo_install_plan.py`, `data/governance/odoo_install_matrix_v0.8.json`, `packaging/odoo_install_test/{docker-compose,conf}`, `docs/odoo_module_install_test_harness_v0.8.md`, `docs/odoo_module_static_lint_rules_v0.8.md`, `docs/odoo_static_lint_report_v0.8.json`, `docs/odoo_install_plan_generated_v0.8.md` for the v0.8 install-test harness (static mode runs without Odoo runtime; Docker mode prepared for `odoo:19` + `postgres:15`).
- Added Odoo module post_install tests under `addons_a1/a1_{l10n_am_coa_reference,armsoft_import,finance_reporting_readonly,legacy_bridge}/tests/` covering COA reference seed, import batch quarantine, reporting ledger immutability, and legacy JSON-2 staging.
- Hardened `addons_a1/a1_security_lockdown/security/a1_groups.xml`: replaced `base.module_category_accounting` reference with a dedicated `A1 Suite` category, removing the implicit dependency on Odoo's accounting app for the security group.
- Hardened `addons_a1/a1_finance_reporting_readonly/security/ir.model.access.csv`: ledger line admin gets `read=1, create=1, write=0, unlink=0`; ledger remains immutable for manual operations because the model blocks creation outside `a1_importer=True` context.
- Added `packaging/odoo_runtime_uat/{docker-compose.runtime-uat.yml, odoo-runtime-uat.conf, run-runtime-uat.sh}` for the v0.9 disposable Odoo runtime harness.
- Added `scripts/run_odoo_runtime_uat.py`, `scripts/parse_odoo_runtime_logs.py`, `scripts/write_runtime_evidence_manifest.py`, `scripts/validate_runtime_evidence.py` for the runtime log parser + evidence manifest gate.
- Added `data/governance/{odoo_runtime_uat_matrix_v0.9.json, odoo_runtime_error_triage_v0.9.json, uat_acceptance_matrix_v0.9.json}` and `data/evidence/sample_v0.9/` sample runtime evidence.
- Added v0.9 docs: `odoo_runtime_uat_runbook_v0.9.md`, `odoo_runtime_evidence_schema_v0.9.md`, `odoo_module_registry_troubleshooting_v0.9.md`, `runtime_uat_evidence_example_v0.9.md`, `deliverable_009_odoo_runtime_uat.md`, `release_notes_v0.9.md`.
- Added `data/governance/{rc1_release_gate_matrix_v1.0.json, release_blockers_v1.0.json}` and `data/release/{rc1_go_no_go_decision_record.json, rc1_deployment_checklist.json, rc1_runtime_evidence_intake_template.json, rc1_checksum_manifest.json}` for RC1.
- Added `scripts/generate_rc1_gate_report.py`, `scripts/validate_rc1_release_package.py`, `scripts/build_rc1_checksum_manifest.py` and `docs/release_gate_report_rc1.md`.
- Added `docs/production_cutover_runbook_v1.0.md`, `docs/rc1_uat_signoff_forms_v1.0.md`, `docs/operator_quickstart_v1.0.md`, `docs/developer_handoff_v1.0.md`, `docs/known_limits_rc1_v1.0.md`, `docs/release_candidate_rc1_plan_v1.0.md`, `docs/release_notes_v1.0.md`, `docs/deliverable_010_release_candidate_pack.md`.
- Updated `scripts/test.sh` to run all v0.8/v0.9/v1.0-rc1 validators on top of v0.5/v0.6/v0.7 layers; restored `pytest.importorskip("openpyxl")` guard in `tests/test_finance_import_multiformat.py` so the XLSX test skips gracefully when openpyxl is not installed.
- Kept v0.6 MCP code (legal-rag parity + role-allowlist + transport enforcement) over sibling v0.8/v0.9/v1.0-rc1 MCP code (which was unchanged from sibling v0.6/v0.7 at v0.5/v0.3).
- Kept `docs/v0.6/MCP-THREAT-MODEL.md` as canonical threat model; sibling's `docs/mcp_security_threat_model_v0.6.md` not copied.
- Restored v0.6 MCP-security `.env.example` vars (`A1_ROLE`, `A1_LOCAL_STUDIO_MODE`, `A1_MCP_NETWORK_EXPOSED`, `A1_CALLER`); sibling v1.0-rc1 had dropped them.

No live call to the local legacy ERP. No real credentials committed. Odoo accounting remains import-only/read-only. No Odoo Enterprise source code. No public MCP exposure. No production go-live approval.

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
