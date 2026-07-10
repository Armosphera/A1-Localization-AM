# Release evidence runbook

## Conclusion
Each A1 release candidate must produce a small evidence packet proving what was built, what controls ran and what remains blocked.

## Procedure

```bash
bash scripts/test.sh
python3 scripts/generate_cyclonedx_sbom.py --root . --out bom/cyclonedx-sbom.generated.json
python3 scripts/validate_sbom.py bom/cyclonedx-sbom.generated.json
python3 scripts/validate_license_policy.py --root . --policy data/governance/license_policy.json
python3 scripts/validate_ci_workflows.py .github/workflows/ci.yml
python3 scripts/build_release_manifest.py --root . --version 0.7 --output RELEASE_MANIFEST.json
python3 scripts/generate_release_evidence.py --root . --out docs/release_evidence_generated.md
```

## Required artifacts

- ZIP release package.
- SHA-256 of ZIP.
- `RELEASE_MANIFEST.json`.
- `bom/cyclonedx-sbom.generated.json`.
- `docs/release_evidence_generated.md`.
- Test output.
- Known limitations.
