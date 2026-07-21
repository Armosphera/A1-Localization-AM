# A1 TTS sidecar

This loopback-only sidecar exposes the governed `a1_voice_tts` runtime to the
Telegram and receptionist channels. It does not discover voices by filename,
fall back across languages, or enable a cloud provider from credentials alone.

The built evaluation image and `docker-compose.voice.yml` use the bundled,
checksummed local Armenian example manifest. Synthesis still fails closed
unless the exact Piper files are present in the read-only voice directory, and
the manifest's `local_evaluation` scope cannot activate production. A direct
source-process launch remains disabled unless both manifest paths are set. To
run that source-process form:

```bash
services/a1_tts/seed_voices.sh /offline/piper-v3 "$HOME/.cache/a1-suite/tts-voices"
export A1_TTS_MANIFEST_PATH=/run/a1-tts/voice-manifest.json
export A1_TTS_MANIFEST_CHECKSUM_PATH=/run/a1-tts/voice-manifest.sha256
services/a1_tts/setup.sh
services/a1_tts/start.sh
```

`POST /speak?lang=hy` accepts UTF-8 text and returns WAV audio plus the exact
candidate, scope, and output digest in headers. A missing exact-language route
returns an error; it never substitutes English or another installed voice.

## Candidate boundaries

- `piper-gor-v3-evaluation` is exact-file local evaluation only. Its model and
  runtime are GPL components, its training-data lineage is incomplete, and it
  has not passed A1 native listening or finance pronunciation gates.
- Azure `hy-AM-AnahitNeural` and `hy-AM-HaykNeural` are synthetic managed
  evaluation candidates. The key must come from a mode-0600 regular file.
- Eleven v3 is a synthetic managed comparison candidate. Every request asks
  for zero logging, but production still requires an Enterprise zero-retention
  or explicitly approved retention contract and a paid commercial plan.

Managed routes reject anything except the `synthetic` data classification.
Production scope is mechanically unavailable while the tracked selection has
`customer_production_enabled=false`; owner approval cannot bypass the missing
provider, privacy, quality, Linux, and signed activation evidence.

Build a native-listening packet with `scripts/voice_tts_benchmark.py build`.
The packet contains synthetic A1-authored business phrases, exact WAV hashes,
full-response synthesis timings, and a review template. These batch timings
are deliberately not labeled streaming first-audio evidence. Automated checks,
STT round trips, and blanket approvals cannot promote a voice without completed
native listening decisions.

Run `make voice-tts-linux-certify` with an exact model directory and a new
owner-only receipt path to reproduce the hardened amd64/arm64 development
matrix. The receipt remains non-promoting until every quality and rights gate
passes.
