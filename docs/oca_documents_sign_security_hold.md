# OCA Documents and Sign Security Hold

Date: 2026-07-17

## Decision

`sign_oca` is reproducibly pinned for isolated review and classified **HELD**.
It cannot enter the default graph, any optional product profile, an upgrade
graph, or a release image. Its successful Odoo 19 install and upstream tests
establish compatibility only; they do not establish security, legal validity,
or product fitness.

The reviewed OCA `dms` 19.0 branch contains no installable module manifest.
A1 Suite therefore retains Community attachments as its document baseline and
makes no Documents/DMS or electronic-signature parity claim.

## Exact Source Identities

| Candidate | Exact identity | Result |
|---|---|---|
| OCA `sign_oca` | commit `3b768318bc5eaccb79535337478f49d59d17d0b1`, tree `16decec6eb57f332263b0e5b5453f4b5ac621e50`, content SHA-256 `dca61e056eba981d0667cd0eb0621419c137e6a55615ba617602e44d4e37a5f4`, 82 files | Odoo 19 compatible; HELD |
| OCA DMS 19.0 | branch head `8a7e8569dac0d5bdbab423d3e019d7938226cc98` | No installable module manifest; DEFER |

`sign_oca` declares AGPL-3, version `19.0.1.0.0`, and depends on `portal`.
It has no upstream development-status marker, so A1 classifies it Beta.

## Blocking Findings

| ID | Severity | Finding |
|---|---|---|
| `SIGN-IDOR-001` | Critical | Authenticated signed-document download sudo-browses a caller-controlled request identifier without the module's access check, allowing cross-record document access. |
| `SIGN-ACL-001` | Critical | Sign-user ACLs permit request/signer mutation more broadly than the own-document record rules, creating same-company cross-record write/delete exposure. |
| `SIGN-INTEGRITY-001` | Critical | Signed-PDF evidence uses SHA-1 and the inalterability chain does not bind the original request PDF bytes. |
| `SIGN-TOKEN-001` | High | Reusable request access tokens are retained in sign logs as plaintext values. |
| `SIGN-LOG-001` | High | Sign users can read sign logs without request-owner or company-scoped record rules. |
| `SIGN-LEGAL-001` | High | Upstream documentation records certificate/inalterability and OTP work as unfinished. |

The deterministic audit is `scripts/audit_oca_sign_candidate.py`. It parses the
pinned Python, XML, CSV, and roadmap sources and fails if the exact finding set
changes, forcing a fresh review instead of silently treating source drift as a
fix.

## Admission Work

No Sign capability may ship until a separate change proves all of the
following:

1. Every public and authenticated document route performs one shared,
   company-aware access decision, with adversarial IDOR tests.
2. ACLs and record rules restrict create/read/write/delete to explicit owners,
   participants, and authorized administrators across companies.
3. Tokens are short-lived, purpose-bound, hashed at rest, revocable, and never
   exposed in readable logs.
4. Modern cryptographic evidence binds the original PDF, all signatures,
   signer identity evidence, timestamps, and the final artifact without SHA-1.
5. OTP, certificate semantics, consent, retention, audit export, and Armenian
   legal validity receive documented security and legal review.
6. Armenian and Russian translations, H2 review, backup/restore, revocation,
   incident response, and operator runbooks pass the exact release graph.

Until then, A1 can exchange ordinary attachments and separately recorded owner
approvals, but it must not represent those workflows as qualified or legally
valid electronic signatures.

## A1 Community Alternative

The held OCA source remains unchanged and outside every install graph. A1 Suite
now ships the separately implemented `a1_suite_documents_sign` baseline for
company-scoped controlled documents and authenticated internal acknowledgement.
It has no public signing route, bearer token, external signer, OTP, certificate,
or trust-service surface, and it must not be marketed as a qualified electronic
signature or full collaborative DMS. See
[`a1_controlled_documents_sign.md`](a1_controlled_documents_sign.md).
