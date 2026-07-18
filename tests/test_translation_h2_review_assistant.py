"""Loopback Armenian H2 review assistant security and persistence tests."""

from __future__ import annotations

import copy
import json
import os
import sqlite3
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from scripts import build_translation_h2_packet as packet_builder
from scripts import translation_h2_review_assistant as assistant

pytest.importorskip("openpyxl", reason="review export requires the pinned openpyxl runtime")


def _decision(decision_id: str, source: str, candidate: str, *, priority: str) -> dict:
    static = {
        "decision_id": decision_id,
        "priority": priority,
        "risk_flags": "machine_draft; visible_ui",
        "review_states": "machine_draft",
        "source": source,
        "candidate_armenian": candidate,
        "context": "",
        "source_plural": "",
        "candidate_plural_0": "",
        "candidate_plural_1": "",
        "occurrence_count": 1,
        "module_count": 1,
        "modules": "synthetic_module",
        "origins": "a1",
        "source_sha256": packet_builder.sha256_json({"context": "", "source": source, "source_plural": ""}),
        "candidate_sha256": packet_builder.sha256_json({"singular": candidate, "plural": []}),
    }
    static["static_row_sha256"] = packet_builder.sha256_json(static)
    return {**static, **{field: "" for field in packet_builder.EDITABLE_FIELDS}}


@pytest.fixture()
def synthetic_packet() -> dict:
    decisions = [
        _decision("H2-" + "A" * 64, "Display Name", "Ցուցադրվող անվանում", priority="P0"),
        _decision("H2-" + "B" * 64, "Company", "Ընկերություն", priority="P1"),
    ]
    occurrences = []
    for index, decision in enumerate(decisions, start=1):
        occurrence = {
            "occurrence_id": f"occurrence-{index}",
            "decision_id": decision["decision_id"],
            "module": "synthetic_module",
            "origin": "a1",
            "source_line": index,
            "review_state": "machine_draft",
            "references": f"model:synthetic,{index}",
            "provenance": "synthetic-fixture",
        }
        occurrence["occurrence_sha256"] = packet_builder.sha256_json(occurrence)
        occurrences.append(occurrence)
    inventory = {
        "coverage": {
            "graph_sha256": "1" * 64,
            "installed_modules_sha256": "2" * 64,
            "source_inventory_sha256": "3" * 64,
        },
        "decisions": decisions,
        "occurrences": occurrences,
        "priority_counts": {"P0": 1, "P1": 1},
        "risk_counts": {"machine_draft": 2, "visible_ui": 2},
        "review_state_counts": {"machine_draft": 2},
    }
    workbook_bytes = packet_builder.build_workbook(inventory)
    packet_set_sha256 = packet_builder._packet_set_sha256(inventory)
    return {
        "inventory": inventory,
        "workbook_bytes": workbook_bytes,
        "manifest": {
            "graph_sha256": inventory["coverage"]["graph_sha256"],
            "packet_set_sha256": packet_set_sha256,
            "base_workbook_sha256": packet_builder.sha256_bytes(workbook_bytes),
            "decision_count": len(decisions),
            "occurrence_count": len(occurrences),
        },
    }


def _owner_dir(path: Path) -> Path:
    path.mkdir(mode=0o700)
    os.chmod(path, 0o700)
    return path


def _approve_values() -> dict[str, str]:
    return {
        "decision": "APPROVE",
        "corrected_armenian": "",
        "corrected_plural_0": "",
        "corrected_plural_1": "",
        "reviewer_note": "",
    }


def test_store_is_owner_only_packet_bound_and_revision_safe(tmp_path: Path, synthetic_packet: dict):
    state_dir = _owner_dir(tmp_path / "state")
    store = assistant.ReviewStore(state_dir / "review.sqlite3", synthetic_packet)
    first_id = synthetic_packet["inventory"]["decisions"][0]["decision_id"]

    assert stat_mode(store.path) == 0o600
    assert store.validate_integrity() == {"revision": 0, "decisions": 0, "events": 0}
    assert store.save_decision(expected_revision=0, decision_id=first_id, values=_approve_values()) == 1
    assert store.snapshot()["stats"] == {
        "total": 2,
        "pending": 1,
        "approved": 1,
        "corrected": 0,
        "rejected": 0,
    }
    with pytest.raises(assistant.ReviewConflictError, match="reload"):
        store.save_decision(expected_revision=0, decision_id=first_id, values=_approve_values())

    mismatched = copy.deepcopy(synthetic_packet)
    mismatched["manifest"]["graph_sha256"] = "9" * 64
    with pytest.raises(assistant.ReviewAssistantError, match="different H2 packet"):
        assistant.ReviewStore(store.path, mismatched)


def stat_mode(path: Path) -> int:
    return path.stat().st_mode & 0o777


def test_clear_is_audited_and_audit_events_cannot_be_rewritten(tmp_path: Path, synthetic_packet: dict):
    store = assistant.ReviewStore(_owner_dir(tmp_path / "state") / "review.sqlite3", synthetic_packet)
    decision_id = synthetic_packet["inventory"]["decisions"][0]["decision_id"]
    assert store.save_decision(expected_revision=0, decision_id=decision_id, values=_approve_values()) == 1
    assert store.clear_decision(expected_revision=1, decision_id=decision_id) == 2
    assert store.validate_integrity() == {"revision": 2, "decisions": 0, "events": 2}

    connection = sqlite3.connect(store.path)
    with pytest.raises(sqlite3.IntegrityError, match="immutable"):
        connection.execute("UPDATE audit_event SET event_type = 'EXPORT' WHERE revision = 1")
    connection.close()


def test_tampered_decision_is_rejected_on_reopen(tmp_path: Path, synthetic_packet: dict):
    store = assistant.ReviewStore(_owner_dir(tmp_path / "state") / "review.sqlite3", synthetic_packet)
    decision_id = synthetic_packet["inventory"]["decisions"][0]["decision_id"]
    store.save_decision(expected_revision=0, decision_id=decision_id, values=_approve_values())
    connection = sqlite3.connect(store.path)
    connection.execute(
        "UPDATE review_decision SET corrected_armenian = 'չարտոնված փոփոխություն' WHERE decision_id = ?",
        (decision_id,),
    )
    connection.commit()
    connection.close()

    with pytest.raises(packet_builder.TranslationH2PacketError, match="cannot include a correction"):
        assistant.ReviewStore(store.path, synthetic_packet)


def test_structurally_valid_state_rewrite_is_rejected_by_audit_binding(
    tmp_path: Path, synthetic_packet: dict
):
    store = assistant.ReviewStore(_owner_dir(tmp_path / "state") / "review.sqlite3", synthetic_packet)
    decision_id = synthetic_packet["inventory"]["decisions"][0]["decision_id"]
    store.save_decision(expected_revision=0, decision_id=decision_id, values=_approve_values())
    connection = sqlite3.connect(store.path)
    connection.execute(
        "UPDATE review_decision SET decision = 'REJECT', reviewer_note = 'tampered but structurally valid' "
        "WHERE decision_id = ?",
        (decision_id,),
    )
    connection.commit()
    connection.close()

    with pytest.raises(assistant.ReviewAssistantError, match="differs from its latest audit event"):
        assistant.ReviewStore(store.path, synthetic_packet)


def test_complete_state_exports_a_validator_accepted_workbook(tmp_path: Path, synthetic_packet: dict):
    state_dir = _owner_dir(tmp_path / "state")
    store = assistant.ReviewStore(state_dir / "review.sqlite3", synthetic_packet)
    revision = 0
    for decision in synthetic_packet["inventory"]["decisions"]:
        revision = store.save_decision(
            expected_revision=revision,
            decision_id=decision["decision_id"],
            values=_approve_values(),
        )
    app = assistant.ReviewApplication(synthetic_packet, store, export_dir=_owner_dir(tmp_path / "exports"))

    result = app.export({"expected_revision": revision})

    output = Path(result["path"])
    assert output.is_file()
    assert stat_mode(output) == 0o600
    assert result["expected_signoff_decision"] == "APPROVE_H2"
    assert result["revision"] == 3
    assert store.validate_integrity() == {"revision": 3, "decisions": 2, "events": 3}


def _request(url: str, *, headers: dict[str, str] | None = None, body: dict | None = None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if body is not None else "GET")
    return urllib.request.urlopen(request, timeout=5)


def test_http_boundary_requires_session_csrf_origin_and_loopback_host(tmp_path: Path, synthetic_packet: dict):
    state_dir = _owner_dir(tmp_path / "state")
    store = assistant.ReviewStore(state_dir / "review.sqlite3", synthetic_packet)
    app = assistant.ReviewApplication(synthetic_packet, store, export_dir=_owner_dir(tmp_path / "exports"))
    server = assistant.ReviewHTTPServer(("127.0.0.1", 0), app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        root = _request(base + "/")
        cookie = root.headers["Set-Cookie"].split(";", 1)[0]
        assert b"__A1_CSRF_TOKEN__" not in root.read()
        with pytest.raises(urllib.error.HTTPError) as missing_session:
            _request(base + "/api/review?status=pending")
        assert missing_session.value.code == 403

        payload = json.loads(_request(base + "/api/review?status=pending", headers={"Cookie": cookie}).read())
        assert payload["filtered_count"] == 2
        assert payload["item"]["decision_id"].startswith("H2-")

        body = {
            "expected_revision": 0,
            "decision_id": payload["item"]["decision_id"],
            **_approve_values(),
        }
        with pytest.raises(urllib.error.HTTPError) as missing_csrf:
            _request(base + "/api/decision", headers={"Cookie": cookie, "Content-Type": "application/json"}, body=body)
        assert missing_csrf.value.code == 403

        response = _request(
            base + "/api/decision",
            headers={
                "Cookie": cookie,
                "Content-Type": "application/json",
                "Origin": base,
                "X-A1-CSRF": app.csrf_token,
            },
            body=body,
        )
        assert json.loads(response.read()) == {"ok": True, "revision": 1}

        bad_host = urllib.request.Request(base + "/healthz", headers={"Host": "attacker.invalid"})
        with pytest.raises(urllib.error.HTTPError) as host_error:
            urllib.request.urlopen(bad_host, timeout=5)
        assert host_error.value.code == 421

        unsupported = urllib.request.Request(base + "/api/review", method="PUT")
        with pytest.raises(urllib.error.HTTPError) as method_error:
            urllib.request.urlopen(unsupported, timeout=5)
        assert method_error.value.code == 405
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_static_assets_are_local_and_non_loopback_bind_is_rejected():
    assistant._validate_static_assets()
    assistant._validate_bind("127.0.0.1", 8765)
    with pytest.raises(assistant.ReviewAssistantError, match="127.0.0.1"):
        assistant._validate_bind("0.0.0.0", 8765)
    with pytest.raises(assistant.ReviewAssistantError, match="port"):
        assistant._validate_bind("127.0.0.1", 80)
