# A1 Authentication Hardening

Date: 2026-07-17

## Decision

A1 Suite uses Odoo Community authentication, passkeys, and TOTP, adds a narrow
A1 password policy, and exact-pins OCA session expiry. It contains no Odoo
Enterprise source and does not replace Odoo's password hashing or session
implementation.

The design follows NIST SP 800-63B-4 password guidance: favor long passwords
and passphrases, permit Unicode, compare against compromised/common values,
avoid composition rules, and do not force periodic rotation without evidence
of compromise.

## Default Controls

| Control | Implementation |
|---|---|
| Minimum length | 15 Unicode characters; configurable upward to 128 |
| Maximum length | 1,024 characters by default; safely bounded from 64 to 4,096 |
| Unicode | NFC normalization and case-folded comparisons; Armenian passphrases are supported |
| Common passwords | Exact 10,000-row SecLists file, SHA-256 and row-count checked before every cached use |
| Context rejection | Rejects exact login, name, email, company, product, country, and short numeric-suffix variants |
| Composition rules | None; no forced mixture of cases, digits, or symbols |
| Periodic rotation | None; reset remains available for compromise or owner policy |
| Existing hashes | Untouched; policy runs only when Odoo sets a new password |
| Inactive sessions | OCA `auth_session_timeout`, default 7,200 seconds |
| Edge throttling | Nginx per-IP limit of 30 requests/minute with burst 20 on login, authenticate, and reset routes |
| Failure mode | Blocklist missing, hash mismatch, invalid UTF-8, or row-count drift blocks password changes |

Configuration parameters:

```text
a1_security.password_min_length
a1_security.password_max_length
inactive_session_time_out_delay
inactive_session_time_out_ignored_url
```

## Exact Source Locks

OCA `auth_session_timeout`:

```text
repository: https://github.com/OCA/server-auth
branch: 19.0
commit: 58213a5b4eef5f2b8e6ff4e6c46e4b928ad833ba
tree: 329e92763b9890dc67f41391beed01e2ed6db1fd
content SHA-256: 38bf06c05e4dbd810cfeca72227c72fe877672ed8aec9ce5d41b9fba08469b54
version: 19.0.1.0.0
license: AGPL-3
maturity: Production/Stable
```

SecLists common-password input:

```text
repository: https://github.com/danielmiessler/SecLists
commit: b474262f819af1ddc6ddd7a4c8ba9d0bb9d8151a
source: Passwords/Common-Credentials/10k-most-common.txt
rows: 10000
SHA-256: 4adb3f0afb4a10cf19ebe48d8c69a46f934bbc8d77c694c210564f9583e7f4ba
```

The lock, third-party notice, and component identity are included in the A1
module and CycloneDX SBOM. Upstream OCA files remain unmodified.

## Verification

- 250 selected upstream OCA tests pass, including all 18
  `auth_session_timeout` tests.
- The 126-module clean Odoo install passes with 17 A1 and 14 default OCA
  modules and no optional or held modules.
- Clone-upgrade passes 60 post-install tests, including 10
  `a1_security_lockdown` tests.
- The full offline host suite passes 337 tests.
- Static addon lint, exact OCA source verification, secrets, tool policy,
  product identity, SBOM, and release evidence gates pass.
- Armenian structural coverage and runtime round trip pass for all 31,249
  exact identities. H2 human-language review remains open.

## Deferred Boundaries

- Case-insensitive login normalization is not enabled. The reviewed OCA module
  rewrites existing login identifiers during installation, so migration,
  collision handling, rollback, and customer notice require a separate gate.
- Per-account lockout is not added in this slice because it can enable denial
  of service. Edge throttling is the current online-guessing control; production
  monitoring must alert on repeated failures without logging credentials.
- SSO/identity-provider activation requires a separately pinned provider,
  tenant configuration, recovery design, and customer UAT.
- Ameriabank credentials are unrelated to authentication hardening and were
  neither requested nor accessed. Banking secrets remain blocked until the
  separate bank-contract, sandbox, schema, allowlist, and secret-store gate.

## Primary References

- [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html)
- [OCA server-auth 19.0](https://github.com/OCA/server-auth/tree/19.0)
- [SecLists](https://github.com/danielmiessler/SecLists)
