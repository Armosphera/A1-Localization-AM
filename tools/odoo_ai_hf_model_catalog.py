#!/usr/bin/env python3
"""Build a metadata-only Hugging Face model catalog for Odoo Armenia AI.

The catalog records the open-source fallback model IDs seeded in the Armenia AI
add-on and, when requested, verifies their public Hugging Face model-card
metadata. It never downloads model files, reads credentials, calls inference
endpoints, crawls legal sources, writes Odoo records, or enables AI backends.
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_ai_hf_model_catalog.v1"
BACKEND_XML = "custom-addons/l10n_am_ai/data/ai_backends.xml"
REQUIRED_MODEL_IDS = (
    "Metric-AI/armenian-text-embeddings-2-base",
    "Tweeties/tweety-7b-armenian-v24a",
)
REFERENCE_MODEL_IDS = (
    "CohereLabs/aya-expanse-8b",
    "facebook/nllb-200-distilled-600M",
    "google/gemma-4-E2B-it",
    "google/gemma-4-E4B-it",
    "google/gemma-4-31B-it",
    "google/gemma-4-E2B-it-qat-q4_0-gguf",
)


def xml_field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    return (field.text or "").strip() if field is not None and field.text else ""


def xml_bool(value: str) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes")


def load_seeded_backends(root: Path) -> list[dict]:
    tree = ET.parse(root / BACKEND_XML)
    backends = []
    for record in tree.findall(".//record[@model='l10n_am.ai.backend']"):
        model_id = xml_field(record, "model_id")
        if not model_id:
            continue
        backends.append({
            "xml_id": record.attrib.get("id", ""),
            "sequence": int(xml_field(record, "sequence") or 0),
            "name": xml_field(record, "name"),
            "backend_type": xml_field(record, "backend_type"),
            "role": xml_field(record, "role"),
            "model_id": model_id,
            "local_only": xml_bool(xml_field(record, "local_only")),
            "network_allowed": xml_bool(xml_field(record, "network_allowed")),
            "model_calls_allowed": xml_bool(xml_field(record, "model_calls_allowed")),
            "approval_status": xml_field(record, "approval_status"),
            "notes": xml_field(record, "notes"),
            "model_card_url": model_card_url(model_id) if is_hf_model_id(model_id) else "",
        })
    return sorted(backends, key=lambda item: (item["sequence"], item["xml_id"]))


def is_hf_model_id(model_id: str) -> bool:
    return "/" in model_id and not model_id.startswith("odoo_")


def model_card_url(model_id: str) -> str:
    return f"https://huggingface.co/{model_id}"


def hf_api_url(model_id: str) -> str:
    encoded = urllib.parse.quote(model_id, safe="/")
    return f"https://huggingface.co/api/models/{encoded}"


def fetch_hf_metadata(model_id: str, timeout: float) -> dict:
    request = urllib.request.Request(
        hf_api_url(model_id),
        headers={"User-Agent": "odoo-armenia-ai-hf-model-catalog/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {
            "model_id": model_id,
            "lookup_status": "http_error",
            "http_status": exc.code,
            "model_card_url": model_card_url(model_id),
            "api_url": hf_api_url(model_id),
        }
    except Exception as exc:  # pragma: no cover - network depends on operator environment.
        return {
            "model_id": model_id,
            "lookup_status": "lookup_error",
            "error": str(exc),
            "model_card_url": model_card_url(model_id),
            "api_url": hf_api_url(model_id),
        }
    tags = payload.get("tags") or []
    return {
        "model_id": payload.get("modelId") or model_id,
        "lookup_status": "found",
        "http_status": 200,
        "sha": payload.get("sha") or "",
        "last_modified": payload.get("lastModified") or "",
        "pipeline_tag": payload.get("pipeline_tag") or "",
        "library_name": payload.get("library_name") or "",
        "private": bool(payload.get("private")),
        "gated": payload.get("gated", False),
        "disabled": bool(payload.get("disabled", False)),
        "downloads": int(payload.get("downloads") or 0),
        "likes": int(payload.get("likes") or 0),
        "tag_count": len(tags),
        "tags": sorted(str(tag) for tag in tags)[:40],
        "model_card_url": model_card_url(model_id),
        "api_url": hf_api_url(model_id),
    }


def _model_lookup(backends: list[dict]) -> dict[str, list[dict]]:
    lookup: dict[str, list[dict]] = {}
    for backend in backends:
        lookup.setdefault(backend["model_id"], []).append(backend)
    return lookup


def build_catalog(root: Path, *, live_check: bool = False, timeout: float = 10.0) -> dict:
    backends = load_seeded_backends(root)
    lookup = _model_lookup(backends)
    hf_model_ids = sorted(model_id for model_id in lookup if is_hf_model_id(model_id))
    required_present = [model_id for model_id in REQUIRED_MODEL_IDS if model_id in lookup]
    required_missing = [model_id for model_id in REQUIRED_MODEL_IDS if model_id not in lookup]
    role_counts = Counter(backend["role"] for backend in backends)
    type_counts = Counter(backend["backend_type"] for backend in backends)
    unsafe_backends = [
        backend for backend in backends
        if backend["network_allowed"] or backend["model_calls_allowed"]
    ]

    model_metadata = {}
    if live_check:
        for model_id in hf_model_ids:
            model_metadata[model_id] = fetch_hf_metadata(model_id, timeout)
    else:
        for model_id in hf_model_ids:
            model_metadata[model_id] = {
                "model_id": model_id,
                "lookup_status": "not_checked",
                "model_card_url": model_card_url(model_id),
                "api_url": hf_api_url(model_id),
            }

    live_found_required = [
        model_id for model_id in REQUIRED_MODEL_IDS
        if (model_metadata.get(model_id) or {}).get("lookup_status") == "found"
    ]
    required_backends = [
        backend for model_id in REQUIRED_MODEL_IDS
        for backend in lookup.get(model_id, [])
    ]
    status = "pass" if (
        len(required_present) == len(REQUIRED_MODEL_IDS)
        and not required_missing
        and not unsafe_backends
    ) else "blocked"
    if live_check and len(live_found_required) < len(REQUIRED_MODEL_IDS):
        status = "blocked"

    return {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "catalog_status": status,
        "sources": {
            "backend_xml": BACKEND_XML,
            "hf_api": "https://huggingface.co/api/models/{model_id}",
            "hf_model_cards": "https://huggingface.co/{model_id}",
        },
        "summary": {
            "backend_count": len(backends),
            "hf_candidate_count": len(hf_model_ids),
            "required_model_ids": list(REQUIRED_MODEL_IDS),
            "required_model_count": len(REQUIRED_MODEL_IDS),
            "required_model_ids_present": required_present,
            "required_model_ids_missing": required_missing,
            "required_model_ids_live_found": live_found_required,
            "required_model_ids_live_found_count": len(live_found_required),
            "live_check_performed": bool(live_check),
            "role_counts": dict(sorted(role_counts.items())),
            "backend_type_counts": dict(sorted(type_counts.items())),
            "network_enabled_count": len([backend for backend in backends if backend["network_allowed"]]),
            "model_calls_enabled_count": len([backend for backend in backends if backend["model_calls_allowed"]]),
            "approved_backend_count": len([backend for backend in backends if backend["approval_status"] == "approved"]),
            "unsafe_backend_count": len(unsafe_backends),
            "embedding_candidate_present": any(
                backend["model_id"] == REQUIRED_MODEL_IDS[0] and backend["role"] == "embedding"
                for backend in required_backends
            ),
            "generation_candidate_present": any(
                backend["model_id"] == REQUIRED_MODEL_IDS[1] and backend["role"] in ("generation", "fallback_generation")
                for backend in required_backends
            ),
        },
        "backends": backends,
        "models": [
            {
                "model_id": model_id,
                "required": model_id in REQUIRED_MODEL_IDS,
                "reference": model_id in REFERENCE_MODEL_IDS,
                "seeded_backend_count": len(lookup.get(model_id, [])),
                "seeded_backend_xml_ids": [backend["xml_id"] for backend in lookup.get(model_id, [])],
                "roles": sorted({backend["role"] for backend in lookup.get(model_id, [])}),
                "backend_types": sorted({backend["backend_type"] for backend in lookup.get(model_id, [])}),
                "all_seeded_backends_blocked": all(
                    not backend["network_allowed"] and not backend["model_calls_allowed"]
                    for backend in lookup.get(model_id, [])
                ),
                "metadata": model_metadata.get(model_id, {}),
            }
            for model_id in hf_model_ids
        ],
        "safety": {
            "metadata_only": True,
            "hf_model_card_api_only": bool(live_check),
            "downloads_model_files": False,
            "calls_inference_api": False,
            "runs_model_calls": False,
            "reads_credentials": False,
            "stores_credentials": False,
            "activates_ai_backends": False,
            "approves_ai_provider_policy": False,
            "creates_odoo_records": False,
            "writes_odoo_database": False,
            "crawls_sources": False,
            "indexes_sources": False,
            "creates_rag_snippets": False,
            "posts_journals": False,
            "files_submissions": False,
        },
    }


def render_markdown(catalog: dict) -> str:
    summary = catalog["summary"]
    lines = [
        "# Odoo Armenia AI Hugging Face Model Catalog",
        "",
        f"Generated: `{catalog['generated_at']}`",
        f"Schema: `{catalog['schema']}`",
        f"Status: `{catalog['catalog_status']}`",
        f"Seeded AI backends: `{summary['backend_count']}`",
        f"Hugging Face candidates: `{summary['hf_candidate_count']}`",
        (
            f"Required fallback models present: `{len(summary['required_model_ids_present'])}` / "
            f"`{summary['required_model_count']}`"
        ),
        (
            f"Required fallback models live-verified: `{summary['required_model_ids_live_found_count']}` / "
            f"`{summary['required_model_count']}`"
        ),
        f"Live check performed: `{str(summary['live_check_performed']).lower()}`",
        f"Unsafe seeded backends: `{summary['unsafe_backend_count']}`",
        "",
        "## Required Fallback Models",
        "",
        "| Model | Purpose | Seeded | Live status | Pipeline | Model card |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    purpose_by_model = {
        REQUIRED_MODEL_IDS[0]: "Armenian embeddings",
        REQUIRED_MODEL_IDS[1]: "Armenian generation",
    }
    models_by_id = {model["model_id"]: model for model in catalog["models"]}
    for model_id in REQUIRED_MODEL_IDS:
        model = models_by_id.get(model_id, {})
        metadata = model.get("metadata") or {}
        seeded = "yes" if model else "no"
        live_status = metadata.get("lookup_status") or "missing"
        pipeline = metadata.get("pipeline_tag") or "-"
        url = model_card_url(model_id)
        lines.append(
            f"| `{model_id}` | {purpose_by_model[model_id]} | `{seeded}` | "
            f"`{live_status}` | `{pipeline}` | [card]({url}) |"
        )

    lines.extend([
        "",
        "## Seeded Hugging Face Candidates",
        "",
        "| Model | Roles | Backend types | Blocked by default | Live status |",
        "| --- | --- | --- | --- | --- |",
    ])
    for model in catalog["models"]:
        metadata = model.get("metadata") or {}
        lines.append(
            f"| `{model['model_id']}` | `{', '.join(model['roles']) or '-'}` | "
            f"`{', '.join(model['backend_types']) or '-'}` | "
            f"`{str(model['all_seeded_backends_blocked']).lower()}` | "
            f"`{metadata.get('lookup_status') or 'not_checked'}` |"
        )

    lines.extend([
        "",
        "## Safety",
        "",
        "- Metadata-only catalog over seeded backend records and public Hugging Face model-card/API metadata.",
        "- Does not download model weights, call inference APIs, read or store credentials, or enable any backend.",
        "- Does not crawl legal sources, index content, create RAG snippets, post journals, or file submissions.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    parser.add_argument("--live-check", action="store_true")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    root = args.root.resolve()
    catalog = build_catalog(root, live_check=args.live_check, timeout=args.timeout)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(catalog)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
