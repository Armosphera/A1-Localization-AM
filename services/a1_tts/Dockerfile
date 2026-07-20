# A1 TTS sidecar — local Piper speech synthesis, ships with the A1 stack.
# Voice weights live in the a1-tts-voices volume (seeded from release media),
# not baked into the image.
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
RUN pip install --no-cache-dir "piper-tts"
WORKDIR /app
COPY server.py /app/server.py
ENV A1_TTS_PORT=8092 \
    A1_TTS_BIND=0.0.0.0 \
    A1_TTS_VOICE_DIR=/voices
EXPOSE 8092
USER nobody
CMD ["python", "/app/server.py"]
