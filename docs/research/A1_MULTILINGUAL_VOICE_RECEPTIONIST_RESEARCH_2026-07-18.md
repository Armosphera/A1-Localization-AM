# A1 Multilingual Voice Receptionist Research

**Research date:** 2026-07-18
**Languages:** Eastern Armenian (`hy-AM`), Russian (`ru`), English (`en`), Arabic (`ar`)
**Decision status:** architecture adopted; every production provider remains disabled.

## Executive decision

A1 should not depend on a single closed receptionist vendor. The production
shape is a provider-neutral, three-layer design:

1. **Media:** self-hosted LiveKit for WebRTC and optional SIP; Pipecat as the
   swappable streaming integration layer.
2. **Control:** A1-owned deterministic session, language, interruption,
   action-supervision, audit, and human-handoff logic.
3. **Speech/reasoning:** customer-selectable certified routes: sovereign local
   cascade or an explicitly approved managed provider.

The strongest unified low-latency four-language managed **benchmark
candidate** is Gemini Live native audio because its current official capability
page explicitly lists all four required languages and supports realtime audio,
interruption, and function calling. This is a capability-based shortlist, not
an A1 latency win: providers have not yet been measured on the same Armenian
corpus and network. Its current model is nevertheless a **Preview** release, so
it cannot be A1's production default. The sovereign local cascade remains the
product-default target and is also held until an Armenian TTS candidate passes
the native quality and Linux gates.

## Evidence and comparison

| Candidate | Current public evidence | A1 disposition |
|---|---|---|
| **A1 sovereign cascade** | Existing Armenian-tuned Whisper primary and multilingual large-v3 fallback are exact-lock candidates. Local Armenian TTS has no production-certified default. | Product-default target; development hold until TTS, latency, and Linux evidence pass. |
| **Gemini Live** | Google's [Live API capability guide](https://ai.google.dev/gemini-api/docs/live-api/capabilities) lists Armenian, Russian, English, and Arabic, native audio output, VAD/barge-in, transcripts, and tools. [Gemini 3.1 Flash Live](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-live-preview) is described as low-latency audio-to-audio but is Preview. | First managed native-audio benchmark candidate; never default while Preview or before A1 Armenian/privacy certification. |
| **ElevenLabs** | [Scribe v2](https://elevenlabs.io/docs/overview/capabilities/speech-to-text/) lists Armenian and reports it in the vendor's 5-10% WER band; [Eleven v3](https://help.elevenlabs.io/hc/en-us/articles/13313366263441-What-languages-do-you-support) lists all four languages. [Scribe Realtime](https://elevenlabs.io/docs/overview/models) reports about 150 ms partial transcription. | Strong managed cascade comparison. Requires A1 listening tests, exact retention/region terms, disclosure, and release lock. |
| **Azure Speech** | Microsoft's [language support matrix](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support) lists Armenian STT/TTS and Armenian neural voices, plus Russian, English, and Arabic. | Strong modular comparison candidate; A1 quality and first-audio tests still required. |
| **Newo** | Newo's [language configuration documentation](https://help.newo.ai/en/articles/13771897-configure-language-settings) lists Arabic, English, and Russian but does not list Armenian. Its [framework documentation](https://docs.newo.ai/docs/agent-framework-deep-dive) describes observer/supervisor patterns; its sound-to-sound and latency figures are vendor claims. | Useful architecture benchmark only. Not eligible as A1's four-language primary without official Armenian support and A1 certification. |
| **Deepgram** | Deepgram's [model/language matrix](https://developers.deepgram.com/docs/models-languages-overview/) does not list Armenian for Flux or Nova-3, and Aura TTS does not cover the required four-language set. | Optional component for a subset of languages only; not eligible as A1's primary. |
| **AVoice** | The [model card](https://huggingface.co/Hak5/AVoice-TTS) publishes an Armenian 0.6B checkpoint under GPL-2.0; the [runtime repository](https://github.com/Hakob-Harutyunyan/AVoice) supplies local API/Docker code but no production quality or latency benchmark. | Local evaluation candidate. Training-data rights, GPL/source bundle, native listening, and runtime evidence are open. |
| **SpeechT5 TTS_NB_2** | The [model card](https://huggingface.co/Edmon02/TTS_NB_2) identifies Armenian SpeechT5 training over Armenian public datasets under an MIT model license, without a production SLA. | Local evaluation candidate; no quality claim until A1 blind listening and business-corpus tests pass. |

## Transport research

[LiveKit](https://docs.livekit.io/intro/about/) provides an open-source,
self-hostable WebRTC server, agent SDKs, and telephony integration; its server
is Apache-2.0. Its [self-hosted SIP documentation](https://docs.livekit.io/transport/self-hosting/sip-server/)
covers the telephony path A1 needs. [Pipecat](https://github.com/pipecat-ai/pipecat)
is BSD-2-Clause and exposes provider-neutral media pipelines. Its
[SmallWebRTC transport](https://docs.pipecat.ai/api-reference/server/services/transport/small-webrtc)
supports local/self-hosted development, while its transport abstraction also
supports LiveKit and telephony.

The adopted split is deliberate: LiveKit owns production media transport;
Pipecat adapts streaming providers; A1 owns business policy. Replacing a speech
provider must not replace A1's permissions, idempotency, audit, or handoff
behavior.

## Newo ideas retained without copying

- Parallel observer for language, slots, risk, and conversation quality.
- Deterministic supervisor before commitments or tool requests.
- Human handoff with context digest and reason code.
- Barge-in, background-speaker handling, and post-call outcome evaluation.

These are product patterns, not Newo source code. A1 does not claim Newo's
proprietary NAF, sound-to-sound implementation, or vendor latency figures.

## Quality and latency gate

- Armenian is release-blocking: native Eastern Armenian listening mean at
  least `4.25/5` and business/finance pronunciation accuracy at least `98%`.
- Zero critical errors for money, dates, quantities, tax identifiers, names,
  and confirmations.
- Target p95 first audible response: `<= 1,500 ms`; barge-in cancellation:
  `<= 250 ms`.
- Test noisy office, vehicle, speakerphone, mixed-language, weak-network,
  interruption, transfer, timeout, and provider-failure cases.
- Vendor benchmarks are discovery evidence only. Only the A1 consented
  Armenian business corpus can promote a route.

## Privacy conclusion

No cloud route is enabled by selecting it in a form. Production requires an
exact tenant opt-in, provider/data-processing terms, region and retention
decision, caller AI/recording disclosure, secret-store evidence, bounded
payloads, and a signed release tuple. Raw audio retention defaults to off.
Models never receive unrestricted private ERP data and never execute Odoo
tools directly.
