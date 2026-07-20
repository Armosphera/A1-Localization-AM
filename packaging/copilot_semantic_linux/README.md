# ATE-2 semantic runtime candidate

This optional profile adds local ATE-2 semantic candidate retrieval to the A1
Copilot gateway. It is not part of the model-off base image and is not
production-certified.

The tracked model lock pins the exact public snapshot and direct runtime
versions. The 2.26 GB model snapshot must be materialized outside Git as
regular, non-writable files and verified before use. The two architecture
locks are generated from `requirements.direct.txt`; each binds the exact
Python 3.12 CPU-only PyTorch wheel for its Linux architecture.

Regenerate and verify the dependency locks with:

```bash
python3 scripts/lock_ate2_semantic_dependencies.py
python3 scripts/lock_ate2_semantic_dependencies.py --check
```

Materialize the exact public model snapshot outside Git with:

```bash
python3 scripts/fetch_ate2_model_snapshot.py \
  --destination "$PWD/private/models/ate2-large-49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe"
```

The fetch is resumable, accepts no alternate model identity, and atomically
publishes only the exact file set after size and SHA-256 verification.

Validate the Linux harness without loading the model:

```bash
make copilot-semantic-linux-validate
```

Run one exact-model platform into a new owner-only receipt:

```bash
ATE2_MODEL_DIR="$PWD/private/models/ate2-large-49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe" \
ATE2_LINUX_PLATFORM=linux/arm64 \
ATE2_LINUX_EVIDENCE="$PWD/private/release_evidence/ate2-linux-arm64.json" \
make copilot-semantic-linux-certify
```

The runtime has no network, runs as UID/GID `10001:10001`, uses a read-only
root filesystem, and receives only the exact snapshot as a read-only bind.
The 2026-07-20 candidate evidence passed natively on Linux arm64 and under
amd64 emulation. Emulation proves functional compatibility, not native amd64
performance or production-site readiness.

The provisional `0.60` cosine cutoff is based only on the exact synthetic
Armenian smoke corpus and remains a production hold. Latin-script Armenian is
conservatively normalized with the exact `transliterate==1.10.2` wheel before
ATE-2; the original request remains the audited user input. Both the cutoff and
normalizer must pass the full Armenian accounting/tax benchmark before semantic
mode can be promoted to production. The normalizer is selected under its
`LGPL-2.1-only` option and bound to source commit
`05b148d9181393bceceb3561dc6d3e0e90237ad6` and wheel SHA-256
`010a5021bf6021689c4fade0985f3f7b3db1f2f16a48a09a56797f171c08ed42`.

Install the systemd drop-in only for a certified semantic deployment. The base
gateway remains capped at 512 MB and continues to work with all models off.

Open gates:

- native Linux amd64 model-load, memory, latency, and failure evidence;
- full Armenian-script and transliterated accounting/tax retrieval benchmark;
- authority-adversarial, stale-source, conflict, bias, and refusal tests over
  the exact production corpus;
- signed provider tuple and customer policy.
