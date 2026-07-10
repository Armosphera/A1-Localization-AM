# Release Notes — v0.6

## Conclusion

v0.6 is the offline production governance and implementation-control release. It adds hardening documents, release gates, environment validation, backup/restore governance, UAT scenarios, and Codex epics. It does not connect to the live legacy ERP and does not add accounting write capability.

## Added

- Production readiness checklist.
- Backup/restore runbook.
- Disaster recovery plan.
- System sizing template.
- Environment profile and validator.
- Release gates YAML and validator.
- MCP security threat model v0.6.
- Odoo JSON-2 contract v0.6.
- Armenian translation governance v0.6.
- Finance import governance v0.6.
- Legal RAG governance v0.6.
- Codex work breakdown v0.6.
- Machine-readable UAT scenarios.
- Backup manifest template.

## Preserved constraints

- No Odoo Enterprise source code.
- No official accounting in Odoo.
- No live LAN ERP connection from this environment.
- No real credentials in the repository.
- No destructive MCP tools.
- Legal RAG requires citations.
