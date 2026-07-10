# RC1 Handoff Gap Closure Runbook

This runbook documents the closure status of every GAP item the RC1 handoff
audit (`docs/rc1_handoff_audit_report.md`) raised. For each GAP it lists
exactly what blocks progress and which script (if any) the operator can run
to advance the closure.

The "blocked on" line is the load-bearing marker — every GAP has a concrete
reason it is not yet closed, and a concrete next action. No GAP is silently
dropped.

## Quick reference table

| # | Item | Status | Where to act | Helper script |
|---|------|--------|--------------|----------------|
| G1 | Re-run Docker Odoo runtime UAT | SCRIPT-READY | `scripts/operator/run_odoo_runtime_uat_evidence_intake.sh` | wraps `make odoo-runtime-uat` + intake fill |
| G2 | Fill in runtime evidence intake template | SCRIPT-READY | `scripts/operator/fill_runtime_evidence_intake.py` | reads manifest, writes filled template |
| G3 | Capture backup drill evidence | SCRIPT-READY | `scripts/operator/capture_backup_drill.py` | scaffolds evidence form + manifest |
| G4 | Capture restore drill evidence | SCRIPT-READY | `scripts/operator/capture_restore_drill.py` | scaffolds `restore_manifest.json` |
| G5 | Mark RC1-GATE-011 reviewer decision | BLOCKED | `docs/release_gate_report_rc1.md` | `scripts/operator/render_reviewer_decisions.py` |
| G6 | Mark RC1-GATE-004 reviewer decision | BLOCKED | `docs/release_gate_report_rc1.md` | same as G5 |
| G7 | Mark all reviewer decisions for GATE-001..010 | BLOCKED | `docs/release_gate_report_rc1.md` | same as G5 |
| G8 | Obtain all six signoffs in the signoff form | BLOCKED | `docs/rc1_uat_signoff_forms_v1.0.md` | `scripts/operator/validate_signoff_form.py` |
| G9 | Update go/no-go decision record | BLOCKED | `data/release/rc1_go_no_go_decision_record.json` | `scripts/operator/set_go_no_go_decision.py` |
| G10 | Complete human review of Armenian translations | BLOCKED | `docs/translation_governance.md`, Weblate | n/a — content review |
| G11 | Complete human review of full ARLIS COA extraction | BLOCKED | `docs/coa_review_workflow_v0.4.md` | n/a — content review |

## Per-GAP entries

### G1 — Re-run Docker Odoo runtime UAT

**Status:** SCRIPT-READY.
**Script:** `scripts/operator/run_odoo_runtime_uat_evidence_intake.sh`.
**What it does:** runs `make odoo-runtime-uat`, validates the produced
manifest, and stamps the operator name + archive SHA-256 into a filled
intake template.
**Blocked on:** a Docker-enabled dev/UAT machine with the `odoo:19` and
`postgres:15` images reachable. The script fails closed with a clear
error if `docker info` is not reachable.
**Operator command:**

```bash
OPERATOR="<your name>" bash scripts/operator/run_odoo_runtime_uat_evidence_intake.sh
```

### G2 — Fill in the runtime evidence intake template

**Status:** SCRIPT-READY.
**Script:** `scripts/operator/fill_runtime_evidence_intake.py`.
**What it does:** reads the runtime evidence manifest, computes the
archive SHA-256, and writes a filled intake template named
`data/release/rc1_runtime_evidence_intake_<run-dir>.json`. The original
template stays clean as a reference.
**Blocked on:** G1 must produce a run dir first. If no local zip is
present, the script writes `<archive-sha256>` as a placeholder and the
operator supplies it manually.
**Operator command (after G1):**

```bash
python3 scripts/operator/fill_runtime_evidence_intake.py \
    --latest --operator "<your name>" --result pass
```

### G3 — Capture backup drill evidence

**Status:** SCRIPT-READY.
**Script:** `scripts/operator/capture_backup_drill.py`.
**What it does:** scaffolds an evidence form with the 13 fields from
`docs/backup_restore_dr_runbook.md` §"Evidence template", and a
machine-generated `backup_manifest.json` from `scripts/backup_manifest.py`.
**Blocked on:** the operator must run DRILL-001 (or DRILL-002/003) on a
host with PostgreSQL + Odoo filestore + the release artifact in scope,
and supply the resulting component files (db dump, filestore archive)
as `--components` arguments.
**Operator command:**

```bash
python3 scripts/operator/capture_backup_drill.py \
    --drill-id DRILL-001 \
    --operator "<your name>" \
    --site pilot-uam-01 \
    --release 1.0.0-rc1 \
    --components /var/backups/a1/db.dump /var/backups/a1/filestore.tgz
```

### G4 — Capture restore drill evidence

**Status:** SCRIPT-READY.
**Script:** `scripts/operator/capture_restore_drill.py`.
**What it does:** creates `data/evidence/runtime/<run>/restore_manifest.json`
plus a matching evidence form, in the format the validator expects
(`restore drill evidence attached` is one of the go_conditions).
**Blocked on:** the operator must perform the restore against an isolated
host and supply the source backup manifest from G3.
**Operator command:**

```bash
python3 scripts/operator/capture_restore_drill.py \
    --source-manifest data/evidence/backup/DRILL-001_<ts>/backup_manifest.json \
    --target-host pilot-restore-01 \
    --operator "<your name>"
```

### G5 — Mark RC1-GATE-011 reviewer decision

**Status:** BLOCKED.
**Where to act:** `docs/release_gate_report_rc1.md` §"RC1-GATE-011 —
Deployment, backup, rollback readiness".
**Helper:** `scripts/operator/render_reviewer_decisions.py --gate-ids
RC1-GATE-011` renders a Markdown template the reviewer fills in.
**Blocked on:** the operations_owner reviewing the G3 + G4 evidence and
flipping the `[ ] pass [ ] conditional [ ] fail` checkbox by hand. The
script cannot make a reviewer judgment.
**Operator action:** open the rendered template, write the decision and
notes, then paste them into the matching section of the gate report.

### G6 — Mark RC1-GATE-004 reviewer decision

**Status:** BLOCKED.
**Where to act:** `docs/release_gate_report_rc1.md` §"RC1-GATE-004 —
Odoo runtime UAT evidence".
**Helper:** `scripts/operator/render_reviewer_decisions.py --gate-ids
RC1-GATE-004`.
**Blocked on:** the odoo_technical_lead reviewing the G1 + G2 evidence
and writing a judgment. The automated evidence status is already PASS
(development/UAT only); the reviewer decision is the human layer on top.

### G7 — Mark all reviewer decisions for GATE-001..010

**Status:** BLOCKED.
**Where to act:** every gate section in `docs/release_gate_report_rc1.md`
except GATE-004 and GATE-011 (which have their own GAP entries above).
**Helper:** `scripts/operator/render_reviewer_decisions.py --all` renders
the full template; pass `--gate-ids` for a subset.
**Blocked on:** each gate's named owner reviewing the listed
`required_evidence` items and the `blocking_conditions` tokens, then
writing a decision. Eleven distinct reviewers, eleven distinct judgments.
The script does not make reviewer judgments.

### G8 — Obtain all six signoffs in the signoff form

**Status:** BLOCKED.
**Where to act:** `docs/rc1_uat_signoff_forms_v1.0.md`.
**Helper:** `scripts/operator/validate_signoff_form.py` parses the form
and reports per-role which checkboxes are still `[ ]` and which
`Name/date:` lines are blank. Exit 0 iff the form is fully signed.
**Blocked on:** the six named role owners (project_owner, finance_product_owner,
odoo_technical_lead, security_owner, operations_owner, legal_knowledge_owner)
each ticking their checkboxes and writing their name/date. The script
fails closed: until G8 is closed, G9 cannot be flipped.

**Operator action (verification):**

```bash
python3 scripts/operator/validate_signoff_form.py
```

Exits non-zero with a per-role breakdown if any signature is missing.

### G9 — Update go/no-go decision record

**Status:** BLOCKED.
**Where to act:** `data/release/rc1_go_no_go_decision_record.json` —
field `decision` (currently `"pending"`).
**Helper:** `scripts/operator/set_go_no_go_decision.py` validates the
`allowed_decisions` set, requires every `go_condition` to be
acknowledged, refuses to flip unless the signoff form is fully signed
(G8), writes a backup of the original record, and records
operator/timestamp/notes in a new `decision_metadata` block.
**Blocked on:** G8 being fully signed (the script refuses to flip the
record otherwise) AND the project_owner choosing one of `go /
conditional_go / no_go`. Both layers are human decisions the script
cannot make.

**Operator command (after G8 + reviewer decisions):**

```bash
python3 scripts/operator/set_go_no_go_decision.py \
    --decision go \
    --operator "<project_owner name>" \
    --acknowledge "all critical gates passed" \
    --acknowledge "no release blockers open" \
    --acknowledge "runtime UAT evidence attached" \
    --acknowledge "restore drill evidence attached" \
    --acknowledge "finance import-only controls verified" \
    --acknowledge "legacy ERP MCP remains read-only or separately approved"
```

### G10 — Complete human review of Armenian translations

**Status:** BLOCKED.
**Where to act:** `docs/translation_governance.md`, Weblate project, and
the per-string approval queue.
**Helper:** none. Content review is human-only.
**Blocked on:** the localization_owner (or delegated reviewers)
approving every critical Armenian string, the glossary, and writing a
review memo. The offline QA infrastructure
(`scripts/validate_translations.py`, `scripts/check_po_quality.py`) is
already in place and gates against `critical_untranslated_strings`,
`placeholder_damage`, and `wrong_language_code_assumed` — see
`data/governance/rc1_release_gate_matrix_v1.0.json` GATE-009.
**Operator action:** follow the per-string review workflow in
`docs/translation_governance.md` and attach the Weblate decision memo
to GATE-009 in the gate report.

### G11 — Complete human review of full ARLIS COA extraction

**Status:** BLOCKED.
**Where to act:** `docs/coa_review_workflow_v0.4.md`,
`docs/armenian_coa.md`, and the COA extraction review CSV.
**Helper:** `scripts/extract_arlis_coa.py` and `scripts/review_arlis_coa.py`
produce the candidate COA seed and the review CSV. Neither can mark a
seed as production-approved.
**Blocked on:** the finance_product_owner (or delegated reviewer)
approving every post-by-post COA entry, attaching the source hashes, and
signing the mapping approval trail. The COA review workflow gates against
`unreviewed_coa_seed_promoted`, `source_hash_missing`, and
`old_coa_used_as_current` — see `data/governance/rc1_release_gate_matrix_v1.0.json`
GATE-010.
**Operator action:** follow `docs/coa_review_workflow_v0.4.md` end to end
and attach the approved COA seed review CSV to GATE-010 in the gate report.

## How to use this runbook

1. The operator works the SCRIPT-READY items (G1–G4) first; each one
   produces artifacts that the BLOCKED items (G5–G11) reference.
2. The reviewer decisions (G5–G7) come next; the rendered template
   (`docs/rc1_reviewer_decisions_template.md`) is the human-readable
   checklist.
3. The signoff form (G8) is the cross-role coordination point.
4. The go/no-go decision (G9) is gated on G8 being fully signed — the
   helper script refuses to flip otherwise.
5. The human reviews (G10, G11) are the only items that cannot be
   templated; they have explicit references to the governance docs.
