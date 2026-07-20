# A1 Dictation STT sidecar — ships with the A1 stack so client machines get
# local Armenian speech-to-text automatically. Model weights are NOT baked
# into the image; they live in the a1-stt-models volume (seeded from release
# media or synced once from HF on a connected machine).
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de
RUN pip install --no-cache-dir "faster-whisper==1.2.1"
WORKDIR /app
COPY server.py /app/server.py
ENV A1_DICTATION_PORT=8091 \
    A1_DICTATION_BIND=0.0.0.0 \
    A1_DICTATION_MODEL_DIR=/models/active \
    A1_DICTATION_PRELOAD=1
EXPOSE 8091
USER nobody
CMD ["python", "/app/server.py"]
