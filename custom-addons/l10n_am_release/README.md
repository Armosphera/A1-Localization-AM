# Armenia Release Manifest & Project Health

`l10n_am_release` is a coordination module for the Odoo Arm project. It
creates release snapshots across the project's `l10n_am_*` add-ons and
records the project health rollup.

## What it captures per release

- installed custom module list and live Odoo module versions
- manifest versions from the filesystem (`__manifest__.py` per module)
- source file counts and Python LOC per module
- per-module test counts
- aligned, mismatched, and missing-filesystem module counts
- `account.move`, `account.account`, and `account.tax` deltas
  before/after the snapshot
- SHA-256 checksum of all bundled fixture files (frozen at the
  snapshot time)

## What it does NOT do

`l10n_am_release` is read-only on Odoo Accounting tables. It does
not load charts, create accounts, create taxes, post journals,
crawl sources, index content, call models, file tax returns, or
submit e-invoices.

## How to use

### From the menu

`Accounting → Release & Health → Releases` to browse past snapshots.
`Accounting → Release & Health → Take Project Snapshot` to take a
fresh snapshot.

### From Python

```python
# Open a record
release = env["l10n_am.release"].browse(<id>)
release.line_ids  # per-module lines
```

### From CI / a cron

`tools/ci.sh` upgrades and runs tests but does not take a snapshot.
A future `tools/release.sh` could invoke the `l10n_am.release.snapshot.wizard`
and tag the resulting `l10n_am.release` row with a version label.

## When to take a snapshot

- After upstream Odoo updates and Armenia add-on upgrades — proves
  custom modules are still installed, aligned with their manifests,
  and covered by source/test inventory.
- Before the operator / accountant / legal approval gates — the
  snapshot is the artifact the approval flow references.
- After fixture changes in `l10n_am_demo` — the fixture checksum
  moves forward, providing a tamper-evident record.

## State machine

`draft` → `ready` (CPA-reviewed) → `shipped` (release-tagged) →
`blocked`. Reopen is supported. Per-module `state` on the line can
be set independently; the line defaults to `ready` on snapshot and
the operator manually flags DRAFT modules.

## Out of scope for v0.1.0

- Notification on state transition (email, webhook).
- Per-period variance comparison (release N vs release N-1).
- Cross-release diff for the same operator-intake record.
- Cross-OCA-readiness check (CONTRIBUTING.md, license, etc.).
- Auto-seed from `custom-addons/REVIEW.md`'s owner-action list.

These are tracked as separate operator-driven follow-ups in the
`custom-addons/REVIEW.md` document.
