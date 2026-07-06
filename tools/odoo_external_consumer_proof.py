"""Shared public-safe external-finance consumer proof snapshot helpers."""

from __future__ import annotations

from collections import Counter


def to_int(value: object) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def to_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def external_consumer_proof_snapshot(report: dict, *, include_rows: bool = True) -> dict:
    runtime = report.get("runtime") or {}
    source_rows = runtime.get("external_reporting_consumer_proof_rows") or []
    rows = []
    for row in source_rows:
        rows.append({
            "proof_key": row.get("proof_key", ""),
            "proof_label": row.get("proof_label", ""),
            "gate_name": row.get("gate_name", ""),
            "consumer_key": row.get("consumer_key", ""),
            "proof_status": row.get("proof_status", ""),
            "expected_row_count": to_int(row.get("expected_row_count")),
            "current_row_count": to_int(row.get("current_row_count")),
            "missing_row_count": to_int(row.get("missing_row_count")),
            "proof_available": to_bool(row.get("proof_available")),
            "private_evidence_bundle_id": row.get("private_evidence_bundle_id", ""),
            "private_evidence_location_template": row.get("private_evidence_location_template", ""),
            "can_clear_gate_from_proof": to_bool(row.get("can_clear_gate_from_proof")),
            "production_ready": to_bool(row.get("production_ready")),
            "development_engine_proof_available": to_bool(row.get("development_engine_proof_available")),
            "sample_pipeline_state": row.get("sample_pipeline_state", ""),
            "development_engine_proof_message": row.get("development_engine_proof_message", ""),
            "proof_safe": to_bool(row.get("proof_safe")),
        })

    status_counts = Counter(row["proof_status"] or "unknown" for row in rows)
    gate_names = sorted({row["gate_name"] for row in rows if row["gate_name"]})
    consumer_keys = sorted({row["consumer_key"] for row in rows if row["consumer_key"]})
    snapshot = {
        "source": "runtime.external_reporting_consumer_proof_rows",
        "query_ok": bool(runtime.get("external_reporting_consumer_proof_rows_query_ok")),
        "row_count": len(rows),
        "gate_count": len(gate_names),
        "consumer_count": len(consumer_keys),
        "linked_blocker_count": len(gate_names),
        "linked_proof_count": len(rows),
        "expected_row_count": sum(row["expected_row_count"] for row in rows),
        "current_row_count": sum(row["current_row_count"] for row in rows),
        "missing_row_count": sum(row["missing_row_count"] for row in rows),
        "available_count": sum(1 for row in rows if row["proof_available"]),
        "development_engine_available_count": sum(
            1 for row in rows if row["development_engine_proof_available"]
        ),
        "clearable_count": sum(1 for row in rows if row["can_clear_gate_from_proof"]),
        "production_ready_count": sum(1 for row in rows if row["production_ready"]),
        "unsafe_count": sum(1 for row in rows if not row["proof_safe"]),
        "proof_status_counts": dict(sorted(status_counts.items())),
        "gate_names": gate_names,
        "consumer_keys": consumer_keys,
        "metadata_only": True,
        "public_safe": True,
        "stores_source_rows": False,
        "stores_amounts": False,
        "stores_private_file_paths": False,
        "stores_private_file_names": False,
        "can_clear_gates_from_snapshot": False,
    }
    if include_rows:
        snapshot["rows"] = rows
    return snapshot


def consumer_proof_summary_fields(snapshot: dict) -> dict:
    return {
        "external_consumer_proof_query_ok": bool(snapshot.get("query_ok")),
        "external_consumer_proof_row_count": to_int(snapshot.get("row_count")),
        "external_consumer_proof_gate_count": to_int(snapshot.get("gate_count")),
        "external_consumer_proof_expected_row_count": to_int(snapshot.get("expected_row_count")),
        "external_consumer_proof_current_row_count": to_int(snapshot.get("current_row_count")),
        "external_consumer_proof_missing_row_count": to_int(snapshot.get("missing_row_count")),
        "external_consumer_proof_available_count": to_int(snapshot.get("available_count")),
        "external_consumer_proof_development_engine_available_count": to_int(
            snapshot.get("development_engine_available_count")
        ),
        "external_consumer_proof_clearable_count": to_int(snapshot.get("clearable_count")),
        "external_consumer_proof_production_ready_count": to_int(snapshot.get("production_ready_count")),
        "external_consumer_proof_unsafe_count": to_int(snapshot.get("unsafe_count")),
    }
