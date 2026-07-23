# Voice TTS Third-Party Notices

The local TTS image is an optional evaluation component and is not a production
default. Its exact Python lock contains:

| Component | Version | License |
| --- | --- | --- |
| `piper-tts` | 1.5.0 | GPL-3.0-or-later |
| `onnxruntime` | 1.27.0 | MIT |
| `flatbuffers` | 25.12.19 | Apache-2.0 |
| `numpy` | 2.5.1 | BSD-3-Clause |
| `packaging` | 26.2 | Apache-2.0 OR BSD-2-Clause |
| `pathvalidate` | 3.3.1 | MIT |
| `protobuf` | 7.35.1 | BSD-3-Clause |

The pinned `davit312/piper-TTS-Armenian` model snapshot is marked GPL-2.0 by
its Hugging Face model card. The selected v3 ONNX artifact is SHA-256
`1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c`.
Its training-data lineage is not sufficiently documented for production and
remains an explicit promotion blocker.

Distribution of the optional local image must include the exact dependency
lock, applicable license texts, A1 integration source, and the corresponding
source offer required by GPL components. This notice is inventory evidence,
not legal advice or production approval.

## A1Voice engine (evaluation only — not in the certified local image above)

The A1Voice neural engine is registered as the `a1voice-armenian-evaluation`
candidate and is **not** part of the certified Piper local image or its
`runtime-lock.json`. It is installed separately for R&D and evaluation and is
not a production default. Its evaluation extra pins:

| Component | Version | License |
| --- | --- | --- |
| `omnivoice` | >=0.2.1 | Apache-2.0 (loader/runtime code) |
| `torch` | 2.8.0 | BSD-3-Clause |
| `torchaudio` | 2.8.0 | BSD-3-Clause |

"A1Voice" is A1 Suite's product name for this engine. The model **weights** are
the `k2-fsa/OmniVoice` snapshot
`c5fdb5ccb189668d56333f77ba2629f4cd7535f4`, licensed **CC-BY-NC-4.0**. The
non-commercial term is set upstream and is not waived by any internal policy
change: commercial redistribution inside the sellable A1 Suite requires a
separate commercial grant from the model authors. Until that grant is on file,
the candidate keeps the
`commercial_redistribution_or_provider_rights_evidence_missing` promotion
blocker and cannot synthesize customer audio. This notice is inventory
evidence, not legal advice or production approval.
