# UAT Scenarios v0.6

## Conclusion

UAT is organized by risk area: finance import, security, MCP discovery, Legal RAG, and operations. The machine-readable scenario set is stored in `data/governance/uat_scenarios_v0.6.json`.

## Mandatory scenarios

1. Balanced daily journal accepted.
2. Unbalanced daily journal quarantined.
3. Accounting write actions blocked.
4. Read-only legacy discovery artifact is redacted.
5. Legal RAG answer requires citations.
6. Backup and restore rehearsal.

## Evidence package

Each scenario must produce:

- test date;
- operator;
- environment;
- input file or fixture hash;
- observed result;
- screenshots if relevant, with sensitive values redacted;
- pass/fail decision;
- corrective action if failed.
