from __future__ import annotations

import hashlib
import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from a1_voice_tts import SynthesisReceipt, SynthesisResult, VoiceTTSError

from services.a1_tts import server as tts_server


class _Runtime:
    languages = ["hy"]
    manifest = SimpleNamespace(scope="local_evaluation", sha256="a" * 64)
    selection_sha256 = "b" * 64

    def synthesize(self, text, *, language, classification):  # noqa: ANN001, ANN201
        if language != "hy":
            raise VoiceTTSError("language_route_missing")
        assert classification == "operational"
        audio = b"RIFF-evaluation-wav"
        receipt = SynthesisReceipt(
            schema_version=1,
            status="evaluation_complete",
            scope="local_evaluation",
            language="hy",
            candidate_id="piper-gor-v3-evaluation",
            provider="piper_local",
            voice_id="hy_AM-gor-medium-v3",
            input_sha256=hashlib.sha256(text.encode()).hexdigest(),
            normalized_input_sha256="c" * 64,
            output_sha256=hashlib.sha256(audio).hexdigest(),
            content_type="audio/wav",
            audio_bytes=len(audio),
            latency_ms=1,
            selection_sha256=self.selection_sha256,
            manifest_sha256=self.manifest.sha256,
        )
        return SynthesisResult(audio=audio, receipt=receipt)


@pytest.fixture
def endpoint(monkeypatch):  # noqa: ANN001, ANN201
    monkeypatch.setattr(tts_server, "_runtime", _Runtime())
    monkeypatch.setattr(tts_server, "_runtime_error", None)
    monkeypatch.setattr(tts_server, "_runtime_loaded", True)
    httpd = tts_server.ThreadingHTTPServer(("127.0.0.1", 0), tts_server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_health_is_value_free_and_reports_exact_contract(endpoint):
    with urllib.request.urlopen(f"{endpoint}/health", timeout=5) as response:
        payload = json.loads(response.read())
    assert payload == {
        "languages": ["hy"],
        "manifest_sha256": "a" * 64,
        "scope": "local_evaluation",
        "selection_sha256": "b" * 64,
        "status": "evaluation_ready",
    }


def test_speak_returns_exact_candidate_and_never_falls_back(endpoint):
    request = urllib.request.Request(
        f"{endpoint}/speak?lang=hy",
        data="Վճարման գումարը 192 000 դրամ է։".encode(),
        headers={"Content-Type": "text/plain; charset=utf-8", "X-A1-Data-Class": "operational"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        assert response.read() == b"RIFF-evaluation-wav"
        assert response.headers["X-A1-TTS-Candidate"] == "piper-gor-v3-evaluation"
        assert response.headers["X-A1-TTS-Scope"] == "local_evaluation"

    request = urllib.request.Request(f"{endpoint}/speak?lang=en", data=b"Payment due")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=5)
    assert error.value.code == 503
    assert json.loads(error.value.read()) == {"error": "language_route_missing"}


def test_missing_manifest_is_disabled_not_implicitly_fallback(monkeypatch):
    tts_server.reset_runtime_for_tests()
    monkeypatch.delenv("A1_TTS_MANIFEST_PATH", raising=False)
    monkeypatch.delenv("A1_TTS_MANIFEST_CHECKSUM_PATH", raising=False)
    runtime, error = tts_server.runtime_state()
    assert runtime is None
    assert error == "runtime_manifest_not_configured"


def test_container_server_path_uses_bundled_contract_fallback():
    assert tts_server._repo_selection(Path("/app/server.py")) == (
        Path("/app/selection.json"),
        Path("/app/selection.sha256"),
    )


def test_malformed_query_is_rejected_without_dispatch(endpoint):
    request = urllib.request.Request(f"{endpoint}/speak?lang", data=b"text")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=5)
    assert error.value.code == 400
    assert json.loads(error.value.read()) == {"error": "query_invalid"}
