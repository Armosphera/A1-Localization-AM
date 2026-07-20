# A1 Dictation sidecar

Loopback-only Whisper STT service for the `a1_suite_dictation` addon.
Local models only — audio never leaves the machine.

    ./setup.sh   # once: creates .venv with pinned faster-whisper
    ./start.sh   # serves 127.0.0.1:8091 (A1_DICTATION_PORT to change)

Model preference: converted Armenian turbo at
`~/.cache/a1_dictation/ct2-armenian-turbo` when present, else the local
Systran/faster-whisper-large-v3 snapshot. Override: A1_DICTATION_MODEL_DIR.

## Containerized (shipped with the A1 stack)

`compose.yaml` defines the `stt` service (image `a1-suite-stt`, model in the
`stt-models` volume, published to `127.0.0.1:8091`). Odoo reaches it in-network
at `http://stt:8091` (set `a1_dictation.url`).

Seed the model volume once (world-readable for the unprivileged container):

    services/a1_dictation/seed_model.sh a1-suite-dev ~/.cache/a1_dictation/ct2-armenian-turbo

Build the Armenian-turbo CT2 model from the HF weights on a connected machine:

    services/a1_dictation/.venv/bin/ct2-transformers-converter \
      --model <hf snapshot of Chillarmo/whisper-large-v3-turbo-armenian> \
      --output_dir ~/.cache/a1_dictation/ct2-armenian-turbo \
      --quantization int8 --copy_files tokenizer.json preprocessor_config.json
