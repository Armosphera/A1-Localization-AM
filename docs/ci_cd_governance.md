# CI/CD governance

## Conclusion
The CI pipeline is intentionally offline-safe. It validates the repository, generates release evidence and blocks obvious unsafe patterns, but does not connect to the local legacy ERP and does not use production secrets.

## Required controls

- `permissions: contents: read` by default.
- No `pull_request_target` workflow trigger.
- No production credentials in CI.
- No browser automation against real internal systems.
- No self-hosted runner unless approved separately.
- No accounting write tests except negative/blocking tests.

## Production hardening still required
Before production, GitHub Actions should be pinned to immutable SHAs or replaced by an internal CI system with equivalent controls. This v0.7 skeleton records that as a production gate rather than pretending it has already happened.
