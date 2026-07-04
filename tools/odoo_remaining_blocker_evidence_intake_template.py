#!/usr/bin/env python3
"""Generate a blank evidence-intake template for remaining Odoo Armenia blockers.

The template is derived from the remaining-blocker resolution packet and is
intentionally blank. It provides a machine-readable shape for accountant,
CPA/SRC, and private TB/GL evidence references without storing private evidence
or clearing any gate.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = "odoo_armenia_remaining_blocker_evidence_intake_template.v1"
DEFAULT_PACKET_JSON = Path("docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json")

APPROVAL_PHRASES = {
    "Accountant chart approval bundle": "I approve this Armenian chart source for production review",
    "CPA/SRC tax and e-invoice approval bundle": "I approve this Armenian tax and e-invoice scope for production review",
    "Armosphera current TB/GL bundle": "I confirm the Armosphera current TB/GL evidence is complete for guarded import review",
}

PRIVATE_EVIDENCE_LOCATIONS = {
    "Accountant chart approval bundle": "private/accountant-chart-approval/",
    "CPA/SRC tax and e-invoice approval bundle": "private/cpa-src-tax-einvoice-approval/",
    "Armosphera current TB/GL bundle": "private/armosphera-llc-tb-gl/",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return cleaned or "bundle"


def evidence_key(label: str) -> str:
    return slug(label)[:80]


def blocker_map(packet: dict) -> dict[str, dict]:
    return {row.get("gate_name", ""): row for row in packet.get("blockers") or []}


def bundle_rows(packet: dict) -> list[dict]:
    by_gate = blocker_map(packet)
    rows = []
    for bundle in packet.get("next_evidence_bundle_checklist") or []:
        applies_to = bundle.get("applies_to") or []
        related_blockers = [by_gate[gate] for gate in applies_to if gate in by_gate]
        categories = sorted({row.get("category", "") for row in related_blockers if row.get("category")})
        regulated = any(row.get("regulated_approval_required") for row in related_blockers)
        private_data = any(row.get("private_data_required") for row in related_blockers)
        required_items = []
        for label in bundle.get("contents") or []:
            required_items.append({
                "key": evidence_key(label),
                "label": label,
                "evidence_reference": "",
                "reviewer_or_owner": "",
                "evidence_date": "",
                "checksum_or_receipt_id": "",
                "notes": "",
            })
        rows.append({
            "id": slug(bundle.get("name", "")),
            "name": bundle.get("name", ""),
            "categories": categories,
            "applies_to": applies_to,
            "verification_gates": sorted({row.get("verification_gate_to_clear", "") for row in related_blockers}),
            "required_evidence_items": required_items,
            "safe_public_output": bundle.get("safe_public_output", ""),
            "private_evidence_location": PRIVATE_EVIDENCE_LOCATIONS.get(bundle.get("name", ""), "private/odoo-armenia-evidence/"),
            "approval_phrase_required": APPROVAL_PHRASES.get(bundle.get("name", ""), ""),
            "approval_phrase_entered": "",
            "bundle_owner": "",
            "bundle_reviewer": "",
            "review_period": "",
            "evidence_complete": False,
            "regulated_approval_required": regulated,
            "private_data_required": private_data,
            "can_clear_gate_when_filled": False,
            "forbidden_until_validated": sorted({
                forbidden
                for row in related_blockers
                for forbidden in (row.get("forbidden_until_cleared") or [])
            }),
        })
    return rows


def filled_value_count(template: dict) -> int:
    count = 0
    for bundle in template.get("bundles") or []:
        for key in (
            "approval_phrase_entered",
            "bundle_owner",
            "bundle_reviewer",
            "review_period",
        ):
            if str(bundle.get(key) or "").strip():
                count += 1
        for item in bundle.get("required_evidence_items") or []:
            for key in (
                "evidence_reference",
                "reviewer_or_owner",
                "evidence_date",
                "checksum_or_receipt_id",
                "notes",
            ):
                if str(item.get(key) or "").strip():
                    count += 1
    return count


def build_template(packet: dict) -> dict:
    bundles = bundle_rows(packet)
    gate_names = sorted({gate for bundle in bundles for gate in bundle["applies_to"]})
    evidence_slot_count = sum(len(bundle["required_evidence_items"]) for bundle in bundles)
    template = {
        "schema": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_resolution_packet_generated_at": packet.get("generated_at", ""),
        "source_sync_generated_at": packet.get("source_sync_generated_at", ""),
        "source_sync_overall": packet.get("source_sync_overall", ""),
        "intake_status": "blank_template_waiting_for_operator_evidence",
        "summary": {
            "bundle_count": len(bundles),
            "gate_count": len(gate_names),
            "evidence_slot_count": evidence_slot_count,
            "filled_value_count": 0,
            "regulated_bundle_count": sum(1 for bundle in bundles if bundle["regulated_approval_required"]),
            "private_data_bundle_count": sum(1 for bundle in bundles if bundle["private_data_required"]),
            "can_clear_gate_when_filled_count": sum(1 for bundle in bundles if bundle["can_clear_gate_when_filled"]),
            "production_ready": False,
        },
        "gate_names": gate_names,
        "bundles": bundles,
        "operator_instructions": [
            "Fill only private evidence references, reviewer identity, dates, checksums, or receipt ids outside public git artifacts.",
            "Run the relevant private preflight or review command before asking the sync checker to clear a gate.",
            "Do not paste source rows, tax credentials, certificates, private keys, or full evidence bodies into this public template.",
            "This template is not an approval and cannot clear gates until a separate validator/import path is explicitly run.",
        ],
        "safety": {
            "read_only": True,
            "blank_template": True,
            "filesystem_only": True,
            "metadata_references_only": True,
            "stores_filled_evidence": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_source_rows": False,
            "imports_files": False,
            "connects_to_odoo": False,
            "creates_odoo_records": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_external_services": False,
            "calls_ai_models": False,
        },
    }
    template["summary"]["filled_value_count"] = filled_value_count(template)
    return template


def comparable(template: dict) -> dict:
    result = dict(template or {})
    result.pop("generated_at", None)
    result.pop("source_resolution_packet_generated_at", None)
    result.pop("source_sync_generated_at", None)
    return result


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(template: dict) -> str:
    summary = template["summary"]
    lines = [
        "# Odoo Armenia Remaining Blocker Evidence Intake Template",
        "",
        f"Generated: `{template['generated_at']}`",
        f"Schema: `{template['schema']}`",
        f"Intake status: `{template['intake_status']}`",
        f"Source sync overall: `{template['source_sync_overall']}`",
        f"Bundles: `{summary['bundle_count']}`; gates: `{summary['gate_count']}`; evidence slots: `{summary['evidence_slot_count']}`",
        f"Filled values: `{summary['filled_value_count']}`",
        f"Regulated bundles: `{summary['regulated_bundle_count']}`; private-data bundles: `{summary['private_data_bundle_count']}`",
        "",
        "Fill the JSON artifact outside public git when real evidence exists. This Markdown is a public summary only.",
        "",
        "## Bundles",
        "",
        "| Bundle | Gates | Evidence slots | Private location | Approval phrase |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for bundle in template["bundles"]:
        lines.append(
            f"| {md_escape(bundle['name'])} | `{len(bundle['applies_to'])}` | "
            f"`{len(bundle['required_evidence_items'])}` | `{bundle['private_evidence_location']}` | "
            f"`{md_escape(bundle['approval_phrase_required'])}` |"
        )
    lines.extend([
        "",
        "## Required Evidence Slots",
        "",
    ])
    for bundle in template["bundles"]:
        lines.extend([
            f"### {bundle['name']}",
            "",
            f"Applies to: {', '.join(f'`{gate}`' for gate in bundle['applies_to'])}",
            f"Safe public output: {bundle['safe_public_output']}",
            "",
        ])
        for item in bundle["required_evidence_items"]:
            lines.append(f"- `{item['key']}`: {item['label']}")
        lines.append("")
    lines.extend([
        "## Safety",
        "",
        "- Blank template only.",
        "- Stores no filled evidence, private paths, private file names, source rows, credentials, certificates, or private keys.",
        "- Does not import files, create Odoo records, clear gates, approve chart/tax mappings, publish reports, post journals, call external services, or call AI models.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet-json", type=Path, default=DEFAULT_PACKET_JSON)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args()

    packet = read_json(args.packet_json)
    template = build_template(packet)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown = render_markdown(template)
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
