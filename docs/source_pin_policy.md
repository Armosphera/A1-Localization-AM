# Source pin policy

## Conclusion
Every source dependency needs a stable identity before production: exact package version, lockfile digest, Git commit or signed release artifact.

## Pinning matrix

| Source type | Prototype | Production requirement |
|---|---|---|
| Odoo Community | branch/tag allowed | commit hash + release notes |
| OCA repository | candidate manifest | branch + commit hash + license decision |
| Python package | semver range allowed | exact version + SBOM |
| Node package | semver range allowed | lockfile + SBOM |
| MCP SDK | temporary `latest` exception | exact version after compatibility test |
| Legal corpus | URL fixture | source URL + retrieval date + content hash |
| ARLIS COA | excerpt fixture | reviewed source hash and approved seed |

## Enforcement
Use:

```bash
python3 scripts/generate_cyclonedx_sbom.py --root . --out bom/cyclonedx-sbom.generated.json
python3 scripts/validate_sbom.py bom/cyclonedx-sbom.generated.json
python3 scripts/validate_license_policy.py --root . --policy data/governance/license_policy.json
```
