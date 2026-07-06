# Odoo Armenia Private Review Receipt Contract

Generated: `2026-07-05T14:20:06.773125+00:00`
Schema: `odoo_armenia_private_review_receipt_contract.v1`
Source placement status: `ready_for_private_evidence_collection`
Contract status: `ready_for_private_receipt_authoring`
Contracts: `3`
Blocked gates represented: `9`
Required evidence slots: `15`
Allowed public receipt fields: `63`
Forbidden public receipt fields: `20`
Receipt lifecycle steps: `5`
Can clear gates from contract: `0`

## Contract Matrix

| Bundle | Receipt Schema | Required Slots | Allowed Public Fields | Gates | Receipt Ready Now |
| --- | --- | ---: | ---: | ---: | --- |
| Accountant chart approval bundle | `odoo_armenia_private_review_receipt.accountant_chart_approval_bundle.v1` | `5` | `20` | `1` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `odoo_armenia_private_review_receipt.cpa_src_tax_and_e_invoice_approval_bundle.v1` | `5` | `21` | `1` | `false` |
| Armosphera current TB/GL bundle | `odoo_armenia_private_review_receipt.armosphera_current_tb_gl_bundle.v1` | `5` | `22` | `7` | `false` |

## Bundle Receipt Fields

### Accountant chart approval bundle

- Private location template: `private/accountant-chart-approval/`
- Private receipt output template: `private/accountant-chart-approval/private-review-receipt.json`
- Safe public output: `updated chart review package and sync-check counters only`
- Allowed public receipt fields:
  - `receipt_schema`: Receipt schema id
  - `bundle_id`: Evidence bundle id
  - `receipt_status`: Aggregate private review status
  - `private_review_completed`: Private review completion flag
  - `reviewed_evidence_slot_count`: Reviewed evidence slot count
  - `missing_evidence_slot_count`: Missing evidence slot count
  - `approval_phrase_matched`: Approval phrase matched flag
  - `reviewer_role_code`: Reviewer role code
  - `review_date_present`: Review date present flag
  - `public_output_references`: Safe public output references
  - `odoo_review_surface_references`: Odoo review surface references
  - `safety_flags_confirmed`: No-private-data safety confirmation
  - `accountant_approval_recorded`: Accountant approval recorded privately
  - `chart_source_reviewed`: Chart source reviewed
  - `source_checksum_recorded_privately`: Source checksum recorded privately
  - `non_production_chart_load_proof_passed`: Non-production chart-load proof passed
  - `account_template_count`: Reviewed account-template count
  - `tax_template_count`: Reviewed tax-template count
  - `missing_required_code_count`: Missing required chart code count
  - `rollback_confirmed`: Rollback confirmed
- Required evidence item keys:
  - `approved_chart_source_file_or_signed_accountant_review_reference`: approved chart source file or signed accountant review reference
  - `reviewer_identity_licence_or_firm_reference`: reviewer identity/licence or firm reference
  - `approval_date_and_scope_covering_production_chart_replacement`: approval date and scope covering production chart replacement
  - `source_csv_template_checksum_and_validation_output`: source CSV/template checksum and validation output
  - `chart_load_proof_after_the_approved_source_is_applied_in_a_non_production_review`: chart-load proof after the approved source is applied in a non-production review database

### CPA/SRC tax and e-invoice approval bundle

- Private location template: `private/cpa-src-tax-einvoice-approval/`
- Private receipt output template: `private/cpa-src-tax-einvoice-approval/private-review-receipt.json`
- Safe public output: `updated tax/e-invoice review package and connector-contract counters only`
- Allowed public receipt fields:
  - `receipt_schema`: Receipt schema id
  - `bundle_id`: Evidence bundle id
  - `receipt_status`: Aggregate private review status
  - `private_review_completed`: Private review completion flag
  - `reviewed_evidence_slot_count`: Reviewed evidence slot count
  - `missing_evidence_slot_count`: Missing evidence slot count
  - `approval_phrase_matched`: Approval phrase matched flag
  - `reviewer_role_code`: Reviewer role code
  - `review_date_present`: Review date present flag
  - `public_output_references`: Safe public output references
  - `odoo_review_surface_references`: Odoo review surface references
  - `safety_flags_confirmed`: No-private-data safety confirmation
  - `cpa_src_review_recorded`: CPA/SRC review recorded privately
  - `tax_mapping_review_status`: Tax mapping review status
  - `required_mapping_count`: Required tax mapping count
  - `approved_mapping_count`: Approved tax mapping count
  - `einvoice_schema_scope_reviewed`: E-invoice schema scope reviewed
  - `taxservice_scope_reviewed`: Tax Service scope reviewed
  - `credential_custody_reviewed`: Credential custody reviewed
  - `certificate_custody_reviewed`: Certificate custody reviewed
  - `hayhashvapah_contract_review_status`: HayHashvapah contract review status
- Required evidence item keys:
  - `cpa_approved_tax_mapping_and_return_line_review`: CPA-approved tax mapping and return-line review
  - `src_or_authorized_provider_sandbox_approval_evidence`: SRC or authorized provider sandbox approval evidence
  - `credential_certificate_and_signing_custody_policy`: credential, certificate, and signing custody policy
  - `taxservice_hayhashvapah_adapter_or_mcp_contract_review`: TaxService/HayHashvapah adapter or MCP contract review
  - `explicit_live_filing_submission_approval_for_the_pilot_company_and_period`: explicit live filing/submission approval for the pilot company and period

### Armosphera current TB/GL bundle

- Private location template: `private/armosphera-llc-tb-gl/`
- Private receipt output template: `private/armosphera-llc-tb-gl/private-review-receipt.json`
- Safe public output: `private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters`
- Allowed public receipt fields:
  - `receipt_schema`: Receipt schema id
  - `bundle_id`: Evidence bundle id
  - `receipt_status`: Aggregate private review status
  - `private_review_completed`: Private review completion flag
  - `reviewed_evidence_slot_count`: Reviewed evidence slot count
  - `missing_evidence_slot_count`: Missing evidence slot count
  - `approval_phrase_matched`: Approval phrase matched flag
  - `reviewer_role_code`: Reviewer role code
  - `review_date_present`: Review date present flag
  - `public_output_references`: Safe public output references
  - `odoo_review_surface_references`: Odoo review surface references
  - `safety_flags_confirmed`: No-private-data safety confirmation
  - `trial_balance_present`: Trial balance export present privately
  - `general_ledger_present`: General ledger export present privately
  - `closed_period_present`: Closed period present flag
  - `tb_header_ready`: Trial balance header ready
  - `gl_header_ready`: General ledger header ready
  - `tb_reviewed_row_count`: Reviewed TB row count
  - `gl_reviewed_row_count`: Reviewed GL row count
  - `private_preflight_status`: Private preflight status
  - `odoo_pair_preflight_status`: Odoo pair-preflight status
  - `draft_import_review_batch_count`: Draft import review batch count
- Required evidence item keys:
  - `current_closed_period_canonical_trial_balance_csv`: current closed-period canonical trial balance CSV
  - `current_closed_period_canonical_general_ledger_csv`: current closed-period canonical general ledger CSV
  - `private_preflight_aggregate_json_with_header_and_bounded_sample_status_only`: private preflight aggregate JSON with header and bounded sample status only
  - `odoo_pair_preflight_receipt_showing_both_files_are_ready`: Odoo pair-preflight receipt showing both files are ready
  - `guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_`: guarded import-review batches and reviewer approval to publish source-of-record summaries

## Forbidden Public Receipt Fields

- private file paths
- private file names
- private hashes or checksums
- signed approval bodies
- reviewer personal names
- licence document bodies
- private contract bodies
- source row values
- source headers
- sample row values
- amount totals
- partner names
- taxpayer identifiers from private exports
- bank account numbers
- credentials
- certificates
- private keys
- API tokens
- Tax Service session data
- AI prompts or completions containing private evidence

## Receipt Lifecycle

- Collect the evidence only inside the private drop zone for the bundle.
- Run the private review or preflight flow outside public git.
- Create a private receipt using this contract and keep the full receipt private if it contains sensitive context.
- Publish only the allowed aggregate fields into public Odoo/sync evidence.
- Regenerate the public blocker, goal, objective, and cutover packets after the normal Odoo gates change.

## Safety

- Public contract only; this is not a private evidence validator.
- Does not read private folders, list private file names, store filled evidence, store private paths or hashes, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.
