#!/usr/bin/env python3
"""Generate a markdown sprint board from A1 governance epics."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

DEFAULT_EPICS = Path('data/governance/implementation_epics.json')


def load_json(path: Path):
    with path.open('r', encoding='utf-8') as f:
        return json.load(f)


def render(epics_payload: dict) -> str:
    lines: list[str] = []
    lines.append('# A1 Suite, built on Odoo Community 19 - Implementation Sprint Board v0.7')
    lines.append('')
    lines.append('## Conclusion')
    lines.append('')
    lines.append('This board converts approved governance epics into implementation work that Codex or developers can execute in controlled increments. Live LAN discovery, real credentials and accounting writes remain outside the offline board.')
    lines.append('')
    lines.append('| Sprint | Epic | Objective | Gate | Status | Definition of Done |')
    lines.append('|---:|---|---|---|---|---|')
    for idx, epic in enumerate(epics_payload.get('epics', []), start=1):
        epic_id = epic.get('id', f'EPIC-{idx:03d}')
        title = epic.get('title') or epic.get('name') or 'Untitled epic'
        objective = epic.get('objective') or epic.get('description') or 'Implement approved scope.'
        gate = epic.get('acceptance_gate', 'TBD')
        dod = '; '.join(epic.get('acceptance_criteria', [])[:2]) if epic.get('acceptance_criteria') else 'Gate passes and tests are updated.'
        lines.append(f'| {idx} | {epic_id}: {title} | {objective} | {gate} | Planned | {dod} |')
    lines.append('')
    lines.append('## Guardrails')
    lines.append('')
    lines.append('- Do not use Odoo Enterprise source code.')
    lines.append('- Do not commit secrets.')
    lines.append('- Do not connect to the real legacy ERP from CI.')
    lines.append('- Do not enable accounting write models in Odoo.')
    lines.append('- Do not answer Legal RAG questions without citations.')
    lines.append('')
    return '\n'.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--epics', default=str(DEFAULT_EPICS))
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    payload = load_json(Path(args.epics))
    text = render(payload)
    Path(args.output).write_text(text, encoding='utf-8')
    print(f'[A1] wrote sprint board: {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
