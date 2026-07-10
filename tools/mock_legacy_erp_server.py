#!/usr/bin/env python3
"""Offline mock legacy ERP page server for discovery tooling tests."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class MockLegacyHandler(BaseHTTPRequestHandler):
    fixture_html: str = '<html><body>mock legacy ERP</body></html>'

    def log_message(self, fmt, *args):  # pragma: no cover
        return

    def do_GET(self):  # noqa: N802
        body = self.fixture_html.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixture-html', default='tests/fixtures/legacy_html/main_aspx_record_fixture.html')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args(argv)
    MockLegacyHandler.fixture_html = Path(args.fixture_html).read_text(encoding='utf-8')
    server = ThreadingHTTPServer((args.host, args.port), MockLegacyHandler)
    print(f'[A1] mock legacy ERP server listening on http://{args.host}:{args.port}')
    server.serve_forever()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
