# Acceptance Gate Matrix

Conclusion: A1 Suite, built on Odoo Community 19 can move toward pilot only by passing mandatory gates. The canonical gate list is machine-readable in `data/governance/acceptance_gates.json`.

## Gate summary

| Gate | Area | Owner | Purpose |
|---|---|---|---|
| GATE-00-SCOPE | project | project owner | Confirm approved scope and non-negotiable rules. |
| GATE-01-BASE-BUILD | Odoo | technical lead | Confirm reproducible Odoo Community base. |
| GATE-02-OCA | OCA | technical lead | Approve OCA compatibility and license decisions. |
| GATE-03-TRANSLATION | localization | translation reviewer | Confirm Armenian language coverage and quality. |
| GATE-04-COA | finance | finance admin | Approve ARLIS COA extraction and mappings. |
| GATE-05-IMPORT | finance | finance admin | Approve import-only finance controls. |
| GATE-06-LEGACY-DISCOVERY | MCP | local operator | Approve redacted local discovery and field map. |
| GATE-07-ODOO-STAGING | integration | technical lead | Approve JSON-2 staging behavior. |
| GATE-08-LEGAL-RAG | RAG/legal | legal reviewer | Approve cited legal corpus behavior. |
| GATE-09-SECURITY | security | security reviewer | Approve deployment, secrets, MCP and backup controls. |
| GATE-10-UAT | UAT | business owner | Approve pilot release. |

## Generate a gate report

```bash
python3 scripts/render_release_gate_report.py --output /tmp/a1_release_gate_report.md
```

## Rule for failed gates

A failed gate blocks production pilot. The project may continue in dev/staging only after documenting the failure, owner, remediation task and retest date.
