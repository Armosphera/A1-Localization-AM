from __future__ import annotations

import json
import stat
import subprocess
from pathlib import Path

import pytest
from a1_voice_wav_am import (
    A1WavVoicePipeline,
    HttpResponse,
    WavAmClient,
    WavAmError,
    WavAmSettings,
    load_api_contract,
    preflight,
)
from a1_voice_wav_am.bootstrap import build_contract

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services" / "a1_voice_wav_am"


class FakeTransport:
    def __init__(self, responses: list[HttpResponse]) -> None:
        self.responses = responses
        self.requests = []

    def send(self, request):
        self.requests.append(request)
        return self.responses.pop(0)


class FakeAgentResponse:
    status = "success"
    summary = "A1 synthetic answer"

    def materialize(self):
        return {
            "status": self.status,
            "summary": self.summary,
            "next_actions": ["Review synthetic evidence."],
            "artifacts": [],
        }


class FakeAgent:
    def __init__(self) -> None:
        self.calls = []

    def handle(self, message, *, context, locale=None):
        self.calls.append((message, context, locale))
        return FakeAgentResponse()


def _contract(tmp_path: Path):
    path = tmp_path / "contract.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "provider": "wav.am",
                "documentation_sha256": "a" * 64,
                "base_url": "https://wav.am",
                "authentication": {"header": "Authorization", "prefix": "Bearer "},
                "stt": {
                    "method": "POST",
                    "path": "/documented/v1/stt",
                    "request_encoding": "multipart/form-data",
                    "response_encoding": "application/json",
                    "input_field": "audio",
                    "language_or_voice_field": "language",
                    "result_field": "text",
                },
                "tts": {
                    "method": "POST",
                    "path": "/documented/v1/tts",
                    "request_encoding": "application/json",
                    "response_encoding": "audio/*",
                    "input_field": "text",
                    "language_or_voice_field": "voice",
                    "result_field": "audio",
                },
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    return load_api_contract(path.resolve())


def _token(tmp_path: Path) -> Path:
    path = tmp_path / "token"
    path.write_text("synthetic-token-value", encoding="utf-8")
    path.chmod(0o600)
    return path.resolve()


def test_defaults_are_disabled_and_token_environment_is_forbidden() -> None:
    result = preflight(WavAmSettings.from_env({}))
    assert result["status"] == "disabled"
    assert result["artifacts"]["provider"] == "wav.am"
    with pytest.raises(WavAmError, match="token_environment_forbidden"):
        WavAmSettings.from_env({"A1_WAV_AM_API_TOKEN": "do-not-put-secrets-here"})


def test_tracked_evaluation_policy_keeps_customer_audio_and_production_disabled() -> None:
    policy = json.loads((ROOT / "data/governance/wav_am_evaluation_v1.json").read_text(encoding="utf-8"))
    assert policy["adapter_version"] == (SERVICE_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    assert policy["customer_audio_mechanically_blocked"] is True
    assert policy["customer_production_enabled"] is False
    assert policy["production_eligible"] is False
    assert "signed_provider_customer_release_tuple_missing" in policy["promotion_blockers"]


def test_preflight_is_ready_only_for_explicit_synthetic_evaluation(tmp_path: Path) -> None:
    contract_path = tmp_path / "contract.json"
    contract = _contract(tmp_path)
    settings = WavAmSettings(
        enabled=True,
        api_contract_path=contract_path.resolve(),
        api_contract_sha256=contract.sha256,
        token_file=_token(tmp_path),
        synthetic_evaluation_approved=True,
    )
    result = preflight(settings)
    assert result["status"] == "ready_for_synthetic_evaluation"
    assert result["artifacts"]["api_contract_sha256"] == contract.sha256
    assert "synthetic-token-value" not in json.dumps(result)


def test_customer_audio_requires_all_approval_gates() -> None:
    settings = WavAmSettings(enabled=True, synthetic_evaluation_approved=True)
    settings.assert_data_allowed("synthetic")
    with pytest.raises(WavAmError, match="real_data_not_approved"):
        settings.assert_data_allowed("approved_customer")
    fully_asserted = WavAmSettings(
        enabled=True,
        real_data_approved=True,
        data_processing_approved=True,
        commercial_rights_approved=True,
    )
    with pytest.raises(WavAmError, match="signed_provider_release_tuple_required"):
        fully_asserted.assert_data_allowed("approved_customer")


def test_schema_driven_stt_and_tts_do_not_guess_endpoints(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    settings = WavAmSettings(
        enabled=True,
        api_contract_path=(tmp_path / "contract.json").resolve(),
        api_contract_sha256=contract.sha256,
        token_file=_token(tmp_path),
        synthetic_evaluation_approved=True,
    )
    transport = FakeTransport(
        [
            HttpResponse(200, {"Content-Type": "application/json"}, '{"text":"Բարեւ աշխարհ"}'.encode()),
            HttpResponse(200, {"Content-Type": "audio/wav"}, b"RIFF-synthetic-audio"),
        ]
    )
    client = WavAmClient(settings=settings, contract=contract, transport=transport)

    transcript = client.transcribe(b"RIFF-synthetic-input")
    speech = client.synthesize("Բարեւ աշխարհ", voice_id="documented-voice")

    assert transcript.text == "Բարեւ աշխարհ"
    assert transport.requests[0].url == "https://wav.am/documented/v1/stt"
    assert speech.content_type == "audio/wav"
    assert transport.requests[1].url == "https://wav.am/documented/v1/tts"
    assert speech.output_sha256


def test_voice_pipeline_keeps_wav_outside_the_agent_tool_boundary(tmp_path: Path) -> None:
    transport = FakeTransport(
        [
            HttpResponse(200, {"Content-Type": "application/json"}, '{"text":"Ստուգիր վիճակը"}'.encode()),
            HttpResponse(200, {"Content-Type": "audio/wav"}, b"RIFF-synthetic-answer"),
        ]
    )
    speech = WavAmClient(
        settings=WavAmSettings(
            enabled=True,
            api_contract_sha256=_contract(tmp_path).sha256,
            token_file=_token(tmp_path),
            synthetic_evaluation_approved=True,
        ),
        contract=load_api_contract((tmp_path / "contract.json").resolve()),
        transport=transport,
    )
    agent = FakeAgent()
    turn = A1WavVoicePipeline(speech=speech, agent=agent).handle_turn(
        b"RIFF-synthetic-input",
        context={"trusted": True},
        voice_id="documented-voice",
    )

    assert agent.calls == [("Ստուգիր վիճակը", {"trusted": True}, "hy_AM")]
    assert b"A1 synthetic answer" in transport.requests[1].body
    assert "trusted" not in transport.requests[1].body.decode("utf-8")
    assert turn.observation()["artifacts"]["provider"] == "wav.am"
    assert "audio" not in turn.observation()


def test_contract_rejects_unpinned_or_insecure_schema(tmp_path: Path) -> None:
    _contract(tmp_path)
    path = tmp_path / "contract.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    value["base_url"] = "http://wav.am"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(WavAmError, match="base_url_invalid"):
        load_api_contract(path.resolve())


def test_token_file_must_be_owner_only(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    token = _token(tmp_path)
    token.chmod(0o644)
    client = WavAmClient(
        settings=WavAmSettings(
            enabled=True,
            api_contract_sha256=contract.sha256,
            token_file=token,
            synthetic_evaluation_approved=True,
        ),
        contract=contract,
        transport=FakeTransport([]),
    )
    with pytest.raises(WavAmError, match="token_file_permissions_invalid"):
        client.transcribe(b"RIFF-synthetic-input")


def test_contract_digest_is_required_and_must_match(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    token = _token(tmp_path)
    missing = preflight(
        WavAmSettings(
            enabled=True,
            api_contract_path=(tmp_path / "contract.json").resolve(),
            token_file=token,
            synthetic_evaluation_approved=True,
        )
    )
    assert "api_contract_digest_missing" in missing["next_actions"]
    mismatch = preflight(
        WavAmSettings(
            enabled=True,
            api_contract_path=(tmp_path / "contract.json").resolve(),
            api_contract_sha256="b" * 64,
            token_file=token,
            synthetic_evaluation_approved=True,
        )
    )
    assert "api_contract_digest_mismatch" in mismatch["next_actions"]
    with pytest.raises(WavAmError, match="api_contract_digest_mismatch"):
        WavAmClient(
            settings=WavAmSettings(
                enabled=True,
                api_contract_sha256="b" * 64,
                token_file=token,
                synthetic_evaluation_approved=True,
            ),
            contract=contract,
            transport=FakeTransport([]),
        )


def test_contract_and_token_symlinks_are_rejected(tmp_path: Path) -> None:
    contract = _contract(tmp_path)
    contract_link = tmp_path / "contract-link.json"
    contract_link.symlink_to(tmp_path / "contract.json")
    with pytest.raises(WavAmError, match="api_contract_unreadable"):
        load_api_contract(contract_link.absolute())

    token = _token(tmp_path)
    token_link = tmp_path / "token-link"
    token_link.symlink_to(token)
    client = WavAmClient(
        settings=WavAmSettings(
            enabled=True,
            api_contract_sha256=contract.sha256,
            token_file=token_link.absolute(),
            synthetic_evaluation_approved=True,
        ),
        contract=contract,
        transport=FakeTransport([]),
    )
    with pytest.raises(WavAmError, match="token_file_unreadable"):
        client.transcribe(b"RIFF-synthetic-input")


def test_stt_response_rejects_duplicate_keys_and_supports_documented_nested_result(tmp_path: Path) -> None:
    contract_path = tmp_path / "contract.json"
    _contract(tmp_path)
    value = json.loads(contract_path.read_text(encoding="utf-8"))
    value["stt"]["result_field"] = "result.text"
    contract_path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    contract_path.chmod(0o600)
    contract = load_api_contract(contract_path.resolve())
    settings = WavAmSettings(
        enabled=True,
        api_contract_sha256=contract.sha256,
        token_file=_token(tmp_path),
        synthetic_evaluation_approved=True,
    )
    duplicate = WavAmClient(
        settings=settings,
        contract=contract,
        transport=FakeTransport(
            [HttpResponse(200, {"Content-Type": "application/json"}, b'{"result":{"text":"one","text":"two"}}')]
        ),
    )
    with pytest.raises(WavAmError, match="stt_response_invalid"):
        duplicate.transcribe(b"RIFF-synthetic-input")

    nested = WavAmClient(
        settings=settings,
        contract=contract,
        transport=FakeTransport(
            [HttpResponse(200, {"Content-Type": "application/json"}, '{"result":{"text":"Բարեւ"}}'.encode())]
        ),
    )
    assert nested.transcribe(b"RIFF-synthetic-input").text == "Բարեւ"


def test_contract_builder_binds_official_documentation_and_refuses_overwrite(tmp_path: Path) -> None:
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    documentation = private / "official-api.export"
    documentation.write_text("Synthetic official API export fixture", encoding="utf-8")
    output = private / "wav-contract.json"

    result = build_contract(
        documentation_path=documentation.resolve(),
        output_path=output.resolve(),
        base_url="https://wav.am",
        stt_path="/documented/v1/stt",
        stt_audio_field="audio",
        stt_language_field="language",
        stt_result_field="text",
        tts_path="/documented/v1/tts",
        tts_text_field="text",
        tts_voice_field="voice",
    )

    assert result["status"] == "success"
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert load_api_contract(output.resolve()).documentation_sha256 == result["artifacts"]["documentation_sha256"]
    with pytest.raises(WavAmError, match="api_contract_write_failed"):
        build_contract(
            documentation_path=documentation.resolve(),
            output_path=output.resolve(),
            base_url="https://wav.am",
            stt_path="/documented/v1/stt",
            stt_audio_field="audio",
            stt_language_field="language",
            stt_result_field="text",
            tts_path="/documented/v1/tts",
            tts_text_field="text",
            tts_voice_field="voice",
        )


def test_synthetic_voice_turn_launcher_fails_closed_without_private_provider_config(tmp_path: Path) -> None:
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    audio = private / "synthetic.wav"
    audio.write_bytes(b"RIFF-synthetic-input")
    output = private / "answer.wav"
    completed = subprocess.run(
        [
            str(SERVICE_ROOT / "bin/a1-wav-voice-turn"),
            "--input",
            str(audio.resolve()),
            "--output",
            str(output.resolve()),
            "--voice-id",
            "documented-voice",
            "--actor-id",
            "1",
            "--company-id",
            "1",
            "--confirm-synthetic",
        ],
        cwd="/",
        env={"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        check=False,
        timeout=10,
    )
    payload = json.loads(completed.stdout)
    assert completed.returncode == 2
    assert payload["status"] == "error"
    assert payload["error"]["code"] == "api_contract_missing"
    assert not output.exists()
    assert completed.stderr == b""
