# WAV.am evaluation for A1 Suite

**Date:** 2026-07-19
**Decision:** adopt as an Armenian STT/TTS evaluation candidate; do not send
customer audio or make it the production default yet.

## What is verified

The [official WAV site](https://wav.am/) describes Armenian batch and real-time
ASR, Armenian TTS with several voices, API access, CPU/GPU execution, and an
on-prem option. It advertises up to 0.5-second real-time transcription latency
and a 5.8% Common Voice WER for WAV. Those are vendor claims, not A1
certification results.

The free tier is 150,000 units, described as approximately three hours of STT
or 1.5 hours of TTS. It is limited evaluation credit, not an unlimited free
service.

FAST's [CAST interview](https://www.linkedin.com/pulse/%D5%B0%D5%A1%D5%B5%D5%A5%D6%80%D5%A5%D5%B6%D5%A8-ai-%D5%AB-%D5%AC%D5%A5%D5%A6%D5%B8%D6%82-%D5%AB%D5%B6%D5%B9%D5%BA%D5%A5%D5%BD-%D5%A7-%D5%BD%D5%BF%D5%A5%D5%B2%D5%AE%D5%BE%D5%A5%D5%AC-cast-%D5%AB-%D5%B0%D5%A1%D5%B5%D5%A1%D5%AC%D5%A5%D5%A6%D5%B8%D6%82-vmive)
states that CAST gathered about 30,000 hours of paired speech/text data,
adapted a model for Armenian, trained/tested it, and evaluated dialects. It
does not identify the deployed architecture or checkpoint.

## What models and architecture are used

WAV does not publicly name its production ASR/TTS architectures, base models,
checkpoint IDs, vocoder, parameter counts, or release versions. Its comparison
with Whisper v3, SeamlessM4T, and Google Chirp V2 is not evidence that WAV uses
any of them.

The related CAST/NVIDIA paper
[Methods to Increase the Amount of Data for Speech Recognition for Low Resource Languages](https://arxiv.org/abs/2501.14788)
uses an English-pretrained FastConformer Hybrid Large model with RNN-T and CTC
decoders and reports 9.9% Armenian WER. This is useful evidence about related
team research, but it is **not proof** that wav.am's current 5.8%-claiming
production ASR is that model.

An AUA [Voice-to-Voice AI project](https://cse.aua.am/wp-content/uploads/2025/06/Voice-to-Voice-AI.pdf)
demonstrates a modular pipeline using Silero VAD, NVIDIA Armenian
FastConformer STT, ChromaDB RAG, GPT-4o, and WAV.am TTS. It is an external
consumer architecture, not WAV's internal architecture.

## A1 architecture

```text
Web / Telegram / WhatsApp / SIP audio
  -> provider-neutral media adapter and A1 session policy
  -> WAV.am Armenian STT (optional approved route)
  -> A1 Agent / Copilot typed capability and confirmation gates
  -> WAV.am Armenian TTS (optional approved route)
  -> audio response and digest-only audit
```

WAV remains a speech component. It never receives Odoo credentials and never
calls Odoo or Armsoft tools. A transcript crosses the deterministic A1 policy
boundary before any business action, and confirmation remains mandatory.

## Privacy and licensing gate

The current public [privacy policy](https://wav.am/privacy_policy_en/) says
submitted text/audio may be stored and processed to provide and improve the
service. The current public
[terms](https://wav.am/terms_and_conditions_en/) restrict resale of TTS/STT
outputs without written consent and allow service changes. A1 therefore uses
the cloud free tier only with synthetic/non-sensitive audio until the owner
has approved customer consent, data-processing terms, retention/deletion,
commercial output rights, and the exact service version. The advertised
on-prem route is the preferred production discussion for private ERP data.

## Integration status

`services/a1_voice_wav_am` implements the hash-pinned contract, no-follow
owner-only token/contract files, classification, request/response, and
preflight boundaries. Live use is blocked until an A1
owner signs in, generates a token, and exports the authenticated official API
documentation. The adapter intentionally does not guess undocumented endpoint
paths or payload fields. Customer audio remains mechanically blocked until a
separate signed provider/customer release tuple is implemented; environment
approval flags alone cannot activate it.
