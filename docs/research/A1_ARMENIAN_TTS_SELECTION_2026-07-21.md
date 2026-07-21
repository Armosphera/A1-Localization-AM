# A1 Armenian TTS selection research

**Checked:** 2026-07-21
**Decision:** implement a governed three-route evaluation plane; keep every
production default empty until exact native listening and customer evidence
passes.

## Primary-source findings

Microsoft's current [Speech language and voice matrix](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support)
lists Armenian `hy-AM` and the female `hy-AM-AnahitNeural` and male
`hy-AM-HaykNeural` voices. The official
[TTS REST contract](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-text-to-speech)
supports SSML, fixed regional HTTPS endpoints, streaming/non-streaming output,
and WAV-compatible PCM formats. This is the clearest locale-specific managed
Armenian candidate.

Azure also documents a neural TTS container and disconnected-container
licensing. However, an exact query of Microsoft's official
[MCR tag registry](https://mcr.microsoft.com/v2/azure-cognitive-services/speechservices/neural-text-to-speech/tags/list)
on the check date returned no tag containing `hy-am`. That registry result is
an A1 inference, not a Microsoft statement that Armenian containers can never
exist. A1 therefore treats Azure Armenian as managed evaluation and does not
claim it as an available sovereign container.

ElevenLabs' current [model matrix](https://elevenlabs.io/docs/overview/models)
lists Armenian in Eleven v3's 70-plus languages. Its
[TTS documentation](https://elevenlabs.io/docs/overview/capabilities/text-to-speech)
states that commercial output rights require a paid subscription. Its
[Zero Retention documentation](https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode)
says TTS text/audio can avoid persistent request logging with
`enable_logging=false`, but that capability is available to selected Enterprise
customers. Eleven v3 is therefore a strong quality comparator, not a default
for sensitive customer data or guaranteed low-latency Armenian dialogue.

The local evidence remains materially weaker:

- [Hak5/AVoice-TTS](https://huggingface.co/Hak5/AVoice-TTS) is a newer Armenian
  0.6B-parameter GPL-2.0 checkpoint with a published runtime, but its model card
  does not document training-data rights sufficiently for a sellable default.
- [davit312/piper-TTS-Armenian](https://huggingface.co/davit312/piper-TTS-Armenian/tree/main)
  exposes a GPL-2.0 v3 ONNX voice. The official Hub API identifies snapshot
  `9d44033fd58c903a3d21f6b3da7dc0a6b6e1df9f`; the v3 model LFS SHA-256 is
  `1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c`.
  Its sparse card does not prove naturalness or complete data lineage.
- `Edmon02/TTS_NB_2` and the Armenian SpeechT5 checkpoint are MIT model-card
  candidates, but still require exact speaker/runtime locks and A1 listening.
- [piper-tts 1.5.0](https://pypi.org/project/piper-tts/1.5.0/) provides current
  macOS/Linux x86-64 and arm64 wheels under GPL-3.0-or-later, enabling a
  reproducible local evaluation harness with corresponding-source obligations.

## Adopted architecture

1. **Azure Armenian neural evaluation first.** Use only a fixed approved
   endpoint, Anahit/Hayk allowlist, mode-0600 key file, synthetic text, bounded
   response, and no redirect. Production needs the customer's subscription,
   region/privacy terms, live failure/latency evidence, and signed activation.
2. **Eleven v3 managed comparison.** Force `eleven_v3`, Armenian language code,
   PCM output, and `enable_logging=false`. Production additionally needs a paid
   commercial plan, approved voice identity/rights, and Enterprise zero
   retention or an explicitly accepted retention contract.
3. **Sovereign evaluation.** Keep AVoice as the first local quality research
   candidate. Use exact Piper v3 now as the lightweight reproducible packet
   generator, never as an automatic fallback or production-quality claim.

All routes pass through the same deterministic Armenian finance normalizer and
native-listening packet. The full pipeline remains usable with all managed
providers disabled. Missing Armenian speech returns an explicit error; it never
speaks Armenian text with an English, Russian, or Arabic voice.

## Implemented evidence

- The exact Piper v3 artifact produced a 12-case A1-authored Eastern Armenian
  business listening packet, SHA-256
  `c5eb67ee62163ba44f2cf598aaf29e9a814721d769da68a086810958cf85c84a`.
- Local full-response synthesis measured 57-758 ms with a 208 ms p95 after
  the first load. This is not streaming first-audio evidence.
- The exact runtime passed hardened model-load synthesis on Linux amd64 and
  arm64. The matrix receipt SHA-256 is
  `67c484090ff001b221834cc892eb34cd5906faf560b9e75f0f33d002aed91dd4`.
- An informational round trip through the local Armenian STT service recovered
  most sentence intent but distorted several names, word boundaries, and
  numbers. It is not promotion evidence and reinforces the native-listening
  hold.

The local candidate is therefore a reproducible sovereign fallback and test
vehicle, not the quality primary. Azure's Armenian-specific neural voices are
the first managed quality evaluation route, Eleven v3 is the managed
comparison, and AVoice remains the first sovereign quality research candidate.

## Remaining promotion evidence

- actual blind listening by native Eastern Armenian reviewers;
- zero critical errors on amounts, dates, account codes, document identities,
  quantities, and prices;
- at least 98% finance-pronunciation accuracy and mean score 4.25/5;
- exact first-audio and failure-mode measurements;
- native Linux amd64 and arm64 proof for any local route (now passed for the
  exact Piper development candidate);
- exact provider contract, privacy/retention/region, credential custody, and
  customer activation for any managed route;
- applicable GPL corresponding source and a signed successor release tuple.

Until those artifacts exist, the honest release state is **evaluation runtime
implemented / natural Armenian production TTS HOLD**.
