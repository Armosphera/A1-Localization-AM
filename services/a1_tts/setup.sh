#!/bin/sh
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet --require-hashes -r "$DIR/requirements.lock"
echo "a1-tts venv ready"
