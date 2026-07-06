# Odoo Armenia Tax/E-Invoice A1 Public Parity Packet

Generated: `2026-07-05T02:03:54.278684+00:00`
Schema: `odoo_armenia_tax_einvoice_a1_public_parity.v1`
Review status: `review_ready_not_cpa_src_approved`
Production status: `blocked_pending_cpa_src_review`

## Public Source Metadata

- Repository: `SamStep74/A1-Localization-AM`
- Ref: `main`
- Source files: `2`
- Relevant public test paths: `7`
- `src/vatReturn.js` blob `ddfe395ff66a0af86fd65acf62102b6f4b06ac4e` sha256 `2f1d6827d3b58ab056b171ed45e4988a18af1c3898b5abffc910b79ff7d08749`
- `src/einvoice.js` blob `e92e41c12bcaa18e3ea522ad54b53687c75b5bc3` sha256 `2ee883c294ac4eb574d1c0f708f8c0454ad012e0a19e67c701703caee53a55ff`

## Summary

- Public VAT required lines covered by local review mapping: `6` / `9`
- Public VAT lines still needing review: `3`
- Public e-invoice validation fields covered locally: `10` / `13`
- Public e-invoice fields needing review: `3`
- Issued invoice VAT-rate overlap: `2` / `2`
- Local tax mappings: `11` rows, `11` metadata-only, `0` approved

## VAT Line Bridge

| Local Box | Public A1 Lines | Status |
| --- | --- | --- |
| `VAT_EXPORT_0_BASE` | `12, 16` | `mapped_for_review` |
| `VAT_INPUT_20_BASE` | `18, 21` | `mapped_for_review` |
| `VAT_INPUT_20_TAX` | `18, 21, 23` | `mapped_for_review` |
| `VAT_NET_POSITION` | `23` | `mapped_for_review` |
| `VAT_OUTPUT_20_BASE` | `7, 16` | `mapped_for_review` |
| `VAT_OUTPUT_20_TAX` | `7, 16, 23` | `mapped_for_review` |

Covered public VAT lines: `12, 16, 18, 21, 23, 7`
Public VAT lines needing review: `13, 17, 9`

## E-Invoice Field Bridge

| Public Field | Local Surface | Status |
| --- | --- | --- |
| `buyer` | `buyer_tax_id` | `covered_for_hvhh_only` |
| `buyer.hvhh` | `buyer_tax_id` | `covered` |
| `issueDate` | `issue_date/cbc:IssueDate` | `covered` |
| `lines` | `line_ids` | `covered` |
| `lines[].description` | `line.name` | `covered` |
| `lines[].netAmount` | `line.line_extension_amount` | `covered` |
| `lines[].quantity` | `line.quantity` | `covered` |
| `lines[].vatAmount` | `line.tax_amount` | `covered` |
| `lines[].vatRate` | `line.tax_rate` | `draft_operator_mapping_required` |
| `number` | `move_id.name/cbc:ID` | `covered` |
| `supplier.hvhh` | `seller_tax_id` | `covered` |
| `supplier.name` | `seller_name` | `covered` |
| `transactionType` | `src_transaction_type` | `field_exists_generator_mapping_missing` |

## Gates

| Gate | Status |
| --- | --- |
| `public_a1_source_files_present` | `pass` |
| `public_a1_source_hashes_present` | `pass` |
| `public_a1_vat_required_lines_present` | `pass` |
| `local_tax_einvoice_review_package_ready` | `pass` |
| `local_vat_line_bridge_review_ready` | `pass` |
| `issued_invoice_vat_rate_overlap_ready` | `pass` |
| `einvoice_field_bridge_review_ready` | `pass` |
| `local_einvoice_submission_blocked` | `pass` |
| `public_body_not_stored` | `pass` |

## Safety

- Stores public file hashes, line identifiers, field identifiers, counts, and bounded review gaps only.
- Does not store public source bodies or labels.
- Does not copy external code, clone repositories, approve tax mappings, implement account reports, unblock/file tax returns, sign/submit e-invoices, call Tax Service, post journals, or call AI models.
