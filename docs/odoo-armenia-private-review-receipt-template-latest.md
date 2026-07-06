# Odoo Armenia Private Review Receipt Template

Generated: `2026-07-05T14:20:06.826589+00:00`
Schema: `odoo_armenia_private_review_receipt_template.v1`
Source contract schema: `odoo_armenia_private_review_receipt_contract.v1`
Source contract status: `ready_for_private_receipt_authoring`
Template status: `blank_template_waiting_for_private_receipts`
Receipts: `3`
Blocked gates represented: `9`
Allowed public receipt fields: `63`
Filled public receipt values: `0`
Receipt-ready bundles: `0`
Can clear gates from template: `0`

## Receipt Templates

| Bundle | Receipt Schema | Allowed Fields | Filled Values | Gates | Receipt Ready |
| --- | --- | ---: | ---: | ---: | --- |
| Accountant chart approval bundle | `odoo_armenia_private_review_receipt.accountant_chart_approval_bundle.v1` | `20` | `0` | `1` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `odoo_armenia_private_review_receipt.cpa_src_tax_and_e_invoice_approval_bundle.v1` | `21` | `0` | `1` | `false` |
| Armosphera current TB/GL bundle | `odoo_armenia_private_review_receipt.armosphera_current_tb_gl_bundle.v1` | `22` | `0` | `7` | `false` |

## Allowed Field Keys

### Accountant chart approval bundle

- Private location template: `private/accountant-chart-approval/`
- Safe public output: `updated chart review package and sync-check counters only`
- Field keys:
  - `receipt_schema`
  - `bundle_id`
  - `receipt_status`
  - `private_review_completed`
  - `reviewed_evidence_slot_count`
  - `missing_evidence_slot_count`
  - `approval_phrase_matched`
  - `reviewer_role_code`
  - `review_date_present`
  - `public_output_references`
  - `odoo_review_surface_references`
  - `safety_flags_confirmed`
  - `accountant_approval_recorded`
  - `chart_source_reviewed`
  - `source_checksum_recorded_privately`
  - `non_production_chart_load_proof_passed`
  - `account_template_count`
  - `tax_template_count`
  - `missing_required_code_count`
  - `rollback_confirmed`

### CPA/SRC tax and e-invoice approval bundle

- Private location template: `private/cpa-src-tax-einvoice-approval/`
- Safe public output: `updated tax/e-invoice review package and connector-contract counters only`
- Field keys:
  - `receipt_schema`
  - `bundle_id`
  - `receipt_status`
  - `private_review_completed`
  - `reviewed_evidence_slot_count`
  - `missing_evidence_slot_count`
  - `approval_phrase_matched`
  - `reviewer_role_code`
  - `review_date_present`
  - `public_output_references`
  - `odoo_review_surface_references`
  - `safety_flags_confirmed`
  - `cpa_src_review_recorded`
  - `tax_mapping_review_status`
  - `required_mapping_count`
  - `approved_mapping_count`
  - `einvoice_schema_scope_reviewed`
  - `taxservice_scope_reviewed`
  - `credential_custody_reviewed`
  - `certificate_custody_reviewed`
  - `hayhashvapah_contract_review_status`

### Armosphera current TB/GL bundle

- Private location template: `private/armosphera-llc-tb-gl/`
- Safe public output: `private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters`
- Field keys:
  - `receipt_schema`
  - `bundle_id`
  - `receipt_status`
  - `private_review_completed`
  - `reviewed_evidence_slot_count`
  - `missing_evidence_slot_count`
  - `approval_phrase_matched`
  - `reviewer_role_code`
  - `review_date_present`
  - `public_output_references`
  - `odoo_review_surface_references`
  - `safety_flags_confirmed`
  - `trial_balance_present`
  - `general_ledger_present`
  - `closed_period_present`
  - `tb_header_ready`
  - `gl_header_ready`
  - `tb_reviewed_row_count`
  - `gl_reviewed_row_count`
  - `private_preflight_status`
  - `odoo_pair_preflight_status`
  - `draft_import_review_batch_count`

## Safety

- Blank public template only.
- Stores no filled receipt values, private file paths, private file names, private hashes, source headers, source rows, amounts, partner names, credentials, certificates, private keys, or approval bodies.
- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.
