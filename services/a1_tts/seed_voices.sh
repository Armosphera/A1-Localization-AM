#!/bin/sh
# Seed the tts-voices volume with Piper voices, world-readable for the
# unprivileged container. Usage: seed_voices.sh <compose-project> <voice-dir>
set -eu
PROJECT="${1:?compose project name}"
SRC="${2:?dir with *.onnx + *.onnx.json voice pairs}"
docker run --rm -v "${PROJECT}_tts-voices:/voices" -v "$SRC:/src:ro" \
  python:3.12-slim sh -c 'cp -rn /src/*.onnx /src/*.onnx.json /voices/ && chmod -R a+rX /voices && ls /voices'
