# Odoo Armenia Remaining Blocker Private Review Runbook

Generated: `2026-07-05T18:02:08.422430+00:00`
Schema: `odoo_armenia_remaining_blocker_private_review_runbook.v1`
Runbook status: `waiting_for_evidence`
Source sync overall: `development_ready_blocked_by_owner_gates`
Bundles: `3`; gates: `9`
Evidence slots complete: `0` / `15`; missing: `15`
Ready private-review bundles: `0`
Can clear gates from this runbook: `0`

## Bundle Steps

| Bundle | Phase | Ready | Next action | Slots complete | Approval phrase | Odoo surfaces |
| --- | --- | --- | --- | ---: | --- | ---: |
| Accountant chart approval bundle | `regulated_chart_review` | `false` | `collect_missing_evidence` | `0` / `5` | `false` | `4` |
| CPA/SRC tax and e-invoice approval bundle | `regulated_tax_einvoice_review` | `false` | `collect_missing_evidence` | `0` / `5` | `false` | `5` |
| Armosphera current TB/GL bundle | `private_armosphera_tb_gl_review` | `false` | `collect_missing_evidence` | `0` / `5` | `false` | `6` |

## Accountant chart approval bundle

Private evidence location template: `private/accountant-chart-approval/`
Private review goal: A licensed Armenian accountant/CPA approves the numbered chart source, source checksum, review scope, and non-production chart-load proof.
Next action: `collect_missing_evidence`

Required private command/setup template:

```bash
mkdir -p "$ODOO_ARMENIA_ROOT/private/accountant-chart-approval"
```

Public refresh or Odoo action templates:

- `./tools/odoo_chart_replacement_review_package.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-chart-replacement-review-package-latest.json --markdown-out docs/odoo-armenia-chart-replacement-review-package-latest.md`

Odoo surfaces:

- Armenia Chart Review > Import Chart Source
- Armenia Chart Review > Run Chart Load Proof
- Armenia Chart Review > Chart Replacement Checklist
- Armenia Chart Review > Chart Approval Packets

Expected public outputs:

- `docs/odoo-armenia-chart-replacement-review-package-latest.json`
- `docs/odoo-armenia-chart-replacement-review-package-latest.md`
- `docs/odoo-armenia-sync-check-latest.json`
- `docs/odoo-armenia-sync-check-latest.md`

Missing evidence slot keys:

- `approved_chart_source_file_or_signed_accountant_review_reference`
- `reviewer_identity_licence_or_firm_reference`
- `approval_date_and_scope_covering_production_chart_replacement`
- `source_csv_template_checksum_and_validation_output`
- `chart_load_proof_after_the_approved_source_is_applied_in_a_non_production_review`

Forbidden until validated:

- clear accountant approval gates from delegated recommendations alone
- create production accounts from the unapproved chart
- mark chart approval packets production-ready
- post journals against the draft chart as production evidence
- replace the production chart source

## CPA/SRC tax and e-invoice approval bundle

Private evidence location template: `private/cpa-src-tax-einvoice-approval/`
Private review goal: A CPA/SRC reviewer approves tax mappings, filing/submission scope, credential custody, and the TaxService/HayHashvapah contract path.
Next action: `collect_missing_evidence`

Required private command/setup template:

```bash
mkdir -p "$ODOO_ARMENIA_ROOT/private/cpa-src-tax-einvoice-approval"
```

Public refresh or Odoo action templates:

- `./tools/odoo_tax_einvoice_review_package.py --root "$ODOO_ARMENIA_ROOT" --sync-check docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-tax-einvoice-review-package-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-review-package-latest.md`
- `./tools/odoo_hayhashvapah_mcp_connector_catalog.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md`

Odoo surfaces:

- Armenia Chart Review > Tax Report Mappings
- Armenia Tax > DRAFT tax return wizards and reports
- Armenia E-Invoice > HayHashvapah MCP Tool Contracts
- Armenia E-Invoice > API Adapter Candidates
- Armenia E-Invoice > Answer Previews

Expected public outputs:

- `docs/odoo-armenia-tax-einvoice-review-package-latest.json`
- `docs/odoo-armenia-tax-einvoice-review-package-latest.md`
- `docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json`
- `docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md`
- `docs/odoo-armenia-sync-check-latest.json`
- `docs/odoo-armenia-sync-check-latest.md`

Missing evidence slot keys:

- `cpa_approved_tax_mapping_and_return_line_review`
- `src_or_authorized_provider_sandbox_approval_evidence`
- `credential_certificate_and_signing_custody_policy`
- `taxservice_hayhashvapah_adapter_or_mcp_contract_review`
- `explicit_live_filing_submission_approval_for_the_pilot_company_and_period`

Forbidden until validated:

- enable TaxService or HayHashvapah runtime calls
- file tax returns
- post journals or mutate accounting records through tax/e-invoice workflows
- sign or submit e-invoices
- store credentials, private keys, or certificates in Odoo

## Armosphera current TB/GL bundle

Private evidence location template: `private/armosphera-llc-tb-gl/`
Private review goal: The current Armosphera LLC canonical TB/GL pair is privately preflighted, Odoo pair-preflighted, imported to draft review batches, reviewed, and published through the no-posting external source-of-record lane.
Next action: `collect_missing_evidence`

Required private command/setup template:

```bash
mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"
```

Public refresh or Odoo action templates:

- `python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"`
- `python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --auto-detect-private-pair --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"`
- `Import the private preflight aggregate JSON through External Finance > Private Export Receipts > Import Private Preflight JSON.`
- `Run External Finance > Daily TB/GL Pair Readiness > Preflight TB/GL Pair, then Import TB/GL Pair only after both private and Odoo pair preflights are ready.`
- `python3 tools/odoo_armosphera_private_preflight_receipt_bridge.py --root "$ODOO_ARMENIA_ROOT" --preflight-json "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --odoo-pair-preflight-status odoo_pair_preflight_ready --draft-import-review-batch-count "$DRAFT_IMPORT_REVIEW_BATCH_COUNT" --private-review-completed --approval-phrase-matched --review-date-present --safety-flags-confirmed --json-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.md"`
- `python3 tools/odoo_private_review_receipt_validate.py --receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json --json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json --markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md`

Odoo surfaces:

- External Finance > Canonical Export Requests
- External Finance > Private Export Receipts
- External Finance > Private Export File Requests
- External Finance > Daily TB/GL Pair Readiness
- External Finance > Import Private Preflight JSON
- External Finance > paired TB/GL import-for-review wizard

Expected public outputs:

- `docs/odoo-armenia-armosphera-private-export-preflight-latest.json`
- `docs/odoo-armenia-armosphera-private-export-preflight-latest.md`
- `docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json`
- `docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md`
- `docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json`
- `docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md`
- `docs/odoo-armenia-sync-check-latest.json`
- `docs/odoo-armenia-sync-check-latest.md`

Missing evidence slot keys:

- `current_closed_period_canonical_trial_balance_csv`
- `current_closed_period_canonical_general_ledger_csv`
- `private_preflight_aggregate_json_with_header_and_bounded_sample_status_only`
- `odoo_pair_preflight_receipt_showing_both_files_are_ready`
- `guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_`

Forbidden until validated:

- clear freshness/reporting gates without a current reviewed TB/GL pair
- create Odoo accounting journal entries from the external import lane
- publish financial statements from stale or missing source data
- store private source rows in git or public artifacts
- treat management-balance or bank-statement files as canonical TB/GL

## Public Refresh Sequence

```bash
./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md
./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md
./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md
./tools/odoo_remaining_blocker_private_review_runbook.py --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md
python3 tools/odoo_armenia_sync_check.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md
```

## Safety

- Metadata-only runbook over public generated packets.
- Uses private location templates only; does not store filled evidence, private file paths, file names, source rows, credentials, certificates, private keys, or reviewer details.
- Does not import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
