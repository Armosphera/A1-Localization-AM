# Odoo Armenia Private Review Receipt Validation

Validated: `2026-07-05T03:19:04.542014+00:00`
Schema: `odoo_armenia_private_review_receipt_validation.v1`
Validation status: `missing_receipt_values`
Payload hash: `cca55a2545aebc75e63cb191c409a5ff351c6483276421d51f462b4cc1d619e3`
Source contract status: `ready_for_private_receipt_authoring`
Receipts: `3` / `3`
Blocked gates represented: `9`
Receipt fields filled: `9` / `63`
Missing receipt values: `54`
Unknown receipt fields: `0`
Unsafe key paths: `0`
Receipt-ready bundles: `0`
Can clear gates from this validator: `0`

## Receipts

| Bundle | Fields Filled | Missing Values | Unknown Fields | Receipt Status | Ready |
| --- | ---: | ---: | ---: | --- | --- |
| Accountant chart approval bundle | `0` / `20` | `20` | `0` | `blank_waiting_for_private_review` | `false` |
| CPA/SRC tax and e-invoice approval bundle | `0` / `21` | `21` | `0` | `blank_waiting_for_private_review` | `false` |
| Armosphera current TB/GL bundle | `9` / `22` | `13` | `0` | `receipt_values_present_but_not_ready` | `false` |

## Safety

- Metadata-only validation.
- Does not echo receipt values, private paths, file names, hashes, headers, rows, amounts, partner names, taxpayer identifiers, credentials, certificates, private keys, or approval bodies.
- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call Tax Service, call external services, or call AI models.
