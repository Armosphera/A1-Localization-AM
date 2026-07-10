# A1 Suite by Odoo — Release Gate Report Template

Version: 0.6

Each gate must be signed by the listed owner before production pilot.

## GATE-00-SCOPE — project

Owner: **project_owner**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] approved scope document exists
- [ ] import-only finance rule is documented
- [ ] Enterprise-code exclusion is documented

Evidence:

- 

Reviewer notes:

- 

## GATE-01-BASE-BUILD — odoo

Owner: **technical_lead**  
Decision type: **automated+manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] Odoo 19 Community build starts
- [ ] addons paths are configured
- [ ] PostgreSQL version meets Odoo 19 minimum
- [ ] restore test dry run exists

Evidence:

- 

Reviewer notes:

- 

## GATE-02-OCA — oca

Owner: **technical_lead**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] OCA candidate has 19.0 compatibility decision
- [ ] license reviewed
- [ ] security impact reviewed
- [ ] module explicitly approved

Evidence:

- 

Reviewer notes:

- 

## GATE-03-TRANSLATION — localization

Owner: **translation_reviewer**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] hy/hy_AM code decision recorded
- [ ] critical Armenian UI strings reviewed
- [ ] PO quality checks pass
- [ ] glossary terms approved

Evidence:

- 

Reviewer notes:

- 

## GATE-04-COA — finance

Owner: **finance_admin**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] ARLIS source metadata stored
- [ ] extraction reviewed by accountant
- [ ] classes 1-9 validated
- [ ] mapping changes audited

Evidence:

- 

Reviewer notes:

- 

## GATE-05-IMPORT — finance

Owner: **finance_admin**  
Decision type: **automated+manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] balanced batch accepted
- [ ] unbalanced batch rejected
- [ ] duplicate hash rejected
- [ ] quarantine report produced
- [ ] ledger remains immutable

Evidence:

- 

Reviewer notes:

- 

## GATE-06-LEGACY-DISCOVERY — mcp

Owner: **local_operator**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] real discovery flag enabled only locally
- [ ] redacted discovery artifact reviewed
- [ ] field map approved per field
- [ ] no accounting target models selected

Evidence:

- 

Reviewer notes:

- 

## GATE-07-ODOO-STAGING — integration

Owner: **technical_lead**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] JSON-2 staging endpoint uses API key
- [ ] preview reviewed
- [ ] apply disabled unless approved
- [ ] non-accounting model allowlist passes

Evidence:

- 

Reviewer notes:

- 

## GATE-08-LEGAL-RAG — rag

Owner: **legal_reviewer**  
Decision type: **automated+manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] sources registered
- [ ] retrieval timestamps stored
- [ ] citations validated
- [ ] outdated/repealed source warnings implemented

Evidence:

- 

Reviewer notes:

- 

## GATE-09-SECURITY — security

Owner: **security_reviewer**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] secrets scan passes
- [ ] MCP exposed only locally/private network
- [ ] audit log configured
- [ ] backup encryption configured
- [ ] access roles reviewed

Evidence:

- 

Reviewer notes:

- 

## GATE-10-UAT — uat

Owner: **business_owner**  
Decision type: **manual**  
Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`

Criteria:
- [ ] finance tie-out completed
- [ ] translation UAT passed
- [ ] staging UAT passed
- [ ] restore drill passed
- [ ] go-live rollback plan signed

Evidence:

- 

Reviewer notes:

- 
