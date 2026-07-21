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
