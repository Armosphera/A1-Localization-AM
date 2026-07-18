# A1 Copilot Native-Linux Certification

This value-free harness certifies the exact model-off A1 Copilot gateway on
`linux/amd64` and `linux/arm64`. It builds from a minimal context containing
only the runtime service tree and lock, then executes without a network,
provider configuration, customer data, model, corpus, or external channel.

The matrix proves launcher compatibility and model-off authorization behavior.
It does not sign a provider tuple, approve an Armenian legal corpus, complete
H2 review, or enable customer production use.

```sh
make copilot-linux-validate
install -d -m 0700 /tmp/a1-copilot-linux-evidence
make copilot-linux-certify \
  COPILOT_LINUX_EVIDENCE=/tmp/a1-copilot-linux-evidence/matrix-receipt.json
```

The output must be a new absolute path in an owner-only directory. It is
written as canonical mode-0600 JSON.
