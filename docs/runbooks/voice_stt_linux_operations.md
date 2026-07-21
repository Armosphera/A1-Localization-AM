# A1 Voice STT Linux Operations

## Status

The software path is integrated and offline-testable. Customer production is
HOLD while `packaging/voice_stt_linux/lock.json` has
`customer_production_enabled: false`. Do not bypass this gate or hand-edit a
runtime approval.

The release graph contains only source contracts, launchers, tests, and the
disabled OpenClaw fragment. Multi-gigabyte model artifacts are acquired or
bundled by the release builder and verified before installation; they never
enter Git.

## Components

- `services/a1_voice_stt/bin/a1-voice-transcribe`: transcript-only OpenClaw
  entrypoint.
- `services/a1_voice_stt/a1_voice_stt`: bounded local runner and validation.
- `scripts/voice_stt_linux.py`: lock, supply, runtime, approval, and OpenClaw
  administration.
- `packaging/voice_stt_linux/lock.json`: exact source, conversion, runtime,
  model, architecture, benchmark, and release contract.
- `packaging/voice_stt_linux/openclaw.audio.template.json`: disabled
  `tools.media` fragment with one-at-a-time admission for OpenClaw.

Install the complete `services/a1_voice_stt` tree beneath the configured
service root; the launcher resolves its sibling Python package without
`PYTHONPATH`. The target `/usr/bin/python3` must be Python 3.10 or newer. The
service root, `bin/`, package directory, launcher, and package source files must
be root-owned and not group- or world-writable.

## Offline Supply Preparation

1. Materialize the exact Hugging Face primary snapshot and every file listed in
   the lock into an owner-controlled staging directory.
2. Materialize OpenAI Whisper commit
   `31243bad24cc746f07d4c8bfdd2d974872cb1803` and verify the archive and
   `assets/mel_filters.npz` hashes from the lock.
3. Materialize `whisper.cpp` commit
   `23ee03506a91ac3d3f0071b40e66a430eebdfa1d` and verify its source archive.
4. In an isolated Python environment, install only the versions in the lock:
   Torch 2.3.1, Transformers 4.43.0, Safetensors 0.4.3, and NumPy 1.26.4.
5. Run the exact converter whose SHA-256 appears in the lock:

```bash
python3 whisper.cpp/models/convert-h5-to-ggml.py \
  /absolute/staging/armenian-source \
  /absolute/staging/openai-whisper \
  /absolute/staging/converted
```

The output `ggml-model.bin` must be renamed only after its SHA-256 and byte size
match the primary runtime identity in the lock. Obtain `ggml-large-v3.bin`
from the exact fallback snapshot and verify it in the same pass:

```bash
python3 scripts/voice_stt_linux.py verify-supply \
  --primary-source-dir /absolute/staging/armenian-source \
  --primary-model /opt/a1-suite/voice-stt/models/armenian-primary-f16.bin \
  --fallback-model /opt/a1-suite/voice-stt/models/ggml-large-v3.bin
```

Any source, conversion, size, or digest mismatch is a release blocker. Do not
select a nearby checkpoint or regenerate the expected hash.

## Native Linux Runtime

Build the exact `whisper.cpp` source independently on `linux/amd64` and
`linux/arm64` with the lock's CMake contract. Native tuning, BLAS, CUDA, Metal,
FFmpeg, and shared libraries are disabled so one host does not silently produce
a different compatibility or hardware dependency profile.

On each native target, verify the candidate:

```bash
python3 scripts/voice_stt_linux.py verify-runtime \
  --binary /opt/a1-suite/voice-stt/bin/whisper-cli \
  --primary-model /opt/a1-suite/voice-stt/models/armenian-primary-f16.bin \
  --fallback-model /opt/a1-suite/voice-stt/models/ggml-large-v3.bin
```

`PASS_RUNTIME_CANDIDATE` confirms the CLI surface and artifact identities. It
does not certify speech quality and does not change the lock. Architecture
evidence and A1 benchmark evidence must be reviewed and promoted through a new
release lock before production can be enabled.

Run the stronger model-load certification with the exact FLEURS WAV bound in
the lock. The output parent must already be an owner-only mode-0700 directory,
and the output file must not exist:

```bash
make voice-stt-runtime-certify \
  VOICE_STT_BINARY=/opt/a1-suite/voice-stt/bin/whisper-cli \
  VOICE_STT_PRIMARY_MODEL=/opt/a1-suite/voice-stt/models/armenian-primary-f16.bin \
  VOICE_STT_FALLBACK_MODEL=/opt/a1-suite/voice-stt/models/ggml-large-v3.bin \
  VOICE_STT_SMOKE_AUDIO=/var/lib/a1-suite/voice-stt/evidence/fleurs-hy-am.wav \
  VOICE_STT_RUNTIME_RECEIPT=/var/lib/a1-suite/voice-stt/evidence/runtime-receipt.json
```

The certifier rejects containers and WSL, binds its own source hash, re-hashes
the executable, models, and audio around execution, and stores only minimized
identities and model-load outcomes. Revalidate a copied receipt before using
its hash in a development descriptor:

The default per-model timeout is 300 seconds. A release engineer may raise it
to at most 3,600 seconds only for cross-architecture QEMU compatibility proof;
the receipt records the exact value. Emulated elapsed time is never production
latency evidence and cannot satisfy the Armenian business-quality gate. Set
`VOICE_STT_CERT_THREADS` and `VOICE_STT_CERT_TIMEOUT_SECONDS` on the `make`
invocation; do not edit the lock or certifier at the target site.

```bash
make voice-stt-runtime-receipt-validate \
  VOICE_STT_RUNTIME_RECEIPT=/var/lib/a1-suite/voice-stt/evidence/runtime-receipt.json
```

As of 2026-07-18, both `linux/amd64` and `linux/arm64` have value-free candidate
receipts. The amd64 receipt was produced under QEMU and proves compatibility,
not production latency. Neither architecture is promoted in the release lock,
and the Armenian quality gate remains HOLD.

## Evaluation Approval

For a local, non-production evaluation on a native Linux host, create a private
mode-0700 evidence directory and a short-lived approval. The media root must be
the exact OpenClaw inbound-media directory, not a home directory or filesystem
root.

```bash
python3 scripts/voice_stt_linux.py approve \
  --lock /opt/a1-suite/voice-stt/lock.json \
  --lock-checksum /opt/a1-suite/voice-stt/lock.sha256 \
  --binary /opt/a1-suite/voice-stt/bin/whisper-cli \
  --primary-model /opt/a1-suite/voice-stt/models/armenian-primary-f16.bin \
  --fallback-model /opt/a1-suite/voice-stt/models/ggml-large-v3.bin \
  --media-root /var/lib/openclaw/media/inbound \
  --audit-log /var/lib/a1-suite/voice-stt/audit.jsonl \
  --scope local-evaluation \
  --output /var/lib/a1-suite/voice-stt/evaluation-approval.json
```

Approvals expire within 31 days and bind the lock, platform, binary, models,
inode/stat identities, media roots, and optional value-free audit path. The
production scope additionally requires certified binaries, root-owned
read-only artifacts and approval directory, a non-root service user, and a
production-enabled lock.

## OpenClaw Handoff

Generate a disabled fragment for review first:

```bash
python3 scripts/voice_stt_linux.py render-openclaw \
  --launcher /opt/a1-suite/voice-stt/bin/a1-voice-transcribe \
  --lock /opt/a1-suite/voice-stt/lock.json \
  --lock-checksum /opt/a1-suite/voice-stt/lock.sha256 \
  --approval /etc/a1-suite/voice-stt-approval.json \
  --output /var/lib/a1-suite/voice-stt/openclaw-audio.disabled.json
```

Merge the reviewed `tools` subtree into OpenClaw configuration; do not replace
unrelated configuration. `--enable` remains blocked until production is
certified. The fragment admits one media task at a time, permits one bounded
attachment in direct chats only, and invokes one A1 CLI. Raise
`tools.media.concurrency` only through a measured host-capacity release profile.
No provider API key, cloud model, HTTP listener, or MCP transport is involved.

The current template is schema-validated against OpenClaw 2026.7.1 and its
SHA-256 is bound into the voice lock. Certify and lock each supported OpenClaw
version independently; do not assume an older or newer version is compatible.

The static OpenClaw profile uses `--language-hint auto`, which routes directly
to the multilingual fallback for language detection. A future channel or
user-locale integration may pass `hy`, `ru`, `ar`, or `en`; only explicit
`hy` invokes the Armenian fine-tune. The Armenian-only checkpoint must never
receive automatic or known non-Armenian traffic because it can force
Armenian-looking output.

## Reproducible Quality Benchmark

Validate the source-controlled quality contract before using any private
runtime evidence:

```bash
make voice-stt-benchmark-validate
make voice-stt-benchmark-test
```

`scripts/voice_stt_benchmark.py run` verifies the exact release lock, engine,
model, FLEURS snapshot, TSV, audio archive, and extracted file set. It selects
samples deterministically, writes mode-0600 hash-minimized details and an
aggregate WER/CER/critical-number receipt, and never places audio or transcript
text in Git. Compare exact primary and fallback receipts with its `compare`
command. Public read speech is comparison evidence only; it cannot satisfy the
consented business/ERP corpus, native Linux, or owner gates.

## Runtime Safety

- Input must be an absolute, same-user, non-symlink regular file beneath an
  approved media root, within the 1 KiB to 20 MiB bound.
- WAV, FLAC, MP3, and Ogg are accepted only when their header matches the
  declared container. Telegram/WhatsApp `.oga` and `.opus` aliases must contain
  Ogg data and are normalized to `.ogg`; M4A and unknown containers are denied.
- The launcher copies it to mode-0600 temporary storage and deletes all audio,
  engine logs, and JSON output on exit.
- The engine runs without a shell, inherited secrets, network listener, stdin,
  core dumps, or unbounded file descriptors/output/CPU time.
- Standard output contains transcript text only. Standard error contains a
  stable generic error code only.
- Audit rows contain time, routing hint, profile ID, success/failure, and
  fallback state. They never contain media paths, audio, transcript text, user
  content, commands, or engine output.
- Voice data is not embedded, retained for model training, or sent to the legal
  RAG corpus.
- Direct-chat scope is not an identity control. Telegram and WhatsApp sender
  allowlists, owner-only task permissions, and the A1 copilot tool policy must
  independently authorize the caller before a transcript can trigger work.

## Daily Checks

```bash
make voice-stt-validate
make voice-stt-test
```

After any model, converter, runtime, compiler, architecture, OpenClaw, or
threshold change, create a new lock and rerun the complete native matrix and A1
benchmark. Never edit an existing approved tuple in place.
