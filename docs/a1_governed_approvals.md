# A1 Governed Approvals

## Purpose

`a1_suite_approvals` is the reusable approval application for A1 Suite. It
turns an operator request into company-scoped, ordered decision evidence while
keeping the underlying business action outside the approval engine. It is built
on the exact-pinned OCA `base_tier_validation` foundation and contains no Odoo
Enterprise source or copied Studio implementation.

The design benchmarks the current Odoo 19 approval-rule concepts documented by
Odoo, including user/group approvers, ordered steps, exclusive approval,
delegation, and an auditable decision trail. A1 implements those concepts with
its own Community code and a deliberately narrower control surface. Arbitrary
server actions are not supported.

References:

- [Odoo 19 approval rules](https://www.odoo.com/documentation/19.0/applications/studio/approval_rules.html)
- [OCA tier-validation 19.0](https://github.com/OCA/tier-validation/tree/19.0)

## Control contract

Each category belongs to one company and defines:

- an authorized requester group;
- typed request fields (`text`, `number`, `date`, or `yes/no`);
- one or more ordered reviewer-group steps;
- exactly one final-owner step, which must be last;
- optional exclusive-actor and bounded-delegation controls;
- a default due-date interval.

Submission snapshots the exact active internal reviewer principals and stores a
SHA-256 content hash plus policy hash. The content hash covers the request,
typed answers, due date, amount/currency, and attachment evidence identities.
The policy hash covers the ordered steps, reviewer principals, exclusivity,
final-owner status, and delegation policy.

Submitted requests, answers, attachments, reviews, and audit events are
immutable. Rejected, approved, or cancelled requests are corrected only through
a linked revision. A final approval fails closed if either hash no longer
matches.

## Roles

| Role | Capability |
|---|---|
| Requester | Create, edit, submit, cancel, and revise own governed requests |
| Reviewer | Decide currently assigned non-owner steps and see assigned evidence |
| Owner | Decide final-owner steps |
| Approval manager | Configure categories and bounded delegations; see company requests |

Record rules restrict requests and evidence to the requester, snapshotted
reviewers, currently valid delegates, and approval managers in an allowed
company. Delegations have a principal, delegate, start date, optional end date,
reason, and immutable decision attribution. If more than one delegation could
authorize a decision, the actor must select the principal explicitly.

## Evidence and audit

Attachments are base64-validated, limited to 10 MiB per file, and recorded with
byte size, MIME label, and SHA-256. The MIME label is descriptive and is not
trusted as executable content.

Every submit, step approval, step rejection, final approval, rejection, or
cancellation creates an immutable audit event containing the actor, represented
principal when delegated, review/delegation identity, timestamp, rationale, and
the bound content/policy hashes.

## Operator flow

1. An approval manager creates a company category, fields, and ordered steps.
2. Every reviewer-group member must hold the matching A1 reviewer or owner role.
3. A requester completes the required fields and attaches bounded evidence.
4. Submission freezes content and policy, generates tier reviews, and assigns a
   due date when one was not supplied.
5. Reviewers act in order and must provide a rationale. Exclusive steps require
   different actors.
6. The last step must be the final owner. Approval is published only after all
   steps and both integrity hashes pass.
7. Any correction starts a linked draft revision; accepted evidence is never
   rewritten.

## Deliberate exclusions

- No Studio or Odoo Enterprise dependency.
- No arbitrary Python expression, server action, or model-write configuration.
- No automatic execution of the approved business action.
- No native Odoo accounting, payment, bank, reconciliation, or valuation write.
- No approval by public, portal, or shared users.
- No claim of human Armenian review from machine translation or automated QA.

Domain modules such as budgeting and dynamic cash flow keep their own
domain-specific approval invariants. They may adopt the reusable engine only
through a separately tested migration; this module does not rewrite their
accepted evidence.

## Localization status

The module owns 237 exact source identities. Its Armenian and Russian catalogs
are structurally complete, placeholder-safe, and module-local. Armenian entries
have hash-bound terminology QA; Russian entries are machine drafts. Neither
catalog is represented as human-approved, and both remain inside the applicable
H2 language-review gate.

## Verification

Nine module post-install tests cover final-owner approval, mandatory rationale,
rejection and revision, bounded delegation attribution, policy drift, malformed
policy/evidence, ordered and exclusive steps, outsider record-rule denial, and
the invariant that the workflow creates no native accounting records. The full
clone-upgrade graph passed 67 tests with zero failures or errors; the repository
host suite passed all 336 tests. The 127-module Armenian runtime round trip also
passed all 31,489 identities, including this module's 237 entries. The H2 review
and signed release-tuple gates remain authoritative for production distribution.
