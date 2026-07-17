# Armsoft Connector Native-Linux Certification

This optional harness certifies the value-free connector runtime on the two
supported on-premise sidecar architectures, `linux/amd64` and `linux/arm64`.
It is not a customer production approval and it never connects to SQL Server.

The official Python 3.12.11 Bookworm base is pinned by multi-architecture
digest and was published in September 2025. The image installs exact Debian
`unixODBC` and FreeTDS ODBC packages. The platform wheels for `cffi`,
`cryptography`, `pycparser`, and `pyodbc` are exact-version and SHA-256 locked;
pip runs with `--require-hashes`. FreeTDS keeps the redistributable engineering image open-source; a
customer deployment may use Microsoft ODBC Driver 18 only after separate
license acceptance and exact-driver certification.

The runner first builds a minimal temporary context containing only the locked
connector runtime and certification files, so repository `private/`, source
backups, credentials, and unrelated files are never sent to the Docker daemon.
It verifies the official image index against both locked platform manifests,
then creates each container with no network, read-only root filesystem,
all capabilities dropped, no-new-privileges, a numeric non-root user, bounded
PIDs/memory/CPU, and a no-exec temporary filesystem. It captures only version,
hash, architecture, and boolean control evidence.

```sh
make armsoft-linux-validate
install -d -m 0700 /tmp/a1-armsoft-linux-evidence
make armsoft-linux-certify \
  ARMSOFT_LINUX_EVIDENCE=/tmp/a1-armsoft-linux-evidence/matrix-receipt.json
```

The receipt is written as a new owner-only mode-0600 canonical JSON file. It
remains `production_customer_certified: false`; the customer-specific signed
activation process hashes separately approved evidence for the exact customer
profile, selected driver, SQL principal, schema, and release tuple. A FreeTDS
matrix receipt must not be relabelled as Microsoft ODBC Driver 18 evidence.
