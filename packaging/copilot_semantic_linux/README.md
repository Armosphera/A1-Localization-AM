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

The manual GitHub Actions workflow
`.github/workflows/ate2-native-amd64-certification.yml` is the reproducible
native-x86 lane. It first proves both `uname -m=x86_64` and Docker server
architecture `amd64`, materializes the exact public snapshot outside the Git
checkout, runs the offline/non-root harness, then independently revalidates the
receipt with `scripts/validate_ate2_linux_evidence.py`. Only the value-free
receipt, source-bound summary, and checksums are uploaded; model weights are
removed from the ephemeral runner and are never uploaded as evidence.

Revalidate a downloaded owner-controlled receipt with:

```bash
ATE2_LINUX_EVIDENCE=/absolute/path/native-amd64.json \
ATE2_LINUX_PLATFORM=linux/amd64 \
make copilot-semantic-linux-evidence-validate
```

Running the workflow does not itself remove a release hold. The validated
receipt must still be reviewed and bound into a newly signed successor tuple;
production corpus rights, exact corpus review, current-law review, expert
labels, customer policy, and provider activation remain independent gates.

The locked `0.60` cosine floor and deterministic
`a1-eastern-armenian-latin-v2` normalizer pass the frozen 51-case protected
accounting/tax development benchmark. Armenian held-out recall@5 is 0.9286;
transliterated recall@5 and MRR are 1.0. The project-native normalizer is
Eastern-Armenian-first, query-only, preserves bounded business identifiers, and
has no third-party runtime dependency. The original request remains the audited
user input. The query-free tracked result is
`data/governance/ate2_domain_benchmark_result_v1.json`; protected queries,
case-level labels, source bodies, and model weights remain outside Git.

Install the systemd drop-in only for a certified semantic deployment. The base
gateway remains capped at 512 MB and continues to work with all models off.

Open gates:

- native Linux amd64 model-load, memory, latency, and failure evidence;
- rights-cleared, current, independently reviewed production corpus and expert
  review of the frozen benchmark labels;
- authority-adversarial, stale-source, conflict, bias, and refusal tests over
  that exact production corpus;
- signed provider tuple and customer policy.
