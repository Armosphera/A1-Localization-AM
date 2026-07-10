# CI Quality Gates v0.7

## Mandatory Gates
1. Offline smoke tests pass.
2. Full Python unit tests pass.
3. Control pack validates.
4. Tool policy validates.
5. Mock E2E passes.
6. Secret scan passes.

## CI Workflow
The GitHub Actions workflow is stored at `.github/workflows/ci.yml`. It does not install Odoo or connect to the local ERP. It validates the skeleton, data contracts, safety policy, legal RAG fixtures and mock Odoo JSON-2 flow.

## Expansion Path
Later CI jobs can add:
- Odoo module install tests against a containerized Odoo 19 Community image.
- OCA 19.0 branch pin validation.
- PO translation coverage report.
- SBOM generation.
- Signed release artifact generation.
