# Codex Task Plan — A1 Suite by Odoo v0.6

Use this task plan after reading `docs/project_goal_prompt_codex_5_6.md`. Every task must preserve the import-only finance rule, the no-Enterprise-code rule, and the local-only MCP discovery rule.

## EPIC-001 — Odoo 19 Community base package

Priority: **P0**  
Owner: **backend**  
Status: **planned**  
Acceptance gate: **GATE-01-BASE-BUILD**

Objective: Create a reproducible on-premise Odoo 19 Community base with A1/OCA add-on paths, PostgreSQL, filestore, backup hooks and smoke tests.

Files to touch:
- `docker-compose.yml`
- `packaging/odoo/odoo.conf`
- `packaging/systemd/a1-odoo.service`

Tests / evidence:
- bash scripts/test.sh
- manual docker compose startup
- restore dry run

## EPIC-002 — OCA parity governance

Priority: **P0**  
Owner: **technical_lead**  
Status: **planned**  
Acceptance gate: **GATE-02-OCA**

Objective: Convert the OCA candidate matrix into explicit approvals, pins and compatibility test decisions for Odoo 19.

Files to touch:
- `addons_oca/oca_candidates.json`
- `docs/oca_parity_matrix.md`
- `addons_oca/pins.yml.example`

Tests / evidence:
- scripts/verify_oca_19_compatibility.py when repositories are available

## EPIC-003 — Armenian localization

Priority: **P0**  
Owner: **translation**  
Status: **planned**  
Acceptance gate: **GATE-03-TRANSLATION**

Objective: Produce reviewed Armenian translation pack using Odoo/OCA Weblate as baseline and A1 fallback PO files for missing strings.

Files to touch:
- `addons_a1/a1_hy_translation_pack`
- `scripts/update_translations.sh`
- `scripts/check_po_quality.py`

Tests / evidence:
- PO placeholder checks
- Armenian UI smoke test

## EPIC-004 — Official Armenian COA reference

Priority: **P0**  
Owner: **finance**  
Status: **planned**  
Acceptance gate: **GATE-04-COA**

Objective: Extract, review and approve ARLIS N 39-Ն chart of accounts as a reference/mapping layer only.

Files to touch:
- `addons_a1/a1_l10n_am_coa_reference`
- `scripts/extract_arlis_coa.py`
- `scripts/review_arlis_coa.py`

Tests / evidence:
- COA class validation
- mapping immutability validation

## EPIC-005 — Import-only finance

Priority: **P0**  
Owner: **finance/backend**  
Status: **in_progress_skeleton**  
Acceptance gate: **GATE-05-IMPORT**

Objective: Implement canonical CSV/XML/XLSX daily journal import, validation, quarantine, immutable ledger projection and reporting views.

Files to touch:
- `libs/a1_finance_import`
- `addons_a1/a1_armsoft_import`
- `addons_a1/a1_finance_reporting_readonly`

Tests / evidence:
- balanced/unbalanced/duplicate/missing mapping fixtures
- read-only ledger permissions

## EPIC-006 — Legacy ERP MCP

Priority: **P1**  
Owner: **integration**  
Status: **in_progress_skeleton**  
Acceptance gate: **GATE-06-LEGACY-DISCOVERY**

Objective: Run local read-only discovery against the existing ASP.NET WebForms ERP/CRM, produce redacted field maps and staged non-accounting payloads.

Files to touch:
- `mcp/a1-legacy-erp-mcp`
- `libs/a1_legacy_discovery`
- `docs/local_discovery_runbook_v0.5.md`

Tests / evidence:
- mock adapter tests
- redaction tests
- non-accounting payload validation

## EPIC-007 — Odoo JSON-2 integration contract

Priority: **P1**  
Owner: **integration**  
Status: **planned**  
Acceptance gate: **GATE-07-ODOO-STAGING**

Objective: Use Odoo 19 JSON-2 for staging and read-only reporting integrations, avoiding new XML-RPC/legacy JSON-RPC implementation.

Files to touch:
- `clients/odoo_json2`
- `docs/odoo_json2_contract.md`
- `data/governance/odoo_json2_contract.json`

Tests / evidence:
- JSON-2 client unit tests
- staging preview tests

## EPIC-008 — Legal RAG MCP

Priority: **P1**  
Owner: **rag/legal**  
Status: **in_progress_skeleton**  
Acceptance gate: **GATE-08-LEGAL-RAG**

Objective: Build separate cited Armenian legislation RAG for business operations, tax/customs/export documents and source version tracking.

Files to touch:
- `mcp/a1-legal-rag-mcp`
- `rag/`
- `docs/legal_rag_governance.md`

Tests / evidence:
- citation validation
- stale source warning tests
- fixture indexing tests

## EPIC-009 — Security and operations hardening

Priority: **P0**  
Owner: **security/devops**  
Status: **planned**  
Acceptance gate: **GATE-09-SECURITY**

Objective: Implement deployment hardening, MCP threat controls, backup encryption, audit logging, release gates and rollback procedures.

Files to touch:
- `docs/security.md`
- `docs/production_readiness_checklist.md`
- `packaging/`
- `data/governance/security_threat_catalog.json`

Tests / evidence:
- secrets scan
- restore drill
- control pack validation

## EPIC-010 — UAT and controlled release

Priority: **P0**  
Owner: **business_owner**  
Status: **planned**  
Acceptance gate: **GATE-10-UAT**

Objective: Execute UAT scripts, reconcile finance imports, validate translations, validate staging and approve go-live with rollback plan.

Files to touch:
- `docs/acceptance_gate_matrix.md`
- `docs/release_upgrade_governance.md`
- `docs/odoo_staging_uat_runbook_v0.5.md`

Tests / evidence:
- signed UAT evidence
- release gate report

