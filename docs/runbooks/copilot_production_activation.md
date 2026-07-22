# Copilot Production Activation

This runbook activates the Community-native A1 Copilot and Armenian legal RAG
for one customer, one release, one corpus, one provider route, and one bounded
time window. Production activation is fail-closed. Environment booleans do not
authorize production and are rejected when set to `true`.

The repository does not contain a production receipt. Owner authorization is
one required input, not a substitute for corpus rights, Armenian H2 review,
expert accounting/tax review, production evaluation, or native-site evidence.

## Required bindings

The certifier binds all of the following into one Ed25519 receipt:

- exact signed A1 release tuple and source manifest;
- customer profile, Odoo company/user/owner IDs, Unix peer UIDs, channels, and
  zero content-retention policy;
- reviewed production corpus manifest, source policy, lexical index, and their
  SHA-256 identities;
- lexical provider plus production evaluation, or the exact ATE-2 model lock,
  semantic index, native Linux platform receipt, and production evaluation;
- nine distinct evidence files: Armenian H2, commercial corpus rights,
  customer identity/retention, expert review, legal-answer evaluation,
  native customer site, owner activation, production-corpus review, and
  provider tuple.

Each evidence file must reference a different source artifact. The activation
receipt is valid for at most 31 days and cannot outlive its customer policy or
any evidence item. Evidence and customer policy validity is capped at 366 days.

## Private workspace

Create an owner-only directory outside Git. Never store private keys, customer
policies, evidence, evaluations, receipts, or production corpus material in the
repository.

```bash
install -d -m 0700 /secure/a1/copilot/customer-am-001
python3 scripts/copilot_activation.py keygen \
  --private-key /secure/a1/copilot/customer-am-001/activation-private.pem \
  --public-key /secure/a1/copilot/customer-am-001/activation-public.pem
```

The private key is created mode `0600`; keep it offline from the runtime host.
The public key may be installed mode `0644`.

## Customer policy

Generate a pending template with the exact deployed identities:

```bash
python3 scripts/copilot_activation.py init-customer-policy \
  --output /secure/a1/copilot/customer-am-001/customer-policy.json \
  --policy-id customer-am-001-2026q3 \
  --customer-profile-id customer-am-001 \
  --allowed-company-id 7 \
  --allowed-user-id 23 \
  --owner-user-id 23 \
  --peer-uid 10001 \
  --enabled-channel odoo \
  --issued-at 2026-07-22T00:00:00Z \
  --expires-at 2026-10-20T00:00:00Z
```

Review it, then change only `status` from `PENDING` to
`APPROVED_PRODUCTION` and serialize canonical JSON. Content retention must stay
zero, personal-data training must stay false, and external channels require
their separate activation gates. The owner users must be a subset of allowed
users.

## Evidence packet

After the exact release tuple and production corpus are final, create templates:

```bash
python3 scripts/copilot_activation.py init-evidence \
  --output-dir /secure/a1/copilot/customer-am-001/evidence \
  --customer-profile-id customer-am-001 \
  --retrieval-mode lexical \
  --corpus-sha256 CORPUS_SHA256 \
  --release-tuple-sha256 RELEASE_TUPLE_FILE_SHA256 \
  --issued-at 2026-07-22T00:00:00Z \
  --expires-at 2026-10-20T00:00:00Z
```

Every template starts `PENDING` with false attestations. For each gate, review
the underlying source evidence, replace the placeholder with that source
file's SHA-256, set all exact attestations to true, set `status` to `APPROVED`,
and preserve canonical JSON and mode `0600`. The evidence directory must be
mode `0700`.

The owner's recorded authorization may be used only as the distinct source
artifact for `owner_activation` after it explicitly identifies this customer,
release, corpus, provider route, go-live window, expiry, and rollback runbook.

## Production evaluation

The owner-only canonical evaluation JSON must contain at least 100 reviewed
cases and bind the customer, retrieval mode, corpus, lexical index, case set,
and, for semantic mode, semantic index and model lock. The certifier enforces
minimum citation, authority, grounding, refusal, temporal, conflict, and
Armenian-language metrics. Lower thresholds or measured failures are rejected.

## Issue the receipt

Supply all nine underlying evidence source files. The command below is
illustrative; paths and hashes must come from the actual approved deployment.

```bash
python3 scripts/copilot_activation.py issue \
  --distribution-root /opt/a1-suite/current \
  --release-tuple /secure/a1/release/a1-suite-release-tuple.json \
  --release-public-key /secure/a1/release/a1-suite-release-public.pem \
  --extracted-source \
  --customer-profile-id customer-am-001 \
  --customer-policy /secure/a1/copilot/customer-am-001/customer-policy.json \
  --retrieval-mode lexical \
  --corpus-manifest /secure/a1/legal/manifest.json \
  --source-policy /secure/a1/legal/source-policy.json \
  --lexical-index /var/lib/a1-suite/legal/legal.sqlite3 \
  --production-evaluation /secure/a1/copilot/customer-am-001/production-evaluation.json \
  --evidence-dir /secure/a1/copilot/customer-am-001/evidence \
  --evidence-source armenian_h2=/secure/a1/evidence/armenian-h2-source.json \
  --evidence-source commercial_corpus_rights=/secure/a1/evidence/corpus-rights-source.json \
  --evidence-source customer_policy=/secure/a1/copilot/customer-am-001/customer-policy.json \
  --evidence-source expert_review=/secure/a1/evidence/expert-review-source.json \
  --evidence-source legal_answer_evaluation=/secure/a1/copilot/customer-am-001/production-evaluation.json \
  --evidence-source native_linux_site=/secure/a1/evidence/native-site-source.json \
  --evidence-source owner_activation=/secure/a1/evidence/owner-activation-source.json \
  --evidence-source production_corpus_review=/secure/a1/evidence/corpus-review-source.json \
  --evidence-source provider_tuple=/secure/a1/evidence/provider-tuple-source.json \
  --private-key /secure/a1/copilot/customer-am-001/activation-private.pem \
  --output /secure/a1/copilot/customer-am-001/activation-receipt.json \
  --issued-at 2026-07-22T00:00:00Z \
  --expires-at 2026-08-21T00:00:00Z \
  --approve-production
```

For semantic mode, add the exact `--semantic-index`, `--model-lock`,
`--model-dir`, `--native-linux-evidence`, and `--native-platform` arguments.

## Deploy and verify

Install readable runtime artifacts without granting write access to the service.
The production evaluation must be owned by `a1-copilot` and mode `0600`; other
runtime evidence may be root-owned mode `0640` with group `a1-suite`. Populate
`/etc/a1-suite/copilot-gateway.env` from the tracked example using absolute
paths. Keep both deprecated production approval booleans false.

The systemd unit executes this before every start:

```bash
python3 scripts/copilot_activation.py validate-env \
  --distribution-root /opt/a1-suite/current \
  --extracted-source
```

Only `PASS_COPILOT_PRODUCTION_ACTIVATION` permits production startup. Any
signature, expiry, identity, release, corpus, index, model, native-platform, or
evaluation drift stops the service. Evaluation and model-off modes pass a
separate non-production preflight without a receipt.

## Renewal and revocation

Issue a new receipt before expiry only after revalidating every bound artifact.
Never edit a receipt. Revoke by stopping the service, removing the receipt path
from the environment, and recording the event in the operator audit. A changed
release, corpus, index, customer identity, provider, model, or policy always
requires new evidence and a new receipt.
