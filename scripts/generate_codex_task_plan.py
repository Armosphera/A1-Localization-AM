#!/usr/bin/env python3
"""Render a Codex-ready task plan from data/governance/implementation_epics.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', default='data/governance/implementation_epics.json')
    parser.add_argument('--output', default='docs/codex_task_plan_generated.md')
    args = parser.parse_args()
    payload = json.loads(Path(args.input).read_text(encoding='utf-8'))
    lines = [
        '# Codex Task Plan - A1 Suite, built on Odoo Community 19 v0.6',
        '',
        'Use this task plan after reading `docs/project_goal_prompt_codex_5_6.md`. Every task must preserve the import-only finance rule, the no-Enterprise-code rule, and the local-only MCP discovery rule.',
        '',
    ]
    for epic in payload['epics']:
        lines.extend([
            f"## {epic['id']} — {epic['title']}",
            '',
            f"Priority: **{epic['priority']}**",
            f"Owner: **{epic['owner']}**",
            f"Status: **{epic['status']}**",
            f"Acceptance gate: **{epic['acceptance_gate']}**",
            '',
            f"Objective: {epic['objective']}",
            '',
            'Files to touch:',
        ])
        for file in epic['files']:
            lines.append(f'- `{file}`')
        lines.extend(['', 'Tests / evidence:'])
        for test in epic['tests']:
            lines.append(f'- {test}')
        lines.append('')
    Path(args.output).write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
    print(f'Generated {args.output}')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
