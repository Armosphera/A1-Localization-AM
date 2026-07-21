"""Build and validate native-listening packets for Armenian TTS candidates."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from pathlib import Path
from typing import Any

from .contract import VoiceTTSError
from .normalization import normalize_for_speech
from .runtime import TTSRuntime

MAX_BENCHMARK_BYTES = 1024 * 1024
ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}\Z")


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise VoiceTTSError("tts_benchmark_duplicate_key")
        value[key] = item
    return value


def load_benchmark(path: Path) -> tuple[dict[str, Any], str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise VoiceTTSError("tts_benchmark_unreadable") from exc
    if not raw or len(raw) > MAX_BENCHMARK_BYTES:
        raise VoiceTTSError("tts_benchmark_size_invalid")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError, VoiceTTSError) as exc:
        raise VoiceTTSError("tts_benchmark_json_invalid") from exc
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 1
        or payload.get("corpus_id") != "a1-eastern-armenian-business-tts-v1"
        or payload.get("language") != "hy"
        or payload.get("latency_measurement") != "full_response_ms_not_streaming_first_audio"
        or payload.get("locale") != "hy-AM-eastern"
        or payload.get("license") != "CC0-1.0"
    ):
        raise VoiceTTSError("tts_benchmark_contract_invalid")
    requirements = payload.get("quality_requirements")
    if requirements != {
        "maximum_critical_number_errors": 0,
        "minimum_finance_pronunciation_accuracy": 0.98,
        "minimum_native_listener_mean_score": 4.25,
        "native_listening_required": True,
    }:
        raise VoiceTTSError("tts_benchmark_requirements_invalid")
    utterances = payload.get("utterances")
    if not isinstance(utterances, list) or len(utterances) < 10:
        raise VoiceTTSError("tts_benchmark_utterances_invalid")
    seen: set[str] = set()
    for utterance in utterances:
        if not isinstance(utterance, dict) or set(utterance) != {"critical_units", "domain", "id", "text"}:
            raise VoiceTTSError("tts_benchmark_utterance_invalid")
        utterance_id = utterance.get("id")
        critical_units = utterance.get("critical_units")
        if (
            not isinstance(utterance_id, str)
            or ID_RE.fullmatch(utterance_id) is None
            or utterance_id in seen
            or not isinstance(utterance.get("domain"), str)
            or not utterance["domain"]
            or not isinstance(utterance.get("text"), str)
            or not utterance["text"].strip()
            or not isinstance(critical_units, list)
            or not critical_units
            or any(not isinstance(unit, str) or not unit for unit in critical_units)
        ):
            raise VoiceTTSError("tts_benchmark_utterance_invalid")
        seen.add(utterance_id)
    return payload, hashlib.sha256(raw).hexdigest()


def build_listening_packet(
    *,
    runtime: TTSRuntime,
    benchmark_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    """Synthesize the exact corpus into a private, no-overwrite review packet."""

    if output_dir.exists():
        raise VoiceTTSError("tts_packet_output_exists")
    benchmark, benchmark_sha256 = load_benchmark(benchmark_path)
    output_dir.mkdir(mode=0o700, parents=True)
    os.chmod(output_dir, 0o700)
    items: list[dict[str, Any]] = []
    for index, utterance in enumerate(benchmark["utterances"], start=1):
        result = runtime.synthesize(utterance["text"], language="hy", classification="synthetic")
        filename = f"{index:03d}-{utterance['id']}.wav"
        audio_path = output_dir / filename
        _exclusive_write(audio_path, result.audio)
        items.append(
            {
                "audio_file": filename,
                "audio_sha256": result.receipt.output_sha256,
                "candidate_id": result.receipt.candidate_id,
                "critical_units": utterance["critical_units"],
                "domain": utterance["domain"],
                "id": utterance["id"],
                "synthesis_ms": result.receipt.latency_ms,
                "normalized_text": normalize_for_speech(utterance["text"], "hy"),
                "provider": result.receipt.provider,
                "text": utterance["text"],
                "voice_id": result.receipt.voice_id,
            }
        )
    packet = {
        "benchmark_sha256": benchmark_sha256,
        "corpus_id": benchmark["corpus_id"],
        "items": items,
        "latency_measurement": benchmark["latency_measurement"],
        "manifest_sha256": runtime.manifest.sha256,
        "quality_requirements": benchmark["quality_requirements"],
        "schema_version": 1,
        "selection_sha256": runtime.selection_sha256,
        "status": "NATIVE_REVIEW_REQUIRED",
    }
    packet_raw = _canonical_json(packet)
    packet_path = output_dir / "packet.json"
    _exclusive_write(packet_path, packet_raw)
    packet_sha256 = hashlib.sha256(packet_raw).hexdigest()
    _exclusive_write(output_dir / "packet.sha256", f"{packet_sha256}  packet.json\n".encode("ascii"))
    review = {
        "decisions": [
            {
                "accepted": None,
                "critical_number_errors": None,
                "eastern_armenian_score": None,
                "finance_pronunciation_correct": None,
                "id": item["id"],
                "naturalness_score": None,
                "notes": "",
            }
            for item in items
        ],
        "packet_sha256": packet_sha256,
        "schema_version": 1,
        "status": "PENDING_NATIVE_LISTENING",
    }
    _exclusive_write(output_dir / "review.json", _canonical_json(review))
    return {"item_count": len(items), "packet_sha256": packet_sha256, "status": packet["status"]}


def evaluate_review(*, packet_path: Path, review_path: Path) -> dict[str, Any]:
    try:
        packet_raw = packet_path.read_bytes()
        review_raw = review_path.read_bytes()
        packet = json.loads(packet_raw.decode("utf-8"), object_pairs_hook=_strict_object)
        review = json.loads(review_raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (OSError, UnicodeError, json.JSONDecodeError, VoiceTTSError) as exc:
        raise VoiceTTSError("tts_review_json_invalid") from exc
    packet_sha256 = hashlib.sha256(packet_raw).hexdigest()
    if (
        not isinstance(packet, dict)
        or not isinstance(review, dict)
        or review.get("schema_version") != 1
        or review.get("packet_sha256") != packet_sha256
        or review.get("status") != "NATIVE_LISTENING_COMPLETE"
    ):
        raise VoiceTTSError("tts_review_contract_invalid")
    items = packet.get("items")
    decisions = review.get("decisions")
    if not isinstance(items, list) or not isinstance(decisions, list) or len(items) != len(decisions):
        raise VoiceTTSError("tts_review_decisions_invalid")
    item_ids = [item.get("id") for item in items if isinstance(item, dict)]
    if len(item_ids) != len(items) or [decision.get("id") for decision in decisions if isinstance(decision, dict)] != item_ids:
        raise VoiceTTSError("tts_review_decisions_invalid")

    scores: list[float] = []
    correct = 0
    critical_errors = 0
    for decision in decisions:
        if set(decision) != {
            "accepted",
            "critical_number_errors",
            "eastern_armenian_score",
            "finance_pronunciation_correct",
            "id",
            "naturalness_score",
            "notes",
        }:
            raise VoiceTTSError("tts_review_decision_invalid")
        naturalness = decision["naturalness_score"]
        eastern = decision["eastern_armenian_score"]
        errors = decision["critical_number_errors"]
        if (
            not isinstance(naturalness, (int, float))
            or isinstance(naturalness, bool)
            or not 1 <= naturalness <= 5
            or not isinstance(eastern, (int, float))
            or isinstance(eastern, bool)
            or not 1 <= eastern <= 5
            or not isinstance(errors, int)
            or isinstance(errors, bool)
            or errors < 0
            or not isinstance(decision["finance_pronunciation_correct"], bool)
            or not isinstance(decision["accepted"], bool)
            or not isinstance(decision["notes"], str)
        ):
            raise VoiceTTSError("tts_review_decision_invalid")
        scores.extend((float(naturalness), float(eastern)))
        correct += int(decision["finance_pronunciation_correct"])
        critical_errors += errors

    requirements = packet.get("quality_requirements", {})
    latencies = sorted(int(item["synthesis_ms"]) for item in items)
    p95_index = max(0, math.ceil(len(latencies) * 0.95) - 1)
    metrics = {
        "critical_number_errors": critical_errors,
        "finance_pronunciation_accuracy": correct / len(decisions),
        "native_listener_mean_score": sum(scores) / len(scores),
        "p95_full_response_ms": latencies[p95_index],
    }
    passed = (
        metrics["critical_number_errors"] <= requirements.get("maximum_critical_number_errors", -1)
        and metrics["finance_pronunciation_accuracy"]
        >= requirements.get("minimum_finance_pronunciation_accuracy", 2)
        and metrics["native_listener_mean_score"] >= requirements.get("minimum_native_listener_mean_score", 6)
        and all(decision["accepted"] for decision in decisions)
    )
    return {
        "metrics": metrics,
        "packet_sha256": packet_sha256,
        "status": "PASS_NATIVE_QUALITY" if passed else "HOLD_NATIVE_QUALITY",
    }


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _exclusive_write(path: Path, payload: bytes) -> None:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as exc:
        raise VoiceTTSError("tts_packet_write_failed") from exc
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise VoiceTTSError("tts_packet_write_failed") from exc
