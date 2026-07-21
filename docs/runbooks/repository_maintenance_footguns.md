# Repository maintenance footguns

Short operator note. Every item below was reproduced on a clean checkout of the
successor branch. None of it changes a gate; it prevents a maintainer from
turning a green gate red by running a command that looks routine.

## 1. Do not run `make package` on a development checkout

`make package` rewrites `RELEASE_MANIFEST.json` in place. That file is bound by
SHA-256 as an immutable historical artifact in
`data/governance/product_identity.json`, so regenerating it fails
`make product-identity` and `tests/test_product_identity.py`, and destroys the
v1.0.0 baseline binding until the file is restored from git.

- Regenerate the manifest only from the tagged commit it belongs to, as
  `AGENTS.md` requires, and never commit the result onto a development branch.
- Recovery: `git checkout -- RELEASE_MANIFEST.json`.
- The manifest is excluded from release bundles (`scripts/release_files.py`),
  so working-tree drift against its recorded hashes is expected and is not a
  gate failure.

## 2. Do not regenerate the audit surfaces without the git-ignored release inputs

`make completion-audit` / `scripts/generate_current_completion_audit.py`
rewrites `GATES.md`, `PARITY.md`, `docs/CURRENT_COMPLETION_AUDIT.md`, and
`docs/HANDOFF.md` from measured state. Measured state includes the release
tuple and promotion attestation, which validate against sources that are **not
in git**: the OCA working copies under `addons_oca/` and the Odoo
corresponding-source tarball under `vendor/source/`.

In a fresh clone or a swarm worktree those inputs are absent, so the generator
downgrades the release tuple, install/upgrade/restore, and successor rows to
`HOLD / STALE` and writes that false regression into the signed-candidate
surfaces.

- Fetch the OCA sources and the corresponding-source tarball first, then
  regenerate; or do not regenerate at all from that checkout.
- `tests/test_current_completion_audit.py::test_generated_completion_surfaces_are_in_sync`
  failing in a checkout that lacks those inputs is an environment symptom, not
  drift. The same applies to `tests/test_a1_release_tuple.py`,
  `tests/test_a1_promotion_attestation.py`, `tests/test_oca_module_policy.py`,
  `tests/test_oca_sign_candidate_audit.py`, and
  `tests/test_v07_supply_chain.py`.
- Recovery: `git checkout -- GATES.md PARITY.md docs/CURRENT_COMPLETION_AUDIT.md docs/HANDOFF.md`.

## 3. Every Markdown file in the tree is scanned for the product name

`scripts/validate_product_identity.py` scans the whole working tree, not just
tracked files, and fails closed on any prohibited label form of the product
name listed in `data/governance/product_identity.json`. An untracked planning,
handoff, or status note using an older label form is enough to fail
`make product-identity`.

- Use the approved public attribution string from
  `data/governance/product_identity.json` in any note that names the product.
- Check before committing agent or orchestration artifacts into the repository:
  `python3 scripts/validate_product_identity.py --root .`

## 4. The development Docker stack is not a deployment profile

`docker-compose.yml` plus `packaging/odoo/odoo.conf` ship a placeholder master
password and leave the Odoo database manager listable. The stack therefore
publishes on `127.0.0.1` by default; `A1_DEV_BIND_ADDRESS` exists only for
disposable, isolated networks. Production uses
`packaging/onprem/docker-compose.onprem.yml`, which renders its configuration
from Docker secrets and sets `list_db = False`.

`tests/test_dev_stack_runtime_config.py` pins these invariants, including the
requirement that the PostgreSQL bootstrap database stays outside the `dbfilter`
namespace while the Odoo database named in `.env.example` stays inside it.
