# Legal source rights evidence

This runbook captures dated, source-specific terms and `robots.txt` evidence
for the A1 Community Copilot. It is an evidence and change-detection control,
not legal advice and not a production-content license.

## Boundaries

- Only the four hosts in
  `data/governance/legal_source_rights_capture_v1.json` are reachable.
- Fetches are direct HTTPS with public-IP pinning, TLS hostname validation,
  bounded redirects, bounded bodies, fixed media types, and no credentials.
- Raw terms and robots responses are immutable mode-0600 files below
  `private/legal_source_rights/`; they never enter Git, a model, or the runtime
  corpus.
- The tracked evidence manifest contains URLs, HTTP/TLS metadata, hashes,
  byte counts, crawl signals, and conservative rights dispositions only.
- An absent or allow-all robots file is a crawl observation, never a copyright
  or redistribution license.

## Capture

Run from the repository root:

```bash
python3 scripts/capture_legal_source_rights.py
```

To keep the private capture in another owner-only store:

```bash
python3 scripts/capture_legal_source_rights.py \
  --output-root /owner-only/path/legal_source_rights \
  --public-manifest data/governance/legal_source_rights_evidence_v1.json
```

The capture is atomic. A successful run writes an immutable private bundle,
then publishes the value-free public manifest. A network, TLS, redirect,
status, size, media-type, or schema failure publishes nothing.

## Verification

```bash
python3 scripts/capture_legal_source_rights.py \
  --verify private/legal_source_rights/c4/<capture-id>
make copilot-source-validate
```

Verification re-hashes every private response, validates owner-only modes,
recomputes the capture identity, and requires the public manifest to be an
exact derivation of the private receipt. CI verifies the public side without
requiring private page bodies.

## Current disposition

The 2026-07-19 evidence records:

| Source | Terms evidence | Robots signal | Production corpus rights |
|---|---|---|---|
| ARLIS | Private hash-bound capture | No root file observed | HOLD: copyright notice, no sold-corpus reuse license |
| SRC / Petekamutner | Private hash-bound capture | Allow-all observed | HOLD: copyright notice, no sold-corpus reuse license |
| DataLex | Private hash-bound capture | No root file observed | HOLD: metadata only; no reuse license located |
| Accountant.am | Private hash-bound capture | Allow-all observed | HOLD: metadata only; no reuse license located |

The capture closes the missing evidence placeholder. It does not close the
commercial-rights gate. Production content requires source-specific written
permission or a documented legal basis accepted through a separately signed
promotion tuple.
