# A1 WhatsApp Bridge

**License:** LGPL-3.0-only

`a1_whatsapp_bridge` is an optional, customer-scoped WhatsApp Cloud API edge for
A1 Suite. It is not part of the default Odoo graph and is provider-disabled in
the repository.

The bridge has three separate planes:

1. A registration-only Unix HTTP service answers Meta's signed-owner-approved
   GET challenge. It cannot accept messages.
2. A production Unix HTTP service verifies `X-Hub-Signature-256` over the exact
   raw body, checks the WABA, phone, contact, and sender registry, and persists
   an immutable hash-only evidence receipt. The raw body exists only in process
   memory for HMAC verification and normalization; it is never written to the
   inbox or retained for replay. It never calls the A1 Agent inline.
3. A one-shot worker revalidates the signed sender mapping, invokes the local
   model-off A1 Agent over its Unix gateway, preserves the response hash, and
   sends one bounded text response through the pinned Graph API contract.

## Safety properties

- No TCP listener exists in this service. TLS termination and public ingress
  belong to the reviewed Nginx profile, which proxies to an AF_UNIX socket.
- Linux `SO_PEERCRED` must match the reverse-proxy UID in the signed activation.
- The registry, activation receipt, app secret, verify token, access token, and
  local database are untracked customer files with strict permissions.
- Every activation is valid for at most 31 days. Both scopes bind the exact
  signed A1 release; production additionally binds the exact signed optional
  component archive, the customer retention period, the Nginx peer UID, the
  local copilot socket, and an exact owner-only evidence directory. Owner
  approval is one receipt and cannot substitute for provider or engineering
  evidence.
- Webhook payload and message identities are idempotent. A duplicate ID with
  different content or identity fails the whole transaction.
- Raw webhook bodies are never retained. Rejected, unsupported, and
  unregistered identities leave only SHA-256 evidence; malformed or
  bad-signature requests leave no inbox record. Only an admitted allowlisted
  sender and normalized prompt/response text enter the deletable payload tables
  for 1-30 approved days. Their immutable hashes and hash-chained audit records
  remain.
- SQLite is forced to `journal_mode=DELETE`, `secure_delete=ON`, and
  `synchronous=FULL`; WAL/SHM and lingering journal sidecars fail the privacy
  check. Expiry therefore means logically overwritten in the SQLite main file
  after the DELETE-mode transaction commits. A legacy raw-body table is
  securely deleted, dropped, and followed by `VACUUM` during upgrade.
- This is not a claim of physical erasure. Copy-on-write filesystems, SSD
  wear-leveling, snapshots, backups, swap, hibernation, and storage outside the
  reviewed service profile can retain older blocks or memory independently and
  require their own lifecycle controls.
- Only an explicit HTTP 429 is automatically retried. A timeout, transport
  failure, provider 5xx, malformed success response, or expired send lease is
  `delivery_unknown` and requires reconciliation before any manual resend.
- Any A1 Agent response reporting `model_used=true` is rejected. The complete
  channel path works with all language models disabled.
- Owner capabilities come only from a signed `role: owner` sender mapping.
  Message text can never self-declare a role, company, or user identity.

## Development check

```bash
PYTHONPATH=services/a1_agent:services/a1_whatsapp_bridge \
  python3 -m pytest -q tests/test_whatsapp_activation.py tests/test_whatsapp_bridge.py
python3 scripts/validate_whatsapp_bridge.py
```

The activation and operating sequence is documented in
`docs/runbooks/whatsapp_cloud_api_onboarding.md`.

## Native-Linux engineering matrix

`packaging/whatsapp_linux_cert` binds the exact bridge, A1 Agent, deployment,
base image, and hash-pinned dependency trees. Its value-free amd64/arm64 runtime
self-test uses synthetic messages and an injected sender with networking
disabled. Run `make whatsapp-linux-validate`; rebuilding the matrix requires a
new mode-0600 receipt path via `make whatsapp-linux-certify`.

This matrix does not activate Meta or replace customer-site certification.

## Independent source bundle

The bridge and its model-off A1 Agent dependency ship through a deterministic
optional-component source bundle. `make whatsapp-component-inspect` validates
the exact source, Linux evidence, LGPL/GPL texts, and inactive provider state.
Use `make whatsapp-component-candidate WHATSAPP_COMPONENT_BUNDLE=/new/path.zip`
for an unsigned engineering candidate. A sellable component archive must use
`make whatsapp-component-release` and therefore requires the exact clean-source
Ed25519 tuple; the builder never treats a candidate as a signed release.

Bundle validation and restore do not activate WhatsApp. Customer registration,
credentials, sender identity, Linux/TLS/peer/egress proof, privacy review, and
the separate customer activation receipt remain mandatory. Production receipt
issuance semantically validates the signed archive and its component tuple; a
file hash supplied without that validation is not activation evidence.

`scripts/component_install.py` provides signed-release-only production install,
versioned slots, atomic `current` switching, deterministic crash recovery,
hash-chained audit, bounded status, and explicit rollback. Unsigned candidates
require a separate command and are rejected at the default production root.
The installer does not manage credentials, Nginx, provider activation, or
systemd activation. See the onboarding runbook for exact operator commands.
