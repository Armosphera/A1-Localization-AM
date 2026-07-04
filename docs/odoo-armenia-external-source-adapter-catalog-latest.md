# Odoo Armenia External Source Adapter Catalog

Generated: `2026-07-04T04:40:20.846954+00:00`
Schema: `odoo_armenia_external_source_adapter_catalog.v1`
Ready source families: `4` / `4`
Trial-balance coverage: `4` / `4`
General-ledger coverage: `4` / `4`
Unsafe profiles: `0`
All source families ready: `true`

## Families

| Family | Profile | Template | Package | TB | GL | Unsafe Posting | Issues |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `armenian_software` | `true` | `true` | `true` | `true` | `true` | `false` | - |
| `one_c` | `true` | `true` | `true` | `true` | `true` | `false` | - |
| `uae` | `true` | `true` | `true` | `true` | `true` | `false` | - |
| `generic` | `true` | `true` | `true` | `true` | `true` | `false` | - |

## Alias Coverage

| Family | Kind | Covered Fields | Family-Specific Fields | Family-Specific Aliases | Missing |
| --- | --- | --- | --- | --- | --- |
| `armenian_software` | `trial_balance` | `8/8` | `8` | `20` | - |
| `armenian_software` | `general_ledger` | `10/10` | `10` | `27` | - |
| `one_c` | `trial_balance` | `8/8` | `8` | `24` | - |
| `one_c` | `general_ledger` | `10/10` | `10` | `29` | - |
| `uae` | `trial_balance` | `8/8` | `8` | `19` | - |
| `uae` | `general_ledger` | `10/10` | `10` | `29` | - |
| `generic` | `trial_balance` | `8/8` | `0` | `0` | - |
| `generic` | `general_ledger` | `10/10` | `0` | `0` | - |

## Safety

- Metadata-only adapter contract proof.
- Does not read, store, or render source rows.
- Does not create source profiles, mappings, imports, batches, lines, or reports.
- Does not call external services or AI models.
- Does not post journals or file returns.
