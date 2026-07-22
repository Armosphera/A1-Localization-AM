"""The bridge stack check must distinguish running from working.

On 2026-07-22 the copilot gateway was found dead with its socket file still
on disk. The bridge process had 21h uptime and logged "serving 1 identity",
so every process-level check said healthy while the backend every /report,
/ask and /partner routes through was refusing connections. These tests pin
the distinction that matters: presence is not liveness.
"""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_bridge_stack import (  # noqa: E402
    Layer,
    check_http,
    check_process,
    check_unix_socket,
    overall,
)


def test_socket_file_present_but_refusing_is_reported_dead(tmp_path):
    """The exact 2026-07-22 outage: stale socket, nothing listening."""
    stale = tmp_path / "copilot.sock"
    stale.write_bytes(b"")  # a plain file standing in for an orphaned socket

    result = check_unix_socket("copilot", str(stale))

    assert result.ok is False
    assert "refus" in result.detail.lower() or "not a socket" in result.detail.lower()
    # Presence must never be mistaken for liveness.
    assert "exists" not in result.detail.lower() or result.ok is False


def test_missing_socket_is_dead_and_says_so(tmp_path):
    result = check_unix_socket("copilot", str(tmp_path / "absent.sock"))
    assert result.ok is False
    assert "missing" in result.detail.lower() or "no such" in result.detail.lower()


def test_live_socket_is_reported_ok():
    # Bind under a short base dir: macOS caps AF_UNIX paths at 104 bytes and
    # pytest's tmp_path routinely exceeds that.
    base = Path(tempfile.mkdtemp(dir="/tmp"))
    path = base / "live.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(path))
    server.listen(1)
    try:
        result = check_unix_socket("copilot", str(path))
        assert result.ok is True
        assert "accepts" in result.detail.lower()
    finally:
        server.close()
        shutil.rmtree(base, ignore_errors=True)


def test_http_probe_ok_and_failure():
    ok = check_http("odoo", "http://example.invalid/health",
                    opener=lambda url, timeout: 200)
    assert ok.ok is True

    def boom(url, timeout):
        raise OSError("connection refused")

    bad = check_http("odoo", "http://example.invalid/health", opener=boom)
    assert bad.ok is False
    assert "refused" in bad.detail.lower()

    non200 = check_http("odoo", "http://example.invalid/health",
                        opener=lambda url, timeout: 502)
    assert non200.ok is False
    assert "502" in non200.detail


def test_process_probe_uses_injected_lister():
    alive = check_process("bridge", "a1-telegram-bridge",
                          lister=lambda pat: [4242])
    assert alive.ok is True and "4242" in alive.detail

    dead = check_process("bridge", "a1-telegram-bridge", lister=lambda pat: [])
    assert dead.ok is False


def test_overall_fails_closed_when_a_required_layer_is_down():
    layers = [
        Layer("bridge", True, "pid 1", required=True),
        Layer("copilot", False, "connection refused", required=True),
        Layer("tts", True, "200", required=False),
    ]
    verdict = overall(layers)
    assert verdict["ok"] is False
    assert "copilot" in verdict["failed_required"]


def test_overall_tolerates_optional_layer_down():
    layers = [
        Layer("bridge", True, "pid 1", required=True),
        Layer("copilot", True, "connected", required=True),
        Layer("tts", False, "timeout", required=False),
    ]
    verdict = overall(layers)
    assert verdict["ok"] is True
    assert "tts" in verdict["degraded"]


def test_cli_emits_json_and_nonzero_exit_when_unhealthy(tmp_path):
    """A stale socket must make the CLI fail loudly, not print a happy summary."""
    stale = tmp_path / "copilot.sock"
    stale.write_bytes(b"")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/check_bridge_stack.py"),
         "--copilot-socket", str(stale),
         "--skip-process", "--skip-http", "--json"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode != 0
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert any(l["name"] == "copilot" and l["ok"] is False for l in payload["layers"])
