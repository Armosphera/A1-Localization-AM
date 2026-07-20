#!/bin/sh
# Seed the a1-stt-models volume with the active CT2 model, world-readable so
# the unprivileged container user can load it. Run once per host (or from
# release media). Usage: seed_model.sh <compose-project> <source-ct2-dir>
set -eu
PROJECT="${1:?compose project name, e.g. a1-suite-dev}"
SRC="${2:?source CT2 model dir with model.bin+tokenizer.json}"
test -f "$SRC/model.bin" || { echo "no model.bin in $SRC" >&2; exit 1; }
docker run --rm -v "${PROJECT}_stt-models:/models" -v "$SRC:/src:ro" \
  python:3.12-slim sh -c 'rm -rf /models/active && cp -r /src /models/active && chmod -R a+rX /models/active && echo seeded && ls /models/active'
