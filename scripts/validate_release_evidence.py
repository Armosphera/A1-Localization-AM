#!/usr/bin/env python3
from __future__ import annotations
import argparse
from pathlib import Path

REQUIRED = ['SBOM SHA-256', 'Control checks', 'Boundaries confirmed', 'Deferred gates']

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('path')
    args = ap.parse_args()
    text = Path(args.path).read_text(encoding='utf-8')
    missing = [x for x in REQUIRED if x not in text]
    if missing:
        for m in missing: print('ERROR: missing', m)
        return 1
    if '| FAIL |' in text:
        print('ERROR: evidence contains failing controls')
        return 1
    print('Release evidence OK')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
