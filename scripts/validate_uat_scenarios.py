#!/usr/bin/env python3
"""Validate v0.6 UAT scenario definitions."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('path')
    args = parser.parse_args(argv)
    payload = json.loads(Path(args.path).read_text(encoding='utf-8'))
    scenarios = payload.get('scenarios', [])
    if len(scenarios) < 7:
        print('expected at least 7 UAT scenarios', file=sys.stderr)
        return 2
    ids = [s.get('id') for s in scenarios]
    if len(ids) != len(set(ids)):
        print('duplicate UAT scenario IDs', file=sys.stderr)
        return 2
    for scenario in scenarios:
        if not scenario.get('gate', '').startswith('GATE-'):
            print(f"scenario {scenario.get('id')} missing gate", file=sys.stderr)
            return 2
        if not scenario.get('steps') or not scenario.get('expected'):
            print(f"scenario {scenario.get('id')} missing steps/expected", file=sys.stderr)
            return 2
    print('A1 UAT scenarios OK')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
