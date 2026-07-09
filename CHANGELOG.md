# Changelog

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
