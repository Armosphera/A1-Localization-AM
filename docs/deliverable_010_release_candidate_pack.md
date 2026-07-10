# Deliverable 010 — v1.0 RC1 Release Candidate Pack

## Conclusion

Deliverable 010 turns the accumulated v0.1-v0.9 work into a release-candidate control package. It adds release gates, blockers, signoff forms, cutover runbook, operator quickstart, developer handoff and validation scripts.

## Added artifacts

- `VERSION`
- `data/governance/rc1_release_gate_matrix_v1.0.json`
- `data/governance/release_blockers_v1.0.json`
- `data/release/rc1_runtime_evidence_intake_template.json`
- `data/release/rc1_go_no_go_decision_record.json`
- `data/release/rc1_deployment_checklist.json`
- `scripts/generate_rc1_gate_report.py`
- `scripts/validate_rc1_release_package.py`
- `scripts/build_rc1_checksum_manifest.py`
- `docs/release_gate_report_rc1.md`
- `docs/release_candidate_rc1_plan_v1.0.md`
- `docs/production_cutover_runbook_v1.0.md`
- `docs/rc1_uat_signoff_forms_v1.0.md`
- `docs/known_limits_rc1_v1.0.md`
- `docs/operator_quickstart_v1.0.md`
- `docs/developer_handoff_v1.0.md`

## Acceptance

RC1 passes when `make rc1-validate`, `make secrets`, `make policy`, `make odoo-static`, `make contract-test` and the targeted Python tests pass. Docker-based Odoo runtime UAT remains the next operator-run step.
