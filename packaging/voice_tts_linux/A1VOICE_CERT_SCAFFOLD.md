# A1Voice Linux certification — scaffold (NOT yet certified)

This is a ready-to-run starting point for the A1Voice dual-arch Linux
certification (promotion gate 3). It fabricates **no** receipt: a real green
`linux/amd64` + `linux/arm64` run on a build host is required, and only that
receipt — plus the human listening packet — may move
`production_eligible`/`customer_production_enabled` off `false`.

## 1. Code that must be wired first (not a metadata edit)

`services/a1_voice_tts/a1_voice_tts/linux_certification.py` is currently
**hard-wired to the Piper route** — it pins `candidate_id: piper-gor-v3-evaluation`,
`provider: piper_local`, and reads deps from `services/a1_tts/requirements.lock`
(today just `piper-tts==1.5.0`). To certify A1Voice it must be extended to:

- select the `a1voice-armenian-evaluation` candidate and `a1voice_local` provider,
- load the reference-voice artifact (digest already locked:
  `voices/samvel.wav` → `2cb1e1d13990d0bddea7a5f9961315830399f6c34fd920965a447c9c192fb23f`),
- build against the A1Voice requirements below and record their real licenses in
  `runtime-lock.json`'s `dependency_licenses`.

This is a deliberate engineering change with real blast radius (torch enlarges
the closure and the arch matrix); do it as reviewed code, then regenerate the
lock via `write_lock()`.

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

## 3. Command (once §1 is wired)

```bash
make voice-tts-linux-certify \
  VOICE_TTS_MODEL_DIR=/secure/a1voice-omnivoice-c5fdb5cc \
  VOICE_TTS_RUNTIME_RECEIPT=/secure/a1voice-linux-receipt.json
```

Runs with runtime networking disabled, read-only root, dropped capabilities,
no-new-privileges, read-only voice mount, UID 65534, on both architectures.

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
