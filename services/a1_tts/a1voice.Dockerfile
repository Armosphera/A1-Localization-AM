# A1Voice (OmniVoice-backed) Linux certification image. Build from the repo root.
#
# SCAFFOLD STATE: installs the DIRECT pins from a1voice-requirements.in without
# --require-hashes. Before a real certification, resolve a1voice-requirements.in
# to a hash-pinned a1voice-requirements.lock on the target host (both arches) and
# switch this COPY/RUN and the a1voice ROUTE_PROFILE "requirements" to that lock,
# so the build is reproducible and the receipt's hash-pinned-deps claim holds.
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
WORKDIR /app
COPY services/a1_tts/a1voice-requirements.in /app/a1voice-requirements.in
RUN python -m pip install --no-cache-dir -r /app/a1voice-requirements.in
COPY services/a1_voice_tts/a1_voice_tts /app/a1_voice_tts
COPY packaging/voice_tts_linux/selection.json /app/selection.json
COPY packaging/voice_tts_linux/selection.sha256 /app/selection.sha256
# The A1Voice manifest is baked as the default manifest so the provider-agnostic
# linux_probe routes the a1voice_local provider with the Samvel reference voice.
COPY packaging/voice_tts_linux/voice-manifest.a1voice.example.json /app/voice-manifest.example.json
COPY packaging/voice_tts_linux/voice-manifest.a1voice.example.sha256 /app/voice-manifest.example.sha256
# OmniVoice weights (k2-fsa/OmniVoice rev c5fdb5cc, CC-BY-NC-4.0) are NOT baked in
# — they are mounted read-only at /weights under the owner-attested commercial
# grant and loaded offline. The certification run has no network.
ENV HF_HOME=/weights \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1
USER nobody
CMD ["python", "-m", "a1_voice_tts.linux_probe", "--help"]
