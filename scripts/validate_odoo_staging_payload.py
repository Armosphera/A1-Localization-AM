#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

FORBIDDEN_KEYS = {"debit", "credit", "account_id", "journal_id", "tax_ids", "move_id", "account_code"}
FORBIDDEN_MODELS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate non-accounting Odoo staging payload safety.")
    parser.add_argument("payload_json")
    parser.add_argument("--entity", required=True)
    args = parser.parse_args()
    payload = json.loads(Path(args.payload_json).read_text(encoding="utf-8"))
    errors: list[str] = []
    if args.entity.startswith("account") or args.entity in FORBIDDEN_MODELS:
        errors.append(f"Forbidden accounting entity: {args.entity}")
    if not isinstance(payload, list):
        errors.append("Payload must be a JSON array")
    else:
        for idx, record in enumerate(payload, start=1):
            if not isinstance(record, dict):
                errors.append(f"Record {idx} is not an object")
                continue
            bad = sorted(k for k in record if k in FORBIDDEN_KEYS or k.startswith("account_"))
            if bad:
                errors.append(f"Record {idx} contains forbidden accounting keys: {bad}")
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"ok": True, "entity": args.entity, "records": len(payload)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
