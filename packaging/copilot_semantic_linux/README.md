# ATE-2 semantic runtime candidate

This optional profile adds local ATE-2 semantic candidate retrieval to the A1
Copilot gateway. It is not part of the model-off base image and is not
production-certified.

The tracked model lock pins the exact public snapshot and direct runtime
versions. The 2.26 GB model snapshot must be materialized outside Git as
regular, non-writable files and verified before use. `requirements.direct.txt`
is an input to the future per-architecture hashed dependency lock; it is not a
complete transitive production lock.

The locked `0.70` cosine cutoff is deliberately conservative for development.
It must be calibrated against the exact Armenian accounting/tax benchmark before
semantic mode can be promoted to production.

Install the systemd drop-in only for a certified semantic deployment. The base
gateway remains capped at 512 MB and continues to work with all models off.

Open gates:

- complete hashed dependency locks for Linux amd64 and arm64;
- exact model-load, peak-memory, latency, and failure evidence on both targets;
- full Armenian-script and transliterated accounting/tax retrieval benchmark;
- authority-adversarial, stale-source, conflict, bias, and refusal tests over
  the exact production corpus;
- signed provider tuple and customer policy.
