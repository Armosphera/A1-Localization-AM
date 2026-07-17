# Vendored runtime dependencies

This directory contains immutable third-party artifacts required by exact-pinned
OCA modules when the official Odoo Community image does not supply them.

`addons_oca/pins.yml` is the source of truth for artifact paths, SHA-256 hashes,
versions, licenses, source archives, and consuming modules. `make oca-check`
validates every byte before an Odoo install or upgrade.

Current artifacts:

- `openupgradelib` 3.13.5 wheel for OCA `queue_job`, with its AGPL-3 license and
  corresponding source archive.
- `python-barcode` 0.16.1 wheel for OCA `barcodes_generator_abstract`, with its
  MIT license and matching source archive.

The wheel is loaded through a read-only `PYTHONPATH` mount. No network package
installation occurs at runtime.
