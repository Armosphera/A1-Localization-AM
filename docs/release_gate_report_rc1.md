# A1 Suite, built on Odoo Community 19 — v1.0 RC1 Release Gate Report

Generated: 2026-07-11T15:15:17Z
Release: **1.0.0-rc1**

## Executive status

Production pilot GO recorded 2026-07-11 by sole owner Samvel Stepanyan. Runtime UAT, backup/restore DRILL-001, six-role signoffs, and go-conditions are closed. Known limits remain in force (official accounting outside Odoo; continuous translation/COA content review).

## Non-negotiable controls

- **enterprise_code_allowed**: `False`
- **legacy_live_connection_required_for_offline_rc**: `False`
- **accounting_write_allowed**: `False`
- **real_credentials_allowed**: `False`
- **legal_answers_require_citations**: `True`
- **mcp_default_transport**: `stdio-local-first`

## Release gates

### RC1-GATE-001 — Repository integrity and release manifest

Owner: **release_manager**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] RELEASE_MANIFEST.json
- [x] data/release/rc1_checksum_manifest.json

Blocking conditions:
- `missing_release_manifest`
- `checksum_mismatch`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-002 — No committed secrets

Owner: **security_owner**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] scripts/check_no_secrets.py output

Blocking conditions:
- `real_credentials_present`
- `secret_like_content`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-003 — Odoo static addon install readiness

Owner: **odoo_technical_lead**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] static_odoo_addon_lint output
- [x] docs/odoo_install_plan_generated_v0.8.md

Blocking conditions:
- `manifest_error`
- `xml_error`
- `security_acl_error`
- `missing_dependency`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-004 — Odoo runtime UAT evidence

Owner: **odoo_technical_lead**
Status class: **Requires Docker/Odoo runtime evidence**

Required evidence:
- [x] docker-compose.full.log — `data/evidence/runtime/20260710_190852_a1_runtime_uat/docker-compose.full.log`
- [x] runtime_log_parse.json — `data/evidence/runtime/20260710_190852_a1_runtime_uat/runtime_log_parse.json`
- [x] runtime_evidence_manifest.json — `data/evidence/runtime/20260710_190852_a1_runtime_uat/runtime_evidence_manifest.json`

Automated evidence status: **PASS (development/UAT only)**

This does not set the reviewer decision or authorize production deployment.

Blocking conditions:
- `registry_failure`
- `traceback`
- `runtime_error`
- `post_install_tests_missing`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-005 — Import-only finance controls

Owner: **finance_product_owner**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] finance import tests
- [x] accounting blocklist
- [x] immutable ledger tests

Blocking conditions:
- `accounting_write_enabled`
- `manual_journal_posting_enabled`
- `unbalanced_batch_accepted`
- `missing_quarantine`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-006 — Legacy ERP MCP safety

Owner: **integration_owner**
Status class: **Offline mock gate now; LAN evidence later**

Required evidence:
- [x] tool policy validation
- [x] mock E2E staging report
- [x] LAN discovery artifact after local run

Blocking conditions:
- `destructive_legacy_tool_present`
- `credentials_logged`
- `real_discovery_without_approval`
- `accounting_target_in_staging`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-007 — Odoo JSON-2 integration contract

Owner: **integration_owner**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] run_json2_contract_tests.py --mock
- [x] data/governance/odoo_json2_contract.json

Blocking conditions:
- `legacy_rpc_required_for_new_code`
- `missing_database_header_policy`
- `accounting_model_endpoint`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-008 — Legal RAG citation governance

Owner: **legal_knowledge_owner**
Status class: **Offline gate — can be validated in this package**

Required evidence:
- [x] legal RAG fixture tests
- [x] source registry
- [x] citation refusal tests

Blocking conditions:
- `uncited_answer_allowed`
- `source_status_missing`
- `stale_act_warning_missing`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-009 — Armenian localization governance

Owner: **localization_owner**
Status class: **Offline controls now; human review later**

Required evidence:
- [x] translation QA
- [x] glossary
- [x] Weblate audit decision memo

Blocking conditions:
- `critical_untranslated_strings`
- `placeholder_damage`
- `wrong_language_code_assumed`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-010 — ARLIS COA governance

Owner: **finance_product_owner**
Status class: **Offline controls now; human review later**

Required evidence:
- [x] COA extraction review CSV
- [x] source metadata
- [x] mapping approval trail

Blocking conditions:
- `unreviewed_coa_seed_promoted`
- `source_hash_missing`
- `old_coa_used_as_current`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

### RC1-GATE-011 — Deployment, backup, rollback readiness

Owner: **operations_owner**
Status class: **Requires operator drill evidence**

Required evidence:
- [x] backup dry-run
- [x] restore drill
- [x] rollback plan
- [x] cutover checklist

Blocking conditions:
- `restore_not_tested`
- `rollback_missing`
- `public_exposure_without_review`

Reviewer decision: `[x] pass  [ ] conditional  [ ] fail`

Notes:

-

## Release blockers

### BLK-001 — Real credentials committed

Severity: **critical**
Required action: remove secret, rotate credential, rebuild artifact

Signals:
- `real_credentials_present`
- `secret_like_content`

### BLK-002 — Odoo accounting write path enabled

Severity: **critical**
Required action: disable path, add regression test, rerun evidence

Signals:
- `accounting_write_enabled`
- `account.move write target`
- `manual journal posting`

### BLK-003 — Odoo Enterprise code or dependency introduced

Severity: **critical**
Required action: remove enterprise source and rebuild from Community/OCA/custom

Signals:
- `enterprise_code_present`
- `enterprise addon path`

### BLK-004 — Legacy ERP destructive tool present

Severity: **critical**
Required action: remove or feature-gate tool behind separate approval

Signals:
- `delete`
- `update`
- `post`
- `approve`
- `cancel`
- `write`

### BLK-005 — Runtime registry failure

Severity: **high**
Required action: triage Odoo runtime log, fix module, rerun runtime UAT

Signals:
- `Traceback`
- `Failed to load registry`
- `Modules loading failed`

### BLK-006 — Legal RAG answer without citations

Severity: **high**
Required action: enforce refusal or citation-backed answer

Signals:
- `uncited legal answer`
- `citation validator fail`

### BLK-007 — Unreviewed ARLIS COA promoted to production seed

Severity: **high**
Required action: complete COA review workflow

Signals:
- `review_status not approved`
- `missing source hash`

### BLK-008 — Restore drill not completed before production pilot

Severity: **high**
Required action: perform restore drill and attach manifest

Signals:
- `restore_not_tested`
- `missing_restore_evidence`

## RC1 decision

Decision: `[x] GO  [ ] CONDITIONAL GO  [ ] NO-GO`

Required signoffs:

- [x] Project owner
- [x] Odoo technical lead
- [x] Finance product owner
- [x] Security owner
- [x] Operations owner
- [x] Legal knowledge owner
