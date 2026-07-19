# Odoo Apps marketplace admission

## Purpose

The Odoo Apps store is a discovery source, not a trusted package repository.
Download counts and rankings change continuously and do not establish source
integrity, redistribution rights, security, Odoo 19 compatibility, Armenian
quality, or compatibility with A1's import-only finance boundary.

The offline decision registry is
`data/governance/odoo_apps_marketplace_admission_v1.json`. It captures the
official Odoo 19 / Free / Downloads filter as a dated snapshot and binds every
admitted module to `addons_oca/pins.yml`.

## Integrated popular modules

| Module | A1 tier | A1 use |
|---|---|---|
| `web_responsive` | Default | Responsive Community backend covered by the exact Armenian graph. |
| `report_xlsx` | Default | Controlled XLSX output from operational or reconciled external-finance projections. |
| `auditlog` | Optional | Audit rules that exclude secrets and unrestricted raw or personal values. |
| `stock_no_negative` | Optional | Customer-specific warehouse control with native accounting and valuation still blocked. |

These modules were already source-pinned, installed or profile-tested, upgraded,
license-inventoried, translated, and covered by A1 rollback and accounting
invariants. The marketplace review records why they are useful; it does not
replace any existing certification.

## Explicit exclusions

The registry records 21 high-visibility free Odoo 19 candidates as rejected.
The rejection groups are:

- Odoo Enterprise or non-redistributable licensing.
- Native accounting, payroll, journal, statement, or bank-import behavior.
- Arbitrary SQL, broad remote model CRUD, or destructive administration.
- Duplicate credential-bearing backup, branding, or menu-concealment controls.

This includes the generic marketplace MCP server. A1 uses local, owner-only,
allowlisted MCP capabilities and does not expose arbitrary Odoo models.

## Admission process

1. Refresh the official filter during the monthly release-candidate review.
2. Record every reviewed candidate and an explicit disposition.
3. Admit only an exact OCA source pin with an accepted redistribution license.
4. Run clean install, clone upgrade, Armenian graph, ACL/security, finance and
   valuation invariants, rollback, license, and corresponding-source gates.
5. Keep Beta modules optional unless a separate maturity decision promotes them.
6. Regenerate completion, parity, gate, and handoff surfaces.

Validation is entirely offline:

```bash
make marketplace-admission-validate
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_marketplace_admission.py
```

The current source links are the
[official Odoo Apps store](https://apps.odoo.com/apps) and its
[Odoo 19 free-app filter](https://apps.odoo.com/apps/modules/browse?order=Downloads&price=Free&series=19.0).
