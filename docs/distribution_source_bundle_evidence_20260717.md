# Source distribution verification - 2026-07-17

## Result

The A1 Suite source-distribution builder and validator pass on the complete
current development tree. The generated archive is structurally complete and
reproducible, but deliberately marked **candidate-only**. It is not a signed
production release.

## Verified controls

- One canonical `a1-suite-1.0.0-source/` archive root.
- Deterministic member ordering, timestamps, permissions, compression,
  manifest, SBOM, license inventory, and SHA-256 checksum file.
- Byte-identical output across two consecutive builds from the same tree.
- Private stores, secrets, `.env`, the local Armsoft database directory,
  `node_modules`, Git/agent state, caches, filestore/database paths,
  translation scratch trees, and filled runtime-evidence forms are absent.
- Included symlinks, special files, duplicate members, path traversal,
  undeclared members, payload tampering, checksum drift, and source-tree output
  recursion are rejected.
- Python, Node, OCA, and container inputs are exact-pinned for the validated
  development graph. Both MCP services use checked-in package lockfiles and
  compile against the pinned MCP SDK.
- CycloneDX inventory contains 93 components and no `NOASSERTION` license
  records.
- The official Odoo OCI index, Docker recipe, Debian `.changes`/`.dsc`
  metadata, 228 MB native source archive, LGPL text, and embedded source commit
  form one offline-validated provenance chain. The exact Community source is
  commit `a893a307689d17f4d0a59d96b566e1dcdf17707f` and archive SHA-256
  `4433b4c804b23d54012d588e1b9298887f358bf728741027c05077a322676a35`.
- Full host suite: 358 tests passed.
- MCP suites: 21 Legal RAG tests and 22 Legacy ERP tests passed; both TypeScript
  builds passed.
- Repository smoke/policy/mock-E2E gate, product identity, production source
  pins, no-secrets scan, exact 127-module translation graph, and 31,489-entry
  translation roundtrip passed.

## Candidate artifact verification

- The Odoo source member is stored verbatim at 228,006,012 bytes and validates
  to SHA-256 `4433b4c804b23d54012d588e1b9298887f358bf728741027c05077a322676a35`.
- A second complete build with the same source epoch produced the identical
  archive SHA-256.
- The independent bundle validator reports `PASS_ODOO_CORRESPONDING_SOURCE`.
- A production-mode build failed before artifact creation because the three
  holds below remain open.
- The exact final candidate path, size, and SHA-256 are recorded in the
  out-of-tree Agent Vault report to avoid a self-referential archive hash.

## Open production holds

1. Armenian H2 review has 11,619 pending decisions.
2. The signed A1 release tuple is not yet present.
3. The shared development working tree is not clean.

The builder fails closed when invoked without `--candidate`, and no production
artifact is written while any of these holds remains open. No customer data,
banking credentials, or external banking system was accessed for this work.
