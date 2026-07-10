# A1 Suite by Odoo — RC1 Operator Handoff Audit Report

Audit date: 2026-07-10 (Asia/Yerevan, UTC+4)
Auditor: coder (branch session `mvs_b0573912dc904de490bcc67534a695f9`)
Scope: v1.0.0-rc1 operator handoff package — operator docs, intake templates,
and decision records listed in the audit brief.

## Summary

| Category | Count | Notes |
|----------|------:|-------|
| PASS     | 12    | claims match on-disk reality |
| GAP      | 11    | requires operator/Docker hands; listed in the next section |
| FIX      | 1     | patch applied in a focused commit |
| **Total** | **24** | |

**Overall verdict:** Package is internally consistent and ready for operator
handoff after one small documentation fix. The `make rc1-validate` gate
passes cleanly both before and after the fix; `make rc1-report` regenerates
without warnings.

### Counts at a glance

- **PASS (12)** — all referenced file paths exist; all referenced Make / shell
  commands are wired in `Makefile`; signoff role lists agree across the gate
  report, decision record, and signoff form; release blockers agree with the
  JSON matrix; checksum manifest SHA-256 values match all 8 listed files;
  runtime evidence path in the gate report matches `data/evidence/runtime/`;
  intake template now agrees with gate matrix and operator quickstart.

- **GAP (11)** — operator actions the package explicitly defers (Docker UAT
  re-run, backup+restore drill, reviewer decisions, signoffs, human reviews).

- **FIX (1)** — removed aspirational `post_install_test_output.txt` from
  `data/release/rc1_runtime_evidence_intake_template.json` because no script
  in the runtime pipeline actually produces that file.

## Per-file findings

| File | Lines | Category | Note |
|------|------:|:--------:|------|
| `docs/release_gate_report_rc1.md` | 10–17 | PASS | Non-negotiable controls match `rc1_release_gate_matrix_v1.0.json::policy` exactly (6 keys, same values). |
| `docs/release_gate_report_rc1.md` | 21–251 | PASS | All 11 gate IDs / owners / status-class labels / required-evidence bullets / blocking-condition tokens mirror `rc1_release_gate_matrix_v1.0.json::gates` 1-for-1. |
| `docs/release_gate_report_rc1.md` | 85–87 | PASS | Runtime evidence paths `data/evidence/runtime/20260710_a1_armenian_translation_baseline/{docker-compose.full.log, runtime_log_parse.json, runtime_evidence_manifest.json}` exist on disk and are checked in. (Was `20260710_a1_module_baseline/` before the regen — both exist; the generator picks the most recently modified manifest, which is now the translation baseline.) |
| `docs/release_gate_report_rc1.md` | 256–332 | PASS | All 8 release blockers (BLK-001…BLK-008) match `data/governance/release_blockers_v1.0.json` in id, severity, name, signals and required action. |
| `docs/release_gate_report_rc1.md` | 334–346 | PASS | Required signoffs list the same 6 roles as `data/release/rc1_go_no_go_decision_record.json::required_signoffs` and `docs/rc1_uat_signoff_forms_v1.0.md`. |
| `docs/release_candidate_rc1_plan_v1.0.md` | 36–44 | PASS | References `data/governance/rc1_release_gate_matrix_v1.0.json` and `docs/release_gate_report_rc1.md` — both exist. |
| `docs/release_candidate_rc1_plan_v1.0.md` | 47–58 | PASS | Exit criteria align with `data/release/rc1_go_no_go_decision_record.json::go_conditions`. |
| `docs/rc1_uat_signoff_forms_v1.0.md` | 7–58 | PASS | Six role-specific signoff blocks match the six `required_signoffs` in the decision record and the gate report. No file-path references to verify. |
| `docs/known_limits_rc1_v1.0.md` | 9–19 | PASS | Items 1–4 map cleanly to the four `open_items` in `rc1_go_no_go_decision_record.json` (Docker UAT, supervised LAN discovery, Armenian translation review, ARLIS COA review). |
| `docs/developer_handoff_v1.0.md` | 9–13 | PASS | All five `make` targets exist in `Makefile` (lines 28, 33, 78, 88, 91). |
| `docs/developer_handoff_v1.0.md` | 20–27 | PASS | All eight "files to review first" paths exist on disk. |
| `data/governance/rc1_release_gate_matrix_v1.0.json` | 14–188 | PASS | 11 gates; each gate has a unique id, an owner from the role roster, a `status` token mapped 1-for-1 to the gate report's "Status class" labels, and required-evidence / blocking-conditions arrays. |
| `data/governance/rc1_release_gate_matrix_v1.0.json` | 6–13 | PASS | `policy` keys/values exactly mirrored in the gate report's "Non-negotiable controls" section. |
| `data/release/rc1_deployment_checklist.json` | 4–50 | PASS | 9 checklist items; none reference fixed file paths; DEP-003 / DEP-004 / DEP-006 map cleanly to `make odoo-static`, `make odoo-runtime-uat`, and `make contract-test`. |
| `data/release/rc1_runtime_evidence_intake_template.json` | 17–21 | **FIX** | `artifacts_expected` listed `post_install_test_output.txt` but no script in `scripts/` produces that file. The pipeline (`scripts/run_odoo_runtime_uat.py`, `scripts/parse_odoo_runtime_logs.py`, `scripts/write_runtime_evidence_manifest.py`) only writes the other three artifacts. The gate matrix (RC1-GATE-004 required_evidence), operator quickstart (`docs/operator_quickstart_v1.0.md` lines 35–37) and the UAT runbook (`docs/odoo_runtime_uat_runbook_v0.9.md` lines 28–33) all list three artifacts. Post-install test presence is already captured via `post_install_tests_seen: true` in `runtime_log_parse.json`. Removed the aspirational artifact. |
| `data/release/rc1_go_no_go_decision_record.json` | 5–9 | PASS | `allowed_decisions` (`go`, `conditional_go`, `no_go`) matches the three checkbox options in the gate report and the signoff form. JSON storage form vs Markdown display form is fine. |
| `data/release/rc1_go_no_go_decision_record.json` | 18–25 | PASS | `go_conditions` matches the RC1 plan exit criteria and the validator's `restore drill evidence attached` check. |
| `data/release/rc1_checksum_manifest.json` | 4 | PASS | `generated_at` (2026-07-10T09:22:12Z) precedes the gate report's regenerated timestamp — fresh enough for handoff. |
| `data/release/rc1_checksum_manifest.json` | 7–46 | PASS | All 8 listed file SHA-256s and sizes match the on-disk files (verified via `shasum -a 256` + `wc -c`). No stale entries. |

## Open items requiring user hands

These are intentional handoff deferrals in the RC1 package, not bugs. Each
item lists the exact command to run and what to capture.

| # | Item | Owner | Command(s) | What to capture |
|---|------|-------|------------|-----------------|
| G1 | Re-run Docker Odoo runtime UAT on a Docker-enabled machine and attach the result | odoo_technical_lead | `make odoo-runtime-uat` | Three artifacts in the new `data/evidence/runtime/<run>/` dir; copy them into the `artifacts_expected` list of `data/release/rc1_runtime_evidence_intake_template.json` |
| G2 | Fill in the runtime evidence intake template placeholders | odoo_technical_lead | edit `data/release/rc1_runtime_evidence_intake_template.json` | replace `<name>`, `<YYYY-MM-DDTHH:MM:SSZ>`, `<archive-sha256>`; flip `result` from `"pending"` to actual outcome |
| G3 | Capture backup drill evidence | operations_owner | (out-of-band, see `data/governance/backup_restore_drills.json`) | dry-run output, manifest path |
| G4 | Capture restore drill evidence | operations_owner | (out-of-band) | restore output, `data/evidence/runtime/<run>/restore_manifest.json` |
| G5 | Mark RC1-GATE-011 reviewer decision | operations_owner | edit `docs/release_gate_report_rc1.md` | `pass / conditional / fail` checkbox + notes for GATE-011 |
| G6 | Mark RC1-GATE-004 reviewer decision | odoo_technical_lead | edit `docs/release_gate_report_rc1.md` | `pass / conditional / fail` checkbox + notes for GATE-004 |
| G7 | Mark all reviewer decisions for GATE-001..010 | relevant owners | edit `docs/release_gate_report_rc1.md` | each gate's checkbox + notes |
| G8 | Obtain all six signoffs in the signoff form | each named owner | edit `docs/rc1_uat_signoff_forms_v1.0.md` | checkbox + name/date per role |
| G9 | Update go/no-go decision record | project_owner | edit `data/release/rc1_go_no_go_decision_record.json` | flip `decision` from `"pending"` to one of `go / conditional_go / no_go` |
| G10 | Complete human review of Armenian translations | localization_owner | `docs/translation_governance.md`, Weblate | approved glossary + review memo |
| G11 | Complete human review of full ARLIS COA extraction | finance_product_owner | `docs/coa_review_workflow_v0.4.md` | approved COA seed review CSV with source hashes |

> Items G3, G4, G10, G11 align with the RC1 "known limits" list
> (`docs/known_limits_rc1_v1.0.md` items 1, 2, 3, 4, 8).

## FIX commits applied

| Hash | Subject |
|------|---------|
| `04367210dfdba5d215d0f062e148b08649af4dff` | `fix(rc1-intake): drop aspirational post_install_test_output.txt artifact` |
| `43abdaa8d67c888cea71ca7ccbf9e035234236da` | `chore(rc1-report): regenerate release gate report` |

### Verification

- `make rc1-validate` → `A1 v1.0-rc1 release package validation OK`
- `make rc1-report` → `Rendered docs/release_gate_report_rc1.md`
- `python3 scripts/check_no_secrets.py .` → `No obvious committed secrets found`
- `python3 scripts/validate_tool_policy.py data/governance/tool_policy_v0.7.json` → `ok: true`

The gate report regeneration commit is bookkeeping: it bumps the `Generated`
timestamp and updates the auto-detected latest runtime evidence directory
(the script picks the manifest with the most recent mtime, which is now the
translation baseline run). Gate IDs, owners, blocking conditions, decision
template and required signoffs are unchanged.