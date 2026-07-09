# Legacy Field Mapping Specification v0.5

## Purpose

The field map translates redacted legacy ERP/CRM field names into safe Odoo staging payload fields.

## CSV columns

| Column | Required | Meaning |
|---|---:|---|
| `source_field` | yes | Field/control name from the legacy discovery artifact. |
| `source_label` | no | Human label, if detected. |
| `source_control_type` | no | Input/select/table/control type. |
| `source_candidate_entity` | no | Heuristic entity: partner, product, stock, document, unknown. |
| `sample_hash` | no | Hash of sample value; not the value itself. |
| `target_model` | yes for approved rows | Odoo model for staging preview. |
| `target_field` | yes for approved rows | Odoo field for staging preview. |
| `transform` | no | `copy`, `strip`, `upper`, or `lower`. |
| `required` | no | Whether missing value should block import later. |
| `approved` | yes | Must be true before use in staging payload generation. |
| `notes` | no | Reviewer comments. |

## Forbidden targets

The legacy ERP bridge must not stage accounting/legal bookkeeping changes. These are blocked:

```text
account.move
account.move.line
account.account
account.journal
account.tax
```

Finance remains handled by the separate Armenian Software/Armsoft daily journal import layer.
