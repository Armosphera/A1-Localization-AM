# Codex Work Breakdown v0.6

## Conclusion

The project should now be implemented through controlled epics, each with files, tests, acceptance criteria, and blocked actions.

## Epics

### EPIC-001 Odoo base package
Objective: pin Odoo 19 Community, configure deployment, and maintain installable A1 modules.
Tests: Odoo starts, modules install, no Enterprise source code.

### EPIC-002 OCA parity audit
Objective: approve OCA modules one by one with 19.0 compatibility and license review.
Tests: dependency graph, install test, UAT category test.

### EPIC-003 Armenian localization
Objective: deliver Armenian UI translations with Weblate-first and A1 fallback workflow.
Tests: `.po` QA, untranslated critical strings, reviewer sign-off.

### EPIC-004 Import-only finance
Objective: daily journal import, immutable reporting ledger, management reports.
Tests: balanced/unbalanced/mapping/duplicate/closed-period cases.

### EPIC-005 Armenian COA reference
Objective: extract, review, approve, and seed official ARLIS COA reference data.
Tests: class hierarchy, source hash, mapping approval workflow.

### EPIC-006 Legacy ERP MCP
Objective: read-only LAN discovery, redacted field map, safe non-accounting staging.
Tests: redaction, no destructive tools, non-accounting payload validation.

### EPIC-007 Legal RAG MCP
Objective: cited Armenian legal and export-documentation retrieval.
Tests: citations required, stale source warning, source registry validation.

### EPIC-008 Security hardening
Objective: secrets, audit logs, role gates, MCP threat controls, network controls.
Tests: no secrets, write guards, audit log entries.

### EPIC-009 Deployment and backup
Objective: production package, backup/restore rehearsal, release process.
Tests: restore rehearsal, release gates, system sizing worksheet.

### EPIC-010 UAT and release
Objective: end-to-end UAT for pilot and release sign-off.
Tests: all UAT scenarios in `data/governance/uat_scenarios_v0.6.json`.
