#!/usr/bin/env python3
"""Offline E2E: legacy fixture -> reviewed map -> non-accounting payload -> mock Odoo JSON-2.

This does not connect to the local legacy ERP and does not use real credentials.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from clients.odoo_json2 import OdooJson2Client, OdooJson2Config
from scripts.build_odoo_staging_payload import load_map, transform_value
from scripts.validate_odoo_staging_payload import FORBIDDEN_KEYS, FORBIDDEN_MODELS
from scripts.run_mock_odoo_json2_server import make_server

def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])

def build_payload(records_path: Path, map_path: Path, entity: str) -> list[dict[str, Any]]:
    records = json.loads(records_path.read_text(encoding="utf-8"))
    mapping = load_map(map_path)
    output: list[dict[str, Any]] = []
    for source_record in records:
        payload: dict[str, Any] = {}
        for row in mapping:
            source_field = row["source_field"]
            target_field = row["target_field"]
            if source_field not in source_record:
                continue
            payload[target_field] = transform_value(source_record[source_field], row.get("transform", "copy"))
        if payload:
            payload["_a1_source_entity"] = entity
            output.append(payload)
    return output

def validate_non_accounting(payload: list[dict[str, Any]], entity: str) -> list[str]:
    errors: list[str] = []
    if entity.startswith("account") or entity in FORBIDDEN_MODELS:
        errors.append(f"Forbidden accounting entity: {entity}")
    for idx, record in enumerate(payload, start=1):
        bad = sorted(k for k in record if k in FORBIDDEN_KEYS or k.startswith("account_"))
        if bad:
            errors.append(f"Record {idx} contains forbidden accounting keys: {bad}")
    return errors

def run_e2e(records_path: Path, map_path: Path, out: Path) -> dict[str, Any]:
    payload = build_payload(records_path, map_path, "partner")
    errors = validate_non_accounting(payload, "partner")
    if errors:
        raise SystemExit("Non-accounting validation failed: " + "; ".join(errors))
    port = free_port()
    server = make_server("127.0.0.1", port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.05)
    try:
        client = OdooJson2Client(OdooJson2Config(
            base_url=f"http://127.0.0.1:{port}",
            api_key="change_me_mock_api_key",
            database="a1suite_test",
            timeout_seconds=5,
        ))
        response = client.call("a1.legacy.bridge", "json2_stage_records", {"records": payload, "apply": False})
        calls = server.state.to_json()["calls"]  # type: ignore[attr-defined]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
    report = {
        "ok": bool(response.get("ok")),
        "stage": "offline_mock_legacy_to_odoo_json2",
        "records_in_payload": len(payload),
        "mock_response": response,
        "json2_calls_recorded": len(calls),
        "first_call": calls[0] if calls else None,
        "blocked_accounting_models": sorted(FORBIDDEN_MODELS),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run offline mock E2E for A1 legacy to Odoo staging.")
    parser.add_argument("--records-json", default=str(ROOT / "tests/fixtures/legacy_records/partner_records.json"))
    parser.add_argument("--field-map", default=str(ROOT / "tests/fixtures/legacy_mapping/field_map_partner_approved.csv"))
    parser.add_argument("--out", default="/tmp/a1_v07_e2e_report.json")
    args = parser.parse_args(argv)
    report = run_e2e(Path(args.records_json), Path(args.field_map), Path(args.out))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
