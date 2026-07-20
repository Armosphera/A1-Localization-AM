# A1 transcript guard

This is an optional loopback sidecar for post-STT validation. It receives a
bounded transcript and language code, returns a pass/review/blocked decision,
and never receives audio, Telegram credentials, Odoo credentials, or raw-data
write authority.

The TensorFlow model contract is deliberately narrow:

- artifact: one hash-bound `.keras` (or HDF5) file;
- input: one UTF-8 string transcript;
- output: one finite acceptance probability in `[0, 1]`;
- no transcript rewriting and no tool/action execution.

The artifact must be trained and tested from a consented, redacted corpus of
Eastern Armenian/Russian/English/Arabic utterances with exact expected
transcripts and action-relevant number/name annotations. Do not place raw
clips or transcripts in this service or Git.

## Modes

The Telegram launcher defaults to `disabled`, so the current A1 voice path is
unchanged. `shadow` calls the guard and records only status/digests in the
launcher log. `enforce` blocks a voice turn unless the guard returns `pass`.
An absent model, digest mismatch, timeout, or invalid score is therefore not
silently treated as safe.

Example candidate launch:

```sh
docker compose -f compose.yaml \
  -f packaging/compose/compose.tensorflow.yaml \
  --profile tensorflow up -d stt-guard
```

Then set the launcher environment only after the model artifact has passed
the A1 benchmark and platform gates:

```text
A1_LAUNCHER_STT_GUARD_URL=http://127.0.0.1:8093
A1_LAUNCHER_STT_GUARD_MODE=shadow
```

Promote `shadow` to `enforce` only after the measured false-block rate,
finance/business-number accuracy, latency, and native Linux amd64/arm64
proof are reviewed. `/health` is liveness; `/ready` requires a loaded,
hash-verified model.
