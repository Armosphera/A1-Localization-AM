# Odoo Armenia AI Hugging Face Model Catalog

Generated: `2026-07-04T04:26:57.566717+00:00`
Schema: `odoo_armenia_ai_hf_model_catalog.v1`
Status: `pass`
Seeded AI backends: `10`
Hugging Face candidates: `8`
Required fallback models present: `2` / `2`
Required fallback models live-verified: `2` / `2`
Live check performed: `true`
Unsafe seeded backends: `0`

## Required Fallback Models

| Model | Purpose | Seeded | Live status | Pipeline | Model card |
| --- | --- | --- | --- | --- | --- |
| `Metric-AI/armenian-text-embeddings-2-base` | Armenian embeddings | `yes` | `found` | `feature-extraction` | [card](https://huggingface.co/Metric-AI/armenian-text-embeddings-2-base) |
| `Tweeties/tweety-7b-armenian-v24a` | Armenian generation | `yes` | `found` | `text-generation` | [card](https://huggingface.co/Tweeties/tweety-7b-armenian-v24a) |

## Seeded Hugging Face Candidates

| Model | Roles | Backend types | Blocked by default | Live status |
| --- | --- | --- | --- | --- |
| `CohereLabs/aya-expanse-8b` | `fallback_generation` | `huggingface_inference` | `true` | `found` |
| `Metric-AI/armenian-text-embeddings-2-base` | `embedding` | `local_model` | `true` | `found` |
| `Tweeties/tweety-7b-armenian-v24a` | `generation` | `local_model` | `true` | `found` |
| `facebook/nllb-200-distilled-600M` | `translation` | `local_model` | `true` | `found` |
| `google/gemma-4-31B-it` | `fallback_generation` | `huggingface_inference` | `true` | `found` |
| `google/gemma-4-E2B-it` | `generation` | `huggingface_inference, local_model` | `true` | `found` |
| `google/gemma-4-E2B-it-qat-q4_0-gguf` | `fallback_generation` | `local_model` | `true` | `found` |
| `google/gemma-4-E4B-it` | `fallback_generation` | `huggingface_inference` | `true` | `found` |

## Safety

- Metadata-only catalog over seeded backend records and public Hugging Face model-card/API metadata.
- Does not download model weights, call inference APIs, read or store credentials, or enable any backend.
- Does not crawl legal sources, index content, create RAG snippets, post journals, or file submissions.
