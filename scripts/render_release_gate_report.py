#!/usr/bin/env python3
"""Render a human-review release gate report from acceptance gate JSON."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default='data/governance/acceptance_gates.json')
    parser.add_argument('--output', default='/tmp/a1_release_gate_report.md')
    args = parser.parse_args()
    payload = json.loads(Path(args.input).read_text(encoding='utf-8'))
    lines = [
        '# A1 Suite, built on Odoo Community 19 - Release Gate Report Template',
        '',
        f"Version: {payload.get('version')}",
        '',
        'Each gate must be signed by the listed owner before production pilot.',
        '',
    ]
    for gate in payload['gates']:
        lines.extend([
            f"## {gate['id']} — {gate['phase']}",
            '',
            f"Owner: **{gate['owner']}**  ",
            f"Decision type: **{gate['decision']}**  ",
            'Status: `[ ] Not started  [ ] In review  [ ] Passed  [ ] Rejected`',
            '',
            'Criteria:',
        ])
        for criterion in gate['criteria']:
            lines.append(f'- [ ] {criterion}')
        lines.extend(['', 'Evidence:', '', '- ', '', 'Reviewer notes:', '', '- ', ''])
    Path(args.output).write_text('\n'.join(lines), encoding='utf-8')
    print(f'Rendered {args.output}')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
