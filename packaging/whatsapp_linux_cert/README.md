# A1 WhatsApp Native-Linux Certification

This value-free harness certifies the exact optional WhatsApp bridge and A1
Agent runtime trees on `linux/amd64` and `linux/arm64`. The image build uses an
exact digest-pinned Python base and hash-pinned binary dependencies. Each
runtime executes as UID/GID 10001 with no network, mounts, capabilities,
provider configuration, credential, customer activation, or customer data.
The lock also binds each installed dependency's SPDX expression and packaged
license-file names; the generated CycloneDX SBOM includes the transitive image
dependencies.

The runtime self-test verifies an ephemeral synthetic Ed25519 activation,
raw-body HMAC, strict WABA/phone/contact/sender admission, privacy-minimized
SQLite retention, hash-only raw-webhook receipts, DELETE-journal/no-WAL
enforcement, the real model-off A1 Agent planner, worker identity context, and
an injected no-network sender. No Meta endpoint is contacted.

```sh
make whatsapp-linux-validate
install -d -m 0700 /tmp/a1-whatsapp-linux-evidence
make whatsapp-linux-certify \
  WHATSAPP_LINUX_EVIDENCE=/tmp/a1-whatsapp-linux-evidence/matrix-receipt.json
```

The matrix is generic engineering evidence only. It does not satisfy the
customer-site Linux, WhatsApp Business registration, sender, privacy, egress,
credential, release-tuple, or owner-activation gates.
