"""Build a private WAV.am API contract from authenticated official documentation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from .contract import WavAmError, load_api_contract
from .private_files import read_bounded_regular, write_private_new

MAX_DOCUMENTATION_BYTES = 16 * 1024 * 1024


def build_contract(
    *,
    documentation_path: Path,
    output_path: Path,
    base_url: str,
    stt_path: str,
    stt_audio_field: str,
    stt_language_field: str,
    stt_result_field: str,
    tts_path: str,
    tts_text_field: str,
    tts_voice_field: str,
) -> dict[str, Any]:
    documentation = read_bounded_regular(
        documentation_path,
        maximum_bytes=MAX_DOCUMENTATION_BYTES,
        code="official_documentation_invalid",
    )
    contract = {
        "schema_version": 1,
        "provider": "wav.am",
        "documentation_sha256": hashlib.sha256(documentation).hexdigest(),
        "base_url": base_url,
        "authentication": {"header": "Authorization", "prefix": "Bearer "},
        "stt": {
            "method": "POST",
            "path": stt_path,
            "request_encoding": "multipart/form-data",
            "response_encoding": "application/json",
            "input_field": stt_audio_field,
            "language_or_voice_field": stt_language_field,
            "result_field": stt_result_field,
        },
        "tts": {
            "method": "POST",
            "path": tts_path,
            "request_encoding": "application/json",
            "response_encoding": "audio/*",
            "input_field": tts_text_field,
            "language_or_voice_field": tts_voice_field,
            "result_field": "audio",
        },
    }
    encoded = (json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    write_private_new(output_path, encoded, code="api_contract_write_failed")
    loaded = load_api_contract(output_path)
    return {
        "status": "success",
        "summary": "Created an owner-only WAV.am API contract bound to the authenticated documentation.",
        "next_actions": ["Store the WAV token in a separate mode-0600 file and run the preflight."],
        "artifacts": {
            "api_contract_path": str(output_path),
            "api_contract_sha256": loaded.sha256,
            "documentation_sha256": loaded.documentation_sha256,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documentation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--stt-path", required=True)
    parser.add_argument("--stt-audio-field", required=True)
    parser.add_argument("--stt-language-field", required=True)
    parser.add_argument("--stt-result-field", required=True)
    parser.add_argument("--tts-path", required=True)
    parser.add_argument("--tts-text-field", required=True)
    parser.add_argument("--tts-voice-field", required=True)
    parser.add_argument("--confirm-official-docs", action="store_true", required=True)
    arguments = parser.parse_args(argv)
    try:
        result = build_contract(
            documentation_path=arguments.documentation,
            output_path=arguments.output,
            base_url=arguments.base_url,
            stt_path=arguments.stt_path,
            stt_audio_field=arguments.stt_audio_field,
            stt_language_field=arguments.stt_language_field,
            stt_result_field=arguments.stt_result_field,
            tts_path=arguments.tts_path,
            tts_text_field=arguments.tts_text_field,
            tts_voice_field=arguments.tts_voice_field,
        )
    except WavAmError as exc:
        result = {
            "status": "error",
            "summary": "The WAV.am API contract was not created.",
            "next_actions": ["Verify the official documentation, exact fields, and owner-only output directory."],
            "artifacts": {},
            "error": {
                "code": str(exc),
                "root_cause_hint": "An input, schema, path, ownership, or permission check failed.",
                "safe_retry": "Correct the documented values or private directory and retry once.",
                "stop_condition": "Stop if the values are inferred from private web endpoints instead of official API docs.",
            },
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "success" else 2


if __name__ == "__main__":
    raise SystemExit(main())
