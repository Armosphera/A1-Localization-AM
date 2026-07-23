# A1Voice Linux certification — scaffold (NOT yet certified)

This is a ready-to-run starting point for the A1Voice dual-arch Linux
certification (promotion gate 3). It fabricates **no** receipt: a real green
`linux/amd64` + `linux/arm64` run on a build host is required, and only that
receipt — plus the human listening packet — may move
`production_eligible`/`customer_production_enabled` off `false`.

## 1. Governance + runner support (DONE — now route-profile aware)

`linux_certification.py` and the certification runner are no longer Piper-only:

- `ROUTE_PROFILES` registers both `piper-gor-v3-evaluation` and
  `a1voice-armenian-evaluation` (provider, dockerfile, requirements, manifest,
  dependency licenses, artifact identity). `expected_lock(root, candidate_id)`,
  `write_lock`, `load_lock`, and `validate_probe_receipt` are all profile-driven.
- `packaging/voice_tts_linux/voice-manifest.a1voice.example.json` routes the
  `a1voice_local` provider with the locked Samvel reference voice and validates
  through the real runtime loader.
- `services/a1_tts/a1voice.Dockerfile` builds the torch/omnivoice image and bakes
  that manifest as the container's default.
- `scripts/run_voice_tts_linux_certification.py certify` takes
  `--candidate a1voice-armenian-evaluation` and `--weights-dir`, verifies the
  Samvel voice digest, selects the A1Voice Dockerfile, and validates the receipt
  against the computed a1voice lock. Docker-mocked runner tests cover this path.

Piper stays the **live** lock; the a1voice profile is never the live lock and
certifies nothing until a real build produces a green receipt.

### Still infra-only before a real run

- Resolve `a1voice-requirements.in` → a hash-pinned `a1voice-requirements.lock`
  on the target host (both arches); switch the Dockerfile `RUN` and the a1voice
  profile `requirements` to it, and replace the profile `dependency_licenses`
  with the resolved transitive closure. Then regenerate any computed lock.
- Provision the OmniVoice weights (rev `c5fdb5cc`) into the `--weights-dir`
  mount under the commercial grant (loaded offline; the run has no network).

## 2. A1Voice runtime requirements (delta from the Piper image)

Pinned to match the A1 AI engine (`pyproject.toml` `a1voice` extra):

```
omnivoice>=0.2.1        # Apache-2.0 loader/runtime
torch==2.8.0            # BSD-3-Clause
torchaudio==2.8.0       # BSD-3-Clause
```

The model weights (`k2-fsa/OmniVoice`, revision
`c5fdb5ccb189668d56333f77ba2629f4cd7535f4`) are CC-BY-NC-4.0 and are provisioned
into the image/mount separately under the owner-attested commercial grant — not
pulled at build time over the network (cert runs network-disabled).

## 3. Command

The `make voice-tts-linux-certify` target certifies the live (Piper) route. For
A1Voice, invoke the runner directly with the candidate + weights mount (after
§ "Still infra-only" above is done on the build host):

```bash
PYTHONPATH=services/a1_voice_tts python3 scripts/run_voice_tts_linux_certification.py certify \
  --candidate a1voice-armenian-evaluation \
  --model-dir /secure/a1voice-voices \        # contains samvel.wav (locked digest)
  --weights-dir /secure/omnivoice-c5fdb5cc \  # HF snapshot, loaded offline
  --output /secure/a1voice-linux-receipt.json
```

Runs with runtime networking disabled, read-only root, dropped capabilities,
no-new-privileges, read-only voice + weights mounts, UID 65534, on both
architectures.

## 4. Promotion still requires (after a real green receipt)

- The dual-arch receipt hash recorded in `release/voice_tts_development.yml`.
- The native blind-listening packet scored ≥4.25 MOS with ≥98% finance/number
  pronunciation and zero critical number errors (see the packet in the agent
  vault outputs).
- A streaming path proven under the 3000 ms first-audio p95 (num_step≈11 hits
  ~2.0 s first-audio on Apple-Silicon dev hardware; Linux/CPU must be
  re-measured).
- Owner-signed exact successor tuple and customer activation.

Only when all of the above are real does the production flag flip — and the
flip must be its own reviewed change, never a side effect.
