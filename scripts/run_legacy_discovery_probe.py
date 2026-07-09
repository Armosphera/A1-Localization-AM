#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "libs" / "a1_legacy_discovery"))

from a1_legacy_discovery.html_probe import discover_html  # noqa: E402
from a1_legacy_discovery.redaction import contains_unredacted_secret  # noqa: E402


def fetch_url(url: str, *, timeout: int = 10) -> str:
    req = Request(url, headers={"User-Agent": "A1-Legacy-Discovery-Probe/0.5"})
    with urlopen(req, timeout=timeout) as response:  # nosec - local operator-approved URL only
        content_type = response.headers.get("content-type", "")
        charset = "utf-8"
        if "charset=" in content_type:
            charset = content_type.split("charset=", 1)[1].split(";", 1)[0].strip()
        return response.read().decode(charset or "utf-8", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a supervised, redacted, read-only discovery probe for the local legacy ERP.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--fixture-html", help="Parse a local HTML fixture instead of making a network request.")
    source.add_argument("--url", help="Approved local legacy ERP URL. Network mode requires --approved and LEGACY_ERP_REAL_DISCOVERY_APPROVED=true.")
    parser.add_argument("--fragment", default="", help="Client-side fragment/context, e.g. #5781982. Fragments are not sent over HTTP but are recorded in metadata.")
    parser.add_argument("--out", required=True, help="Output JSON artifact path.")
    parser.add_argument("--approved", action="store_true", help="Operator confirms this is an approved local LAN read-only discovery window.")
    parser.add_argument("--timeout", type=int, default=10)
    args = parser.parse_args()

    if args.fixture_html:
        html = Path(args.fixture_html).read_text(encoding="utf-8")
        artifact = discover_html(html, url="fixture://" + args.fixture_html, fragment=args.fragment, source="fixture")
    else:
        if not args.approved or os.environ.get("LEGACY_ERP_REAL_DISCOVERY_APPROVED", "").lower() not in {"1", "true", "yes", "y"}:
            raise SystemExit("Network discovery is blocked. Use --approved and LEGACY_ERP_REAL_DISCOVERY_APPROVED=true during an approved local discovery window.")
        if not (args.url.startswith("http://172.") or args.url.startswith("http://10.") or args.url.startswith("http://192.168.") or args.url.startswith("http://127.") or args.url.startswith("http://localhost")):
            raise SystemExit("Only private/local URLs are allowed in this discovery probe.")
        html = fetch_url(args.url, timeout=args.timeout)
        artifact = discover_html(html, url=args.url, fragment=args.fragment, source="local_lan_probe")

    text = json.dumps(artifact, ensure_ascii=False, indent=2)
    if contains_unredacted_secret(text):
        raise SystemExit("Discovery artifact failed secret redaction check; refusing to write output.")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out), "summary": artifact["summary"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
