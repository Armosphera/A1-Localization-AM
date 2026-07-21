from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from a1_voice_stt.benchmark import (
    BenchmarkSample,
    _decode_whisper_json,
    _validate_private_outputs,
    compare_receipts,
    critical_tokens,
    edit_distance,
    load_benchmark_contract,
    normalize_text,
    score_pair,
    select_samples,
)
from a1_voice_stt.errors import VoiceSTTError

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "data/governance/armenian_voice_stt_benchmark_v1.json"
CHECKSUM = ROOT / "data/governance/armenian_voice_stt_benchmark_v1.sha256"


def _contract_candidate(tmp_path: Path, mutate) -> tuple[Path, Path]:
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    mutate(payload)
    raw = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    contract = tmp_path / CONTRACT.name
    contract.write_bytes(raw)
    checksum = tmp_path / CHECKSUM.name
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  {CONTRACT.name}\n", encoding="ascii")
    return contract, checksum


def test_contract_is_checksummed_strict_and_non_promoting():
    contract, checksum = load_benchmark_contract(CONTRACT, CHECKSUM)
    assert len(checksum) == 64
    assert contract["public_corpus"]["required_sample_count"] == 395
    assert contract["business_corpus_gate"]["status"] == "required_not_versioned"
    assert contract["business_corpus_gate"]["maximum_critical_number_errors"] == 0
    assert contract["production_policy"]["automatic_promotion_allowed"] is False
    assert contract["production_policy"]["public_read_speech_can_satisfy_business_gate"] is False


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda value: value["public_corpus"].update({"maximum_wer": 0.21}), "benchmark_public_threshold_weakened"),
        (lambda value: value["business_corpus_gate"].update({"maximum_wer": 0.11}), "benchmark_business_gate_weakened"),
        (
            lambda value: value["production_policy"].update({"automatic_promotion_allowed": True}),
            "benchmark_production_policy_invalid",
        ),
        (lambda value: value["public_corpus"].update({"snapshot_sha": "0" * 40}), "benchmark_public_corpus_invalid"),
    ],
)
def test_contract_rejects_quality_or_provenance_weakening(tmp_path, mutate, code):
    contract, checksum = _contract_candidate(tmp_path, mutate)
    with pytest.raises(VoiceSTTError, match=code):
        load_benchmark_contract(contract, checksum)


def test_normalization_preserves_armenian_and_scores_formatting_equally():
    reference = "Վճարել 192,000 AMD հաշիվ B8030260210։"
    hypothesis = "վճարել 192,000 amd հաշիվ b8030260210"
    assert normalize_text(reference) == "վճարել 192 000 amd հաշիվ b8030260210"
    score = score_pair(reference, hypothesis)
    assert score.word_edits == 0
    assert score.character_edits == 0
    assert score.exact_match is True
    assert score.critical_tokens_match is True
    assert score.critical_reference_count == 2


def test_number_or_document_identity_change_is_a_critical_error():
    reference = "192,000 AMD, ապրանք 10013, փաստաթուղթ B8030260210"
    hypothesis = "193,000 AMD, ապրանք 10013, փաստաթուղթ B8030260211"
    score = score_pair(reference, hypothesis)
    assert score.word_edits == 2
    assert score.critical_tokens_match is False
    assert critical_tokens(reference) == ("192,000", "10013", "b8030260210")


def test_failed_sample_scores_every_reference_token_as_an_error():
    reference = "Վճարել 192,000 AMD հաշիվ B8030260210"
    score = score_pair(reference, "")
    assert score.word_edits == score.reference_words
    assert score.character_edits == score.reference_characters
    assert score.exact_match is False
    assert score.critical_reference_count == 2
    assert score.critical_tokens_match is False
    assert score.armenian_letter_ratio == 0.0


def test_benchmark_outputs_are_distinct_private_and_new(tmp_path):
    tmp_path.chmod(0o700)
    details = (tmp_path / "details.json").resolve()
    receipt = (tmp_path / "receipt.json").resolve()
    _validate_private_outputs(details, receipt)

    details.touch(mode=0o600)
    with pytest.raises(VoiceSTTError, match="benchmark_output_invalid"):
        _validate_private_outputs(details, receipt)
    with pytest.raises(VoiceSTTError, match="benchmark_output_invalid"):
        _validate_private_outputs(receipt, receipt)


def test_engine_output_rejects_unicode_replacement_character(tmp_path):
    output = tmp_path / "result.json"
    output.write_text(
        json.dumps(
            {
                "result": {"language": "hy"},
                "transcription": [{"text": "Հայերեն\ufffd"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(VoiceSTTError, match="benchmark_engine_output_invalid"):
        _decode_whisper_json(output)


def test_edit_distance_and_deterministic_selection_are_stable():
    assert edit_distance(["ա", "բ", "գ"], ["ա", "գ"]) == 1
    samples = [
        BenchmarkSample(str(index), f"{index}.wav", f"տեքստ {index}", 16_000, "FEMALE")
        for index in range(30)
    ]
    first = select_samples(samples, seed="a1-fleurs-hy-am-v1", limit=24)
    second = select_samples(list(reversed(samples)), seed="a1-fleurs-hy-am-v1", limit=24)
    assert [sample.filename for sample in first] == [sample.filename for sample in second]
    assert len({sample.filename for sample in first}) == 24


def _receipt(
    profile_id: str,
    *,
    wer: float,
    cer: float,
    exact_match_ratio: float = 0.5,
    engine_failure_count: int = 0,
) -> dict:
    return {
        "benchmark_contract_sha256": "a" * 64,
        "corpus": {"corpus_id": "test", "sample_count": 24},
        "lock_sha256": "b" * 64,
        "metrics": {
            "wer": wer,
            "cer": cer,
            "engine_failure_count": engine_failure_count,
            "exact_match_ratio": exact_match_ratio,
        },
        "profile_id": profile_id,
        "schema_version": 1,
    }


def test_comparison_selects_primary_only_when_both_error_rates_are_no_worse():
    primary = _receipt("armenian-whisper-large-v3-turbo-44df5fa4-f16", wer=0.1, cer=0.02)
    fallback = _receipt("whisper-large-v3-5359861c-f16", wer=0.2, cer=0.04)
    result = compare_receipts(primary, fallback)
    assert result["status"] == "PASS_PRIMARY_OUTPERFORMS_FALLBACK"
    assert result["primary_quality_better"] is True
    assert result["primary_selected"] is True
    assert result["production_gate_satisfied"] is False


def test_comparison_holds_better_primary_when_either_engine_has_failures():
    primary = _receipt(
        "armenian-whisper-large-v3-turbo-44df5fa4-f16",
        wer=0.30,
        cer=0.22,
        exact_match_ratio=0.16,
        engine_failure_count=3,
    )
    fallback = _receipt(
        "whisper-large-v3-5359861c-f16",
        wer=0.52,
        cer=0.23,
        exact_match_ratio=0.04,
        engine_failure_count=2,
    )
    result = compare_receipts(primary, fallback)
    assert result["status"] == "HOLD_COMPARISON_ENGINE_FAILURES"
    assert result["primary_quality_better"] is True
    assert result["primary_selected"] is False


def test_selection_document_does_not_send_auto_audio_to_armenian_only_model():
    selection = (ROOT / "docs/armenian_voice_stt_selection.md").read_text(encoding="utf-8")
    runbook = (ROOT / "docs/runbooks/voice_stt_linux_operations.md").read_text(encoding="utf-8")
    assert "`auto`, `ru`, `ar`, and `en` route directly" in selection
    assert "automatic routing remain Armenian-primary first" not in runbook
