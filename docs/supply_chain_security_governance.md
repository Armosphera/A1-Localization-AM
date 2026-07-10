# Supply-chain security governance

## Conclusion
A1 Suite must treat every dependency as a controlled input. Odoo core, OCA add-ons, Python packages, MCP SDK packages, Node packages, deployment templates and legal corpus sources all need pinning, review and release evidence.

## Dependency intake gates

| Gate | Required evidence |
|---|---|
| Identify | Name, source, version/commit, license, purpose |
| Review | Odoo 19 compatibility, license, security posture, maintainer activity |
| Pin | Commit hash or exact package version before production |
| Test | Offline tests and targeted integration tests |
| Approve | Decision register with reviewer/date |
| Monitor | Freshness, vulnerabilities, upstream changes |

## Floating dependency policy
Prototype packages may contain temporary floating versions where the SDK version must be selected during local install testing. Production release candidates must replace them with exact versions or commit pins.

## OCA intake policy
OCA modules must not be installed blindly. A module is approved only after the parity matrix has a decision, the license is accepted, Odoo 19 compatibility is confirmed, and the module passes UAT in the A1 environment.

## SBOM policy
Each release candidate must generate a CycloneDX JSON SBOM and archive it together with `RELEASE_MANIFEST.json` and the generated release evidence document.

## Forbidden items

- Odoo Enterprise source code.
- Secrets and customer data fixtures.
- Unlicensed copied code.
- CI workflows that can reach the internal legacy ERP.
- Self-hosted runners with access to the whole LAN unless explicitly approved and isolated.
