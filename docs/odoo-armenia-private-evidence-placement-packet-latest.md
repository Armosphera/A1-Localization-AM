# Odoo Armenia Private Evidence Placement Packet

Generated: `2026-07-05T17:26:35.239332+00:00`
Schema: `odoo_armenia_private_evidence_placement_packet.v1`
Source bootstrap status: `ready_for_operator_upload`
Placement status: `ready_for_private_evidence_collection`
Bundles: `3`
Directories ready: `3` / `3`
Blocked gates represented: `9`
Evidence slots: `0` complete, `15` missing, `15` total
Approval phrases matched: `0` / `3`
Can clear gates from placement packet: `0`

## Placement Matrix

| Bundle | Location Template | Directory Ready | Required Items | Approval Phrase Matched | Gates | Live Count Gate | Ready For Private Review |
| --- | --- | --- | ---: | --- | ---: | --- | --- |
| Accountant chart approval bundle | `private/accountant-chart-approval/` | `true` | `5` | `false` | `1` | `-` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `private/cpa-src-tax-einvoice-approval/` | `true` | `5` | `false` | `1` | `-` | `false` |
| Armosphera current TB/GL bundle | `private/armosphera-llc-tb-gl/` | `true` | `5` | `false` | `7` | `armosphera_private_drop_zone_live_count_gate` | `false` |

## Bundle Details

### Accountant chart approval bundle

- Phase: `regulated_chart_review`
- Private location template: `private/accountant-chart-approval/`
- Private review goal: A licensed Armenian accountant/CPA approves the numbered chart source, source checksum, review scope, and non-production chart-load proof.
- Approval phrase required: `I approve this Armenian chart source for production review`
- Public live-count gate: `-`
- Public live-count artifact: `-`
- Required evidence items:
  - `approved_chart_source_file_or_signed_accountant_review_reference`: approved chart source file or signed accountant review reference
  - `reviewer_identity_licence_or_firm_reference`: reviewer identity/licence or firm reference
  - `approval_date_and_scope_covering_production_chart_replacement`: approval date and scope covering production chart replacement
  - `source_csv_template_checksum_and_validation_output`: source CSV/template checksum and validation output
  - `chart_load_proof_after_the_approved_source_is_applied_in_a_non_production_review`: chart-load proof after the approved source is applied in a non-production review database
- Odoo/public review surfaces:
  - Armenia Chart Review > Import Chart Source
  - Armenia Chart Review > Run Chart Load Proof
  - Armenia Chart Review > Chart Replacement Checklist
  - Armenia Chart Review > Chart Approval Packets
- Forbidden until validated:
  - clear accountant approval gates from delegated recommendations alone
  - create production accounts from the unapproved chart
  - mark chart approval packets production-ready
  - post journals against the draft chart as production evidence
  - replace the production chart source

### CPA/SRC tax and e-invoice approval bundle

- Phase: `regulated_tax_einvoice_review`
- Private location template: `private/cpa-src-tax-einvoice-approval/`
- Private review goal: A CPA/SRC reviewer approves tax mappings, filing/submission scope, credential custody, and the TaxService/HayHashvapah contract path.
- Approval phrase required: `I approve this Armenian tax and e-invoice scope for production review`
- Public live-count gate: `-`
- Public live-count artifact: `-`
- Required evidence items:
  - `cpa_approved_tax_mapping_and_return_line_review`: CPA-approved tax mapping and return-line review
  - `src_or_authorized_provider_sandbox_approval_evidence`: SRC or authorized provider sandbox approval evidence
  - `credential_certificate_and_signing_custody_policy`: credential, certificate, and signing custody policy
  - `taxservice_hayhashvapah_adapter_or_mcp_contract_review`: TaxService/HayHashvapah adapter or MCP contract review
  - `explicit_live_filing_submission_approval_for_the_pilot_company_and_period`: explicit live filing/submission approval for the pilot company and period
- Odoo/public review surfaces:
  - Armenia Chart Review > Tax Report Mappings
  - Armenia Tax > DRAFT tax return wizards and reports
  - Armenia E-Invoice > HayHashvapah MCP Tool Contracts
  - Armenia E-Invoice > API Adapter Candidates
  - Armenia E-Invoice > Answer Previews
- Forbidden until validated:
  - enable TaxService or HayHashvapah runtime calls
  - file tax returns
  - post journals or mutate accounting records through tax/e-invoice workflows
  - sign or submit e-invoices
  - store credentials, private keys, or certificates in Odoo

### Armosphera current TB/GL bundle

- Phase: `private_armosphera_tb_gl_review`
- Private location template: `private/armosphera-llc-tb-gl/`
- Private review goal: The current Armosphera LLC canonical TB/GL pair is privately preflighted, Odoo pair-preflighted, imported to draft review batches, reviewed, and published through the no-posting external source-of-record lane.
- Approval phrase required: `I confirm the Armosphera current TB/GL evidence is complete for guarded import review`
- Public live-count gate: `armosphera_private_drop_zone_live_count_gate`
- Public live-count artifact: `docs/odoo-armenia-sync-check-latest.json`
- Required evidence items:
  - `current_closed_period_canonical_trial_balance_csv`: current closed-period canonical trial balance CSV
  - `current_closed_period_canonical_general_ledger_csv`: current closed-period canonical general ledger CSV
  - `private_preflight_aggregate_json_with_header_and_bounded_sample_status_only`: private preflight aggregate JSON with header and bounded sample status only
  - `odoo_pair_preflight_receipt_showing_both_files_are_ready`: Odoo pair-preflight receipt showing both files are ready
  - `guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_`: guarded import-review batches and reviewer approval to publish source-of-record summaries
- Odoo/public review surfaces:
  - External Finance > Canonical Export Requests
  - External Finance > Private Export Receipts
  - External Finance > Private Export File Requests
  - External Finance > Daily TB/GL Pair Readiness
  - External Finance > Import Private Preflight JSON
  - External Finance > paired TB/GL import-for-review wizard
- Forbidden until validated:
  - clear freshness/reporting gates without a current reviewed TB/GL pair
  - create Odoo accounting journal entries from the external import lane
  - publish financial statements from stale or missing source data
  - store private source rows in git or public artifacts
  - treat management-balance or bank-statement files as canonical TB/GL

## Operator Sequence

- Use the listed private drop-zone template for the bundle.
- Place only private evidence in the git-ignored private location; do not put source rows or signed approvals in public docs.
- Fill or review the private evidence intake metadata outside public git.
- Run the bundle-specific private preflight or Odoo review surfaces.
- For Armosphera TB/GL, rerun the sync check so the public live-count gate compares only aggregate drop-zone counts with the generated preflight packet.
- Regenerate only public aggregate receipts and the full sync check after private review.

## Safety

- Public metadata packet only.
- Does not create directories or files, read private files, list private file names, store live private filenames, full paths, hashes, filled evidence, import files, connect to Odoo, create records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.
