# Odoo Armenia Remaining Blocker Evidence Intake Template

Generated: `2026-07-05T05:18:50.463083+00:00`
Schema: `odoo_armenia_remaining_blocker_evidence_intake_template.v1`
Intake status: `blank_template_waiting_for_operator_evidence`
Source sync overall: `development_ready_blocked_by_owner_gates`
Bundles: `3`; gates: `9`; evidence slots: `15`
Filled values: `0`
Regulated bundles: `2`; private-data bundles: `1`

Fill the JSON artifact outside public git when real evidence exists. This Markdown is a public summary only.

## Bundles

| Bundle | Gates | Evidence slots | Private location | Approval phrase |
| --- | ---: | ---: | --- | --- |
| Accountant chart approval bundle | `1` | `5` | `private/accountant-chart-approval/` | `I approve this Armenian chart source for production review` |
| CPA/SRC tax and e-invoice approval bundle | `1` | `5` | `private/cpa-src-tax-einvoice-approval/` | `I approve this Armenian tax and e-invoice scope for production review` |
| Armosphera current TB/GL bundle | `7` | `5` | `private/armosphera-llc-tb-gl/` | `I confirm the Armosphera current TB/GL evidence is complete for guarded import review` |

## Required Evidence Slots

### Accountant chart approval bundle

Applies to: `chart_accountant_approval_gate`
Safe public output: updated chart review package and sync-check counters only

- `approved_chart_source_file_or_signed_accountant_review_reference`: approved chart source file or signed accountant review reference
- `reviewer_identity_licence_or_firm_reference`: reviewer identity/licence or firm reference
- `approval_date_and_scope_covering_production_chart_replacement`: approval date and scope covering production chart replacement
- `source_csv_template_checksum_and_validation_output`: source CSV/template checksum and validation output
- `chart_load_proof_after_the_approved_source_is_applied_in_a_non_production_review`: chart-load proof after the approved source is applied in a non-production review database

### CPA/SRC tax and e-invoice approval bundle

Applies to: `tax_report_cpa_approval_gate`
Safe public output: updated tax/e-invoice review package and connector-contract counters only

- `cpa_approved_tax_mapping_and_return_line_review`: CPA-approved tax mapping and return-line review
- `src_or_authorized_provider_sandbox_approval_evidence`: SRC or authorized provider sandbox approval evidence
- `credential_certificate_and_signing_custody_policy`: credential, certificate, and signing custody policy
- `taxservice_hayhashvapah_adapter_or_mcp_contract_review`: TaxService/HayHashvapah adapter or MCP contract review
- `explicit_live_filing_submission_approval_for_the_pilot_company_and_period`: explicit live filing/submission approval for the pilot company and period

### Armosphera current TB/GL bundle

Applies to: `external_finance_freshness_gate`, `external_finance_reporting_readiness_gate`, `external_finance_statement_consumer_gate`, `external_finance_balance_sheet_presentation_gate`, `external_finance_analysis_metric_gate`, `external_finance_ratio_gate`, `external_finance_trend_gate`
Safe public output: private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters

- `current_closed_period_canonical_trial_balance_csv`: current closed-period canonical trial balance CSV
- `current_closed_period_canonical_general_ledger_csv`: current closed-period canonical general ledger CSV
- `private_preflight_aggregate_json_with_header_and_bounded_sample_status_only`: private preflight aggregate JSON with header and bounded sample status only
- `odoo_pair_preflight_receipt_showing_both_files_are_ready`: Odoo pair-preflight receipt showing both files are ready
- `guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_`: guarded import-review batches and reviewer approval to publish source-of-record summaries

## Safety

- Blank template only.
- Stores no filled evidence, private paths, private file names, source rows, credentials, certificates, or private keys.
- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
