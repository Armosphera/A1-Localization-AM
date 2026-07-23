from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from a1_voice_tts import (
    TTSRuntime,
    VoiceTTSError,
    armenian_integer_to_words,
    build_listening_packet,
    evaluate_review,
    load_benchmark,
    load_runtime_manifest,
    load_selection,
    normalize_for_speech,
)
from a1_voice_tts.providers import (
    A1VoiceProvider,
    AzureSpeechProvider,
    ElevenLabsProvider,
    HttpResponse,
    read_secret,
)

ROOT = Path(__file__).resolve().parents[1]
SELECTION_PATH = ROOT / "packaging/voice_tts_linux/selection.json"
SELECTION_CHECKSUM = ROOT / "packaging/voice_tts_linux/selection.sha256"
BENCHMARK = ROOT / "data/governance/armenian_voice_tts_benchmark_v1.json"


def _checked_json(tmp_path: Path, payload: dict, name: str = "manifest.json") -> tuple[Path, Path]:
    raw = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    path = tmp_path / name
    path.write_bytes(raw)
    checksum = tmp_path / f"{name}.sha256"
    checksum.write_text(f"{hashlib.sha256(raw).hexdigest()}  {name}\n", encoding="ascii")
    return path, checksum


def _local_manifest(selection_sha256: str) -> dict:
    return {
        "routes": [
            {
                "candidate_id": "piper-gor-v3-evaluation",
                "config_path": "/voices/hy_AM-gor-medium.onnx.json",
                "config_sha256": "955e32363a4636fa13ca6b0cf70d12ac2f2745470b026e0919cd33d5f82cb19c",
                "language": "hy",
                "model_path": "/voices/hy_AM-gor-medium.onnx",
                "model_sha256": "1c91fc33fecbbfc6b7921f9d11fd7487a859053a3a1987147f5c361155b89e7c",
                "provider": "piper_local",
                "voice_id": "hy_AM-gor-medium-v3",
            }
        ],
        "schema_version": 1,
        "scope": "local_evaluation",
        "selection_sha256": selection_sha256,
        "service": "a1_voice_tts_runtime",
    }


def _managed_manifest(selection_sha256: str, key_file: Path) -> dict:
    return {
        "routes": [
            {
                "candidate_id": "azure-hy-am-neural-evaluation",
                "endpoint": "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1",
                "key_file": str(key_file),
                "language": "hy",
                "provider": "azure_speech",
                "voice_id": "hy-AM-AnahitNeural",
            }
        ],
        "schema_version": 1,
        "scope": "synthetic_managed_evaluation",
        "selection_sha256": selection_sha256,
        "service": "a1_voice_tts_runtime",
    }


def _wav() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24_000)
        wav_file.writeframes(b"\x00\x00" * 240)
    return output.getvalue()


class _FakeProvider:
    def __init__(self, provider_id: str) -> None:
        self.provider_id = provider_id
        self.seen: list[str] = []

    def synthesize(self, text: str) -> tuple[bytes, str]:
        self.seen.append(text)
        return _wav(), "audio/wav"


class _Transport:
    def __init__(self, response: HttpResponse) -> None:
        self.response = response
        self.requests = []

    def send(self, request):  # noqa: ANN001, ANN201
        self.requests.append(request)
        return self.response


def _runtime(tmp_path: Path) -> tuple[TTSRuntime, _FakeProvider]:
    selection, selection_sha256 = load_selection(SELECTION_PATH, SELECTION_CHECKSUM)
    manifest_path, checksum_path = _checked_json(tmp_path, _local_manifest(selection_sha256))
    manifest = load_runtime_manifest(
        manifest_path,
        checksum_path,
        selection=selection,
        selection_sha256=selection_sha256,
    )
    provider = _FakeProvider("piper_local")
    runtime = TTSRuntime(
        selection=selection,
        selection_sha256=selection_sha256,
        manifest=manifest,
        provider_factory=lambda route: provider,
    )
    return runtime, provider


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "զրո"),
        (19, "տասնինը"),
        (32, "երեսուներկու"),
        (192_000, "հարյուր իննսուներկու հազար"),
        (1_250_400, "մեկ միլիոն երկու հարյուր հիսուն հազար չորս հարյուր"),
        (1_000_000_000, "մեկ միլիարդ"),
    ],
)
def test_armenian_integer_normalization(value, expected):  # noqa: ANN001
    assert armenian_integer_to_words(value) == expected


def test_finance_text_normalization_is_deterministic_and_preserves_identity():
    normalized = normalize_for_speech(
        "10.04.2026-ի B8030260210 փաստաթուղթը ներառում է 6 տուփ՝ յուրաքանչյուրն 32 000 դրամ։",
        "hy",
    )
    assert normalized == (
        "երկու հազար քսանվեց թվականի ապրիլի տասի բի ութ զրո երեք զրո երկու վեց զրո երկու մեկ զրո "
        "փաստաթուղթը ներառում է վեց տուփ՝ յուրաքանչյուրն երեսուներկու հազար դրամ։"
    )
    assert normalize_for_speech("Հաշիվ 714-ի մնացորդը 1 250 400,50 դրամ է։", "hy") == (
        "Հաշիվ յոթ մեկ չորսի մնացորդը մեկ միլիոն երկու հարյուր հիսուն հազար չորս հարյուր դրամ "
        "հիսուն լումա է։"
    )
    assert normalize_for_speech("«Սփայկա» ՍՊԸ-ին վճարումը ներառում է ԱԱՀ-ի գումարը։", "hy") == (
        "«Սփայկա» սահմանափակ պատասխանատվությամբ ընկերությանը վճարումը ներառում է "
        "ավելացված արժեքի հարկի գումարը։"
    )


def test_runtime_has_no_cross_language_or_unapproved_managed_fallback(tmp_path):
    runtime, provider = _runtime(tmp_path)
    result = runtime.synthesize("Վճարման գումարը 192 000 դրամ է։", language="hy", classification="operational")
    assert provider.seen == ["Վճարման գումարը հարյուր իննսուներկու հազար դրամ է։"]
    assert result.receipt.provider == "piper_local"
    assert result.receipt.scope == "local_evaluation"
    assert "Վճարման" not in json.dumps(result.receipt.as_dict(), ensure_ascii=False)
    with pytest.raises(VoiceTTSError, match="language_route_missing"):
        runtime.synthesize("Payment due", language="en")


def test_managed_route_accepts_synthetic_text_only(tmp_path):
    selection, selection_sha256 = load_selection(SELECTION_PATH, SELECTION_CHECKSUM)
    key = tmp_path / "azure.key"
    key.write_text("not-a-real-key", encoding="utf-8")
    key.chmod(0o600)
    manifest_path, checksum_path = _checked_json(tmp_path, _managed_manifest(selection_sha256, key))
    manifest = load_runtime_manifest(
        manifest_path,
        checksum_path,
        selection=selection,
        selection_sha256=selection_sha256,
    )
    provider = _FakeProvider("azure_speech")
    runtime = TTSRuntime(
        selection=selection,
        selection_sha256=selection_sha256,
        manifest=manifest,
        provider_factory=lambda route: provider,
    )
    with pytest.raises(VoiceTTSError, match="managed_customer_text_forbidden"):
        runtime.synthesize("Գործառնական տվյալ", language="hy", classification="operational")
    assert runtime.synthesize("Սինթետիկ փորձարկում", language="hy", classification="synthetic").audio


def test_manifest_rejects_checksum_candidate_scope_and_production_bypass(tmp_path):
    selection, selection_sha256 = load_selection(SELECTION_PATH, SELECTION_CHECKSUM)
    payload = _local_manifest(selection_sha256)
    manifest_path, checksum_path = _checked_json(tmp_path, payload)
    manifest_path.write_text(manifest_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(VoiceTTSError, match="runtime_manifest_checksum_mismatch"):
        load_runtime_manifest(
            manifest_path,
            checksum_path,
            selection=selection,
            selection_sha256=selection_sha256,
        )

    payload["scope"] = "production"
    manifest_path, checksum_path = _checked_json(tmp_path, payload, "production.json")
    with pytest.raises(VoiceTTSError, match="production_not_certified"):
        load_runtime_manifest(
            manifest_path,
            checksum_path,
            selection=selection,
            selection_sha256=selection_sha256,
        )


def test_secret_files_and_managed_provider_requests_are_bounded(tmp_path):
    key = tmp_path / "provider.key"
    key.write_text("secret-value", encoding="utf-8")
    key.chmod(0o600)
    symlink = tmp_path / "provider-link.key"
    symlink.symlink_to(key)
    with pytest.raises(VoiceTTSError, match="secret_file_unreadable"):
        read_secret(symlink)
    assert read_secret(key) == "secret-value"
    key.chmod(0o644)
    with pytest.raises(VoiceTTSError, match="secret_file_permissions_invalid"):
        read_secret(key)
    key.chmod(0o600)

    azure_transport = _Transport(HttpResponse(200, {"Content-Type": "audio/wav"}, _wav()))
    azure = AzureSpeechProvider(
        endpoint="https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1",
        key_file=key,
        voice_id="hy-AM-AnahitNeural",
        language="hy",
        transport=azure_transport,
    )
    audio, content_type = azure.synthesize("Հաշիվ <714>")
    assert content_type == "audio/wav" and audio.startswith(b"RIFF")
    request = azure_transport.requests[0]
    assert request.url.startswith("https://westeurope.tts.speech.microsoft.com/")
    assert b"&lt;714&gt;" in request.body
    assert request.headers["Ocp-Apim-Subscription-Key"] == "secret-value"

    eleven_transport = _Transport(HttpResponse(200, {"Content-Type": "application/octet-stream"}, b"\0\0" * 100))
    eleven = ElevenLabsProvider(
        base_url="https://api.elevenlabs.io",
        key_file=key,
        voice_id="A1Voice123",
        language="hy",
        model_id="eleven_v3",
        transport=eleven_transport,
    )
    audio, content_type = eleven.synthesize("Սինթետիկ փորձարկում")
    assert content_type == "audio/wav" and audio.startswith(b"RIFF")
    request = eleven_transport.requests[0]
    assert "enable_logging=false" in request.url
    assert json.loads(request.body)["model_id"] == "eleven_v3"
    assert request.headers["xi-api-key"] == "secret-value"


def test_runtime_initializes_one_provider_under_parallel_requests(tmp_path):
    runtime, provider = _runtime(tmp_path)
    calls = 0

    def factory(route):  # noqa: ANN001, ANN202
        nonlocal calls
        calls += 1
        time.sleep(0.02)
        return provider

    runtime.provider_factory = factory
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda _: runtime.synthesize("Վճարման գումարը 192 000 դրամ է։", language="hy"),
                range(8),
            )
        )
    assert len(results) == 8
    assert calls == 1


def test_benchmark_packet_is_hash_bound_private_and_requires_complete_native_review(tmp_path):
    benchmark, benchmark_sha256 = load_benchmark(BENCHMARK)
    assert len(benchmark["utterances"]) == 12
    assert len(benchmark_sha256) == 64
    runtime, _ = _runtime(tmp_path)
    output = tmp_path / "packet"
    result = build_listening_packet(runtime=runtime, benchmark_path=BENCHMARK, output_dir=output)
    assert result["item_count"] == 12
    assert stat.S_IMODE(output.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in output.iterdir())
    with pytest.raises(VoiceTTSError, match="tts_review_contract_invalid"):
        evaluate_review(packet_path=output / "packet.json", review_path=output / "review.json")

    review = json.loads((output / "review.json").read_text(encoding="utf-8"))
    review["status"] = "NATIVE_LISTENING_COMPLETE"
    for decision in review["decisions"]:
        decision.update(
            {
                "accepted": True,
                "critical_number_errors": 0,
                "eastern_armenian_score": 5,
                "finance_pronunciation_correct": True,
                "naturalness_score": 5,
            }
        )
    (output / "review.json").write_text(
        json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    evaluated = evaluate_review(packet_path=output / "packet.json", review_path=output / "review.json")
    assert evaluated["status"] == "PASS_NATIVE_QUALITY"
    assert evaluated["metrics"]["critical_number_errors"] == 0
    assert "p95_full_response_ms" in evaluated["metrics"]
    assert "p95_first_audio_ms" not in evaluated["metrics"]


def test_review_read_errors_are_normalized(tmp_path):
    with pytest.raises(VoiceTTSError, match="tts_review_json_invalid"):
        evaluate_review(packet_path=tmp_path / "missing-packet.json", review_path=tmp_path / "missing-review.json")


def test_benchmark_refuses_overwrite(tmp_path):
    runtime, _ = _runtime(tmp_path)
    output = tmp_path / "packet"
    os.mkdir(output)
    with pytest.raises(VoiceTTSError, match="tts_packet_output_exists"):
        build_listening_packet(runtime=runtime, benchmark_path=BENCHMARK, output_dir=output)


_A1VOICE_REPO = "k2-fsa/OmniVoice"
_A1VOICE_REVISION = "c5fdb5ccb189668d56333f77ba2629f4cd7535f4"


def _voice_ref(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "reference.wav"
    path.write_bytes(_wav())
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _a1voice(tmp_path: Path, **overrides) -> A1VoiceProvider:  # noqa: ANN003
    ref_path, ref_sha = _voice_ref(tmp_path)
    kwargs = {
        "repository": _A1VOICE_REPO,
        "model_revision": _A1VOICE_REVISION,
        "voice_ref_path": ref_path,
        "voice_ref_sha256": ref_sha,
        "ref_text": "Բարև ձեզ",
        "language": "hy",
    }
    kwargs.update(overrides)
    return A1VoiceProvider(**kwargs)


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"language": "ru"}, "a1voice_language_not_certified"),
        ({"repository": "not-a-repo"}, "a1voice_repository_invalid"),
        ({"model_revision": "not-hex"}, "a1voice_revision_invalid"),
        ({"voice_ref_sha256": "z" * 64}, "voice_artifact_digest_invalid"),
        ({"ref_text": "   "}, "a1voice_ref_text_invalid"),
        ({"num_step": 0}, "a1voice_num_step_invalid"),
    ],
)
def test_a1voice_provider_rejects_unapproved_construction(tmp_path, overrides, code):  # noqa: ANN001
    with pytest.raises(VoiceTTSError, match=code):
        _a1voice(tmp_path, **overrides)


def test_a1voice_provider_verifies_reference_digest(tmp_path):
    ref_path, _ = _voice_ref(tmp_path)
    with pytest.raises(VoiceTTSError, match="voice_artifact_digest_mismatch"):
        _a1voice(tmp_path, voice_ref_path=ref_path, voice_ref_sha256="0" * 64)


def test_a1voice_provider_is_local_and_runtime_gated(tmp_path):
    provider = _a1voice(tmp_path)
    assert provider.provider_id == "a1voice_local"
    # torch/omnivoice are intentionally not a hard dependency of the certified
    # runtime yet, so synthesis fails closed with a normalized code until the
    # engine is installed (part of the exact-runtime-lock promotion blocker).
    with pytest.raises(VoiceTTSError, match="a1voice_runtime_unavailable"):
        provider.synthesize("Վճարումը 192 000 դրամ է։")
