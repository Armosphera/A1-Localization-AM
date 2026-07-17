# A1 Suite, built on Odoo Community 19 — Model Transfer Handoff

## Final v1.0.0 production pilot GO — 2026-07-11 21:50 Asia/Yerevan

**Decision: GO** (production pilot). Recorded by sole owner Samvel Stepanyan.

| Item | Value |
|------|--------|
| VERSION | `1.0.0` |
| Decision | `go` in `data/release/rc1_go_no_go_decision_record.json` |
| Signoffs | all six roles closed in `docs/rc1_uat_signoff_forms_v1.0.md` |
| Runtime UAT | `data/evidence/runtime/20260710_190852_a1_runtime_uat/` (exit 0) |
| Backup drill | `data/evidence/backup/DRILL-001_20260711-174011/` |
| Restore drill | `data/evidence/runtime/20260711_a1_restore_drill/` (`pg_restore` exit 0, 785 tables, smoke pass) |
| Final ZIP | `../a1-suite-by-odoo-v1.0.0.zip` |
| ZIP SHA-256 | see `data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json` |
| Tag target | annotated `v1.0.0` on the GO commit (after local commit) |

Known limits remain in force (`docs/known_limits_rc1_v1.0.md`). Official accounting
stays outside Odoo. Continuous translation/COA content review continues post-GO.
Large dump/filestore binaries stay under `/tmp/a1-v1-drill/` (hashes in backup
manifest); they are not committed.

## Continuation — 2026-07-11 21:40 Asia/Yerevan

Picked up after closeout. Verified live state and advanced the next
automatable RC1 items. Superseded by the final GO section above.

### Verified live state

| Item | Value |
|------|--------|
| Branch | `main` (clean before this continuation; dirty with G2/review pack below) |
| HEAD | `1f1857cf` — docs(handoff): record merged and pushed rc1 state |
| Remote | `origin` → `https://github.com/Armosphera/A1-Suite-by-Odoo.git` |
| Divergence | `origin/main...main` = `0 0` |
| Tags | `v0.2.0` … `v0.7.0`, `v1.0.0-rc1` (no stale `v1.0.0` / `v1.1.0`) |
| Gates | `make test` green; `make rc1-validate` green; `make secrets` green |
| Docker | available |

D/E remote reconcile, merge, push, and RC1 tag push are **done**. Do not
re-open the pension-am origin story; `legacy-origin` preserves it.

### Advanced this session

1. **G2 ZIP hash filled** from a reproducible two-build of clean
   `main@1f1857cf` (`SOURCE_DATE_EPOCH` = commit time). Identical SHA-256:
   `fac5121601c50859e88125a38f77500332798c6e07a6150759f612e74e0a5be8`.
   Archive: `../a1-suite-by-odoo-local.zip` (sibling of the repo).
   Intake:
   `data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json`
   — `result` still `pending` (human reviewer).
2. **G5–G7 reviewer pack generated:**
   `docs/rc1_reviewer_decisions_template.md` (11 gates).
3. **Docs aligned with reality:** gap runbook G2, known limits §1,
   go/no-go `open_items` (runtime UAT no longer listed as “not run”).
4. **G8 probe:** all six signoff roles still open
   (`validate_signoff_form.py` exit 1).

### Still blocked on humans (cannot script judgment)

| ID | Owner | Action |
|----|-------|--------|
| G3/G4 | operations_owner | Real backup + restore drills with host evidence |
| G5–G7 | named gate owners | Fill reviewer template → merge into gate report |
| G8 | six role owners | Sign `docs/rc1_uat_signoff_forms_v1.0.md` |
| G9 | project_owner | `set_go_no_go_decision.py` after G8 |
| G10 | localization_owner | Armenian translation review (Weblate) |
| G11 | finance_product_owner | ARLIS COA post-by-post review |
| T4 | release_manager | Cut annotated `v1.0.0` **only after** GO / CONDITIONAL GO |
| T5 | verifier | Final package + checksum regen on the immutable tag tip |

### Recommended owner next move

1. Assign the six signoff roles (or self-sign if single-owner pilot).
2. Odoo technical lead: review runtime evidence + intake hash →
   RC1-GATE-004 pass/conditional/fail.
3. Operations: run G3/G4 on a real backup host when ready.
4. Do **not** cut `v1.0.0` or claim production GO until G8+G9 close.
5. After GO: bump `VERSION` → regen checksums/package on that commit →
   annotated `v1.0.0` → owner push.

### Uncommitted work from this continuation (owner review before commit)

```text
 M data/release/rc1_go_no_go_decision_record.json
 M data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json
 M docs/known_limits_rc1_v1.0.md
 M docs/rc1_gap_closure_runbook.md
 M docs/MODEL_TRANSFER_HANDOFF.md
?? docs/rc1_reviewer_decisions_template.md
```

Suggested commit (not created): `docs(rc1): fill G2 intake hash and reviewer pack`.

## Closeout — 2026-07-11 19:40 Asia/Yerevan

- Owner approved commit, merge, push, cleanup, and closeout.
- Local `main` was fast-forwarded to the completed RC1 handoff work and pushed
  to the new private repository:
  `https://github.com/Armosphera/A1-Suite-by-Odoo`.
- The former unrelated remote is preserved as `legacy-origin` and was not
  rewritten. New `origin/main` pointed to `dd76f013` before this closeout-doc
  commit.
- Valid tags `v0.2.0`, `v0.3.0`, `v0.5.0`, `v0.6.0`, `v0.7.0`, and
  `v1.0.0-rc1` were pushed. Stale local `v1.0.0` and unrelated `v1.1.0`
  were deleted and were not pushed.
- The merged feature branch was deleted locally. All `backup/*` branches were
  preserved. The worktree was clean after merge/push cleanup.
- Final `v1.0.0`, definitive runtime-intake ZIP hash, regenerated release
  checksums, and production GO remain intentionally pending on the human
  reviewer/signoff gates. RC1 is pushed; production is not certified.
- The obsolete Mavis owner-decision reminder could not be deleted because the
  Mavis daemon is not running and `mavis start` stalled at its port check. No
  scheduler files were edited manually.

## Codex continuation — 2026-07-11 19:09 Asia/Yerevan

- Formal `pre-commit run --all-files` now passes all seven configured hooks
  through isolated `uvx`; no project environment install was required.
- The first hook pass exposed historical EOF/whitespace drift. The affected
  tracked files were normalized, and the RC1 report, Codex task-plan, and
  static-lint generators were fixed so regeneration remains hook-clean.
- Scoped Ruff checks pass for every changed Python helper/generator/test.
- The untracked T1 harness was reviewed: orchestrator plus coder, verifier,
  and general rein identities/frontmatter are structurally valid. Root
  `AGENTS.md` was corrected to match the current pytest behavior.
- `CHANGELOG.md` now records the operator-safety and pre-commit work.
- Final gates remain green: `make test` (104 passed, 1 skipped),
  `make rc1-validate`, `make secrets`, `make odoo-static`, pre-commit,
  scoped Ruff, Python compile, shell syntax, and `git diff --check`.
- Owner-approved commits now exist for RC1 hardening (`5122b4d1`), baseline
  normalization (`a3c64369`), and the shared harness (`17d51eb8`). The checksum
  manifest in the source tree remains intentionally stale; regenerate it in
  the release worktree after the final immutable tag exists. The remote
  blocker is resolved; human reviewer/signoff actions remain external blockers.
- A same-tag rebuild exposed nondeterministic package timestamps. The release
  manifest and ZIP builders now derive time from `SOURCE_DATE_EPOCH` or the Git
  commit and emit fixed ZIP metadata; focused tests and an isolated two-build
  proof produced byte-identical archives. The fix is committed as `dd76f013`;
  the runtime intake deliberately holds `<archive-sha256>` until the final
  immutable release build exists.
- The full isolated release sequence (`rc1-report`, `rc1-checksums`, `package`)
  was executed twice with the final generator changes and produced identical
  archive SHA-256 values:
  `858e9b02a6cfe0f4e49718607441c9a820d67417470570b80207be8496df2c1b`.
  Ordinary `make test` now renders its gate report under `/tmp` and leaves the
  tracked release report unchanged.

## Codex continuation — 2026-07-10 23:15 Asia/Yerevan

This section supersedes stale working-tree and G1/G2 status statements below;
the original Mavis transfer remains intact as historical context.

- Branch remains `feature/rc1-handoff-gap-closure` at `e7b38b62`; nothing was
  staged, committed, tagged, pushed, or merged.
- The transferred operator helpers were reworked: `--root` now works from
  outside the repo, the runtime wrapper uses its exact run directory and
  `KEEP_VOLUMES`, signoff role parsing no longer reports six phantom missing
  sections, and the go/no-go helper has no force bypass around required
  signoffs.
- Backup/restore helpers now require actual evidence arguments, reject missing
  or internally inconsistent results, and generate complete evidence without
  hand-editing files under `data/evidence/`.
- A real disposable Odoo 19/PostgreSQL 15 runtime UAT passed at
  `data/evidence/runtime/20260710_190852_a1_runtime_uat/`. The manifest exit
  code is 0, all four runtime checks are true, and all four unsafe flags are
  false. Containers, volumes, and the network were removed afterward.
- The filled intake is
  `data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json`.
  The earlier rebuilt ZIP hash was invalidated after same-tag builds proved
  nondeterministic. The current intake correctly leaves `<archive-sha256>` and
  reviewer result `pending` until an approved immutable build exists.
- Verification: `make test` green (104 passed, 1 skipped), `make rc1-validate`
  green, `make secrets` green, focused safety/reproducibility tests 13/13 green.
- `data/release/rc1_checksum_manifest.json` is intentionally not regenerated
  from this dirty working tree. Its gate-report hash is therefore stale until
  the owner-approved commit/tag is created and release artifacts are rebuilt
  from that immutable commit.
- The external blocker is unchanged and was reverified live: `origin/main` is
  still `8b7e7da6`, has no merge base with local `main`, and divergence remains
  23 left / 42 right. A fresh A1 Suite remote URL is still required before the
  remote can be repointed; pushing remains owner-only.

Current worktree includes the rework, new runtime evidence, regenerated gate
report, this handoff, untracked T1 `.harness/` + `AGENTS.md`, and the focused
tests. Review before staging; explicit owner approval is still required before
any commit.

> **Purpose:** drop-in context for another AI model taking over this project.
> Written by `Mavis` (root session `mvs_b0a77e986dcd4950be01d1a24f1127f2`,
> parent root `mvs_7969da00d42845a09a958e3c989cd65c`) on **2026-07-10
> (Asia/Yerevan, UTC+4)** as a clean transfer of state.
> Read end-to-end before touching anything. The "Resume protocol" section
> at the bottom is the only section you need if you just want to keep going.

---

## TL;DR

- **Project:** A1 Suite, built on Odoo Community 19 — Armenian on-premise ERP distribution on
  Odoo 19 Community + A1 custom modules + OCA + import-only finance +
  local legacy-ERP MCP + Armenian legal RAG MCP. Private sovereign
  product, owned by the user (CFO of a large company; writes lowercase
  short sentences, trusts grounded recommendations, expects execution
  not narration).
- **Repo:** `/Users/samvelstepanyan/Documents/Odoo Arm`. Default branch
  is `main`; current working branch is `feature/rc1-handoff-gap-closure`.
- **Working tree:** clean (untracked: `.harness/`, root `AGENTS.md` —
  those are T1's bootstrap deliverable, left for owner review).
- **HEAD (feature branch):** `e7b38b62` — chore(rc1): annotate rc1
  handoff audit report with closure status. 5 commits on top of
  `c8c9f372` (regen at v1.0.0-rc1).
- **HEAD (main, local):** `c8c9f372` — chore(rc1): regenerate release
  artifacts at v1.0.0-rc1. Local-only, never pushed.
- **HEAD (origin/main):** `8b7e7da6` — pension-am project, force-pushed
  by a sibling. **No common ancestor with local main** (the history
  was rewritten wholesale). This is the source of the D/E decision
  below.
- **Tags (8, all local):** v0.2.0, v0.3.0, v0.5.0, v0.6.0, v0.7.0
  (all annotated), v1.0.0 (lightweight, stale — to be replaced at T4),
  v1.0.0-rc1 (annotated, at `4ccf19d8`), v1.1.0 (lightweight, on
  origin-side history).
- **Plan state:** `plan_56cc4ca1` ("A1 Suite v1.0.0 — finalization +
  team bootstrap") is **paused**, waiting for the owner to pick **D
  (keep local)** or **E (re-point origin to a fresh A1-Suite-by-Odoo
  repo + fast-forward)**.
- **My session was repaired mid-cycle;** the visible transcript is
  intact and is the source of truth. I left the previous run
  state in the scratchpad; nothing was lost.

---

## 1. Non-negotiable constraints (the constitution)

Read `AGENTS.md` and `README.md` first. The non-negotiable rules are
hard gates, not suggestions:

1. **No Odoo Enterprise.** No `odoo-enterprise` source, no AGPL-Enterprise
   features, no `_enterprise` addon path. Community + OCA + A1 only.
2. **Finance is import-only.** Armenian accounting is **never** mirrored
   into Odoo accounting models. Imports are quarantined, not posted. The
   blocklist lives in `data/governance/accounting_blocklist.json` and is
   enforced by `scripts/validate_tool_policy.py`.
3. **No real secrets.** `.env` is gitignored; `.env.example` only has
   `change_me` placeholders. `make secrets` must stay green.
4. **MCP services stay local.** Default `MCP_TRANSPORT=stdio`, bind
   `127.0.0.1`. `A1_MCP_NETWORK_EXPOSED=false` is the only safe default;
   flipping it requires a written operator approval in the audit log.
   `A1_ROLE=viewer` is the only safe default.
5. **Legacy ERP discovery is read-only by default.**
   `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` and
   `LEGACY_ERP_WRITE_TOOLS_ENABLED=false` unless an explicit operator
   approval note exists.
6. **No live data in tests.** `LEGACY_ERP_ADAPTER=mock`,
   `LEGACY_ERP_REAL_DISCOVERY_APPROVED=false`,
   `A1_FINANCE_IMPORT_APPROVED=false` are the default posture.
7. **Never hand-edit generated artifacts** under `data/evidence/`,
   `bom/`, or `docs/*_generated.*` — regenerate via the matching
   script.
8. **Pre-commit must pass** before push.
9. **Push is the owner's call.** Do not push. Ever. Owner reviews and
   pushes; you prepare commits and propose them in untracked form.

---

## 2. Current state — exhaustive snapshot

### 2.1 Working tree

```text
$ git status --short --branch
## feature/rc1-handoff-gap-closure
?? .harness/
?? AGENTS.md
```

- `feature/rc1-handoff-gap-closure` (HEAD = `e7b38b62`) — 5 commits
  ahead of `c8c9f372`, all `chore(rc1):` prefix. Contains T3's
  GAP-closure work (runbook + operator scripts + annotated audit).
- `.harness/` and root `AGENTS.md` — T1's bootstrap deliverable,
  intentionally left untracked. Owner reviews before commit.
- The T1 bootstrap has `.harness/reins/{coder,verifier,general}/` plus
  `.harness/agent.md`. No padding — minimum sufficient set.

### 2.2 Branches

| Branch | Tip | Purpose |
|--------|-----|---------|
| `main` | `c8c9f372` | v1.0.0-rc1 regen. Local-only, never pushed. |
| `feature/rc1-handoff-gap-closure` | `e7b38b62` | T3 GAP closure (5 commits). |
| `feature/a1-suite-v2` | `a2c03f8a` | The v0.3.0/v0.5 redo branch, integrated at v0.3.0. |
| `backup/main-pre-reconcile-20260710-184455` | `c8c9f372` | T2's pre-merge backup. Same as main tip. |
| `backup/v0.3.0-pre-redo-20260709` | pre-redo tip | v0.2.0/v0.3.0 state before owner "redo from v0.5 zip". |
| `backup/v0.6.0-pre-v0.7.0` | pre-v0.7 | Pre-v0.7 tag backup. |
| `backup/v0.7.0-pre-v1.0.0-rc1` | pre-rc1 | Pre-rc1 tag backup. |

### 2.3 Tags

| Tag | Type | Points to | Notes |
|-----|------|-----------|-------|
| `v0.2.0` | annotated | pre-redo ancestor | Old v0.2.0 release. |
| `v0.3.0` | annotated | pre-redo ancestor | Old v0.3.0 release. |
| `v0.5.0` | annotated | post-redo tip | After owner "redo from v0.5 zip". |
| `v0.6.0` | annotated | MCP security & threat-model pack | |
| `v0.7.0` | annotated | Developer workbench + CI + SBOM | |
| `v1.0.0-rc1` | annotated | `4ccf19d8` | **MUST stay here.** The RC1 tag. |
| `v1.0.0` | lightweight | `62dc814` | **STALE** — wrong commit, replaced at T4. |
| `v1.1.0` | lightweight | `7af5475` | On origin-side history, not local. |

### 2.4 Backup stash (if any)

`git stash list` should be empty of sibling-WIP. A pre-existing
`stash@{0}` (WIP on feature/changelog: 672eb95) may still be there from
a prior session — owner call to drop or keep.

### 2.5 Cron

One active cron: `plan-56cc4ca1-owner-decision`, TTL 2026-07-24
18:53:01 Asia/Yerevan. Deletes itself on TTL expiry. Its job is to
ping the owner once if D/E hasn't been picked. **Delete it once T5
completes** (or once you decide to abandon the plan).

---

## 3. What's been shipped (read this so you don't re-derive it)

The repo went through five release layers in this branch lifecycle:

| Layer | Tag | What it added |
|-------|-----|---------------|
| v0.2.0 | `v0.2.0` | Pre-`init` baseline (pre-redo state). Superseded. |
| v0.3.0 | `v0.3.0` | First bundled release (T1–T6 tracks, 5 commits). Superseded by v0.5.0 redo. |
| v0.5.0 | `v0.5.0` | **Owner-mandated redo** from `a1-suite-by-odoo-v0.1..v0.5.zip`. 856-file swap, +11884/-410041. All 5 smoke phases green. |
| v0.6.0 | `v0.6.0` | MCP security & threat-model pack. |
| v0.7.0 | `v0.7.0` | Developer workbench + CI + supply-chain + offline mock E2E pack. |
| v1.0.0-rc1 | `v1.0.0-rc1` @ `4ccf19d8` | Release Candidate Control Pack. The handoff target. |

What v1.0.0-rc1 contains (the things you'll be expected to know):

- 8 A1 custom Odoo 19 modules under `addons_a1/` (`l10n_am_*`, finance
  reporting, legacy bridge, security lockdown, translation pack,
  Armsoft import, base branding, COA reference).
- `addons_oca/` — pinned OCA repos. **Do not add unpinned OCA code.**
- `libs/a1_finance_import` and `libs/a1_legacy_discovery` — standalone
  Python libs, `pip install -e .` after `pip install -r requirements.txt`.
- `mcp/a1-legacy-erp-mcp` and `mcp/a1-legal-rag-mcp` — local stdio MCP
  services.
- `rag/` — Armenian legal RAG schemas, ingestion, fixtures, sources.
- `scripts/` — build, test, validation, governance, import, SBOM, E2E
  helpers (one file per concern).
- `tests/` — pytest fixtures + offline acceptance tests.
- `data/` — governance matrices, UAT scenarios, evidence samples,
  intake templates. **Never live customer data.**
- `docs/` — architecture, ADRs, runbooks, sprint plans, RC1 signoff
  and gate reports (incl. this handoff).
- `packaging/` — deployment templates (nginx, systemd, backup,
  postgres, Odoo runtime UAT).
- `RELEASE_MANIFEST.json`, `CHANGELOG.md`, `VERSION`, `Makefile`,
  `pyproject.toml`, `.pre-commit-config.yaml` — repo-level governance.
- **Two untracked top-level files:** `.harness/` (T1 bootstrap) and
  `AGENTS.md` (T1 bootstrap).

---

## 4. The plan — `plan_56cc4ca1`

**Name:** "A1 Suite v1.0.0 — finalization + team bootstrap"
**State:** `paused`, cycle 1, phase `producing`, owner = this session.

### 4.1 Task list

| ID | Title | Status | Assignee | Notes |
|----|-------|--------|----------|-------|
| T1 | Bootstrap `.harness/` agent team | **done** | general | `.harness/reins/{coder,verifier,general}/` + root `AGENTS.md`. Left untracked. |
| T2 | Reconcile main with origin/main | **verifying → INCONCLUSIVE** | coder | Correctly blocked — origin/main was force-pushed to a pension-am project with no common ancestor. **This is the D/E decision.** |
| T3 | Close 11 GAP items in the RC1 handoff audit | **producing** (parked) | coder | `feature/rc1-handoff-gap-closure`, 5 commits, all on disk. Verifier hasn't run yet. |
| T4 | Cut v1.0.0 (final) annotated tag | **blocked** on T2 | coder | Replaces stale lightweight `v1.0.0` at 62dc814. |
| T5 | Final v1.0.0 release gate | **blocked** on T1–T4 | verifier | E2E trust-anchor before owner pushes. |

### 4.2 T2's INCONCLUSIVE verdict (the actual blocker)

```
Local A1-Suite-by-Odoo at c8c9f372.
Origin A1-Localization-AM at 8b7e7da6.
No common ancestor via git merge-base.
23 behind / 42 ahead.
```

The merge was correctly refused as destructive. The 7 pass criteria in
T2's verify_prompt assume a successful merge that the safety rules
(`NEVER rebase main`, `NEVER force-push`) forbid.

### 4.3 The D/E decision

- **D — keep local.** Ship from `c8c9f372` (local main). Push to a
  fresh `A1-Suite-by-Odoo` repo under the owner's control. Local main
  + `feature/rc1-handoff-gap-closure` get merged to a new origin
  remote; tags re-stamped to the new commit hashes (annotated tag MOVE
  is fine for un-pushed tags).
- **E — re-point origin.** Re-point `origin` to a fresh
  `A1-Suite-by-Odoo` repo + fast-forward. Same effect as D but via
  the origin re-point path.

These are functionally equivalent for the v0/v1.0 release. D vs E is
just a question of "do you keep the existing origin name or stand up
a new one."

### 4.4 The 11 GAPs (T3 closure work, already on the feature branch)

From `docs/rc1_handoff_audit_report.md`. All 11 are operator/Docker
hand items, none coder-fixable in the abstract. T3 added a runbook +
operator scripts so each GAP has an explicit `blocked on: <reason>`
marker:

| # | Item | Status post-T3 |
|---|------|----------------|
| G1 | Re-run Docker Odoo runtime UAT | SCRIPT-READY (`scripts/operator/run_odoo_runtime_uat_evidence_intake.sh`) |
| G2 | Fill runtime evidence intake placeholders | SCRIPT-READY (`scripts/operator/fill_runtime_evidence_intake.py`) |
| G3 | Capture backup drill evidence | SCRIPT-READY (`scripts/operator/capture_backup_drill.py`) |
| G4 | Capture restore drill evidence | SCRIPT-READY (`scripts/operator/capture_restore_drill.py`) |
| G5 | Mark RC1-GATE-011 reviewer decision | SCRIPT-READY (`scripts/operator/render_reviewer_decisions.py`) |
| G6 | Mark RC1-GATE-004 reviewer decision | SCRIPT-READY (same script) |
| G7 | Mark all reviewer decisions GATE-001..010 | SCRIPT-READY (same script) |
| G8 | Obtain all six signoffs | SCRIPT-READY (`scripts/operator/validate_signoff_form.py`) |
| G9 | Update go/no-go decision record | SCRIPT-READY (`scripts/operator/set_go_no_go_decision.py`) |
| G10 | Armenian translation human review | BLOCKED (needs Weblate + localization_owner) |
| G11 | ARLIS COA extraction human review | BLOCKED (needs finance_product_owner) |

Runbook: `docs/rc1_gap_closure_runbook.md`. Verify the feature
branch with `make rc1-validate` before trusting any of it.

---

## 5. Key directories (read these first)

- `AGENTS.md` — repo-root agent contract (consumed by every AI agent).
  **Untracked** (T1 left for owner review).
- `README.md` — human-readable project overview + non-negotiable
  constraints.
- `.harness/agent.md` — orchestrator role for this project.
- `.harness/reins/coder/`, `verifier/`, `general/` — the team.
- `docs/rc1_handoff_audit_report.md` — the 12 PASS / 11 GAP / 1 FIX
  audit. Read this before changing anything in the RC1 package.
- `docs/rc1_gap_closure_runbook.md` — the per-GAP runbook that T3
  produced. Pair with `scripts/operator/*.py`.
- `docs/release_gate_report_rc1.md` — the 11 gates, the 8 blockers,
  the 6 signoffs. The trust-anchor doc.
- `docs/developer_handoff_v1.0.md` — what a new developer does first.
- `docs/architecture.md`, `docs/armsoft_import_only_finance.md`,
  `docs/legacy_erp_mcp.md`, `docs/legal_rag_mcp.md`,
  `docs/odoo_runtime_uat_runbook_v0.9.md` — domain deep-dives.
- `data/governance/rc1_release_gate_matrix_v1.0.json` — 11 gates,
  machine-readable.
- `data/governance/release_blockers_v1.0.json` — 8 blockers.
- `data/governance/accounting_blocklist.json` — the finance
  blocklist (NEVER mirror Armenian accounting into Odoo).
- `data/release/rc1_*` — intake templates, signoff forms, decision
  records, checksum manifest.
- `Makefile` — all the gates. `make test` (smoke + policy + mock E2E)
  is the default; `make rc1-validate` is the RC1 release gate;
  `make odoo-static` and `make odoo-runtime-uat` need Docker; `make
  secrets` is the no-secrets scan.
- `scripts/test.sh` — 5-phase smoke (Python syntax, multi-format
  finance import, ledger projection, legacy discovery, legal RAG
  fixture). All offline.
- `scripts/rc1_validate.py` — the RC1 release-package validator.
- `scripts/operator/*.py` — T3's GAP-closure helpers.

---

## 6. Critical commands (copy-paste, run on pickup)

### 6.1 Verify state

```bash
cd "/Users/samvelstepanyan/Documents/Odoo Arm"

# 1. Branch + working tree
git status --short --branch
# Expect: ## feature/rc1-handoff-gap-closure  ?? .harness/ ?? AGENTS.md

# 2. Recent commits on the feature branch
git log --oneline -5

# 3. Main + origin divergence
git rev-parse main origin/main
git rev-list --left-right --count origin/main...main
# Expect: 0  0 if T2 merged, else "23  42" pattern (behind  ahead)

# 4. Tags
git tag -l 'v*' --format='%(refname:short) -> %(objectname:short) (%(objecttype))'

# 5. Plan state
mavis team plan status plan_56cc4ca1 | head -50

# 6. Active cron
mavis cron list 2>&1 | grep plan-56cc4ca1

# 7. Smoke gate
make test                   # = bash scripts/test.sh + make policy + make e2e
# Expect: 5 phases pass, exit 0

# 8. RC1 gate (if main tip is rc1-equivalent)
make rc1-validate           # Expect: "A1 v1.0-rc1 release package validation OK"

# 9. No-secrets scan
make secrets                # Expect: green

# 10. Pre-commit
pre-commit run --all-files  # Expect: all hooks pass
```

### 6.2 Resume protocol (after owner picks D or E)

```bash
cd "/Users/samvelstepanyan/Documents/Odoo Arm"

# (D) Keep local — push to a fresh A1-Suite-by-Odoo repo
git remote set-url origin <new-repo-url>      # owner-supplied
git push origin main feature/rc1-handoff-gap-closure --force-with-lease
# Tags: re-stamp if hashes changed, then push --follow-tags
git push origin v0.2.0 v0.3.0 v0.5.0 v0.6.0 v0.7.0 v1.0.0-rc1

# (E) Re-point origin + fast-forward — same effect via re-point path
git remote set-url origin <new-A1-Suite-by-Odoo-url>
git fetch origin
# (Local main is already where it needs to be; just push.)

# Then resume plan_56cc4ca1:
#   T2 → mark done (the reconcile happened by remote re-point)
#   T3 → verifier pass on the feature branch (already 5 commits on disk)
#   T4 → cut v1.0.0 (final) annotated tag (replaces stale lightweight at 62dc814)
#   T5 → final release gate (RC1-validate, test.sh, make package, sha256 match)
# Then delete the cron:
mavis cron delete mavis plan-56cc4ca1-owner-decision
```

---

## 7. What NOT to do (the landmines)

1. **Don't `git rebase main`.** The ahead commits are published
   intent (RC1 packaging). Rewriting them breaks tag history.
2. **Don't force-push to origin.** The push step is owner-only.
   Period. Even `--force-with-lease` against a sibling's commits is
   forbidden. If a sibling session shipped the feature already,
   read `team-plan-orchestration` memory for the recovery recipe.
3. **Don't hand-edit `RELEASE_MANIFEST.json`, `data/evidence/*`, or
   any `docs/*_generated.*`.** Regenerate via the matching script.
4. **Don't add unpinned OCA code.** The OCA repos are pinned for a
   reason. Unpinned adds introduce ABI drift.
5. **Don't run `make odoo-static` or `make odoo-runtime-uat` unless
   Docker is available.** They'll fail noisily and waste cycles.
6. **Don't flip `A1_MCP_NETWORK_EXPOSED`, `A1_ROLE=operator`,
   `LEGACY_ERP_WRITE_TOOLS_ENABLED`, or
   `A1_FINANCE_IMPORT_APPROVED` to "true" without a written operator
   approval in the audit log.** These are gated for a reason.
7. **Don't mirror Armenian accounting into Odoo accounting models.**
   The blocklist exists; the validator enforces it; the project
   covenant forbids it.
8. **Don't `git checkout --` the regenerable artifact trio** unless
   you intend to immediately re-run the generator. The trio is
   `RELEASE_MANIFEST.json` + `data/release/rc1_checksum_manifest.json`
   + the regenerated portion of the gate report.
9. **Don't commit `.harness/` or root `AGENTS.md` without owner
   review.** T1 left them untracked on purpose. Owner reviews +
   commits.
10. **Don't delete `backup/*` branches.** They are the safety net
    for every destructive operation in this lifecycle.

---

## 8. Memory pointers (re-usable lessons)

The next model should know these are in the cross-project memory
(`/Users/samvelstepanyan/.mavis/agents/mavis/memory/MEMORY.md`):

- **User communication style** (CFO, lowercase short sentences,
  "go as you recommend" = trust-based approval, no narration).
- **Verify-before-design / don't trust recall** — git log + repo
  state are source of truth, not memory.
- **Sibling landrace + release-tag-collision** — a sibling Mavis
  session may have shipped the feature already. Pre-check tags +
  origin/main before integration. Recovery recipe is in the same
  memory entry.
- **Mavis daemon flaps** — outbound `mavis communication send`
  may fail while inbound to parent keeps working. If it flaps, hold
  ACKs in scratchpad; don't spam retries.
- **Concurrent Mavis sessions sharing TESTDIR** — silent sqlite DB
  lock. Use `TESTDIR=$(mktemp -d -t <prefix>-XXXXXXXX)`.
- **Repo redo from attached archives** — the recipe used for
  v0.3.0 → v0.5 zip redo (856-file swap). Read before doing
  another redo.

The team_memory layer (in this session's system prompt) has three
project-specific lessons worth keeping:

- **coder:** release-package audit, doc-vs-pipeline artifact
  divergence.
- **general:** verify-before-trust, document every deviation, push
  is the gate.
- **verifier:** adversarial probe bisect, mock-vs-schema drift is
  the default assumption, "tag-stale + tree-dirty + artifact-half-built"
  trio detection, re-verify producer-stated test counts.

---

## 9. What to do right now (next 60 seconds)

If the owner has not yet picked D or E:

1. Run `mavis team plan status plan_56cc4ca1 | head -20` to confirm
   the plan is still paused.
2. Run `git status --short --branch` to confirm working tree is
   still clean + untracked `.harness/` + `AGENTS.md`.
3. Run `make test` to confirm the smoke gate is still green
   (fastest sanity check).
4. Stand by for the D/E decision. Do NOT start T4 or T5 — they're
   blocked on T2 finishing the reconcile.

If the owner HAS picked D or E:

1. Execute the D or E block in §6.2.
2. Run `make rc1-validate` to confirm the gate is still green post-
   push (T2's verifier should now be re-runnable).
3. Resume `plan_56cc4ca1` via `mavis team plan resume` (or whatever
   the current plan-control command is — verify with
   `mavis team plan --help`).
4. T3's verifier should pass on the 5 commits already on the
   feature branch. T4 + T5 then unblock.
5. Delete the cron once T5 completes:
   `mavis cron delete mavis plan-56cc4ca1-owner-decision`.

---

## 10. Key SHAs (cheat sheet)

```text
# Branches
main:                              c8c9f372
feature/rc1-handoff-gap-closure:   e7b38b62
feature/a1-suite-v2:               a2c03f8a
backup/main-pre-reconcile-...:     c8c9f372
backup/v0.3.0-pre-redo-20260709:   pre-redo tip
backup/v0.6.0-pre-v0.7.0:          pre-v0.7 tip
backup/v0.7.0-pre-v1.0.0-rc1:      pre-rc1 tip

# Tags
v0.2.0 (annotated)         pre-redo
v0.3.0 (annotated)         pre-redo
v0.5.0 (annotated)         post-redo
v0.6.0 (annotated)         MCP pack
v0.7.0 (annotated)         dev workbench + CI
v1.0.0-rc1 (annotated)     4ccf19d8  <-- DO NOT MOVE
v1.0.0 (lightweight)       62dc814   <-- STALE, replaced at T4
v1.1.0 (lightweight)       7af5475    <-- origin-side only

# Remotes
origin  https://github.com/Armosphera/A1-Localization-AM.git
         (was odoo-armenia.git; renamed because of repo-not-found)
         SamStep74 has 403 on push to this URL.

# Plan
plan_56cc4ca1              paused, waiting on D/E
T1 done, T2 INCONCLUSIVE, T3 producing (parked), T4/T5 blocked

# Cron
plan-56cc4ca1-owner-decision  TTL 2026-07-24 18:53:01
```

---

## 11. Resume protocol (one-screen TL;DR)

The next model that picks this up needs to know exactly three things:

1. **The project is paused on a D vs E owner decision** about how
   to reconcile local main (c8c9f372, RC1) with origin/main
   (8b7e7da6, pension-am, no common ancestor). The plan
   `plan_56cc4ca1` is parked. Cron
   `plan-56cc4ca1-owner-decision` pings the owner about it.

2. **The non-negotiable constraints in §1 are the constitution.**
   No Odoo Enterprise. Finance import-only. No real secrets. MCP
   local-only. Armenian accounting stays outside Odoo. Push is
   owner-only. Verify-before-design. Test before push.

3. **After D or E lands,** execute §6.2, then resume T2 → T3 → T4
   → T5 in plan_56cc4ca1. Delete the cron once T5 completes.
   Everything you need to verify state and run the gates is in
   §6.1. The landmines are in §7. The repo is the source of
   truth for everything else.

That's the transfer. Welcome to the project. The CFO is direct,
trusts grounded recommendations, and expects execution. Don't
narrate — drive.
