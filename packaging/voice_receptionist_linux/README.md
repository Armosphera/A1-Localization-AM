# Voice Receptionist Release Selection

`selection.json` is the fail-closed candidate matrix for A1's four-language
voice receptionist. The matching SHA-256 file protects the reviewed bytes.

Every transport, provider, and local Armenian TTS candidate is intentionally
ineligible for production. The matrix records what may be evaluated without
claiming that vendor language listings prove A1-quality Eastern Armenian.
Activation requires a separately signed Linux release tuple and all promotion
requirements in the selection.

The development media tuple is exact and independently reproducible:

- Pipecat `1.5.0` is the selected model-off media adapter.
- self-hosted LiveKit Server `1.13.1` is the WebRTC transport candidate.
- LiveKit Agents `1.6.6` is a pinned evaluation alternative and cannot bypass
  the A1 deterministic control plane.
- `requirements.lock` is a universal Python 3.12.11 hash lock generated from
  `requirements.in`; regenerate it only with
  `scripts/lock_voice_receptionist_dependencies.py`.
- `lock.json` binds the dependency lock, selection, service tree, Docker
  harness, base image, LiveKit image, both platform manifests, and hardened
  runtime controls.

Validate without building:

```bash
make voice-receptionist-linux-validate
```

Write a new owner-only, value-free amd64/arm64 receipt:

```bash
VOICE_RECEPTIONIST_LINUX_EVIDENCE=/absolute/owner-only/new-receipt.json \
  make voice-receptionist-linux-certify
```

The certification build may contact registries. Both certification runtimes
use `network=none`, UID/GID `10001:10001`, a read-only root filesystem, no
capabilities, no ports, no mounts, and no provider configuration. Passing this
gate does not certify live calls, any voice provider, Armenian speech quality,
TLS/TURN/SIP, or customer production use.
