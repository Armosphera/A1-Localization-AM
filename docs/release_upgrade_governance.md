# Release, Upgrade and Rollback Governance

Conclusion: every A1 Suite, built on Odoo Community 19 release must be treated as a controlled artifact with a manifest, pre-release backup, acceptance gates, UAT evidence and rollback instructions.

## Release classes

| Class | Example | Required review |
|---|---|---|
| Patch | translation fix, minor validator fix | technical lead |
| Minor | new OCA module, new import adapter | technical lead + affected business owner |
| Major | Odoo version change, financial model change, MCP apply behavior | project owner + finance + security |

## Pre-release checklist

- [ ] Build release artifact.
- [ ] Generate `RELEASE_MANIFEST.json`.
- [ ] Run `bash scripts/test.sh`.
- [ ] Run secret scan.
- [ ] Run control pack validation.
- [ ] Review OCA pins.
- [ ] Review migration scripts.
- [ ] Create backup before deployment.
- [ ] Confirm rollback artifact is available.

## Upgrade procedure

1. Freeze user changes where required.
2. Create database and filestore backup.
3. Export current release manifest.
4. Deploy new artifact to staging.
5. Run module upgrade in staging.
6. Run import-only finance fixtures.
7. Run Armenian UI smoke test.
8. Run MCP mock tests.
9. Run Legal RAG citation tests.
10. Approve production deployment.

## Rollback procedure

1. Stop Odoo and MCP services.
2. Restore previous database and filestore backup.
3. Redeploy previous artifact.
4. Start services.
5. Run smoke tests.
6. Verify one finance import report and one key business workflow.
7. Record incident and root cause.

## Release gate report

Generate a release gate report with:

```bash
python3 scripts/render_release_gate_report.py --output /tmp/a1_release_gate_report.md
```

The generated report must be filled with evidence and reviewer decisions before pilot production.
