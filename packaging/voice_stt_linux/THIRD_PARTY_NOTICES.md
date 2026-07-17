# A1 Voice STT Third-Party Notices

This source repository does not contain the model weights or a compiled
`whisper.cpp` binary. The exact external identities are recorded in
`lock.json`.

When an A1 distribution bundle includes those artifacts, the release builder
must include and inventory the corresponding upstream license texts and any
notices from the exact locked snapshots:

| Component | Locked identity | Declared license |
| --- | --- | --- |
| Armenian primary model | `Chillarmo/whisper-large-v3-turbo-armenian` at `44df5fa4c1f349ac68505fb17dc1933cfc465180` | Apache-2.0 |
| Multilingual fallback model | `ggerganov/whisper.cpp` at `5359861c739e955e79d9a303bcbc70fb988958b1` | MIT |
| Native inference runtime | `ggml-org/whisper.cpp` at `23ee03506a91ac3d3f0071b40e66a430eebdfa1d` | MIT |

The component lock, model card, source files, binary/model checksums, SBOM,
license inventory, and copied license texts must agree before distribution.
Absence of a required license text blocks packaging. A license declaration in
this table is provenance metadata, not legal advice or a substitute for the
release license review.
