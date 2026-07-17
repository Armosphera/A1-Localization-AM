# Product Identity

The approved public identity is **A1 Suite, built on Odoo Community 19**.

`A1 Suite` is the product name. `Odoo Community 19` identifies the upstream
open-source platform; it is not part of an A1-owned mark and does not imply
Odoo S.A. sponsorship, endorsement, partnership, or Enterprise licensing.

## Rules

- Use `A1 Suite` in compact product UI where attribution is not required.
- Use `A1 Suite, built on Odoo Community 19` in README, packaging, release,
  service, legal, and first-use attribution surfaces.
- Keep Odoo's upstream copyright, license, and technical notices intact.
- Do not use the labels recorded as prohibited in
  `data/governance/product_identity.json`.
- Do not use `Odoo Enterprise` components or imply Enterprise feature origin.
- Historical pre-clearance artifacts listed by exact path and SHA-256 in the
  identity policy remain unchanged for provenance. They are not current release
  inputs and must not be redistributed as current A1 Suite identity evidence.

Run `make product-identity` before packaging. The same validator runs in the
default test gate and fails on a new prohibited label, a modified historical
exception, or a missing canonical attribution surface.
