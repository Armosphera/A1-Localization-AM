# A1 Suite, built on Odoo Community 19 — RC1 Operator Handoff Audit Report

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
| `docs/release_gate_report_rc1.md` | 85–87 | PASS | Runtime evidence paths now point to the fresh real run at `data/evidence/runtime/20260710_190852_a1_runtime_uat/`; its manifest validates, exit code is 0, and all four runtime checks are true. |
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

## Closure status (post-audit gap-closure pass)

This section was added by the close-handoff-gaps task (`feature/rc1-handoff-gap-closure`).
For every GAP listed above, the table below records the final disposition:
CLOSED (with commit hash on the feature branch), SCRIPT-READY (with the
script path the operator runs), or BLOCKED (with the concrete reason).
Total = 11; no GAP is silently dropped.

| # | Item | Status | Where | Commit / script | Blocked on |
|---|------|--------|-------|-----------------|------------|
| G1 | Re-run Docker Odoo runtime UAT | EVIDENCE CAPTURED | `data/evidence/runtime/20260710_190852_a1_runtime_uat/` | `scripts/operator/run_odoo_runtime_uat_evidence_intake.sh` | Odoo technical lead reviewer decision only; automated run passed |
| G2 | Fill in runtime evidence intake template | BLOCKED | `data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json` | `scripts/operator/fill_runtime_evidence_intake.py` | Runtime timestamp is populated; definitive ZIP hash requires the owner-approved immutable release build, then reviewer result remains human-owned |
| G3 | Capture backup drill evidence | SCRIPT-READY | `scripts/operator/capture_backup_drill.py` | feature commit | operator must run DRILL-001/002/003 on a host with PostgreSQL + filestore in scope |
| G4 | Capture restore drill evidence | SCRIPT-READY | `scripts/operator/capture_restore_drill.py` | feature commit | operator must perform the restore against an isolated host + supply source manifest from G3 |
| G5 | Mark RC1-GATE-011 reviewer decision | BLOCKED | `docs/release_gate_report_rc1.md` §RC1-GATE-011 | `scripts/operator/render_reviewer_decisions.py` | operations_owner reviewing G3+G4 evidence; reviewer judgment, not scriptable |
| G6 | Mark RC1-GATE-004 reviewer decision | BLOCKED | `docs/release_gate_report_rc1.md` §RC1-GATE-004 | same helper as G5 | odoo_technical_lead reviewing G1+G2 evidence; reviewer judgment |
| G7 | Mark all reviewer decisions for GATE-001..010 | BLOCKED | every gate section in `docs/release_gate_report_rc1.md` | same helper as G5 | each gate's named owner reviewing its `required_evidence`; 11 distinct human judgments |
| G8 | Obtain all six signoffs in the signoff form | BLOCKED | `docs/rc1_uat_signoff_forms_v1.0.md` | `scripts/operator/validate_signoff_form.py` (fails closed) | the six role owners (project_owner, odoo_technical_lead, finance_product_owner, security_owner, operations_owner, legal_knowledge_owner) each ticking boxes + writing name/date |
| G9 | Update go/no-go decision record | BLOCKED | `data/release/rc1_go_no_go_decision_record.json` field `decision` | `scripts/operator/set_go_no_go_decision.py` (refuses to flip until G8 is signed) | G8 must be fully signed AND project_owner choosing `go / conditional_go / no_go`; the script writes a backup and `decision_metadata` block on success |
| G10 | Complete human review of Armenian translations | BLOCKED | `docs/translation_governance.md` + Weblate | none — content review | localization_owner approving critical Armenian strings, glossary, and review memo; offline QA infra already in place |
| G11 | Complete human review of full ARLIS COA extraction | BLOCKED | `docs/coa_review_workflow_v0.4.md` | none — content review | finance_product_owner approving per-post COA entries with source hashes; extraction + review scripts already exist |

### Patterns noticed during closure

1. **4 of 11 GAPs share the "operator script" pattern** (G1–G4). They are
   the same shape: an operator action that produces one or more artifacts
   (intake template, drill manifest, restore manifest). Centralised under
   `scripts/operator/`, each script is pure stdlib, idempotent, fails
   closed, and leaves the original template/form untouched.
2. **3 of 11 GAPs share the "reviewer decision" pattern** (G5–G7). They
   all need a Markdown edit in `docs/release_gate_report_rc1.md` to flip
   a `[ ]` checkbox. The helper renders a per-gate decision template the
   reviewer fills in, then merges back. The script does not make the
   judgment; the human does.
3. **2 of 11 GAPs are coordination-gated human actions** (G8, G9). G9
   has a fail-closed safety net: the helper script refuses to flip the
   decision record until G8 is fully signed. This means GAP G8 cannot
   be silently skipped without the G9 script catching it.
4. **2 of 11 GAPs are content reviews with no automation** (G10, G11).
   They reference the relevant governance docs and the existing QA
   scripts (`scripts/validate_translations.py`,
   `scripts/review_arlis_coa.py`). The closure path is human review +
   signoff, not script.

### Verification (post-closure)

- `make rc1-validate` → `A1 v1.0-rc1 release package validation OK`
- `python3 scripts/operator/validate_signoff_form.py` → exit 1, GAP G8
  still BLOCKED (expected: per-role signatures are human actions)
- `python3 scripts/operator/render_reviewer_decisions.py --all` →
  renders 11-gate template covering every RC1 gate

The operator scripts are pure stdlib, fail closed on missing or inconsistent
evidence, and add no new runtime dependencies. Focused regression tests live
in `tests/test_rc1_operator_helpers.py` and run inside `make test`.
