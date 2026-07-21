#!/bin/sh
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$DIR/../a1_voice_tts${PYTHONPATH:+:$PYTHONPATH}"
exec "$DIR/.venv/bin/python" "$DIR/server.py"
