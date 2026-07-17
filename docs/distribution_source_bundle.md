# A1 Suite source distribution

The distribution builder creates a deterministic ZIP rooted at
`a1-suite-<version>-source/`. It is the release boundary for A1 source, the
materialized exact-pinned OCA modules, translation overlays, build/install
scripts, vendored Python source archives, CycloneDX SBOM, license inventory,
corresponding-source notice, payload manifest, and SHA-256 checksums.

It never includes `private/`, `secrets/`, `.env`, the local Armsoft database
folder, Git/agent state, `node_modules`, database/filestore directories,
translation scratch trees, caches, filled runtime-evidence intake forms, or
symlinks. Archive validation rejects path traversal, duplicate members,
symlinks, special files, undeclared payloads, checksum drift, product-identity
drift, and oversized archives.

## Candidate build

Open gates are allowed only with the explicit `--candidate` switch. They are
embedded in `distribution/DISTRIBUTION_MANIFEST.json`, and the resulting
archive cannot pass production validation.

```bash
python3 scripts/build_distribution_bundle.py \
  --root . \
  --output /tmp/a1-suite-1.0.0-source-candidate.zip \
  --candidate
python3 scripts/validate_distribution_bundle.py \
  /tmp/a1-suite-1.0.0-source-candidate.zip
```

## Production build

Omit `--candidate`. The builder fails before publication if any production
hold is open. The final archive must then pass the stricter validator:

```bash
python3 scripts/build_distribution_bundle.py \
  --root . \
  --output /secure-release/a1-suite-1.0.0-source.zip
python3 scripts/validate_distribution_bundle.py \
  /secure-release/a1-suite-1.0.0-source.zip \
  --require-production-ready
```

Production requires a clean source tree, approved product identity, exact
Python/Node/OCA/image pins, package lock integrity and license metadata, zero
pending Armenian H2 decisions, an exact Odoo Community source lock tied to the
runtime image, and a signed A1 release tuple. The builder does not reinterpret
an open gate as a warning.

## Exact Odoo corresponding source

The runtime lock resolves to official image tag `19.0-20260630` and OCI index
digest `sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5`.
Its OCI platform annotations select official Docker recipe commit
`6f3febcf4fc91b069d707b7b1bf93c77b019d0aa`. That recipe verifies Debian
package `odoo_19.0.20260630_all.deb`; Odoo's matching `.changes` metadata binds
the binary package to `odoo_19.0.20260630.tar.xz`, and the source archive's
`odoo/release.py` identifies Community commit
`a893a307689d17f4d0a59d96b566e1dcdf17707f`.

The 228 MB archive is deliberately excluded from ordinary Git storage. Fetch
or check the immutable local cache, then validate the complete offline chain:

```bash
make odoo-source-fetch
make odoo-source-check
make odoo-source-validate
```

The final distribution includes the archive itself, not only its URL. A
missing archive, altered byte, package mismatch, image drift, missing platform,
unapproved repository, or source-commit mismatch fails validation.

Odoo documents Community 19 as LGPLv3 software in its
[official license documentation](https://www.odoo.com/documentation/19.0/legal/licenses.html).
OCA AGPL components are delivered with their materialized source; the
[GNU AGPLv3 text](https://www.gnu.org/licenses/agpl-3.0.html.en) defines the
corresponding-source obligations that the final delivery process must satisfy.
