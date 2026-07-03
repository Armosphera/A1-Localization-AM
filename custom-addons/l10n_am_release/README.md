# Armenia Release Manifest & Project Health

`l10n_am_release` is a read-only coordination module for the Odoo Armenia project.

It creates release snapshots across the separate Armenia add-ons and records:

- installed custom module list;
- live Odoo module versions;
- manifest versions from the filesystem;
- source file counts and Python LOC;
- test counts;
- aligned, mismatched, and missing-filesystem module counts;
- account move, account, and tax deltas before/after the snapshot.

The module is intentionally non-accounting. It does not load charts, create accounts, create taxes, post journals, crawl sources, index content, call models, file tax returns, or submit e-invoices.

Use it after upstream Odoo updates and Armenia add-on upgrades to prove that custom modules are still installed, aligned with their manifests, present on disk, and covered by source/test inventory before moving to owner/accountant/legal approval gates.
