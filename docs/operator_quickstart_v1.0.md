# A1 Suite, built on Odoo Community 19 — Operator Quickstart v1.0.0

## Conclusion

Use this quickstart for **v1.0.0 production pilot** on a controlled host.
Official accounting stays outside Odoo (Armsoft / client package of record).
Do not connect the real legacy ERP until an explicit discovery approval exists.

Immutable pilot artifact (verify only):

```bash
shasum -a 256 ../a1-suite-by-odoo-v1.0.0.zip
# Expected: 2146fde8c1738eb62e2c45532e2585200f921c5cd41533c3a991449388590795
```

The archive filename, tag annotation, and embedded release manifest predate the
permanent safe wording and are retained only as hash-bound historical
provenance. Do not use their former wording in current product presentation.
Do not rebuild, rename internally, retag, or republish `v1.0.0` from current
`main`: the worktree contains separately governed post-v1.0 development. A
successor release must be built from its own clean, signed release worktree and
use the canonical `a1-suite-<version>.zip` filename.

## 1. Verify the package (offline)

```bash
cd "/path/to/Odoo Arm"   # or the verified historical archive directory

make secrets             # no committed secrets
make test                # smoke + policy + mock E2E
make rc1-validate        # release-control pack (accepts VERSION=1.0.0)
make odoo-static         # addon install-readiness lint
make contract-test       # JSON-2 mock contract
```

Expect exit 0 on all of the above.

## 2. Local pilot stack (Docker)

```bash
cp .env.example .env
# Edit .env: set strong POSTGRES_PASSWORD / Odoo admin secrets.
# Keep LEGACY_ERP_ADAPTER=mock and write tools false for pilot defaults.

docker compose up -d
# Odoo UI: http://127.0.0.1:8069
```

Safe defaults in `.env` (do not flip without written approval):

| Variable | Pilot default |
|----------|----------------|
| `LEGACY_ERP_ADAPTER` | `mock` |
| `LEGACY_ERP_WRITE_TOOLS_ENABLED` | `false` |
| `LEGACY_ERP_REAL_DISCOVERY_APPROVED` | `false` |
| `A1_FINANCE_IMPORT_APPROVED` | `false` until import is approved |
| `MCP_TRANSPORT` | `stdio` |
| `A1_MCP_BIND_HOST` | `127.0.0.1` |
| `A1_ROLE` | `viewer` |
| `A1_MCP_NETWORK_EXPOSED` | `false` |

## 3. Day-to-day finance import (import-only)

1. Export daily journal from Armsoft / official accounting.
2. Validate offline before any Odoo touch:

```bash
python3 scripts/validate_armsoft_journal.py /path/to/export
# or multi-format path via the finance-import library / make test fixtures
```

3. Import only through the A1 Armsoft import module (quarantine on failure).
4. Never post to Odoo `account.move` / native accounting — blocklist enforced.
5. Review quarantined batches; fix source file; re-import. Ledger lines are immutable.

## 4. Optional MCP services (local only)

```bash
# Legacy ERP discovery MCP — read-only, stdio by default
# See docs/legacy_erp_mcp.md and packaging/systemd/a1-legacy-erp-mcp.service

# Legal RAG MCP — citations required
# See docs/legal_rag_mcp.md and packaging/systemd/a1-legal-rag-mcp.service
```

Do **not** bind MCP to a public interface. Do **not** enable write tools without
a separate approval recorded in the audit trail.

## 5. Backup / restore (required for pilot ops)

Evidence pattern already used for GO:

```bash
# After real host dumps exist:
python3 scripts/operator/capture_backup_drill.py --help
python3 scripts/operator/capture_restore_drill.py --help
```

See `docs/backup_restore_dr_runbook.md` and `docs/production_cutover_runbook_v1.0.md`.
Keep dumps and filestore archives **outside** git (`*.dump`, `private/`, secrets).

## 6. Signoff / decision status

| Artifact | Purpose |
|----------|---------|
| `docs/rc1_uat_signoff_forms_v1.0.md` | Six-role pilot signoffs |
| `data/release/rc1_go_no_go_decision_record.json` | **GO** for v1.0.0 pilot |
| `docs/release_gate_report_rc1.md` | Gate checklist + decisions |
| `docs/known_limits_rc1_v1.0.md` | Limits still in force |

```bash
python3 scripts/operator/validate_signoff_form.py   # expect fully signed
```

## 7. What not to do

- Do not commit real credentials or put them in chat/fixtures.
- Do not enable Odoo accounting write/posting workflows.
- Do not enable destructive legacy ERP tools.
- Do not expose MCP HTTP publicly.
- Do not run live LAN discovery before explicit approval.
- Do not treat pilot GO as a silent replacement of the official ERP/accounting system.

## 8. Where to read next

| Need | Doc |
|------|-----|
| Architecture | `docs/architecture.md` |
| Import-only finance | `docs/armsoft_import_only_finance.md` |
| Cutover / pilot launch | `docs/production_cutover_runbook_v1.0.md` |
| Developer gates | `docs/developer_handoff_v1.0.md` |
| Release notes | `docs/release_notes_v1.0.md` |
| Full command list | `make help` |
