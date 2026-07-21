"""Remote STT backend of the dictation sidecar: opt-in, non-Armenian, safe.

The remote backend sends audio off the machine, so its guarantees are as much
security properties as features: Armenian never leaves, nothing leaves unless
explicitly configured, and a provider fault degrades to the local model rather
than failing the request.
"""

import importlib.util
from pathlib import Path

SERVER = (Path(__file__).resolve().parents[1]
          / "services" / "a1_dictation" / "server.py")


def _load(monkeypatch, **env):
    """Import server.py fresh under a given environment."""
    for key in [k for k in dict(__import__("os").environ) if k.startswith("A1_DICTATION_")]:
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    spec = importlib.util.spec_from_file_location("a1_dictation_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_armenian_and_auto_are_dropped_from_the_configured_language_set(monkeypatch):
    # Even when the operator lists them, neither known Armenian nor an unknown
    # language clip may enter the remote-eligible set.
    srv = _load(monkeypatch, A1_DICTATION_REMOTE_LANGS="hy,ru,en,ar,auto")
    assert "hy" not in srv.REMOTE_LANGS
    assert "auto" not in srv.REMOTE_LANGS
    assert frozenset({"ru", "en", "ar"}) == srv.REMOTE_LANGS


def test_armenian_is_refused_in_code_even_if_it_reaches_the_set(monkeypatch):
    # Defense in depth: force hy into the set and a key present; still refused.
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru")
    srv.REMOTE_LANGS = frozenset({"hy", "ru"})  # simulate a careless refactor
    srv._remote_key = "sk-test"
    assert srv.remote_eligible("hy") is False
    assert srv.remote_eligible("ru") is True


def test_remote_is_off_without_url_or_key(monkeypatch):
    # No config at all -> disabled.
    srv = _load(monkeypatch)
    srv._remote_key = ""
    assert srv.remote_eligible("ru") is False
    # URL but no key -> still disabled: it must not half-enable.
    srv2 = _load(monkeypatch,
                 A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                 A1_DICTATION_REMOTE_LANGS="ru")
    srv2._remote_key = ""
    assert srv2.remote_eligible("ru") is False


def test_only_configured_languages_are_eligible(monkeypatch):
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru,en")
    srv._remote_key = "sk-test"
    assert srv.remote_eligible("ru") is True
    assert srv.remote_eligible("en") is True
    assert srv.remote_eligible("ar") is False  # not listed
    assert srv.remote_eligible("de") is False  # never configured


def test_key_is_read_from_its_file_not_the_environment(monkeypatch, tmp_path):
    key_file = tmp_path / "openrouter.key"
    key_file.write_text("sk-from-file\n", encoding="utf-8")
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_STT_KEY_FILE=str(key_file),
                A1_DICTATION_REMOTE_LANGS="ru")
    assert srv.load_remote_key() == "sk-from-file"
    # A missing file disables remote rather than raising.
    srv2 = _load(monkeypatch,
                 A1_DICTATION_REMOTE_STT_KEY_FILE=str(tmp_path / "absent"))
    assert srv2.load_remote_key() == ""


def test_remote_transcribe_returns_none_on_provider_failure(monkeypatch):
    # A network/provider fault must become None so the caller uses the local
    # model; it must never raise out of the request handler.
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru")
    srv._remote_key = "sk-test"

    def boom(*_a, **_k):
        raise OSError("connection refused")

    monkeypatch.setattr(srv.urllib.request, "urlopen", boom)
    assert srv.remote_transcribe(b"audio", "ru") is None


def test_remote_transcribe_parses_openai_shape(monkeypatch):
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru")
    srv._remote_key = "sk-test"

    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return b'{"text": "\\u041f\\u043e\\u043a\\u0430\\u0436\\u0438", "language": "ru"}'

    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        captured["auth"] = request.headers.get("Authorization")
        captured["ctype"] = request.headers.get("Content-type")
        return _Resp()

    monkeypatch.setattr(srv.urllib.request, "urlopen", fake_urlopen)
    text, lang = srv.remote_transcribe(b"audio-bytes", "ru")
    assert text == "Покажи"
    assert lang == "ru"
    assert captured["auth"] == "Bearer sk-test"
    assert captured["ctype"].startswith("multipart/form-data; boundary=")


def test_empty_provider_text_falls_back(monkeypatch):
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru")
    srv._remote_key = "sk-test"

    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"text": ""}'

    monkeypatch.setattr(srv.urllib.request, "urlopen",
                        lambda *a, **k: _Resp())
    assert srv.remote_transcribe(b"audio", "ru") is None


def test_auto_never_sends_unknown_audio_to_remote(monkeypatch):
    # The clip may be Armenian, so provider-side language detection is too late
    # to enforce the local-only boundary.
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="auto")
    srv._remote_key = "sk-test"
    assert srv.remote_eligible("auto") is False
    srv.REMOTE_LANGS = frozenset({"auto", "ru"})  # simulate bad live config
    assert srv.remote_eligible("auto") is False


# --- selectable engine (backend param) -------------------------------------

def test_backend_local_forces_local_even_when_remote_is_eligible(monkeypatch):
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru,en")
    srv._remote_key = "sk-test"
    # ru is fully eligible, but the caller asked for local.
    assert srv.use_remote("local", "ru") is False
    assert srv.use_remote("auto", "ru") is True
    assert srv.use_remote("remote", "ru") is True


def test_backend_choice_cannot_override_the_armenian_exclusion(monkeypatch):
    srv = _load(monkeypatch,
                A1_DICTATION_REMOTE_STT_URL="https://x/audio/transcriptions",
                A1_DICTATION_REMOTE_LANGS="ru")
    srv.REMOTE_LANGS = frozenset({"hy", "auto", "ru"})  # even if misconfigured
    srv._remote_key = "sk-test"
    for backend in ("auto", "remote", "local"):
        assert srv.use_remote(backend, "hy") is False
        assert srv.use_remote(backend, "auto") is False


def test_backend_remote_without_config_resolves_to_local(monkeypatch):
    srv = _load(monkeypatch)  # nothing configured
    srv._remote_key = ""
    assert srv.use_remote("remote", "ru") is False
    assert srv.use_remote("auto", "ru") is False
