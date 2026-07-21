# Build from the repository root so the governed TTS contract is included.
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
WORKDIR /app
COPY services/a1_tts/requirements.lock /app/requirements.lock
RUN python -m pip install --no-cache-dir --require-hashes -r /app/requirements.lock
COPY services/a1_voice_tts/a1_voice_tts /app/a1_voice_tts
COPY services/a1_tts/server.py /app/server.py
COPY packaging/voice_tts_linux/selection.json /app/selection.json
COPY packaging/voice_tts_linux/selection.sha256 /app/selection.sha256
COPY packaging/voice_tts_linux/voice-manifest.example.json /app/voice-manifest.example.json
COPY packaging/voice_tts_linux/voice-manifest.example.sha256 /app/voice-manifest.example.sha256
COPY packaging/voice_tts_linux/runtime-lock.json /app/runtime-lock.json
COPY packaging/voice_tts_linux/runtime-lock.sha256 /app/runtime-lock.sha256
ENV A1_TTS_PORT=8092 \
    A1_TTS_BIND=0.0.0.0 \
    A1_TTS_SELECTION_PATH=/app/selection.json \
    A1_TTS_SELECTION_CHECKSUM_PATH=/app/selection.sha256 \
    A1_TTS_MANIFEST_PATH=/app/voice-manifest.example.json \
    A1_TTS_MANIFEST_CHECKSUM_PATH=/app/voice-manifest.example.sha256
EXPOSE 8092
USER nobody
CMD ["python", "/app/server.py"]
