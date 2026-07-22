# WhatsApp Cloud API onboarding

## Release position

The WhatsApp bridge is a separately activated optional component. The tracked
tree contains no Meta credential, customer sender, signed activation, public
listener, or enabled timer. Installing these files does not activate a channel.

The implementation is pinned to Meta Graph API `v25.0`. A customer using a
different or later API version must pass a new contract and simulator test; the
bridge must never silently choose a nearest version.

The generic `linux/amd64` and `linux/arm64` model-off matrix is an engineering
prerequisite, not customer activation evidence. Every installed customer site
must still certify its exact service users, numeric Nginx peer UID, filesystem,
TLS, DNS, firewall/egress policy, backup/restore, and signed release tuple.

## Independently updatable component package

The WhatsApp edge is versioned and packaged separately from Odoo, OCA, and A1
addons. Its source bundle contains the exact bridge and A1 Agent source,
deployment profiles, API contract, Linux lock, checksums, official LGPLv3/GPLv3
texts, license inventory, CycloneDX SBOM, public verification key, and release
boundary notice. It intentionally contains no customer registry, credential,
private evidence, or provider activation.

Inspect the tracked component state and run the adversarial bundle tests:

```bash
make whatsapp-component-inspect
make whatsapp-component-test
```

Build and independently validate an unsigned engineering candidate at a new
path outside the repository:

```bash
make whatsapp-component-candidate \
  WHATSAPP_COMPONENT_BUNDLE=/tmp/a1-whatsapp-bridge-0.3.0-candidate.zip
make whatsapp-component-validate \
  WHATSAPP_COMPONENT_BUNDLE=/tmp/a1-whatsapp-bridge-0.3.0-candidate.zip
make whatsapp-component-restore \
  WHATSAPP_COMPONENT_BUNDLE=/tmp/a1-whatsapp-bridge-0.3.0-candidate.zip \
  WHATSAPP_COMPONENT_RESTORE=/tmp/a1-whatsapp-bridge-restored
```

`whatsapp-component-release` omits the candidate override and fails unless a
valid, unexpired Ed25519 component tuple binds the exact clean source revision,
policy, Linux evidence, and owner authorization hash. Validate a sellable
archive with `whatsapp-component-release-validate`. Neither command satisfies
the separate customer activation holds or enables the Meta provider.

### Atomic install and rollback

The versioned component root defaults to
`/opt/a1-suite/components/a1_whatsapp_bridge`. Create its parent under the
dedicated updater account (or root), with mode `0750` or tighter, then
initialize the root once:

```bash
make whatsapp-component-initialize \
  WHATSAPP_COMPONENT_INSTALL_ROOT=/opt/a1-suite/components/a1_whatsapp_bridge
make whatsapp-component-status \
  WHATSAPP_COMPONENT_INSTALL_ROOT=/opt/a1-suite/components/a1_whatsapp_bridge
```

A production install accepts only an exact signed component release:

```bash
make whatsapp-component-install \
  WHATSAPP_COMPONENT_INSTALL_ROOT=/opt/a1-suite/components/a1_whatsapp_bridge \
  WHATSAPP_COMPONENT_BUNDLE=/owner-only/inbox/a1-whatsapp-bridge-0.3.0.zip
```

The installer validates the pinned public-key hash, release signature, payload
hashes and modes, embedded policy, source manifest, license/SBOM metadata, and
model-off Linux contract from one stable archive snapshot. It restores to a
new versioned slot, runs offline bridge and Linux validation, atomically moves
the `current` symlink, and records mode-`0600` state plus a hash-chained audit.
Reinstalling the same archive is an audited no-op. An interrupted operation is
recovered fail-closed before the next status, install, or rollback command.

Rollback defaults to the previously active signed release; use
`WHATSAPP_COMPONENT_RELEASE_ID` to select another retained signed slot:

```bash
make whatsapp-component-rollback \
  WHATSAPP_COMPONENT_INSTALL_ROOT=/opt/a1-suite/components/a1_whatsapp_bridge
```

Unsigned candidates are prohibited at the default production root. For an
isolated engineering root, create an owner-only parent and use the visibly
separate candidate commands:

```bash
install -d -m 0700 "$HOME/a1-component-lab"
make whatsapp-component-initialize \
  WHATSAPP_COMPONENT_INSTALL_ROOT="$HOME/a1-component-lab/whatsapp"
make whatsapp-component-install-candidate \
  WHATSAPP_COMPONENT_INSTALL_ROOT="$HOME/a1-component-lab/whatsapp" \
  WHATSAPP_COMPONENT_BUNDLE=/owner-only/inbox/a1-whatsapp-candidate.zip
make whatsapp-component-rollback-candidate \
  WHATSAPP_COMPONENT_INSTALL_ROOT="$HOME/a1-component-lab/whatsapp"
```

The component installer never writes credentials, installs customer identity,
starts or enables a service, changes Nginx, or clears activation holds. It
retains at most eight slots and refuses automatic pruning; archive/removal
requires a separate reviewed operator procedure.

## Required evidence

Create a private customer packet containing:

- exact Meta Business Portfolio, WhatsApp Business Account ID, business phone
  number ID, approved display number, app ID, and Graph API version;
- approved WhatsApp Business registration evidence;
- sender allowlist mapping each `wa_id` to one existing A1 actor, company, role,
  and locale;
- privacy notice, lawful purpose, retention period from 1 through 30 days,
  deletion owner, and incident contact;
- native-Linux service, TLS, reverse-proxy UID, Unix-socket permissions, backup,
  restore, and outbound-egress evidence;
- exact signed A1 release tuple, exact signed WhatsApp component archive, and
  owner activation decision.

Each activation packet is an owner-only mode-`0700` directory containing only
the exact canonical mode-`0600` JSON receipts for its scope. Every receipt binds
the customer profile, WABA, phone ID, registry and contract hashes, signed A1
release tuple, retention, peer UID, gateway socket when applicable, a distinct
source-artifact hash, and a validity window no longer than 31 days. Production
uses eleven receipts; registration uses four. An extra file, reused source
hash, stale receipt, or mismatched deployment fact rejects the whole packet.

The owner's signature may satisfy `registration_window_authorization` or
`owner_activation`. It does not satisfy Meta registration, TLS, secret store,
Linux runtime, egress, privacy, sender, sidecar, component, or backup evidence.

The access token, app secret, and verification token are secrets. Record only
their custody and non-secret hashes in evidence. Never paste their values into
Odoo, Git, shell history, an issue, a message, or an activation receipt.

## Two-stage activation

### 1. Registration only

1. Install the bridge under `/opt/a1-suite/whatsapp` and create the dedicated
   `a1-whatsapp` service account.
2. Put the exact customer registry in
   `/etc/a1-suite/whatsapp/identity-registry.json`; set owner/root ownership and
   mode `0600` or root-owned group-readable `0640`.
3. Put the random verification token in a separate mode-`0600`/`0640` file.
4. Prepare the four registration evidence receipts: registration-window owner
   authorization, TLS reverse proxy, numeric reverse-proxy peer, and private
   verification-token store.
5. Issue the schema-v2 registration receipt. It binds the exact signed A1
   release and expires within 31 days. Run `scripts/whatsapp_activation.py
   validate --scope registration ...`.
6. Start `a1-suite-whatsapp-registration.service` manually and load the
   reviewed TLS Nginx virtual host.
7. Enter the HTTPS callback ending in `/whatsapp/webhook` and the verification
   token in Meta. The service answers only the GET challenge; POST returns 503.
8. Stop the registration unit after Meta confirms the callback.

### 2. Production message receipt

1. Complete all eleven production evidence items listed in
   `data/governance/whatsapp_cloud_api_contract_v1.json`.
2. Store the Meta app secret and access token in separate private files. Use a
   dedicated least-privilege system-user access token and the minimum WhatsApp
   permissions required by the reviewed Meta application.
3. Retain the exact signed component archive used for installation in the
   protected component-release store. Issue a new production receipt with
   status `APPROVED_WHATSAPP_PRODUCTION`; issuance semantically validates both
   the signed A1 tuple and signed component archive. A registration receipt
   cannot start the webhook receiver or worker.
4. Run `make whatsapp-linux-validate`, then run
   `scripts/whatsapp_activation.py validate --scope production ...` and the
   customer-site native-Linux acceptance suite.
5. Restrict outbound HTTPS at the host firewall or approved egress proxy to the
   reviewed Meta Graph API route. The webhook service itself remains
   `IPAddressDeny=any` and AF_UNIX-only.
6. Grant the reviewed Nginx worker account access to the `a1-whatsapp` runtime
   group (or an equivalent explicit ACL), restart Nginx, and verify that only
   that worker UID can connect to `/run/a1-suite-whatsapp/webhook.sock`. Bind
   the same numeric UID in the signed activation receipt.
7. The systemd `ExecStartPre` must report the value-free production preflight;
   it rejects direct enablement booleans and revalidates the signed A1 release,
   signed component archive, evidence directory, secrets, and runtime facts
   without contacting Meta. Start `a1-suite-whatsapp-webhook.service`, send one allowlisted test message,
   then invoke `a1-suite-whatsapp-worker.service` once manually.
8. Verify the immutable receipt, model-off A1 Agent result, outbound message,
   delivery status, retention purge, restart recovery, and backup/restore.
9. Only then install the worker timer as an explicit customer activation step.

## Sender registry

The registry schema is illustrated by
`services/a1_whatsapp_bridge/identity-registry.example.json`. The tracked
example is disabled and contains no customer identity. Production rules:

- one `wa_id` may appear exactly once;
- `actor_id` and `company_id` must already exist and belong together in A1;
- `owner` is granted only after owner review; all others are `viewer`;
- removing, disabling, or changing any sender requires a newly signed activation
  because the activation binds the complete registry hash;
- a service restart is required after a reviewed registry replacement.

## Operations and incidents

- `status` prints table counts plus value-free secure-delete, DELETE-journal,
  no-sidecar, and no-raw-body booleans; it emits no sender, prompt, response,
  token, or provider message ID.
- The exact webhook body is held in process memory only long enough to verify
  its HMAC and normalize it. Nginx request buffering is disabled and its maximum
  in-memory body buffer equals the accepted request maximum. The bridge stores
  only the raw-body SHA-256, byte count, normalized counts, registry SHA-256,
  and `raw_body_retained=false`.
- Signed but wrong-scope, unsupported, or unregistered messages preserve only
  hashed sender and message identifiers plus bounded reason/type tokens.
  Bad-signature and malformed bodies create no inbox or quarantine record.
- The inbox forbids WAL, uses SQLite `secure_delete=ON` with DELETE journaling,
  and refuses to complete a privacy check while `-wal`, `-shm`, or `-journal`
  sidecars exist. An upgraded legacy raw-body table is securely deleted,
  dropped, and followed by `VACUUM` before the bridge opens.
- A successful purge guarantees logical overwrite in the SQLite main database
  after its DELETE-mode transaction commits. It does not make prior blocks
  unrecoverable from APFS/copy-on-write storage, SSD wear-leveling, snapshots,
  backups, swap, hibernation, or other host-level captures. Customer backup,
  snapshot, and media-retirement policies must enforce those separate scopes.
- A 429 response is retried with bounded delay, at most five times, without
  replanning the A1 Agent answer.
- `delivery_unknown` is a stop state. Reconcile in Meta before an owner chooses
  whether a new, separately audited message is appropriate.
- A conflicting replay, changed registry, invalid signature, wrong WABA/phone,
  wrong Unix peer, expired receipt, unavailable retained normalized payload, or
  model-backed response fails closed.
- Rotate a compromised token in Meta first, stop both bridge units, replace the
  private secret file, review audit hashes and delivery state, issue new
  activation evidence when bound facts changed, and then repeat production UAT.

## Provider references

- Meta send-message contract:
  <https://developers.facebook.com/docs/whatsapp/cloud-api/guides/send-messages>
- Meta webhook components:
  <https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks/components>
- Meta sample repository used only to verify public protocol names (no source
  copied): <https://github.com/fbsamples/whatsapp-api-examples>
