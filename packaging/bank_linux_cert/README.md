# A1 Bank Connector Native-Linux Certification

This provider-off harness certifies the exact read-only bank connector on
`linux/amd64` and `linux/arm64`. It builds from a minimal context containing
only connector runtime files and the certification lock. The container runs
without network access, provider configuration, credentials, customer data,
mounts, or exposed ports.

The matrix proves generic launcher and packaging compatibility. It does not
prove an Ameriabank contract, sandbox tie-out, IP allowlist, customer secret
store, customer reconciliation, or a signed provider tuple. Those activation
gates remain mandatory.

```sh
make bank-linux-validate
install -d -m 0700 /tmp/a1-bank-linux-evidence
make bank-linux-certify \
  BANK_LINUX_EVIDENCE=/tmp/a1-bank-linux-evidence/matrix-receipt.json
```

The output must be a new absolute path in an owner-only directory. It is
written as canonical mode-0600 JSON.
