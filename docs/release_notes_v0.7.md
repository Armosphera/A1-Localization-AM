# Release notes v0.7 — CI, SBOM, license and release evidence pack

## Summary
v0.7 adds offline supply-chain and CI governance. It prepares the project for controlled development and later release candidate signoff without requiring local ERP access.

## Added

- Secure-by-default GitHub Actions skeleton.
- CycloneDX SBOM generator and validator.
- License policy and license validator.
- CI workflow validator.
- Dependency/source pin policy.
- OCA license decision register template.
- Release evidence generator.
- v0.7 supply-chain unit tests.

## Still blocked

- Real connection to local ERP.
- Real credentials.
- Accounting writes in Odoo.
- Destructive MCP tools.
- Automatic production COA seed generation from unreviewed sources.
- Production release without exact dependency pins.
