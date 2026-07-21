# A1 Voice Assistant and Receptionist Architecture v0.3

**Status:** owner-commissioned optional workstream; control plane and exact
model-off dual-Linux media candidate implemented, live provider activation
held. This document supersedes
`VOICE_TO_VOICE_CODEX_HANDOFF_V0_2.md` where they differ.

## Product contract

A1 provides two profiles over the same governed engine:

- **External receptionist:** web or telephone intake, availability, lead/ticket
  capture, and contextual human transfer. It cannot retrieve private ERP data.
- **Internal assistant:** an authenticated Odoo user can ask the existing A1
  Copilot for reports, trace evidence, or allowlisted tasks. Existing Copilot
  company/role checks remain authoritative.

Both profiles speak Eastern Armenian, Russian, English, and Arabic. Explicit
language choice wins. Automatic switching requires two meaningful, confident,
final utterances so a name, number, or short acknowledgement cannot flip the
session language.

## Architecture

```mermaid
flowchart LR
    A["Web, mobile, Telegram voice, WhatsApp voice, or SIP"] --> B["Self-hosted LiveKit media plane"]
    B --> C["Pipecat provider adapter"]
    C --> D["A1 deterministic receptionist control plane"]
    D --> E["Sovereign local STT, LLM, and TTS route"]
    D --> F["Optional certified native-audio route"]
    D --> G["Optional certified managed cascade"]
    D --> H["Transcript observer and commitment supervisor"]
    H --> I["Existing local A1 Copilot gateway"]
    I --> J["Odoo allowlisted executor and immutable audit"]
    D --> K["Human handoff with context digest"]
```

`services/a1_voice_receptionist` owns session state, sticky language routing,
barge-in identity, bounded action envelopes, deterministic capability policy,
idempotency, result acknowledgement, and digest-only audit. The media/model
adapter cannot bypass it.

`addons_a1/a1_suite_copilot` owns tenant profiles and immutable session,
action, and handoff evidence. No API key, raw audio, or transcript body is
stored in those models. A dedicated non-human `Voice Gateway Service` group
is the only ORM principal allowed to create or advance evidence; Copilot
Owners can inspect it but cannot forge gateway context from the UI or RPC.

At the Unix boundary, each enabled role is bound to an explicit operating-
system UID and an allowlisted A1 company. A permitted media UID cannot promote
itself to owner or executor by changing request JSON.

## Route modes

1. **Sovereign local:** Armenian fine-tuned Whisper primary; multilingual
   Whisper large-v3 fallback; local LLM; independently certified local TTS.
2. **Managed native audio:** Gemini Live is the first benchmark candidate for
   all four languages. A transcript side channel remains mandatory for exact
   confirmations and tool audit.
3. **Managed cascade:** ElevenLabs or Azure may be certified per customer.
4. **Component-only:** Newo and Deepgram cannot be selected as A1's current
   four-language primary.

All production defaults are `null` in
`packaging/voice_receptionist_linux/selection.json`. Provider selection is an
evaluation request, not activation.

## Deterministic action path

1. The model proposes a typed capability and bounded payload.
2. The user explicitly confirms the request.
3. A1 checks audience, authenticated role, company, capability, payload size,
   and idempotency key.
4. A1 emits a `ready_to_enqueue` envelope containing hashes, not a direct side
   effect.
5. An authenticated executor calls the existing governed Odoo/Copilot method.
6. The result digest closes the action. Retry with the same key returns the
   same action; changed content under that key is rejected.

Native accounting, payment, Armsoft write, unrestricted raw access, and bank
write capabilities are denied in both the service and Odoo ORM layer.

## Media behavior

- Browser/mobile audio uses WebRTC; production SIP terminates in self-hosted
  LiveKit.
- Push-to-talk is the first client mode. Open-microphone mode requires a visible
  indicator and separate privacy approval.
- User speech during playback cancels only the exact active playback ID.
- Provider outage, policy uncertainty, repeated misunderstanding, caller
  request, or sensitive request triggers deterministic human handoff.
- No filler phrase may acknowledge a booking, payment, price, quantity, or
  report figure before the corresponding action/result is confirmed.

## Implementation state

Implemented now:

- fail-closed, checksum-bound provider/transport/TTS candidate matrix;
- model-off session and language control;
- interruption, idempotent action supervision, executor acknowledgement, and
  human handoff;
- digest-only append-only audit sinks;
- Odoo owner profiles and immutable session/action/handoff records;
- four-language session policy plus complete Armenian and Russian Odoo admin
  catalogs over the English source UI;
- offline regression tests and validation targets.
- exact Pipecat `1.5.0` wheel and universal dependency hash lock;
- exact self-hosted LiveKit Server `1.13.1` image index and amd64/arm64
  manifests, with LiveKit Agents `1.6.6` retained as an evaluation alternative;
- a small media adapter that emits four-language transcription, interruption,
  and terminal frames without granting tool authority;
- hardened model-off Linux amd64/arm64 certification with no provider, model,
  runtime network, credentials, ports, mounts, capabilities, or private data;
- a hash-only public development binding to the owner-only matrix receipt.

Still blocked before a live call:

- WebRTC/SIP adapter and client push-to-talk UI;
- one certified Armenian TTS route;
- managed-provider tenant/privacy agreements and credentials;
- A1 four-language quality, latency, noise, interruption, and handoff evidence;
- customer-site TLS, TURN, telephony, and failure certification;
- a fresh signed successor tuple containing the exact media checkpoint.

The complete model-off control path must continue to pass when MCP, every LLM,
and every cloud provider are disabled.
