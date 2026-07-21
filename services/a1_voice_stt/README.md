# A1 Voice STT 0.1.0

`a1_voice_stt` is the Linux-only, local speech-to-text launcher for A1 Suite's
OpenClaw-linked Telegram and WhatsApp channels. It is deliberately a CLI, not
an HTTP or MCP service.

The primary provider is an exact Armenian Whisper large-v3-turbo fine-tune.
The fallback is full multilingual Whisper large-v3. A primary process error,
unsupported output language/script, empty output, or failed confidence/Armenian
quality gate advances to the fallback without exposing engine logs.
Known Russian, Arabic, or English callers can pass `--language-hint ru`,
`--language-hint ar`, or `--language-hint en` to constrain the multilingual
model. `auto` also routes directly to the multilingual model. Only an explicit
`--language-hint hy` may invoke the Armenian fine-tune, followed by the
multilingual fallback if its Armenian quality gate fails.

Run only after a release approval exists:

```sh
PYTHONPATH=services/a1_voice_stt \
  python3 -m a1_voice_stt \
  --lock /opt/a1-suite/voice-stt/lock.json \
  --lock-checksum /opt/a1-suite/voice-stt/lock.sha256 \
  --approval /etc/a1-suite/voice-stt-approval.json \
  /absolute/path/to/openclaw-media.ogg
```

The default required scope is `customer-production`. The repository lock is
currently fail-closed while native Linux matrix and A1-domain Armenian
benchmark evidence are pending.
