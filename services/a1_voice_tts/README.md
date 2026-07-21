# A1 Voice TTS

`a1_voice_tts` is the fail-closed contract and provider-neutral runtime for A1
speech output. Armenian voice quality is a release gate, so the tracked
production provider map stays empty until an exact candidate passes every
commercial, linguistic, runtime, privacy, and customer activation control.

The runtime enforces:

- one explicit route per language and no cross-language fallback;
- exact selection and runtime-manifest checksums;
- exact local model/config hashes before model load;
- mode-0600 regular secret files, fixed HTTPS origins, no redirects, bounded
  request/response sizes, and digest-only receipts for managed providers;
- synthetic-only Azure/ElevenLabs evaluation;
- deterministic Eastern Armenian expansion of dates, AMD values, percentages,
  document identifiers, account codes, and common legal abbreviations;
- a native-listening packet whose hashes, latency, finance pronunciation,
  critical number errors, and reviewer scores are promotion inputs.

The current evaluation order is Azure Armenian neural voices, Eleven v3, then
the local AVoice/Piper/SpeechT5 candidates. This is a research priority, not a
production default. Azure and ElevenLabs require customer provider contracts;
local candidates remain held on rights, naturalness, finance pronunciation,
and Linux evidence.

```bash
python3 scripts/validate_voice_tts_selection.py
python3 scripts/voice_tts_benchmark.py build \
  --manifest /private/voice-manifest.json \
  --manifest-checksum /private/voice-manifest.sha256 \
  --output /private/tts-listening-packet
```

`evaluate` accepts only a review file bound to the exact packet with every
decision completed. A passing review is necessary but not sufficient: the
selection still requires a signed customer/provider activation and exact
successor tuple before production.
