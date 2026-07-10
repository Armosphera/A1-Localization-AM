# Offline acceptance workflow v0.7

## Conclusion
v0.7 is accepted when the offline quality gates pass and the release evidence packet can be generated from a clean checkout.

## Acceptance sequence

1. Unpack release archive.
2. Confirm `.env.example` contains placeholders only.
3. Run `bash scripts/test.sh`.
4. Review `bom/cyclonedx-sbom.generated.json`.
5. Review `docs/release_evidence_generated.md`.
6. Confirm no Odoo Enterprise source is present.
7. Confirm CI does not contain internal ERP URL, credentials, `pull_request_target`, or self-hosted runner.
8. Confirm accounting write targets are still blocked.

## Deferred gates

- Real OCA module install UAT.
- Real LAN discovery.
- Real Odoo test database staging.
- Production dependency pinning.
- Full ARLIS COA reviewed seed.
