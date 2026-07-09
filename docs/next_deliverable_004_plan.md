# Deliverable 004 plan — Odoo import hardening and supervised discovery readiness

## Conclusion

The next engineering step is to connect the v0.3 offline validators to the Odoo modules in a controlled way, without changing the import-only/read-only accounting principle and without touching the live legacy ERP until a supervised discovery window is approved.

## 1. Odoo finance import wizard hardening

Current v0.3 includes a preliminary CSV staging wizard. In v0.4 it must be hardened so the Odoo wizard and the standalone validator produce identical results.

Tasks:

1. move shared parsing/validation rules into a reusable package or duplicate-free service boundary;
2. call the validator before any `a1.armsoft.import.batch` is created;
3. store the JSON validation report on the import batch;
4. create blocking errors as `a1.armsoft.import.error` rows;
5. prevent batch import to reporting ledger unless validation status is clean;
6. add mapping lookup from `a1.coa.mapping`;
7. add Odoo tests for balanced, unbalanced, duplicate, and unmapped cases.

## 2. XML/XLSX import preparation

CSV remains the test fixture format. XML and XLSX should be added only after real sample exports are provided.

Tasks:

1. define accepted XML schema or mapping profile;
2. define XLSX sheet/header profile;
3. add sample anonymized files under `tests/fixtures/`;
4. add parser adapters;
5. keep the normalized batch contract identical across CSV/XML/XLSX.

## 3. Mapping workflow

Tasks:

1. create mapping approval views;
2. require finance admin approval for mapping changes;
3. prevent silent overwrite;
4. store `active_from`, `active_to`, and approval user;
5. add mapping export/import for rollout.

## 4. Read-only finance reports

Tasks:

1. Trial Balance model/query;
2. General Ledger view;
3. P&L view based on official/reference account classes;
4. Balance Sheet view;
5. Cash Flow placeholder until source dimensions are known;
6. XLSX export through Community/OCA-compatible reporting.

## 5. Legacy ERP discovery readiness

Tasks:

1. prepare local `.env` without committing secrets;
2. run `legacy.config_redacted` first;
3. run `legacy.health_check` during an approved LAN session;
4. fetch login page only;
5. record field names and screen navigation;
6. redact screenshots/HTML;
7. create a mapping document for screen `#5781982`;
8. rotate the temporary Finance password after discovery.

## 6. Acceptance criteria for v0.4

- Odoo wizard refuses unbalanced files before batch creation or marks batch quarantined with blocking errors.
- Odoo wizard refuses duplicate file hashes.
- Mapping changes are audited.
- Read-only reporting ledger cannot be modified by normal users.
- At least one financial report view is available from imported fixture data.
- MCP real discovery remains disabled by default.
- Legal RAG still refuses uncited answers.
