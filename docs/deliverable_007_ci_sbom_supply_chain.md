# Deliverable 007 — CI, SBOM, license and release evidence pack

## Conclusion
v0.7 adds an offline supply-chain governance layer around the existing A1 Suite, built on Odoo Community 19 prototype. It does not connect to the legacy ERP, does not use real credentials, and does not enable accounting write functions.

## Scope
This deliverable adds:

- GitHub Actions CI skeleton with least-privilege default permissions.
- CycloneDX SBOM generation script.
- SBOM validator.
- License policy validator.
- CI workflow control validator.
- Source pin policy and OCA approval register.
- Release evidence generator.
- Release evidence requirements.

## Why this matters
A1 Suite depends on several ecosystems: Odoo Community, OCA modules, Python helpers, Node/MCP servers and local deployment services. Before moving from prototype to UAT, the project needs a repeatable way to show what code is in a release, what licenses are present, what dependencies are floating, and what controls passed.

## Non-negotiable boundaries

- Odoo Enterprise source code is not allowed.
- Real credentials are not committed.
- CI must not connect to `172.16.10.111`.
- CI must not run browser automation against local production systems.
- Odoo accounting write models remain blocked.
- Legal RAG answers remain citation-first.

## v0.7 acceptance criteria

1. `bash scripts/test.sh` passes offline.
2. `python3 scripts/generate_cyclonedx_sbom.py --root . --out bom/cyclonedx-sbom.generated.json` creates an SBOM.
3. `python3 scripts/validate_sbom.py bom/cyclonedx-sbom.generated.json` passes.
4. `python3 scripts/validate_license_policy.py --root . --policy data/governance/license_policy.json` passes with no blocked licenses.
5. `python3 scripts/validate_ci_workflows.py .github/workflows/ci.yml` passes.
6. `python3 scripts/generate_release_evidence.py --root . --out docs/release_evidence_generated.md` creates an evidence packet.
