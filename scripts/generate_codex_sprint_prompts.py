#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

TEMPLATE = """# {id}: {title}

## Objective
{objective}

## Context Rules
- Do not use Odoo Enterprise source code.
- Do not connect to the real legacy ERP unless the owner explicitly approves LAN discovery.
- Do not commit real credentials.
- Do not implement official accounting in Odoo.
- Block accounting write models: account.move, account.move.line, account.account, account.journal, account.tax.
- Prefer Odoo 19 JSON-2 for new integrations.

## Tasks
{tasks}

## Acceptance Criteria
{acceptance}

## Required Checks
```bash
make test
make policy
make e2e
python3 scripts/check_no_secrets.py .
```
"""

def bullet(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Codex sprint prompts from v0.7 backlog.")
    parser.add_argument("--backlog", default="data/governance/codex_sprint_backlog_v0.7.json")
    parser.add_argument("--out-dir", default="prompts/codex")
    args = parser.parse_args(argv)
    data = json.loads(Path(args.backlog).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    generated = []
    for sprint in data["sprints"]:
        text = TEMPLATE.format(
            id=sprint["id"], title=sprint["title"], objective=sprint["objective"],
            tasks=bullet(sprint.get("tasks", [])), acceptance=bullet(sprint.get("acceptance", [])),
        )
        path = out_dir / f"{sprint['id'].lower()}_{sprint['title'].lower().replace(' ', '_').replace('/', '_')}.md"
        path.write_text(text, encoding="utf-8")
        generated.append(str(path))
    print(json.dumps({"ok": True, "generated": generated}, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
