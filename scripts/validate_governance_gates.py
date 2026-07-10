#!/usr/bin/env python3
"""Lightweight validator for data/governance/release_gates.yml without external YAML dependency."""
from __future__ import annotations
import argparse, re, sys
from pathlib import Path

REQUIRED_IDS = {f'GATE-{i:02d}' for i in range(0, 11)}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('path')
    args = parser.parse_args(argv)
    text = Path(args.path).read_text(encoding='utf-8')
    ids = set(re.findall(r'id:\s*(GATE-\d{2}(?:-[A-Z-]+)?)', text))
    normalized = {i[:7] for i in ids}
    missing = REQUIRED_IDS - normalized
    if missing:
        print('missing gates: ' + ', '.join(sorted(missing)), file=sys.stderr)
        return 2
    if text.count('owner:') < 11 or text.count('evidence:') < 11:
        print('each gate must include owner and evidence', file=sys.stderr)
        return 2
    print('A1 release gates OK')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
