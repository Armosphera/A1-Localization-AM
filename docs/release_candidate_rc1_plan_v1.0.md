# A1 Suite, built on Odoo Community 19 — v1.0 RC1 Release Candidate Plan

## Conclusion

v1.0 RC1 is the first controlled release-candidate package for developer and UAT execution. It is not a production go-live approval. RC1 freezes the offline architecture, governance, safety controls, test harnesses and release evidence process so that the next work can focus on real Odoo runtime evidence, supervised LAN discovery and human review of localization/COA content.

## RC1 objective

RC1 must prove that A1 Suite, built on Odoo Community 19 can be handed to a developer or Codex agent with clear boundaries:

- Odoo 19 Community remains the base.
- Odoo Enterprise source code is not allowed.
- Finance remains import-only and read-only for reporting and analytics.
- Armenian Software/Armsoft or the approved local accounting system remains the official accounting source of truth.
- Legacy ERP MCP remains local-first and read-only unless a separate approval changes that.
- Legal RAG answers must carry source citations and source-status metadata.
- ARLIS COA is a reference/mapping source, not an Odoo legal-accounting engine.

## RC1 evidence flow

```text
static checks
→ finance import fixture checks
→ JSON-2 mock contract checks
→ Odoo runtime UAT on disposable database
→ runtime evidence manifest
→ restore drill evidence
→ signoff package
→ RC1 GO / CONDITIONAL GO / NO-GO decision
```

## RC1 release gates

The machine-readable source is:

```text
data/governance/rc1_release_gate_matrix_v1.0.json
```

The human-readable gate report is:

```text
docs/release_gate_report_rc1.md
```

## RC1 exit criteria

RC1 can move to pilot preparation only when:

1. no release blocker remains open;
2. Docker-based Odoo runtime UAT passes on a disposable test DB;
3. import-only finance controls pass;
4. no real credentials are committed;
5. no Enterprise code is introduced;
6. restore drill evidence is attached;
7. human review tasks are assigned for Armenian translation and ARLIS COA;
8. supervised LAN discovery is scheduled or explicitly deferred.

## RC1 non-goals

RC1 does not:

- connect to the real legacy ERP;
- import real business data;
- approve production go-live;
- complete full Armenian translation review;
- complete full ARLIS COA extraction review;
- enable accounting write functions in Odoo.
