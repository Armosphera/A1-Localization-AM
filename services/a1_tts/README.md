# A1 TTS sidecar

Loopback-only Piper text-to-speech for voice-conversation mode. Local voices
only — audio never leaves the machine. Mirror of `services/a1_dictation`.

    ./setup.sh   # once: venv with piper-tts
    ./start.sh   # serves 127.0.0.1:8092

POST /speak?lang=hy  (body: UTF-8 text)  -> audio/wav

Voices (hy/ru/ar/en), place `<locale>-*.onnx` + `.onnx.json` pairs in
A1_TTS_VOICE_DIR:
- ru/ar/en: rhasspy/piper-voices (official)
- hy_AM: davit312/piper-TTS-Armenian (community, Eastern Armenian)

Containerized: compose `tts` service, tts-voices volume, http://tts:8092.
Seed once: `services/a1_tts/seed_voices.sh a1-suite-dev <voice-dir>`.
