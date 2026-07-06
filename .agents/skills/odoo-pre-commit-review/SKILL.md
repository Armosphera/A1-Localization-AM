---
name: odoo-pre-commit-review
description: Pre-commit review and polish for the Odoo Arm custom-addons suite (l10n_am_* modules). Use whenever the user says "improve before commit", "review before commit", "polish", "clean up", "lint", "is this safe to commit?", or otherwise wants uncommitted Odoo changes checked before staging/committing. Triggers on any commit-adjacent phrasing in this repo — even when the user doesn't explicitly say "Odoo".
---

# Odoo Arm — Pre-Commit Review

A project-specific review workflow for the Odoo Armenia workspace (`custom-addons/l10n_am_*` + `tools/` + `Dockerfile` + `compose.prod.yaml`). The point is: **before you `git add`, catch the things Odoo cares about that a generic reviewer misses.**

This is *not* a generic code-style skill. It encodes conventions that are actually enforced by this repo's `tools/ci.sh` pipeline, the Odoo 19 framework, and the safety story in `custom-addons/REVIEW.md`.

## When to run

- The user mentions commit, push, PR, polish, or review in this repo.
- `git status` shows untracked or modified files under `custom-addons/`, `tools/`, or top-level (`Dockerfile`, `compose*.yaml`, `OPERATIONS.md`).

**Do not run if:** the change is purely under `upstream/odoo/` (that's a shallow clone of Odoo Community — don't edit it), or under `docs/` only (markdown — different concerns, lighter review).

## The 6 checkpoints

Run them in order. Each has a *what to check* and a *how to verify*. Don't move past a failing check without either fixing it or explicitly telling the user "checkpoint N failed: <reason>, want me to fix or proceed?".

### 1. Manifest correctness (`__manifest__.py`)

For every changed or new module under `custom-addons/`:

- ✅ Valid Python dict, `installable: True`, `license` set (this repo uses `LGPL-3`).
- ✅ `version` follows Odoo convention `19.0.X.Y.Z` (major Odoo 19, then module semver). Public-facing semver is the second digit — bump it if behavior changed.
- ✅ Every file referenced in `data: [...]`, `demo: [...]`, `qweb: [...]`, `assets: [...]` actually exists at that path relative to the module. Missing files break `-u` upgrade.
- ✅ New models added in this commit's Python files have matching entries in `data/security/ir.model.access.csv` (checkpoint 3 covers this in depth).
- ✅ If you added a new `*.xml` data file, it's listed in `data: [...]` — Odoo won't load it otherwise.

```bash
# list manifests touched by this change
git status --porcelain | awk '{print $2}' | grep '__manifest__.py$'
# verify each data path resolves
python3 -c "import ast,sys,pathlib; m=ast.literal_eval(open(sys.argv[1]).read()); [pathlib.Path(sys.argv[1]).parent.joinpath(p).resolve().stat() for p in m.get('data',[])]; print('ok')" <manifest>
```

### 2. View XML well-formedness + Odoo 19 syntax

The repo uses Odoo 19 modern syntax. Common drift in hand-written views:

- ✅ `<list>` not `<tree>` (Odoo 17+ renamed it).
- ✅ `<form>`, `<kanban>`, `<search>` wrappers inside `<field name="arch" type="xml">`.
- ✅ Every `<record id="...">` has a unique `id` within its file; if it overrides an existing view, it has `inherit_id` ref.
- ✅ No leftover `<tree>` strings from copy-paste (search for the literal `<tree` — almost always wrong).
- ✅ XML parses (the most common silent failure mode for `-u` upgrades).

```bash
python3 -c "import xml.etree.ElementTree as ET,sys; ET.parse(sys.argv[1])" <view.xml>
grep -rn '<tree' custom-addons/  # should return nothing in modern code
```

### 3. Security (`ir.model.access.csv`) — the most-missed check

Every new model `_name = "l10n_am.something"` **must** have at least one ACL row. A missing row means `AccessError` on first read in production. The CSV format:

```
id,name,model_id:id,group_id:id,perm_read,perm_write,perm_create,perm_unlink
```

- ✅ For each new model in this change, search the module's `security/ir.model.access.csv` for `model_l10n_am_something`.
- ✅ The `model_id:id` column references `model_<model_name_with_underscores>` — must match the `_name` exactly.
- ✅ Prefer least privilege: most modules in this repo need only `perm_read=1` for the baseline user and full CRUD for `account.group_account_manager` or a custom group.
- ✅ If the model stores anything that could be PII (partner identifiers, tax IDs, bank account numbers), default to **no access for non-admin groups** and document why in REVIEW.md.

### 4. Test coverage

This repo's contract: **every new model or non-trivial method gets a test.** Tests live in `<module>/tests/test_*.py` and use the `@tagged("post_install", "-at_install", "<module>")` convention so `tools/ci.sh` picks them up via `--test-tags=/<module>`.

- ✅ New model → at least one `tests/test_<feature>.py` exercising create/search/write constraints.
- ✅ Tests don't depend on live network (providers stubbed, fixtures used). External calls go through a seams the test mocks.
- ✅ Tests don't store PII or real taxpayer IDs — use obviously-fake fixtures (`"1234567890"` style).
- ✅ `tools/smoke.sh --module <module>` passes locally before commit. If you can't run it (no Docker), say so explicitly — don't claim green when you didn't verify.

```bash
# fast: just the touched module
tools/smoke.sh --module l10n_am_external_finance
# full pipeline (slow, ~minutes)
tools/ci.sh
```

### 5. Safety invariants (project-specific)

These come from `custom-addons/REVIEW.md` and are non-negotiable for this project:

- ✅ **No PII in fixtures or demo data.** Partner identifiers in test fixtures must be obviously fake.
- ✅ **External-finance / bank-import modules stay read-only / metadata-only.** Don't introduce a `write` or `create` on `account.move` / `account.move.line` from these modules without explicit owner approval — that breaks the "source-of-record without Odoo postings" design.
- ✅ **Identity-validation candidates stay review-only.** The fields `metadata_only`, `review_only`, `enforcement_blocked` on `l10n_am.identity.validation.rule` must stay `True` on seeded rows; `enforce_on_partner` / `enforce_on_import` must stay `False`. Don't "fix" this by flipping them.
- ✅ **Tax / e-invoice reports stay DRAFT until state=reviewed.** Don't strip the "DRAFT — NOT FOR FILING" watermark logic.
- ✅ **XML parsers use `defusedxml` or a stdlib fallback that forbids DTD + external entities.** New XML parsers must follow the same pattern (see `l10n_am_bank_import` for the reference).
- ✅ **No new dependencies without explicit owner approval.** Check `pyproject.toml` / `__manifest__.py` `external_dependencies` — additions are a review conversation, not an auto-decision.

### 6. Docs + changelog alignment

- ✅ `CHANGELOG.md` `[Unreleased]` section has an entry matching the change.
- ✅ If a new model/field was added, `custom-addons/REVIEW.md` cross-module table or the relevant module README mentions it.
- ✅ `OPERATIONS.md` doesn't need an entry for code-only changes, but anything operator-facing (new wizard, new cron, new env var, new compose file) should be reflected there.

## Decision: fix or report?

For each checkpoint failure:

1. **Trivial fix** (typo, missing import, wrong tag, missing CSV row) — **fix it**, mention what you fixed.
2. **Judgment call** (architecture choice, security trade-off, scope creep) — **report it**, propose 2 options, let the user decide.
3. **Project-safety invariant violation** (any of checkpoint 5) — **never auto-fix to "make it pass"**. Stop and explain why the change conflicts with the documented safety story. The user may have a legitimate reason, but it needs to be a deliberate decision.

## After review passes

Once all 6 checkpoints pass (or the user has explicitly accepted every reported issue):

1. `git status` — confirm what's about to be staged.
2. **Group logically**: a single commit for one coherent change. Don't lump unrelated modules together. If `git status` shows changes across `l10n_am` + `l10n_am_external_finance` + a top-level `Dockerfile`, those are likely **three separate commits** unless they're all part of one feature.
3. Propose commit message(s) following the repo's convention (look at `git log --oneline -10` — it uses `WIP: <summary>` for in-progress work).
4. **Don't commit until the user confirms.** Show them `git diff --cached` after staging, before the actual `git commit`.

## What not to do

- ❌ Don't edit anything under `upstream/odoo/` — it's a shallow clone of Odoo Community, not your code.
- ❌ Don't strip the safety flags described in checkpoint 5 even if they look "redundant".
- ❌ Don't run `tools/ci.sh` automatically — it boots Docker and takes minutes. Run `tools/smoke.sh --module X` for a quick check, or ask before invoking the full pipeline.
- ❌ Don't add new dependencies, new modules, or new top-level directories without explicit owner approval — these are scope decisions.
- ❌ Don't claim tests pass if you didn't run them. Say "couldn't verify — needs Docker" and let the user decide.

## References (read on demand)

- `custom-addons/REVIEW.md` — the cross-module safety story and review table. Read this if checkpoint 5 is unclear or you're unsure whether a change violates the safety contract.
- `tools/ci.sh` — the canonical test pipeline. Read it to understand how `--test-tags` discovery works before writing test commands.
- `OPERATIONS.md` — module purposes, dependency graph, and operator workflows. Read if a change touches operator-facing behavior.
- `CHANGELOG.md` — release history and the `[Unreleased]` bucket you should be appending to.
