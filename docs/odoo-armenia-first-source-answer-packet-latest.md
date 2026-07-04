# Odoo Armenia First Source Answer Packet

Generated: `2026-07-04T01:13:44.577070+00:00`
Source sync check generated: `2026-07-04T01:07:25.683626+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Source kind for later preview: `operator_supplied`
Answer keys: `20`; source-intake required keys: `13`; direct overlap: `13`.

Answer these questions in the JSON artifact, then copy the completed first-source answers into the full operator evidence bundle before using `Import Bundle Preview` as `operator_supplied`.

## Questions

| Key | Source Intake | Question | Guidance | Example |
| --- | --- | --- | --- | --- |
| `source_family` | `no` | Which source family should be used first? | Choose one: armenian_software, one_c, uae, or generic. | armenian_software |
| `software_name` | `yes` | What accounting software will be the external source of record? | Name the actual product used by the operator, not only the source family. | Armenian accounting software / 1C / Zoho Books / Tally / exported Excel workbook |
| `software_version` | `no` | What version or release of the accounting software is in use? | Use the version shown in the software or export metadata if available. | 2026.1 |
| `operator_role` | `no` | Who will operate the daily export from the source system? | Capture role or team, not personal contact details. | chief accountant |
| `import_scope` | `no` | Should the first source provide trial balance, general ledger, or both? | Choose trial_balance, general_ledger, or both. | both |
| `export_cadence` | `no` | How often will the source export be provided? | Daily is the starter source-of-record target; weekly/monthly can be documented as deferred. | daily |
| `freshness_tolerance_days` | `yes` | For non-on-demand sources, how many days late can the latest confirmed export be before reporting is stale? | Use a non-negative integer. Daily starter profiles default to one day. | 1 |
| `delivery_method` | `yes` | How will the export reach Odoo? | Choose one intake value: manual upload, shared folder, SFTP, API, or email. API/SFTP are not activated by this question. | manual_upload |
| `file_format` | `yes` | What export file format will be used? | Choose CSV, Excel, XML, JSON, API response, or unknown until a sample is provided. | csv |
| `csv_delimiter` | `yes` | If the export is CSV, what delimiter is used? | This is required only when file format is CSV. | , or ; or tab |
| `export_language` | `yes` | What language are the export headers in? | Choose Armenian, Russian, English, or mixed. Header aliases are Unicode-aware. | hy |
| `sample_export_file` | `yes` | Can the operator provide one sample export file? | Capture file name and checksum metadata. Do not store source rows in the question packet. | yes, sample file name: trial-balance-2026-07-03.csv |
| `header_row_status` | `yes` | Does the export include a header row? | Choose yes or no. If no, the importer will need a fixed column-position profile later. | yes |
| `account_code_sample` | `yes` | What is one real-looking account code from the export? | Use a representative code shape only; do not paste full ledger rows. | 1110 or 01.01 or 5210 |
| `currency_source` | `yes` | Is currency fixed for the company or present per row? | Choose single company currency, per row, or unknown. Per-row currency needs additional mapping before reporting. | single_company_currency |
| `chart_alignment_status` | `yes` | How should external accounts align to the Armenian/Odoo chart? | Choose needs mapping, Odoo equivalent, or synthetic reporting. This does not approve mappings. | needs_mapping |
| `trial_balance_headers` | `yes` | What are the trial-balance export headers? | Provide only the header row names in order. Do not provide account balances in this question packet. | Account Code, Account Name, Opening Debit, Opening Credit, Period Debit, Period Credit, Closing Debit, Closing Credit |
| `general_ledger_headers` | `yes` | What are the general-ledger export headers? | Provide only the header row names in order. Do not provide transaction rows in this question packet. | Date, Document, Journal, Partner, Account, Label, Debit, Credit |
| `sample_file_status` | `no` | Is a representative sample export available for private review? | Use metadata or a private file reference; do not paste ledger rows into this packet. | available_private_reference |
| `approval_phrase` | `no` | Has the owner approved this first source for intake review? | This phrase does not approve profile creation by itself; Odoo still requires the guarded approval wizard. | I approve this external source intake |

## Blank JSON Shape

Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.

```json
{
  "checklist_item": "First external source owner answers and approval",
  "target_module": "l10n_am_external_finance",
  "blocking_gate": "external_finance_source_intake_gate",
  "source_kind": "operator_supplied",
  "answers": {
    "source_family": "",
    "software_name": "",
    "software_version": "",
    "operator_role": "",
    "import_scope": "",
    "export_cadence": "",
    "freshness_tolerance_days": "",
    "delivery_method": "",
    "file_format": "",
    "csv_delimiter": "",
    "export_language": "",
    "sample_export_file": "",
    "header_row_status": "",
    "account_code_sample": "",
    "currency_source": "",
    "chart_alignment_status": "",
    "trial_balance_headers": "",
    "general_ledger_headers": "",
    "sample_file_status": "",
    "approval_phrase": ""
  },
  "evidence": "",
  "owner_notes": ""
}
```

## Safety

- Blank template only.
- Does not store filled answer bodies.
- Does not create Odoo records or source intakes.
- Does not create source profiles.
- Does not clear owner gates.
- Does not call external services or AI models.
- Does not post journals, file returns, or import source rows.
