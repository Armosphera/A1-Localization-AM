# Odoo Armenia Tax/E-Invoice Answer Packet

Generated: `2026-07-04T10:12:30.030196+00:00`
Source sync check generated: `2026-07-04T10:04:12.251256+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Decision: `tax_einvoice_review`
Recommended default: `keep_tax_and_einvoice_audit_only_until_cpa_src_review`
Answer keys: `9`; filled answers: `0`.

Answer these questions in the JSON artifact. This packet prepares CPA/SRC review only; it does not approve mappings, enable filings, sign e-invoices, submit e-invoices, or clear owner gates.

## Live Evidence

Tax mappings: 11; active: 11; required/approved/needs review: 11/0/11; VAT/profit/withholding: 6/4/1; metadata/account reports/blocks production: 11/0/11; tax returns: 0; reviewed/unblocked/filing attempted: 0/0/0; filed state options: 0; return report actions/templates/wizards: 3/3/3; e-invoice documents: 0; operator uploads: 0; unblocked/SRC/PKI/provider attempts: 0/0/0/0; e-invoice models/wizard/safety fields: 1/1/1/1/6; next: cpa_src_review

## Questions

| Key | SRC Review | Question | Guidance | Example |
| --- | --- | --- | --- | --- |
| `reviewer_name` | `yes` | Who is the CPA/legal/SRC reviewer for the tax and e-invoice gate? | Capture role/name metadata only; avoid personal contact details in this packet. | CPA reviewer / Armenian tax counsel |
| `vat_rate_confirmed` | `no` | Has the VAT mapping and rate basis been confirmed? | Reference the reviewed mapping rows and current Armenian tax-law source. | yes - evidence reference only |
| `profit_tax_rate_confirmed` | `no` | Has the profit-tax mapping and rate basis been confirmed? | Reference the reviewed mapping rows and current Armenian tax-law source. | yes - evidence reference only |
| `employee_withholding_rate_confirmed` | `no` | Has the employee withholding mapping and rate basis been confirmed? | Reference the reviewed mapping rows and current Armenian tax-law source. | yes - evidence reference only |
| `src_reference_urls` | `yes` | Which SRC/legal references support the approved tax return and e-invoice scope? | Use URLs or private evidence references; do not paste copyrighted source text. | arlis.am/...; petekamutner.am/... |
| `approved_mapping_rows` | `no` | Which tax mapping rows are approved for pilot review? | List mapping identifiers or a private review artifact reference. | all 11 current rows reviewed in private packet |
| `src_schema_version` | `yes` | Which SRC e-invoice schema/provider version was reviewed? | Record the schema/provider version or mark it explicitly deferred. | deferred until provider contract |
| `provider_contract_status` | `yes` | What is the e-invoice provider/SRC integration contract status? | Use not_started, under_review, approved_for_pilot, or deferred. | under_review |
| `approval_status` | `yes` | What is the approval status for this tax/e-invoice gate? | Use blocked, approved_for_review, approved_for_pilot, or rejected_with_changes. | blocked |

## Blank JSON Shape

Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.

```json
{
  "decision_id": "tax_einvoice_review",
  "title": "Approve tax mappings and e-invoice submission scope",
  "source_kind": "operator_supplied",
  "blocking_gates": [
    "tax_report_cpa_approval_gate"
  ],
  "answers": {
    "reviewer_name": "",
    "vat_rate_confirmed": "",
    "profit_tax_rate_confirmed": "",
    "employee_withholding_rate_confirmed": "",
    "src_reference_urls": "",
    "approved_mapping_rows": "",
    "src_schema_version": "",
    "provider_contract_status": "",
    "approval_status": ""
  },
  "evidence": "",
  "owner_notes": ""
}
```

## Safety

- Blank template only.
- Does not store filled answer bodies.
- Does not create Odoo records.
- Does not clear owner gates.
- Does not approve tax mappings or implement official account reports.
- Does not unblock, file, sign, upload, or submit tax/e-invoice records.
- Does not call external services or AI models.
- Does not post journals.
