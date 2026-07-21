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
  SpeechT5 candidates remain comparisons. None is production eligible.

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
