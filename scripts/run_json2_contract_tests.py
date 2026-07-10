#!/usr/bin/env python3
"""Run offline contract tests for the A1 Odoo JSON-2 integration surface."""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.mock_odoo_json2_server import build_server, load_contract

ACCOUNTING_DENYLIST = {'account.move', 'account.move.line', 'account.account', 'account.journal', 'account.tax'}
WRITE_LIKE_MODES = {'staging', 'controlled_apply', 'finance_import'}


def fail(message: str) -> None:
    raise AssertionError(message)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])


def validate_contract(contract: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    if contract.get('base') != '/json/2':
        fail('contract base must be /json/2')
    messages.append('base path is /json/2')

    endpoints = contract.get('endpoints', [])
    if not endpoints:
        fail('contract must define endpoints')
    names = [e.get('name') for e in endpoints]
    if len(names) != len(set(names)):
        fail('endpoint names must be unique')

    for endpoint in endpoints:
        path = endpoint.get('path', '')
        if not path.startswith('/json/2/'):
            fail(f"endpoint {endpoint.get('name')} path must start with /json/2/")
        if endpoint.get('method') != 'POST':
            fail(f"endpoint {endpoint.get('name')} must use POST")
        allowed = set(endpoint.get('allowed_targets', []))
        if allowed & ACCOUNTING_DENYLIST:
            fail(f"endpoint {endpoint.get('name')} allows denied accounting targets: {sorted(allowed & ACCOUNTING_DENYLIST)}")
        if endpoint.get('mode') in WRITE_LIKE_MODES and endpoint.get('default_enabled') is True:
            fail(f"endpoint {endpoint.get('name')} is write-like and must be disabled by default")
    messages.append(f'{len(endpoints)} endpoints pass static contract checks')
    return messages


def post_json(url: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return int(res.status), json.loads(res.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode('utf-8', errors='replace')
        return int(exc.code), json.loads(raw or '{}')


def run_mock_tests(contract: dict[str, Any]) -> list[str]:
    port = free_port()
    server = build_server('127.0.0.1', port, contract)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{port}'
    messages: list[str] = []
    try:
        for endpoint in contract['endpoints']:
            status, payload = post_json(base + endpoint['path'], {'contract_test': True, 'endpoint': endpoint['name']})
            if status != 200 or not payload.get('ok'):
                fail(f"mock endpoint failed: {endpoint['name']} status={status} payload={payload}")
            if payload.get('endpoint') != endpoint['name']:
                fail(f"mock endpoint mismatch for {endpoint['name']}")
        messages.append(f"{len(contract['endpoints'])} declared endpoints respond in mock server")

        status, payload = post_json(base + '/json/2/account.move/create', {'blocked': True})
        if status != 404:
            fail('unknown/accounting endpoint must not be available in mock contract')
        messages.append('unknown accounting endpoint is rejected')
    finally:
        server.shutdown()
        thread.join(timeout=5)
    return messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--contract', default='data/governance/odoo_json2_contract.json')
    parser.add_argument('--mock', action='store_true')
    args = parser.parse_args(argv)
    contract = load_contract(Path(args.contract))
    try:
        for message in validate_contract(contract):
            print(f'[A1] {message}')
        if args.mock:
            for message in run_mock_tests(contract):
                print(f'[A1] {message}')
    except AssertionError as exc:
        print(f'[A1] JSON-2 contract test failed: {exc}')
        return 2
    print('[A1] JSON-2 contract tests OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
