# Voice-to-Voice Integration — Codex Handoff v0.2

**Status:** owner-commissioned implementation handoff, 2026-07-18. Supersedes
the design in `VOICE_CONVERSATION_MODE_V0_1.md` where they differ. Target:
**minimum-latency spoken conversation with A1** in **Armenian, Russian,
Arabic, and English**, fully local by default. Owner GO already given for
this workstream; new UI strings fall under the 2026-07-18 blanket review
approval.

## 1. Research: how newo.ai does it (and what transfers)

Newo.ai (AI-receptionist vendor, $25M Series A 2026) reaches **sub-second**
voice loops with a "Gen3" stack whose defining property is **direct
sound-to-sound processing — no intermediate text stage**: the platform runs
on Google Vertex AI with Gemini 2.5 Flash as the reasoning engine, wrapped in
proprietary main-speaker isolation (suppresses TVs, kitchens, background
voices), intelligent interruption handling (barge-in), on-the-fly language
switching across 60+ languages, and parallel "supervisor" agents that verify
answers before they are spoken ("zero-hallucination" marketing framing).
Their latency is bought with a *hosted realtime speech-to-speech model*, not
a faster cascade.

Benchmarks of open cascaded pipelines (30+ stack combinations, 2026) give the
transferable engineering facts:

- With **streaming STT**, transcription latency becomes negligible; **LLM
  time-to-first-token plus TTS time-to-first-byte are 90%+ of the loop**.
- Human-comfortable turn gap is ~200 ms; beyond ~600–700 ms an agent reads
  as robotic. Best hosted cascades today: ~0.73 s first syllable, ~0.65–0.8 s
  steady-state (with KV-cache warm).
- LiveKit-style WebRTC orchestration keeps STT/LLM/TTS independently
  swappable.

**What transfers to A1:** streaming-first cascade, aggressive endpointing,
sentence-chunked TTS, barge-in, warm models, speaker isolation as a
pre-stage. **What does NOT transfer:** the hosted S2S engine itself — no
local sound-to-sound model speaks Armenian today (Moshi: en/fr; GLM-4-Voice,
Qwen-Omni: zh/en). A1 is on-prem by product identity, so v1 is a **local
low-latency cascade**; S2S stays a watch item, and hosted Gemini-Live-class
engines are explicitly a non-default, owner-opt-in mode only.

## 2. Language matrix (hy · ru · ar · en)

| Stage | hy | ru | ar | en | Engine decision |
|---|---|---|---|---|---|
| STT | **Chillarmo turbo (CT2, shipped)** | large-v3 | large-v3 | large-v3 | Both models live in the existing `stt` container; **router required** — the Armenian fine-tune force-outputs Armenian, so it must serve ONLY `hy` (verified in session: it Armenianizes English audio). `lang=hy` → turbo; anything else/auto → base large-v3 (already local, strong ru/ar/en). RAM ≈ 0.8 GB + 1.6 GB int8. |
| TTS | **MMS-TTS `hye`** | MMS `rus` | MMS `ara` | MMS `eng` | Meta MMS per-language models: small (~100–200 MB each), CPU-real-time, permissive license, consistent family across all four. **XTTS-v2** optional later for branded/cloned voice on ru/ar/en (no hy) — not v1. |
| LLM | armenian-cfo / qwen via local Ollama (exists) | same | same (verify ar quality; fallback qwen) | same | Streamed tokens; system prompt = channel policy v1.2.1. |
| Language pick | STT autodetect per utterance + sticky per session; user override in UI. TTS voice follows the ANSWER language. |

## 3. Target architecture

```
Browser/Telegram mic ──WebSocket duplex──> a1_voice_gateway (new service)
     ▲                                        │ VAD endpointing (silence 350–500 ms)
     │ barge-in: client detects speech        │ rolling-chunk STT stream → stt container
     │ during playback → cancel + new turn    │ (partials via LocalAgreement-2)
     │                                        │ final text → agent turn (policy v1.2.1,
 audio chunks (sentence-sized) <──────────────┤   FX/report/grounding routes unchanged)
                                              │ LLM stream → sentence splitter
                                              └─> tts container (per-lang MMS) → chunks
```

- **`a1_voice_gateway`** (new, `services/a1_voice_gateway/`): stdlib-first
  WebSocket server orchestrating the turn; owns endpointing, the STT/LLM/TTS
  streams, barge-in state, and the audit (digest-only, as channels).
- **`stt` container** (exists): add the dual-model router + a
  `/transcribe_stream` chunked mode (rolling 1–2 s windows, emit partials,
  finalize on endpoint). Keep the plain `/transcribe` for dictation.
- **`tts` container** (new, mirror of stt): `/speak?lang=hy` → wav/opus
  chunks, sentence-in/audio-out streaming; models in a `tts-models` volume
  seeded like STT (`seed_model.sh` pattern).
- **Client** (`a1_suite_voice` addon): push-to-talk v1 (hold shortcut/mic),
  Web Audio playback with cancel-on-speech, listening/speaking indicator
  (never a hidden hot mic), per-user enable toggle.
- **Telegram voice replies** (cheap win): the channels launcher already
  receives voice notes; wire voice-note → stt → governed route → tts →
  `sendVoice`. No new transport needed.

### Latency budget (local, Apple-class client hardware)

| Stage | Technique | p50 target |
|---|---|---|
| Endpoint detection | VAD, 350–500 ms silence window | 0.4 s |
| STT finalize | chunk already processed during speech; finalize last window only | 0.3–0.8 s |
| LLM first token | warm Ollama, short policy prompt, KV reuse per session | 0.3–0.8 s |
| TTS first audio | synthesize sentence 1 while LLM still streaming | 0.2–0.5 s |
| **First audio heard** | | **≤ 2.0 s p50 / ≤ 3.0 s p95** (v1 gate) |

Honest expectation-setting: newo's sub-second needs hosted S2S; a fully local
cascade at ≤2 s first-audio with barge-in FEELS conversational and is the
right v1 bar. Filler backchannel ("մի վայրկյան…") is allowed only when the
turn will exceed ~1.5 s, and never for governed numbers.

## 4. Build gates for codex (G1–G7, each fail-closed)

- **G1 — TTS sidecar**: `services/a1_tts` container (digest-pinned, unprivileged,
  in-memory, loopback/compose-net only) serving MMS hye/rus/ara/eng.
  *Gate:* `/speak` returns intelligible wav in all four; FAKE-mode host tests;
  image+volume pattern identical to stt.
- **G2 — STT router + streaming**: dual-model routing (hy→turbo, else large-v3),
  `/transcribe_stream` partials. *Gate:* hy AND ar/ru/en clips route correctly
  (the session-verified Armenianization bug cannot recur); partial-then-final
  ordering proven.
- **G3 — Gateway turn loop**: WS duplex, endpointing, ordered cancel-safe
  pipeline. *Gate:* scripted wav-in → wav-out conversation passes; barge-in
  cancels playback ≤ 250 ms; audit rows are digest-only.
- **G4 — Client PTT**: `a1_suite_voice` addon in the demo DB. *Gate:* spoken
  "որքա՞ն է դրամական մնացորդը" yields a SPOKEN governed `/report` answer with
  the audible source tag; provenance rules R1/R10 hold in audio.
- **G5 — Latency certification**: automated harness measures the budget table
  on the dev host. *Gate:* ≤2.0 s p50 / ≤3.0 s p95 first-audio across 20 mixed-
  language turns; numbers recorded as evidence, not claimed.
- **G6 — Telegram voice replies** via the launcher. *Gate:* voice note in →
  voice note out, all four languages, policy provenance retained.
- **G7 — Packaging**: tts service + volumes in compose and release media;
  fresh-host bring-up with no manual model step; H2 strings via blanket
  approval; runbook.

Sequencing: G1‖G2 → G3 → G4/G6 → G5 → G7. Reuse, don't rebuild: dictation
STT container, channel policy/prompt, launcher outbox, seed_model pattern.

## 5. Owner inputs still open

1. **GO to download TTS weights**: 4 × MMS models (~0.5–0.8 GB total) from
   Hugging Face (facebook/mms-tts-hye, -rus, -ara, -eng).
2. Arabic answer-quality check on the local LLM (if weak, answers in ar may
   route to qwen model — codex to benchmark, owner to accept voice).
3. Later, optional: branded voice via XTTS (ru/ar/en only) — separate GO.

## 6. Explicitly out of scope for v1

Telephony/SIP (newo's core channel) — A1 v1 is web + Telegram; hosted voice
APIs (Deepgram/ElevenLabs/Cartesia/Gemini Live) — benchmark references only,
excluded by the on-prem default; continuous always-listening mode — PTT and
per-utterance VAD only, visible indicator mandatory.
