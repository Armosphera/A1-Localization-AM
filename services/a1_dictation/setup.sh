#!/bin/sh
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet "faster-whisper==1.2.1"
echo "a1-dictation venv ready"
