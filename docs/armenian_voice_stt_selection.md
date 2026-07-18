# Armenian Voice STT Selection

Decision date: 2026-07-16

## Decision

A1 Suite uses the exact Armenian-specific
`Chillarmo/whisper-large-v3-turbo-armenian` snapshot as its primary local
speech-to-text model. Full multilingual Whisper large-v3 is the fallback.
Both run through the exact `whisper.cpp` 1.8.6 compatibility tuple recorded in
`packaging/voice_stt_linux/lock.json`.

The channel adapter is separately bound to the OpenClaw 2026.7.1
`tools.media` schema and the exact disabled template hash. Other OpenClaw
versions require a compatibility check and a new lock; they are never treated
as a guessed nearest version.

This is the strongest commercially deployable Armenian-specific fine-tune
found in the current survey, not a claim that its public benchmark is already
an A1 production certification. Its model card self-reports 15.31 percent WER
and 2.86 percent CER on the held-out Armenian Common Voice 20 test split. A1
must reproduce quality on consented business, accounting, agriculture, names,
numbers, and mixed-language audio before customer activation.

## Why This Pair

| Candidate | Decision | Reason |
| --- | --- | --- |
| Armenian large-v3-turbo fine-tune | Primary | Armenian-specific adaptation, Apache-2.0 declaration, exact source snapshot, smallest selected runtime artifact, and strongest disclosed Armenian metrics found in the survey. |
| Full multilingual Whisper large-v3 | Fallback | Mature multilingual coverage for Armenian, Russian, and English; MIT runtime/model distribution path; exact pre-converted artifact available. |
| Meta MMS Armenian adapter | Excluded | Non-commercial license is incompatible with a product sold to customers. |
| Armenian checkpoints without a clear license | Excluded | An unspecified or placeholder license cannot enter the commercial release graph. |
| General ASR models without Armenian in their declared language set | Excluded | No defensible Armenian support contract. |
| Desktop voice companions | Excluded | A1 requires a Linux on-prem release graph and one auditable local CLI. |

## Routing Contract

- Only an explicit `hy` hint tries the Armenian primary first.
- A primary process failure, timeout, invalid JSON, missing confidence,
  unsupported language/script, low confidence, or failed Armenian-letter ratio
  advances once to full Whisper large-v3.
- `auto`, `ru`, `ar`, and `en` route directly to full Whisper large-v3 because
  an Armenian-only checkpoint can force Armenian-looking output for speech in
  another language. Automatic language detection belongs to the multilingual
  fallback.
- The fallback is never an online provider. A1 remains functional with all
  language models and external networks disabled.

## Compatibility Finding

The converted Armenian F16 artifact loaded and transcribed with the exact
`whisper.cpp` 1.8.6 build. A locally available 1.9.1 CLI segfaulted on the same
artifact. A1 therefore treats engine, converter, model snapshots, and runtime
hashes as one indivisible release tuple. A newer runtime is not accepted merely
because its version is newer.

## Remaining Certification

Production remains fail-closed until all of these exist:

1. Native `linux/amd64` and `linux/arm64` binary/model-tuple evidence. Both
   exact tuples passed the non-promoting model-load candidate gate on
   2026-07-18; their value-free receipt hashes are bound in
   `release/voice_stt_development.yml`.
2. A versioned A1 Armenian business-audio corpus with consent and retention
   rules, including domain terms, names, dates, quantities, money, and mixed
   Armenian/Russian/English samples.
3. Reproducible WER, CER, numeric-accuracy, language-routing, silence,
   hallucination, latency, and memory results with acceptance thresholds.
4. An owner-controlled deployment approval and disabled-by-default OpenClaw
   profile promoted through the release process.

The checksummed public benchmark contract is
`data/governance/armenian_voice_stt_benchmark_v1.json`. It binds the exact
CC-BY-4.0 FLEURS `hy_am` development split for reproducible cross-domain
read-speech comparison. Passing it cannot replace the consented A1 business
corpus, native Linux matrix, or owner approval.

The dual-architecture result proves runtime compatibility only. The amd64
receipt was produced under QEMU and is explicitly not latency evidence. These
receipts do not override the current public benchmark HOLD, satisfy Armenian
business-language quality, or authorize a customer deployment.

## Continuous Tool Review

The local Codex automation `a1-armenian-ai-model-watch` runs every Monday at
10:00 Asia/Yerevan. It reviews current Armenian STT, TTS, LLM, embedding, OCR,
and translation-QA candidates from primary sources against exact licensing,
commercial redistribution, privacy, quality, and hardware evidence. It may
recommend a candidate but cannot download weights, alter locks, activate a
provider, or promote a release graph. Every adoption still requires a separate
checksummed tuple and the applicable A1 benchmark and review gates.

## Upstream References

- https://huggingface.co/Chillarmo/whisper-large-v3-turbo-armenian
- https://huggingface.co/ggerganov/whisper.cpp
- https://github.com/ggml-org/whisper.cpp/releases/tag/v1.8.6
- https://github.com/ggml-org/whisper.cpp/blob/master/models/README.md
- https://docs.openclaw.ai/nodes/audio
