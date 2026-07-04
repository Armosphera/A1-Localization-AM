#!/usr/bin/env python3
"""Generate the blank operator evidence bundle template for Odoo Armenia.

The output is intentionally import-compatible with the `l10n_am_oc` bundle
intake preview wizard, but it contains only blank answer slots. Filled answer
bodies should remain outside git unless the owner explicitly approves another
private storage policy.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


ITEM_XML = "custom-addons/l10n_am_oc/data/operator_checklist_items.xml"


def _field(record: ET.Element, name: str) -> str:
    field = record.find(f"./field[@name='{name}']")
    if field is None or field.text is None:
        return ""
    return field.text.strip()


def _answer_keys(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def load_items(path: Path) -> list[dict]:
    tree = ET.parse(path)
    items = []
    for record in tree.findall(".//record[@model='l10n_am_oc.item']"):
        answer_key_text = _field(record, "answer_key_text")
        keys = _answer_keys(answer_key_text)
        if not keys:
            continue
        sequence = _field(record, "sequence")
        items.append({
            "id": record.attrib.get("id", ""),
            "name": _field(record, "name"),
            "description": _field(record, "description"),
            "category": _field(record, "category"),
            "target_module": _field(record, "target_module"),
            "priority": _field(record, "priority") or "1",
            "sequence": int(sequence or 0),
            "state": "open",
            "blocking_gate": _field(record, "blocking_gate"),
            "answer_keys": keys,
            "evidence_required": _field(record, "evidence_required"),
            "completion_criteria": _field(record, "completion_criteria"),
            "safety_notes": _field(record, "safety_notes"),
        })
    return sorted(items, key=lambda item: (item["sequence"], item["id"]))


def load_sync_check(path: Path) -> dict:
    if not path.exists():
        return {"generated_at": "", "evaluation": {"overall": "missing_sync_check"}}
    return json.loads(path.read_text(encoding="utf-8"))


def build_template(items: list[dict], sync_check: dict | None = None) -> dict:
    sync_check = sync_check or {}
    payload_items = []
    for item in items:
        payload_items.append({
            "id": item["id"],
            "name": item["name"],
            "state": item["state"],
            "category": item["category"],
            "target_module": item["target_module"],
            "priority": item["priority"],
            "sequence": item["sequence"],
            "blocking_gate": item["blocking_gate"],
            "answer_keys": item["answer_keys"],
            "evidence_required": item["evidence_required"],
            "completion_criteria": item["completion_criteria"],
            "safety_notes": item["safety_notes"],
            "answer_template": {
                "checklist_item": item["name"],
                "category": item["category"],
                "target_module": item["target_module"],
                "blocking_gate": item["blocking_gate"],
                "answers": {key: "" for key in item["answer_keys"]},
                "evidence": "",
                "owner_notes": "",
            },
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_sync_check_generated_at": sync_check.get("generated_at", ""),
        "overall_status": sync_check.get("evaluation", {}).get("overall", "unknown"),
        "source_kind": "operator_supplied",
        "item_count": len(payload_items),
        "answer_key_count_total": sum(len(item["answer_keys"]) for item in items),
        "filled_answer_count": 0,
        "answer_body_filled": False,
        "items": payload_items,
        "safety": {
            "read_only": True,
            "blank_template": True,
            "operator_supplied_import_template": True,
            "stores_filled_answer_bodies": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "calls_external_services": False,
            "posts_journals": False,
            "runs_model_calls": False,
            "imports_source_rows": False,
        },
    }


def render_markdown(template: dict) -> str:
    lines = [
        "# Odoo Armenia Operator Evidence Bundle Template",
        "",
        f"Generated: `{template['generated_at']}`",
        f"Source sync check generated: `{template['source_sync_check_generated_at'] or 'unknown'}`",
        f"Overall status: `{template['overall_status']}`",
        f"Source kind for import: `{template['source_kind']}`",
        (
            f"Items: `{template['item_count']}`; answer keys: "
            f"`{template['answer_key_count_total']}`; filled answers: "
            f"`{template['filled_answer_count']}`."
        ),
        "",
        "Fill the blank values in the JSON artifact, then import it through "
        "`Operator Checklist > Answer Bundles > Import Bundle Preview` with "
        "`source_kind` set to `operator_supplied`.",
        "",
        "## Items",
        "",
    ]
    for item in template["items"]:
        lines.extend([
            f"### {item['name']}",
            "",
            f"Target module: `{item['target_module']}`",
            f"Blocking gate: `{item['blocking_gate']}`",
            f"Evidence required: {item['evidence_required']}",
            "",
            "Blank answer keys:",
        ])
        lines.extend(f"- `{key}`" for key in item["answer_template"]["answers"])
        lines.extend([
            "- `evidence`",
            "- `owner_notes`",
            "",
        ])
    lines.extend([
        "## Safety",
        "",
        "- Blank template only.",
        "- Import-compatible with the no-body bundle preview wizard.",
        "- Does not store filled answer bodies.",
        "- Does not create Odoo records by itself.",
        "- Does not clear owner gates.",
        "- Does not call external services or AI models.",
        "- Does not post journals, file returns, or import source rows.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Workspace root.")
    parser.add_argument("--item-xml", default=ITEM_XML, help="Checklist item XML path.")
    parser.add_argument(
        "--sync-check",
        default="docs/odoo-armenia-sync-check-latest.json",
        help="Path to the current sync-check JSON.",
    )
    parser.add_argument(
        "--json-out",
        default="docs/odoo-armenia-operator-evidence-bundle-template-latest.json",
        help="Output JSON template path.",
    )
    parser.add_argument(
        "--markdown-out",
        default="docs/odoo-armenia-operator-evidence-bundle-template-latest.md",
        help="Output Markdown template summary path.",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    items = load_items(root / args.item_xml)
    sync_check = load_sync_check(root / args.sync_check)
    template = build_template(items, sync_check)

    json_out = root / args.json_out
    markdown_out = root / args.markdown_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    markdown_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(template, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown = render_markdown(template)
    markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
