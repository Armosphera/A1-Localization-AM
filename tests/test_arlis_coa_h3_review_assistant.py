"""Loopback ARLIS COA H3 review-assistant regressions."""

from __future__ import annotations

import csv
import http.client
import io
import json
import sqlite3
import stat
import threading
from pathlib import Path

import pytest

from scripts import arlis_coa_h3_review_assistant as assistant
from scripts import arlis_coa_h3_review_workbook as workbook
from scripts.build_arlis_coa_h3_packet import (
    CLASS_BALANCE,
    CORROBORATION_PARAGRAPHS,
    EXTRA_FIELDNAMES,
    apply_structural_corrections,
)
from scripts.extract_arlis_coa import ACCOUNT_FIELDNAMES
from scripts.review_arlis_coa import read_rows, validate_rows

pytest.importorskip("openpyxl", reason="H3 assistant tests require the pinned openpyxl runtime")

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = ROOT / "data/processed/arlis_39n_coa_candidate.csv"


def _evidence() -> dict[str, dict[str, object]]:
    return {
        key: {"line": index, "sha256": value, "text": key}
        for index, (key, value) in enumerate(CORROBORATION_PARAGRAPHS.items(), start=1)
    }


def _csv_bytes(rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=[*ACCOUNT_FIELDNAMES, *EXTRA_FIELDNAMES], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


@pytest.fixture(scope="module")
def current_packet() -> dict:
    rows = [
        {**row, **{field: "" for field in EXTRA_FIELDNAMES}}
        for row in read_rows(CANDIDATE, require_provenance=True)
    ]
    changes = apply_structural_corrections(rows, _evidence())
    for row in rows:
        row["normal_balance"] = CLASS_BALANCE[row["class_code"]]
        row["review_status"] = "pending_h3_review"
        row["h3_suggestion_basis"] = "class_default_requires_h3"
    csv_payload = _csv_bytes(rows)
    receipt = {
        "schema_version": 1,
        "status": "PENDING_H3_ACCOUNTANT_REVIEW",
        "release_effect": "HOLD",
        "product": workbook.PRODUCT,
        "gate": workbook.GATE,
        "source_document_sha256": rows[0]["source_document_sha256"],
        "candidate_manifest_sha256": "2" * 64,
        "candidate_csv_sha256": "3" * 64,
        "pre_review_csv_sha256": workbook.sha256_bytes(csv_payload),
        "row_count": 961,
        "unique_account_code_count": 961,
        "source_review_item_count": 11,
        "source_correction_count": 19,
        "promotion_probe_error_counts": {"not_approved": 961},
        "promotion_authorized": False,
        "native_odoo_accounting_authorized": False,
        "ai_pre_review_is_h3_approval": False,
        "changes": changes,
    }
    return workbook.build_packet(csv_payload, workbook.canonical_bytes(receipt))


@pytest.fixture
def inventory(current_packet: dict) -> dict:
    return assistant.build_review_inventory(current_packet)


def _store(tmp_path: Path, current_packet: dict, inventory: dict) -> assistant.H3ReviewStore:
    return assistant.H3ReviewStore(tmp_path / "state" / "review.sqlite3", current_packet, inventory)


def _approve(row: dict) -> dict[str, str]:
    return {"decision": "APPROVE", **assistant._proposed_values(row), "reviewer_note": ""}


def test_inventory_covers_every_row_once_without_batching_risk(current_packet: dict, inventory: dict):
    grouped = [candidate for group in inventory["groups"].values() for candidate in group["members"]]
    individual = [row["candidate_row_id"] for row in inventory["rows"] if not row["safe_batch"]]

    assert len(inventory["rows"]) == len(set(grouped) | set(individual)) == 961
    assert not set(grouped) & set(individual)
    assert len(individual) == 21
    assert len(inventory["groups"]) > 1
    assert len(inventory["groups"]) + len(individual) < 961
    assert all(
        row["review_tier"] != "P0" and row["h3_source_correction"] != "yes" and not row["extraction_issues"]
        for candidate in grouped
        for row in (inventory["by_id"][candidate],)
    )
    assert inventory["contract"]["automatic_approval"] is False
    assert inventory["contract"]["p0_batch_approval_allowed"] is False
    assert inventory["contract"]["review_set_sha256"] == current_packet["review_set_sha256"]


def test_store_is_owner_only_resumable_and_conflict_safe(tmp_path: Path, current_packet: dict, inventory: dict):
    store = _store(tmp_path, current_packet, inventory)
    group_id = sorted(inventory["groups"])[0]
    revision, count = store.approve_group(expected_revision=0, group_id=group_id)

    assert revision == 1
    assert count == len(inventory["groups"][group_id]["members"])
    assert stat.S_IMODE(store.path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert store.snapshot()["stats"]["pending"] == 961 - count
    assert store.validate_integrity() == {"revision": 1, "events": 1, "decision_items": count}
    resumed = assistant.H3ReviewStore(store.path, current_packet, inventory)
    assert resumed.snapshot() == store.snapshot()
    individual = next(row for row in inventory["rows"] if not row["safe_batch"])
    with pytest.raises(assistant.H3ReviewConflictError, match="reload"):
        resumed.save_row(expected_revision=0, candidate_row_id=individual["candidate_row_id"], values=_approve(individual))
    assert resumed.snapshot()["revision"] == 1


def test_store_detects_mutation_and_schema_drift(tmp_path: Path, current_packet: dict, inventory: dict):
    store = _store(tmp_path, current_packet, inventory)
    row = inventory["rows"][0]
    store.save_row(expected_revision=0, candidate_row_id=row["candidate_row_id"], values=_approve(row))
    connection = sqlite3.connect(store.path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="immutable"):
            connection.execute("UPDATE audit_event SET scope_id = 'changed' WHERE revision = 1")
        connection.rollback()
        connection.execute("CREATE TABLE unexpected(value TEXT)")
        connection.commit()
    finally:
        connection.close()
    with pytest.raises(assistant.H3ReviewAssistantError, match="schema inventory"):
        store.validate_integrity()


def test_batch_endpoint_rejects_injected_p0_scope(tmp_path: Path, current_packet: dict, inventory: dict):
    store = _store(tmp_path, current_packet, inventory)
    row = next(item for item in inventory["rows"] if not item["safe_batch"])
    inventory["groups"]["H3G-" + "f" * 64] = {
        "group_id": "H3G-" + "f" * 64,
        "identity": assistant._group_identity(row),
        "members": (row["candidate_row_id"],),
        "member_set_sha256": assistant._sha256_json([row["candidate_row_id"]]),
    }

    with pytest.raises(assistant.H3ReviewAssistantError, match="cannot be batch-approved"):
        store.approve_group(expected_revision=0, group_id="H3G-" + "f" * 64)
    assert store.snapshot()["revision"] == 0


def test_decisions_are_strict_and_export_fails_closed_while_pending(
    tmp_path: Path, current_packet: dict, inventory: dict
):
    store = _store(tmp_path, current_packet, inventory)
    app = assistant.H3ReviewApplication(current_packet, inventory, store, export_dir=tmp_path / "state" / "exports")
    row = inventory["rows"][0]
    with pytest.raises(assistant.H3ReviewAssistantError, match="must alter"):
        store.save_row(
            expected_revision=0,
            candidate_row_id=row["candidate_row_id"],
            values={"decision": "CORRECT", **assistant._proposed_values(row), "reviewer_note": "Ուղղում"},
        )
    with pytest.raises(assistant.H3ReviewAssistantError, match="requires a reviewer note"):
        store.save_row(
            expected_revision=0,
            candidate_row_id=row["candidate_row_id"],
            values={"decision": "REJECT", **assistant._proposed_values(row), "reviewer_note": ""},
        )
    with pytest.raises(assistant.H3ReviewAssistantError, match="all 961"):
        app.export({"expected_revision": 0})
    assert not any((tmp_path / "state" / "exports").iterdir())


def test_all_explicit_actions_round_trip_to_existing_h3_validator(
    tmp_path: Path, current_packet: dict, inventory: dict
):
    store = _store(tmp_path, current_packet, inventory)
    revision = 0
    for group_id in sorted(inventory["groups"]):
        revision, _count = store.approve_group(expected_revision=revision, group_id=group_id)
    for row in (item for item in inventory["rows"] if not item["safe_batch"]):
        revision = store.save_row(
            expected_revision=revision,
            candidate_row_id=row["candidate_row_id"],
            values=_approve(row),
        )
    action_count = len(inventory["groups"]) + sum(not item["safe_batch"] for item in inventory["rows"])
    assert revision == action_count
    assert store.snapshot()["stats"] == {
        "total": 961,
        "pending": 0,
        "approved": 961,
        "corrected": 0,
        "rejected": 0,
    }
    app = assistant.H3ReviewApplication(current_packet, inventory, store, export_dir=tmp_path / "state" / "exports")
    result = app.export({"expected_revision": revision})

    assert result["revision"] == action_count + 1
    assert result["accountable_signature_required"] is True
    assert result["promotion_authorized"] is False
    paths = {key: Path(value) for key, value in result["paths"].items()}
    assert all(path.is_file() and stat.S_IMODE(path.stat().st_mode) == 0o600 for path in paths.values())
    assert validate_rows(
        read_rows(paths["reviewed_csv"], require_provenance=True),
        require_approved=True,
        require_provenance=True,
        require_review_fields=True,
    )["status"] == "valid"
    assert json.loads(paths["validator_receipt"].read_bytes())["status"] == "PASS_H3_REVIEWED_WORKBOOK_EXPORT"
    signoff = json.loads(paths["signoff_template"].read_bytes())
    assert signoff["decision"] == ""
    assert signoff["ai_generated_accounting_approval"] is False
    assert store.validate_integrity()["revision"] == action_count + 1


def test_loopback_http_session_csrf_and_batch_boundary(tmp_path: Path, current_packet: dict, inventory: dict):
    store = _store(tmp_path, current_packet, inventory)
    app = assistant.H3ReviewApplication(current_packet, inventory, store, export_dir=tmp_path / "state" / "exports")
    server = assistant.H3ReviewHTTPServer(("127.0.0.1", 0), app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    try:
        connection.request("GET", "/api/review")
        response = connection.getresponse()
        assert response.status == 403
        response.read()

        connection.request("GET", "/")
        response = connection.getresponse()
        assert response.status == 200
        cookie = response.getheader("Set-Cookie").split(";", 1)[0]
        assert "default-src 'none'" in response.getheader("Content-Security-Policy")
        assert "Հաշվային պլանի H3 ստուգում" in response.read().decode()

        connection.request("GET", "/api/review?status=pending", headers={"Cookie": cookie})
        response = connection.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200
        assert payload["stats"]["pending"] == 961
        assert payload["stats"]["pending_actions"] == (
            len(inventory["groups"]) + sum(not item["safe_batch"] for item in inventory["rows"])
        )
        assert payload["item"]["type"] in {"group", "row"}

        group_id = sorted(inventory["groups"])[0]
        request = json.dumps({"expected_revision": 0, "group_id": group_id})
        connection.request(
            "POST",
            "/api/batch-approve",
            body=request,
            headers={"Cookie": cookie, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        assert response.status == 403
        response.read()

        connection.request(
            "POST",
            "/api/batch-approve",
            body=request,
            headers={
                "Cookie": cookie,
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{server.server_port}",
                "X-A1-CSRF": app.csrf_token,
            },
        )
        response = connection.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200
        assert payload["revision"] == 1
        assert payload["row_count"] == len(inventory["groups"][group_id]["members"])
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
