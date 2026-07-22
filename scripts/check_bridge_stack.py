#!/usr/bin/env python3
"""Verify the Telegram bridge stack is WORKING, not merely running.

Motivating incident (2026-07-22): the copilot gateway died leaving its unix
socket file on disk. The bridge process had 21 hours of uptime and was
logging "serving 1 identity(ies)", so every process-level and file-level
check reported healthy — while the backend that every /report, /ask and
/partner is routed through refused connections. Nobody noticed.

The rule this encodes: presence is not liveness. A socket is healthy only
if it accepts a connection; an HTTP service only if it answers 200; a
process only if it is actually there. Each layer is probed for the thing
that would fail a real request, and required layers fail the verdict
closed.

Offline-testable by construction: every probe takes an injectable
callable, so the checks can be exercised without a live stack.
"""
from __future__ import annotations

import argparse
import json
import socket
import stat
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path

DEFAULT_COPILOT_SOCKET = "/tmp/a1-copilot/copilot.sock"
DEFAULT_ODOO_HEALTH = "http://localhost:8069/web/health"
DEFAULT_VOICE = {
    "stt": "http://127.0.0.1:8091/health",
    "tts": "http://127.0.0.1:8092/health",
    "stt-guard": "http://127.0.0.1:8093/health",
}
CONNECT_TIMEOUT = 4.0


@dataclass
class Layer:
    name: str
    ok: bool
    detail: str
    required: bool = True


def _default_connect(path: str, timeout: float) -> None:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(path)
    finally:
        sock.close()


def check_unix_socket(name: str, path: str, *, connect=_default_connect,
                      required: bool = True, timeout: float = CONNECT_TIMEOUT) -> Layer:
    """A socket is healthy only if it accepts a connection.

    The file existing proves only that something once bound it — that is
    exactly the stale-socket state the motivating incident sat in.
    """
    target = Path(path)
    if not target.exists():
        return Layer(name, False, f"socket missing at {path}", required)
    try:
        mode = target.stat().st_mode
    except OSError as exc:  # pragma: no cover - stat failure is environmental
        return Layer(name, False, f"cannot stat {path}: {exc}", required)
    if not stat.S_ISSOCK(mode):
        return Layer(name, False, f"path is not a socket (stale file?): {path}", required)
    try:
        connect(path, timeout)
    except OSError as exc:
        return Layer(name, False, f"socket present but connection refused: {exc}", required)
    return Layer(name, True, f"accepts connections at {path}", required)


def _default_opener(url: str, timeout: float) -> int:
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
        return int(response.status)


def check_http(name: str, url: str, *, opener=_default_opener,
               required: bool = True, timeout: float = CONNECT_TIMEOUT) -> Layer:
    try:
        status = opener(url, timeout)
    except Exception as exc:  # noqa: BLE001 - any transport failure is "down"
        return Layer(name, False, f"unreachable: {exc}", required)
    if status != 200:
        return Layer(name, False, f"unhealthy status {status} from {url}", required)
    return Layer(name, True, f"200 from {url}", required)


def _default_lister(pattern: str) -> list[int]:
    result = subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True, check=False)
    return [int(line) for line in result.stdout.split() if line.strip().isdigit()]


def check_process(name: str, pattern: str, *, lister=_default_lister,
                  required: bool = True) -> Layer:
    pids = lister(pattern)
    if not pids:
        return Layer(name, False, f"no process matching {pattern!r}", required)
    return Layer(name, True, f"running: {', '.join(str(p) for p in pids)}", required)


def overall(layers: list[Layer]) -> dict:
    failed_required = [l.name for l in layers if l.required and not l.ok]
    degraded = [l.name for l in layers if not l.required and not l.ok]
    return {
        "ok": not failed_required,
        "failed_required": failed_required,
        "degraded": degraded,
        "layers": [asdict(l) for l in layers],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--copilot-socket", default=DEFAULT_COPILOT_SOCKET)
    parser.add_argument("--odoo-health", default=DEFAULT_ODOO_HEALTH)
    parser.add_argument("--skip-process", action="store_true",
                        help="skip process probes (for offline/CI use)")
    parser.add_argument("--skip-http", action="store_true",
                        help="skip HTTP probes (for offline/CI use)")
    parser.add_argument("--json", action="store_true", help="emit JSON only")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layers: list[Layer] = []

    if not args.skip_process:
        layers.append(check_process("bridge", "a1-telegram-bridge"))
    # The gateway is required: the bridge is model-off and serves nothing
    # without it, which is precisely the outage this script exists to catch.
    layers.append(check_unix_socket("copilot", args.copilot_socket))
    if not args.skip_http:
        layers.append(check_http("odoo", args.odoo_health))
        for name, url in DEFAULT_VOICE.items():
            # Voice is optional: text commands still work without it.
            layers.append(check_http(name, url, required=False))

    verdict = overall(layers)
    if args.json:
        print(json.dumps(verdict, indent=2))
    else:
        state = "HEALTHY" if verdict["ok"] else "UNHEALTHY"
        print(f"[bridge-stack] {state}")
        for layer in layers:
            mark = "ok  " if layer.ok else ("FAIL" if layer.required else "warn")
            print(f"  {mark} {layer.name}: {layer.detail}")
        if verdict["degraded"]:
            print(f"  degraded (non-blocking): {', '.join(verdict['degraded'])}")
    return 0 if verdict["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
