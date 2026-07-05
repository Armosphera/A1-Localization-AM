# Odoo Armenia Armosphera Private Export Preflight

Generated: `2026-07-05T02:43:27.427928+00:00`
Schema: `odoo_armenia_armosphera_private_export_preflight.v1`
Dataset owner: `Armosphera LLC`
Source family: `armenian_software`
Preflight status: `waiting_for_private_exports`
Canonical export request ready: `true`
Canonical production status: `blocked_until_private_exports_preflight_and_review_pass`
Private evidence location: `private/armosphera-llc-tb-gl/`
Private evidence directory status: `waiting_for_canonical_pair_files`
Auto-detect private pair: `disabled`
Supplied files: `0` / `2`
Headers ready: `0` / `2`
Samples ready: `0` / `2`
Can proceed to guarded import review: `false`
Can clear freshness gate: `false`

## Operator Export Checklist

| Step | Kind | Expected File | Headers | Supplied | Header Ready | Sample Ready | Next Action |
| ---: | --- | --- | ---: | --- | --- | --- | --- |
| `1` | `trial_balance` | `armosphera_llc_trial_balance_YYYY-MM-DD.csv` | `8` | `false` | `false` | `false` | `export_private_file` |
| `2` | `general_ledger` | `armosphera_llc_general_ledger_YYYY-MM-DD.csv` | `10` | `false` | `false` | `false` | `export_private_file` |

## Private Drop Directory

| Location | Git Ignored | Exists | Top-Level Files | TB Candidates | GL Candidates | Pair Candidate | Next Action |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `private/armosphera-llc-tb-gl/` | `true` | `true` | `0` | `0` | `0` | `false` | `place_canonical_private_exports` |

## Auto-Detect Private Pair

| Enabled | Status | Selected Files | TB Candidates | GL Candidates | Next Action |
| --- | --- | ---: | ---: | ---: | --- |
| `false` | `disabled` | `0` | `0` | `0` | `use_explicit_paths_or_enable_auto_detect` |

## Slots

| Kind | Expected File | Supplied | Status | Header Ready | Sample Ready |
| --- | --- | --- | --- | --- | --- |
| `trial_balance` | `armosphera_llc_trial_balance_YYYY-MM-DD.csv` | `false` | `pending_private_export` | `false` | `false` |
| `general_ledger` | `armosphera_llc_general_ledger_YYYY-MM-DD.csv` | `false` | `pending_private_export` | `false` | `false` |

## Next Steps

- Create the private evidence directory if it is missing.
- Place the private Armosphera LLC trial-balance and general-ledger CSV exports outside git.
- Run this preflight tool with both private file paths, or use auto-detect after placing exactly one canonical TB file and one canonical GL file in the private directory.
- If both files are ready, run the Odoo header preflight wizard for the same files.
- Then run bounded Odoo sample preflight, guarded manual import, mapping/classification review, and read-only confirmation.
- Only a confirmed published import can clear external-finance freshness/reporting gates.

## Private Preflight Command Template

```bash
mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --auto-detect-private-pair --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"
```

## Safety

- Public pending receipt stores no private file names, paths, hashes, source rows, row values, numeric totals, partner names, credentials, or private exports.
- Private drop-directory scan stores only counts and expected-pattern status; it does not store file names or read file bodies.
- Auto-detect mode is opt-in and only selects files when exactly one canonical trial-balance candidate and one canonical general-ledger candidate exist.
- Real file mode inspects headers and bounded sample rows in memory, then discards row values.
- Does not create Odoo records, source profiles, mappings, import runs, batches, reports, journal entries, external calls, AI calls, staging, or commits.
