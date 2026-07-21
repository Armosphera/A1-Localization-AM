# Detached Promotion Attestation

The signed successor tuple proves the exact source identity and owner review boundary. It intentionally cannot prove a
post-build archive hash or restore result: embedding either value inside the archive would make the archive hash depend
on itself.

A1 Suite therefore publishes `release/a1-suite-promotion-attestation.json` as a detached Ed25519 sidecar. It is excluded
from the signed source manifest and source archive, but remains versioned as a generated release-status surface. The
attestation binds:

- the exact signed successor tuple and source manifest;
- two-byte-identical deterministic archive identity;
- clean default and optional install and clone-upgrade counts;
- the complete host, policy, secrets, translation, and pre-commit gates;
- the destructive exact-archive backup, volume-destruction, restore, and post-restore result;
- hashes of owner-only private engineering and restore receipts;
- every candidate and component hold, with `production_release_approved=false` and `promotion_ready=false`.

The public attestation contains no customer values, paths, credentials, protected benchmark cases, or private evidence.
It cannot activate a provider, connector, customer profile, model-backed service, or native Odoo accounting.

## Promotion Sequence

1. Commit the exact source change and issue the signed successor tuple from a clean worktree.
2. Run the complete host suite, default and optional Odoo install and clone-upgrade gates, and pre-commit.
3. Build the candidate archive twice and require byte-identical SHA-256 values.
4. Validate both archives and run destructive restore/rollback against one exact archive.
5. Create an owner-only, canonical final engineering receipt that binds those logs and the restore receipt.
6. Issue the detached attestation to an ignored owner-only path, validate it with all private inputs, then copy its exact
   bytes to `release/a1-suite-promotion-attestation.json` as mode `0644`.
7. Regenerate `docs/CURRENT_COMPLETION_AUDIT.md`, `PARITY.md`, `GATES.md`, and `docs/HANDOFF.md`.
8. Rebuild the archive. Because the detached attestation is excluded, its SHA-256 must remain byte-identical.

Example issuance:

```bash
python3 scripts/a1_promotion_attestation.py issue \
  --root . \
  --private-key private/release_keys/a1-suite-successor-ed25519-private.pem \
  --bundle /secure-release/a1-suite-candidate.zip \
  --rebuild-bundle /secure-release/a1-suite-candidate-rebuild.zip \
  --restore-receipt private/release_evidence/restore-rollback.json \
  --engineering-receipt private/release_evidence/final-engineering.json \
  --output private/release_evidence/promotion-attestation-candidate.json \
  --issued-at 2026-07-20T00:00:00Z \
  --expires-at 2027-07-20T00:00:00Z \
  --acknowledge-candidate-holds
```

Public validation requires no private inputs:

```bash
make promotion-attestation-validate
```

Release engineering should additionally revalidate the exact archive and owner-only evidence:

```bash
python3 scripts/a1_promotion_attestation.py validate \
  --root . \
  --bundle /secure-release/a1-suite-candidate.zip \
  --rebuild-bundle /secure-release/a1-suite-candidate-rebuild.zip \
  --restore-receipt private/release_evidence/restore-rollback.json \
  --engineering-receipt private/release_evidence/final-engineering.json
```

The detached attestation closes only the current candidate's clean install, clone-upgrade, archive, and synthetic
restore engineering gate. Actual deployed native-Linux site recovery and all customer/provider certifications remain
independent production requirements.
