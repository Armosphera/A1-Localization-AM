# A1 WAV.am Voice Adapter

This is a disabled-by-default Armenian STT/TTS adapter for evaluating WAV.am
inside A1's governed voice cascade:

`audio -> WAV.am STT -> A1 Agent/Copilot -> WAV.am TTS -> audio`

WAV.am's public site describes API and on-prem deployment, but the exact API
schema is visible only to an authenticated account. This adapter therefore
does not copy the website's private UI endpoints or guess request fields. It
requires a small contract transcribed from the official authenticated API
documentation, bound to that documentation's SHA-256 digest, and pinned at
runtime by `A1_WAV_AM_API_CONTRACT_SHA256`.

The access token must be stored in an absolute, owner-owned mode `0600` file.
An `A1_WAV_AM_API_TOKEN` environment value is rejected so tokens do not leak
through process inspection, configuration dumps, or logs.

## Safe first run

1. Create/sign in to the owner's WAV.am account and generate an API token.
2. Export the official API documentation to an owner-only file and record its
   SHA-256 in a private API contract matching `a1_voice_wav_am.contract`.
3. Copy `a1-wav-am.env.example` into an owner-only runtime configuration.
4. Set `A1_WAV_AM_API_CONTRACT_SHA256` to the exact digest printed by the
   contract builder.
5. Keep all real-data and commercial gates `false`; approve only synthetic
   evaluation.
6. Run `services/a1_voice_wav_am/bin/a1-wav-am-preflight`.

The private contract can be built without copying any token. Every endpoint
path and field name must come directly from the authenticated WAV API docs:

```bash
services/a1_voice_wav_am/bin/a1-wav-am-contract \
  --documentation /absolute/private/wav-api-docs.export \
  --output /absolute/private/wav-am-api-contract.json \
  --base-url https://wav.am \
  --stt-path /exact/documented/stt/path \
  --stt-audio-field exact_audio_field \
  --stt-language-field exact_language_field \
  --stt-result-field exact_transcript_field \
  --tts-path /exact/documented/tts/path \
  --tts-text-field exact_text_field \
  --tts-voice-field exact_voice_field \
  --confirm-official-docs
```

The output directory must already exist, be owned by the operator, and have
mode `0700`; the builder creates a new mode-`0600` contract and refuses to
overwrite it.

The free plan is an evaluation credit, not an A1 production license. Version
0.1.1 rejects customer audio even when environment approval flags are set:
customer consent, data-processing and commercial-use approval, a native
Eastern Armenian listening benchmark, and an exact signed provider/customer
deployment tuple must be implemented and validated first. Environment flags
alone cannot promote the adapter. No WAV component may call Odoo tools; only
the A1 Agent/Copilot gateway can emit governed typed actions.

`A1WavVoicePipeline` implements one complete audio turn. It transcribes with
WAV, passes only the transcript to the A1 Agent, synthesizes only the agent's
curated summary, and returns an audio-free observation with input/output
digests. It never gives WAV direct access to A1 tools or curated result data.

After preflight passes, one explicitly synthetic end-to-end turn can be run
with a WAV voice ID copied from the authenticated official documentation:

```bash
services/a1_voice_wav_am/bin/a1-wav-voice-turn \
  --input /absolute/path/synthetic-armenian.wav \
  --output /absolute/private/output/answer.wav \
  --voice-id exact_documented_voice_id \
  --actor-id <odoo-user-id> \
  --company-id <odoo-company-id> \
  --confirm-synthetic
```

The output directory must be owner-only and the output file must not already
exist. This runner has no real-data mode; customer audio remains blocked.
