#!/bin/sh
# Start the A1 dictation STT sidecar (loopback only).
set -eu
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/.venv/bin/python" "$DIR/server.py"
