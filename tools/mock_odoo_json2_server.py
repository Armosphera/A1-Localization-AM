#!/usr/bin/env python3
"""Small mock Odoo JSON-2 server for A1 offline contract tests.

This server is not a substitute for Odoo. It only validates request shape and
returns deterministic payloads for declared `/json/2/<model>/<method>` calls.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


def load_contract(path: Path) -> dict[str, Any]:
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def endpoint_index(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {endpoint['path']: endpoint for endpoint in contract.get('endpoints', [])}


class Json2MockHandler(BaseHTTPRequestHandler):
    contract: dict[str, Any] = {}
    endpoints: dict[str, dict[str, Any]] = {}

    def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover - keep tests quiet
        return

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(length) if length else b'{}'
        try:
            payload = json.loads(raw.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            self._send(400, {'ok': False, 'error': 'invalid_json'})
            return

        endpoint = self.endpoints.get(self.path)
        if not endpoint:
            self._send(404, {'ok': False, 'error': 'unknown_json2_endpoint', 'path': self.path})
            return

        if endpoint.get('method', 'POST') != 'POST':
            self._send(405, {'ok': False, 'error': 'method_not_allowed'})
            return

        self._send(200, {
            'ok': True,
            'mock': True,
            'endpoint': endpoint['name'],
            'mode': endpoint.get('mode'),
            'received_keys': sorted(payload.keys()),
            'default_enabled': endpoint.get('default_enabled'),
        })

    def do_GET(self) -> None:  # noqa: N802
        if self.path == '/healthz':
            self._send(200, {'ok': True, 'service': 'mock-odoo-json2'})
            return
        self._send(405, {'ok': False, 'error': 'post_required'})


def build_server(host: str, port: int, contract: dict[str, Any]) -> ThreadingHTTPServer:
    Json2MockHandler.contract = contract
    Json2MockHandler.endpoints = endpoint_index(contract)
    return ThreadingHTTPServer((host, port), Json2MockHandler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--contract', default='data/governance/odoo_json2_contract.json')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args(argv)
    contract = load_contract(Path(args.contract))
    server = build_server(args.host, args.port, contract)
    print(f'[A1] mock Odoo JSON-2 server listening on http://{args.host}:{args.port}')
    server.serve_forever()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
