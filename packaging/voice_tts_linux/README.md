# A1 Armenian-First Voice TTS Profile

This directory locks the TTS selection and its example local runtime manifest.
Both JSON files have adjacent SHA-256 files, and runtime loading rejects any
drift, duplicate key, unapproved candidate, provider mismatch, or language
substitution.

## Current decision

- **Managed quality primary for evaluation:** Azure Speech with
  `hy-AM-AnahitNeural` and `hy-AM-HaykNeural`. Microsoft lists both Armenian
  voices, but current public neural-container tags do not establish an Armenian
  image, so this is a customer-opt-in managed route rather than a sovereign
  local default.
- **Managed comparison:** Eleven v3 supports Armenian, but commercial output
  requires a paid plan and sensitive use requires an approved retention model;
  zero retention is an Enterprise capability.
- **Sovereign candidates:** AVoice remains first for quality research. The exact
  Piper v3 model is now runnable and hash locked for listening-packet creation;
  SpeechT5 candidates remain comparisons. **A1Voice** (`a1voice-armenian-evaluation`)
  now has a real in-process provider wired into the runtime (zero-shot cloning,
  backed by the `k2-fsa/OmniVoice` CC-BY-NC-4.0 weights via the Apache-2.0
  `omnivoice` loader — see `THIRD_PARTY_NOTICES.md`). It is evaluation-only: no
  reference voice is digest-locked yet, the engine is not a hard runtime
  dependency, and commercial use is gated on a separate grant from the model
  authors. None is production eligible.

The example manifest routes only Armenian. Russian, Arabic, and English are not
silently mapped to it. A customer can add those languages only through their
own exact, certified routes.

## Linux development evidence

The exact Piper candidate and Python dependency graph are bound by
`runtime-lock.json`. The repeatable certifier builds and synthesizes on both
Linux architectures with runtime networking disabled, a read-only root,
dropped capabilities, no-new-privileges, a read-only voice mount, and UID
65534:

```bash
make voice-tts-linux-certify \
  VOICE_TTS_MODEL_DIR=/secure/exact-piper-v3 \
  VOICE_TTS_RUNTIME_RECEIPT=/secure/new-tts-linux-receipt.json
```

The generic 2026-07-21 development matrix passed `linux/amd64` and
`linux/arm64`; its hash is recorded in `release/voice_tts_development.yml`.
That receipt proves only exact runtime/model-load synthesis with synthetic
text. It sets both `quality_certified` and `production_enabled` to false.

## Promotion gate

Natural Eastern Armenian blind listening, at least 98% finance pronunciation,
zero critical number errors, p95 first audio within three seconds, exact local
Linux proof or managed-provider failure evidence, commercial and privacy
rights, signed customer activation, and an exact successor tuple are all
mandatory. The local dual-architecture runtime gate now passes; native quality,
real streaming first-audio, rights, and activation do not. Automated metrics
and owner blanket approval cannot substitute for actual listening or provider
evidence.

### A1Voice remaining gates (owner / infrastructure actions)

The A1Voice provider is wired and unit-tested, but the following are still open
and cannot be produced by code review alone:

1. **Commercial rights** — obtain a commercial grant from the `k2-fsa/OmniVoice`
   authors (as was done for Boson/Higgs). Until on file, the candidate keeps the
   `commercial_redistribution_or_provider_rights_evidence_missing` blocker.
2. **Reference-voice lock** — enroll the production voice, then populate the
   candidate's `artifacts` with the clip's exact SHA-256 so a route can pass
   `runtime_voice_artifact_not_approved`.
3. **Hard runtime + Linux cert** — promote the `omnivoice`/`torch` evaluation
   extra into the certified runtime and re-run `make voice-tts-linux-certify`
   for `linux/amd64` and `linux/arm64` (torch materially enlarges the dependency
   closure — a deliberate, separate certification, not a metadata edit).
4. **Native quality + finance-pronunciation + streaming latency** — run the
   blind listening packet and the number/name pronunciation and first-audio
   gates on real A1Voice output.
5. **Signed activation** — the exact successor tuple and customer activation,
   after 1–4. Only then may `production_eligible`/`customer_production_enabled`
   move off `false`.
