#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

HEADER = [
    "source_field",
    "source_label",
    "source_control_type",
    "source_candidate_entity",
    "sample_hash",
    "target_model",
    "target_field",
    "transform",
    "required",
    "approved",
    "notes",
]

TARGET_HINTS = {
    "partner": ("res.partner", "name"),
    "product": ("product.template", "name"),
    "stock": ("stock.quant", "quantity"),
    "document": ("", ""),
    "unknown": ("", ""),
}


def infer_target(control: dict) -> tuple[str, str]:
    entity = control.get("candidate_entity", "unknown")
    model, field = TARGET_HINTS.get(entity, ("", ""))
    hay = " ".join(str(control.get(k, "")) for k in ["name", "id", "label"]).lower()
    if entity == "partner":
        if "email" in hay:
            return "res.partner", "email"
        if "phone" in hay or "mobile" in hay:
            return "res.partner", "phone"
        if "tax" in hay or "tin" in hay or "vat" in hay:
            return "res.partner", "vat"
        if "code" in hay or "id" in hay:
            return "res.partner", "ref"
    if entity == "product":
        if "code" in hay or "sku" in hay or "barcode" in hay:
            return "product.template", "default_code"
        if "barcode" in hay:
            return "product.template", "barcode"
    return model, field


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a reviewable source-to-Odoo field map template from a redacted discovery artifact.")
    parser.add_argument("--discovery", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    artifact = json.loads(Path(args.discovery).read_text(encoding="utf-8"))
    rows = []
    for control in artifact.get("controls", []):
        if control.get("hidden"):
            continue
        source = control.get("name") or control.get("id")
        if not source:
            continue
        target_model, target_field = infer_target(control)
        rows.append({
            "source_field": source,
            "source_label": control.get("label", ""),
            "source_control_type": control.get("type") or control.get("tag", ""),
            "source_candidate_entity": control.get("candidate_entity", "unknown"),
            "sample_hash": control.get("value_hash", ""),
            "target_model": target_model,
            "target_field": target_field,
            "transform": "copy",
            "required": "false",
            "approved": "false",
            "notes": "Review manually before staging.",
        })
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"ok": True, "out": str(out), "rows": len(rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
