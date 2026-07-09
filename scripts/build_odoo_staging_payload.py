#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ACCOUNTING_TARGETS = {"account.move", "account.move.line", "account.account", "account.journal", "account.tax"}


def truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y", "approved"}


def load_map(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    approved = [r for r in rows if truthy(r.get("approved", ""))]
    for row in approved:
        target_model = (row.get("target_model") or "").strip()
        if target_model in ACCOUNTING_TARGETS or target_model.startswith("account."):
            raise ValueError(f"Accounting target model is forbidden: {target_model}")
    return approved


def transform_value(value, transform: str):
    if transform == "strip":
        return str(value).strip()
    if transform == "upper":
        return str(value).upper()
    if transform == "lower":
        return str(value).lower()
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a JSON-2/Odoo staging payload from reviewed field map and local legacy records JSON.")
    parser.add_argument("--records-json", required=True, help="JSON array of local legacy records. Keep this file inside LAN if it contains real data.")
    parser.add_argument("--field-map", required=True)
    parser.add_argument("--entity", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    records = json.loads(Path(args.records_json).read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise SystemExit("records-json must contain a JSON array")
    mapping = load_map(Path(args.field_map))
    output = []
    for source_record in records:
        payload = {}
        for row in mapping:
            source_field = row["source_field"]
            target_field = row["target_field"]
            if source_field not in source_record:
                continue
            payload[target_field] = transform_value(source_record[source_field], row.get("transform", "copy"))
        if payload:
            payload["_a1_source_entity"] = args.entity
            payload["_a1_source_hash"] = __import__("hashlib").sha256(json.dumps(source_record, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            output.append(payload)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": str(out), "records": len(output)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
