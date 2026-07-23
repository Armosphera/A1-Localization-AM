# Odoo Apps marketplace admission

## Purpose

The Odoo Apps store is a discovery source, not a trusted package repository.
Download counts and rankings change continuously and do not establish source
integrity, redistribution rights, security, Odoo 19 compatibility, Armenian
quality, or compatibility with A1's import-only finance boundary.

The offline decision registry is
`data/governance/odoo_apps_marketplace_admission_v2.json`. Its hash-bound
`data/governance/odoo_apps_marketplace_snapshot_20260723.json` captures all 20
modules on the first page of the official Odoo 19 / Free / Downloads filter.
Every ranked module must have one disposition; every admitted module is also
bound to `addons_oca/pins.yml` and concrete runtime, translation, SBOM, source,
rollback, and finance-lockdown evidence.

## Integrated popular modules

| Module | A1 tier | A1 use |
|---|---|---|
| `web_responsive` | Default | Responsive Community backend covered by the exact Armenian graph. |
| `report_xlsx` | Default | Controlled XLSX output from operational or reconciled external-finance projections. |

Both modules are source-pinned, installed by the default pack, exercised by
module-specific runtime assertions, present at 100% in the exact Armenian graph,
license-inventoried in the SBOM, included in corresponding source, and covered
by the full-profile rollback and accounting invariants.

## Explicit holds

| Module | Current evidence | Missing gate |
|---|---|---|
| `auditlog` | Exact OCA pin; Beta maturity | It is deliberately absent from runtime profiles and lacks a certified field-level policy excluding secrets, raw Armsoft values, and unrestricted personal data. |
| `stock_no_negative` | Exact OCA pin; optional install/upgrade and valuation-lockdown tests | It is absent from the exact Armenian translation graph, so it is not admitted to the sellable product. |

The optional engineering harness may continue exercising a held module. That is
test evidence, not product admission.

## Explicit exclusions

The registry records 27 high-visibility free Odoo 19 candidates as rejected.
The rejection groups are:

- Odoo Enterprise or non-redistributable licensing.
- Native accounting, payroll, journal, statement, or bank-import behavior.
- Arbitrary SQL, broad remote model CRUD, or destructive administration.
- Duplicate credential-bearing backup, branding, or menu-concealment controls.

This includes the generic marketplace MCP server. A1 uses local, owner-only,
allowlisted MCP capabilities and does not expose arbitrary Odoo models.

## Admission process

1. Refresh the official first ranked page during the monthly release-candidate review.
2. Hash the normalized snapshot and disposition every ranked candidate.
3. Admit only an exact OCA source pin with an accepted redistribution license.
4. Run clean install, clone upgrade, Armenian graph, ACL/security, finance and
   valuation invariants, rollback, license, and corresponding-source gates.
5. Keep Beta or incomplete modules held until every missing gate is independently closed.
6. Regenerate completion, parity, gate, and handoff surfaces.

Validation is entirely offline:

```bash
make marketplace-admission-validate
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_marketplace_admission.py
```

The monthly review begins with a bounded network capture to a new candidate
file. Never overwrite the admitted snapshot until its complete dispositions and
hash binding pass review:

```bash
make marketplace-snapshot-capture \
  MARKETPLACE_SNAPSHOT_OUTPUT=/tmp/odoo-apps-marketplace-candidate.json
```

The capture utility accepts only the exact HTTPS `apps.odoo.com` Odoo 19 / Free
/ Downloads URL, limits the response to 4 MiB, requires exactly 20 unique cards,
and publishes the normalized JSON atomically. Normal CI does not use the network.

The current source links are the
[official Odoo Apps store](https://apps.odoo.com/apps) and its
[Odoo 19 free-app filter](https://apps.odoo.com/apps/modules/browse?order=Downloads&price=Free&series=19.0).
