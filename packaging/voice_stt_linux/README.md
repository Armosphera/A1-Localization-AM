# A1 Voice STT Native-Linux Profile

This profile is the only supported A1 voice transcription path. It has no
listener, cloud provider, runtime download, or desktop companion dependency.
OpenClaw invokes one local CLI for direct Telegram or WhatsApp voice notes.

The ordered model chain is:

1. the exact Apache-2.0 Armenian fine-tune
   `Chillarmo/whisper-large-v3-turbo-armenian` at snapshot
   `44df5fa4c1f349ac68505fb17dc1933cfc465180`, converted to GGML with the
   exact upstream converter; then
2. the exact MIT multilingual `ggml-large-v3.bin` fallback for auto-detected,
   non-Armenian, mixed-language, or failed primary output.

The Armenian fine-tune is invoked only for an explicit `hy` request because it
can Armenianize speech in other languages. `auto`, `ru`, `ar`, and `en` route
directly to the multilingual model.

Both models run through statically built `whisper.cpp` 1.8.6. Runtime drift is
not allowed: a newer host `whisper-cli` is not a substitute. The primary GGML
artifact was load-smoked against 1.8.6; the locally installed 1.9.1 binary
segfaulted on the same artifact, which is why the release binds the engine and
models as one compatibility tuple.

`openclaw.audio.template.json` ships disabled. Enabling it requires:

- native `linux/amd64` and `linux/arm64` binary certification in `lock.json`;
- an exact, owner-controlled runtime approval bound to binary/model identities;
- an A1 Armenian business/ERP corpus benchmark against the source checkpoint;
- explicit confirmation that the OpenClaw media directory is the only approved
  input root.

The template is hash-bound and schema-validated against OpenClaw 2026.7.1. It
admits one media task and one direct-chat attachment at a time. Telegram/WhatsApp
`.oga` and `.opus` filenames are accepted only with an Ogg signature and are
normalized to `.ogg`; unknown containers remain denied.

The launcher copies a stable, same-user, regular input into mode-0600 temporary
storage, runs without a shell or network service, captures bounded engine
output, deletes all temporary audio/output, and prints transcript text only.
Value-free audit events contain provider ID, success/failure, and fallback use,
never audio, transcript, file path, or command content.
