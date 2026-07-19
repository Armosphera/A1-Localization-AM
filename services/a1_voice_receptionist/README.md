# A1 Voice Receptionist

This service is the deterministic control plane for A1's Armenian-first
multilingual voice assistant and receptionist. It supports `hy`, `ru`, `en`,
and `ar` session policy, stable language switching, interruption, idempotent
action requests, human handoff, and digest-only audit.

It deliberately does **not** activate a speech or media provider. The release
selection at `packaging/voice_receptionist_linux/selection.json` keeps every
provider and transport candidate disabled until its exact artifacts, rights,
privacy terms, four-language benchmarks, native Eastern Armenian review, and
Linux tuple are certified. The fake provider proves model-off orchestration
only and cannot satisfy a production or quality gate.

Target media architecture:

- Pipecat `1.5.0` for the exact provider-neutral media adapter.
- self-hosted LiveKit Server `1.13.1` for the WebRTC and optional SIP transport
  candidate; LiveKit Agents `1.6.6` remains a separately pinned evaluation
  alternative.
- the existing A1 Armenian STT primary plus multilingual Whisper fallback for
  the sovereign cascade.
- an independently certified Armenian TTS route; no robotic or noncommercial
  fallback.
- optional Gemini Live native audio, ElevenLabs, or Azure routes only after
  tenant opt-in and certification.

No model may call Odoo tools directly. The control plane emits an allowlisted,
confirmed, idempotent action request for an authenticated executor. Native
Odoo accounting writes, Armsoft writes, unrestricted raw access, and payment
actions are mechanically denied.

The value-free media container is certified on Linux amd64 and arm64 with all
models and providers disabled. It proves exact dependency imports, Armenian,
Russian, English, and Arabic frame mappings, interruption, and the A1 action
blocklist under a non-root, offline, read-only runtime. It does not activate a
live WebRTC room, SIP, STT, TTS, LLM, cloud provider, or customer data route.
The hash-only development binding is
`release/voice_receptionist_development.yml`; the owner-only receipt remains
outside Git.

The Unix gateway fails closed until the operator explicitly binds allowed A1
company IDs and each enabled role to an operating-system UID:

- `A1_VOICE_RECEPTIONIST_ALLOWED_COMPANY_IDS`
- `A1_VOICE_RECEPTIONIST_CALLER_UIDS`
- `A1_VOICE_RECEPTIONIST_OPERATOR_UIDS`
- `A1_VOICE_RECEPTIONIST_OWNER_UIDS`
- `A1_VOICE_RECEPTIONIST_EXECUTOR_UIDS`

An empty role list disables that role. The gateway never accepts a role or
company merely because it appears in a request, never replaces an existing
Unix socket, and writes only digest evidence to an owner-only regular file.
