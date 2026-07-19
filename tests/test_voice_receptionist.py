from __future__ import annotations

import json
import os
import socket
import stat
import threading
from pathlib import Path

import pytest
from a1_voice_receptionist.audit import AuditEvent, JsonlAuditSink, MemoryAuditSink
from a1_voice_receptionist.contract import load_selection
from a1_voice_receptionist.errors import AuthorizationError, ContractError, StateError
from a1_voice_receptionist.fake_provider import FakeVoiceProvider
from a1_voice_receptionist.gateway import GatewayDispatcher, UnixServer
from a1_voice_receptionist.orchestrator import ReceptionistOrchestrator
from a1_voice_receptionist.policy import RuntimePolicy

ROOT = Path(__file__).resolve().parents[1]
SELECTION = ROOT / "packaging/voice_receptionist_linux/selection.json"
CHECKSUM = ROOT / "packaging/voice_receptionist_linux/selection.sha256"


def _external(orchestrator: ReceptionistOrchestrator, session_id: str = "voice-session-1") -> None:
    orchestrator.open_session(
        session_id=session_id,
        company_id=1,
        profile_id="public-reception",
        audience="external_receptionist",
        channel="web",
        actor_role="caller",
        language="hy",
    )


def _internal(orchestrator: ReceptionistOrchestrator, role: str = "owner") -> None:
    orchestrator.open_session(
        session_id="internal-session-1",
        company_id=1,
        profile_id="owner-assistant",
        audience="internal_assistant",
        channel="odoo",
        actor_role=role,
        language="hy",
    )


def test_selection_is_checksum_bound_and_fail_closed() -> None:
    selection = load_selection(SELECTION, CHECKSUM)
    assert selection.production_enabled is False
    assert selection.payload["production_default"] is None
    assert selection.payload["model_off_full_pipeline_required"] is True
    assert selection.payload["supported_languages"] == ["hy", "ru", "en", "ar"]
    assert all(provider["production_eligible"] is False for provider in selection.payload["providers"])
    transports = {item["transport_id"]: item for item in selection.payload["transports"]}
    assert transports["pipecat"]["version"] == "1.5.0"
    assert transports["pipecat"]["requirements_lock_sha256"] == (
        "c8a57278d2ac7c855c25bfaebc0703265cd83e13c3b7feca75f4b88734f01073"
    )
    assert transports["livekit-agents"]["version"] == "1.6.6"
    assert transports["livekit-self-hosted"]["image"].endswith(
        "@sha256:2c6869d2d5ff6c9c0166f47be1c92dad6928bfecfa5e4060a6ece48db8accfa3"
    )
    with pytest.raises(ContractError, match="provider_not_certified"):
        selection.assert_activatable("gemini-live-native-audio", "hy")


def test_selection_rejects_tampering_and_duplicate_keys(tmp_path: Path) -> None:
    selection = tmp_path / "selection.json"
    checksum = tmp_path / "selection.sha256"
    selection.write_bytes(SELECTION.read_bytes() + b" ")
    checksum.write_text(CHECKSUM.read_text(encoding="ascii"), encoding="ascii")
    with pytest.raises(ContractError, match="selection_checksum_mismatch"):
        load_selection(selection, checksum)

    selection.write_text('{"schema_version":1,"schema_version":1}\n', encoding="utf-8")
    checksum.write_text(
        "0" * 64 + "  selection.json\n",
        encoding="ascii",
    )
    with pytest.raises(ContractError):
        load_selection(selection, checksum)


def test_external_and_internal_identity_boundaries() -> None:
    service = ReceptionistOrchestrator()
    with pytest.raises(AuthorizationError, match="external_role_invalid"):
        service.open_session(
            session_id="wrong-external",
            company_id=1,
            profile_id="public",
            audience="external_receptionist",
            channel="sip",
            actor_role="owner",
        )
    with pytest.raises(AuthorizationError, match="internal_role_invalid"):
        service.open_session(
            session_id="wrong-internal",
            company_id=1,
            profile_id="internal",
            audience="internal_assistant",
            channel="odoo",
            actor_role="caller",
        )


def test_sticky_language_switch_requires_two_meaningful_final_utterances() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    first = service.observe_transcript(
        "voice-session-1",
        text="I would like an appointment",
        detected_language="en",
        confidence=0.97,
        final=True,
    )
    assert first == {"language": "hy", "language_switched": False, "state": "thinking"}
    second = service.observe_transcript(
        "voice-session-1",
        text="Please connect me with sales",
        detected_language="en",
        confidence=0.96,
        final=True,
    )
    assert second["language"] == "en"
    assert second["language_switched"] is True


def test_short_acknowledgement_does_not_flip_language() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    for text in ("yes", "12345", "Sam"):
        result = service.observe_transcript(
            "voice-session-1",
            text=text,
            detected_language="en",
            confidence=0.99,
            final=True,
        )
        assert result["language"] == "hy"


def test_external_safe_action_is_idempotent_and_payload_is_not_audited() -> None:
    audit = MemoryAuditSink()
    service = ReceptionistOrchestrator(audit=audit)
    _external(service)
    payload = {"name": "Synthetic caller", "callback_window": "afternoon"}
    first = service.request_action(
        "voice-session-1",
        action_id="action-1",
        capability="crm.lead_intake",
        idempotency_key="lead-1",
        payload=payload,
        user_confirmed=True,
    )
    second = service.request_action(
        "voice-session-1",
        action_id="action-2",
        capability="crm.lead_intake",
        idempotency_key="lead-1",
        payload=payload,
        user_confirmed=True,
    )
    assert first == second
    assert first["state"] == "ready_to_enqueue"
    serialized = json.dumps([event.__dict__ for event in audit.events], ensure_ascii=False)
    assert "Synthetic caller" not in serialized
    assert "afternoon" not in serialized


def test_idempotency_conflict_is_rejected() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    service.request_action(
        "voice-session-1",
        action_id="action-1",
        capability="crm.lead_intake",
        idempotency_key="lead-1",
        payload={"request": "one"},
        user_confirmed=True,
    )
    with pytest.raises(StateError, match="idempotency_conflict"):
        service.request_action(
            "voice-session-1",
            action_id="action-2",
            capability="crm.lead_intake",
            idempotency_key="lead-1",
            payload={"request": "different"},
            user_confirmed=True,
        )


@pytest.mark.parametrize(
    "capability",
    ["account.move.create", "payment.send", "armsoft.write_document", "raw.customer_dump"],
)
def test_finance_write_and_raw_capabilities_are_mechanically_denied(capability: str) -> None:
    service = ReceptionistOrchestrator()
    _internal(service)
    with pytest.raises(AuthorizationError, match="accounting_or_raw_action_forbidden"):
        service.request_action(
            "internal-session-1",
            action_id=f"denied-{capability}",
            capability=capability,
            idempotency_key=f"key-{capability}",
            payload={},
            user_confirmed=True,
        )


def test_internal_owner_task_allowed_but_operator_task_denied() -> None:
    owner = ReceptionistOrchestrator()
    _internal(owner, "owner")
    allowed = owner.request_action(
        "internal-session-1",
        action_id="task-1",
        capability="task.assign",
        idempotency_key="task-key-1",
        payload={"task_template": "prepare-report"},
        user_confirmed=True,
    )
    assert allowed["state"] == "ready_to_enqueue"

    operator = ReceptionistOrchestrator()
    _internal(operator, "operator")
    denied = operator.request_action(
        "internal-session-1",
        action_id="task-2",
        capability="task.assign",
        idempotency_key="task-key-2",
        payload={"task_template": "prepare-report"},
        user_confirmed=True,
    )
    assert denied["state"] == "denied"
    assert denied["denial_code"] == "capability_not_allowed"


def test_barge_in_cancels_only_the_active_playback() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    audio = FakeVoiceProvider().synthesize(language="hy", text="Սա սինթետիկ ստուգում է։")
    assert audio.production_evidence is False
    service.start_playback(
        "voice-session-1",
        playback_id="playback-1",
        audio_sha256=audio.audio_sha256,
    )
    with pytest.raises(StateError, match="playback_not_active"):
        service.interrupt("voice-session-1", playback_id="playback-other")
    result = service.interrupt("voice-session-1", playback_id="playback-1")
    assert result == {"cancelled": True, "state": "listening"}


def test_handoff_and_close_are_deterministic() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    handoff = service.request_handoff(
        "voice-session-1",
        reason_code="caller_requested_human",
        target="sales-desk",
    )
    assert handoff["state"] == "handoff"
    closed = service.close_session("voice-session-1", outcome="completed")
    assert closed["state"] == "completed"
    assert service.close_session("voice-session-1", outcome="completed") == closed
    with pytest.raises(StateError, match="session_outcome_conflict"):
        service.close_session("voice-session-1", outcome="failed")


def test_only_executor_can_record_action_result() -> None:
    service = ReceptionistOrchestrator()
    _external(service)
    service.request_action(
        "voice-session-1",
        action_id="lead-action",
        capability="crm.lead_intake",
        idempotency_key="lead-key",
        payload={"request": "callback"},
        user_confirmed=True,
    )
    with pytest.raises(AuthorizationError, match="action_result_denied"):
        service.mark_action_result(
            "voice-session-1",
            action_id="lead-action",
            executor_role="caller",
            succeeded=True,
            result={"record_id": 1},
        )
    completed = service.mark_action_result(
        "voice-session-1",
        action_id="lead-action",
        executor_role="executor",
        succeeded=True,
        result={"record_id": 1},
    )
    assert completed["state"] == "completed"


def test_unix_gateway_dispatch_is_peer_bound_and_shape_strict(tmp_path: Path) -> None:
    policy = RuntimePolicy(
        socket_path=tmp_path / "voice.sock",
        audit_path=tmp_path / "audit.jsonl",
        allowed_company_ids=frozenset({1}),
        caller_peer_uids=frozenset({501}),
        operator_peer_uids=frozenset(),
        owner_peer_uids=frozenset({503}),
        executor_peer_uids=frozenset({504}),
    )
    dispatcher = GatewayDispatcher(policy=policy, orchestrator=ReceptionistOrchestrator())
    request = {
        "protocol_version": 1,
        "request_id": "request-1",
        "company_id": 1,
        "role": "caller",
        "operation": "session.open",
        "payload": {
            "session_id": "gateway-session-1",
            "profile_id": "public-reception",
            "audience": "external_receptionist",
            "channel": "web",
            "language": "hy",
        },
    }
    with pytest.raises(AuthorizationError, match="peer_role_not_allowed"):
        dispatcher.dispatch(request, peer=502)
    with pytest.raises(AuthorizationError, match="company_not_allowed"):
        dispatcher.dispatch({**request, "company_id": 2}, peer=501)
    with pytest.raises(AuthorizationError, match="peer_role_not_allowed"):
        dispatcher.dispatch({**request, "role": "owner"}, peer=501)
    opened = dispatcher.dispatch(request, peer=501)
    assert opened["state"] == "listening"

    status_request = {
        **request,
        "request_id": "request-2",
        "operation": "session.status",
        "payload": {"session_id": "gateway-session-1"},
    }
    assert dispatcher.dispatch(status_request, peer=501)["language"] == "hy"
    with pytest.raises(ContractError, match="gateway_request_shape_invalid"):
        dispatcher.dispatch({**status_request, "unexpected": True}, peer=501)


def test_runtime_policy_requires_explicit_company_and_role_bindings(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = (
        "A1_VOICE_RECEPTIONIST_ALLOWED_COMPANY_IDS",
        "A1_VOICE_RECEPTIONIST_CALLER_UIDS",
        "A1_VOICE_RECEPTIONIST_OPERATOR_UIDS",
        "A1_VOICE_RECEPTIONIST_OWNER_UIDS",
        "A1_VOICE_RECEPTIONIST_EXECUTOR_UIDS",
    )
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ContractError, match="company_policy_invalid"):
        RuntimePolicy.from_env()

    monkeypatch.setenv("A1_VOICE_RECEPTIONIST_ALLOWED_COMPANY_IDS", "1")
    with pytest.raises(ContractError, match="peer_role_policy_empty"):
        RuntimePolicy.from_env()

    monkeypatch.setenv("A1_VOICE_RECEPTIONIST_CALLER_UIDS", str(os.getuid()))
    policy = RuntimePolicy.from_env()
    policy.authorize(os.getuid(), company_id=1, role="caller")
    with pytest.raises(AuthorizationError, match="peer_role_not_allowed"):
        policy.authorize(os.getuid(), company_id=1, role="owner")


def test_audit_sink_and_socket_path_resist_link_or_takeover(tmp_path: Path) -> None:
    audit_directory = tmp_path / "audit"
    audit_directory.mkdir(mode=0o700)
    audit_path = audit_directory / "voice.jsonl"
    sink = JsonlAuditSink(audit_path)
    sink.append(
        AuditEvent(
            sequence=1,
            session_id="session-1",
            company_id=1,
            event_type="session.opened",
            outcome="allowed",
            input_sha256="a" * 64,
        )
    )
    assert stat.S_IMODE(audit_path.stat().st_mode) == 0o600

    target = audit_directory / "target.jsonl"
    target.write_text("protected\n", encoding="utf-8")
    link = audit_directory / "linked.jsonl"
    link.symlink_to(target)
    with pytest.raises(ContractError, match="audit_path_unsafe"):
        JsonlAuditSink(link)

    socket_directory = Path("/tmp") / f"a1vr-{os.getpid()}"
    socket_directory.mkdir(mode=0o700, exist_ok=True)
    socket_path = socket_directory / "voice.sock"
    socket_path.unlink(missing_ok=True)
    policy = RuntimePolicy(
        socket_path=socket_path,
        audit_path=audit_path,
        allowed_company_ids=frozenset({1}),
        caller_peer_uids=frozenset({os.getuid()}),
        operator_peer_uids=frozenset(),
        owner_peer_uids=frozenset(),
        executor_peer_uids=frozenset(),
    )
    dispatcher = GatewayDispatcher(policy=policy, orchestrator=ReceptionistOrchestrator())
    occupied = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    occupied.bind(str(policy.socket_path))
    try:
        with pytest.raises(ContractError, match="gateway_socket_already_exists"):
            UnixServer(policy.socket_path, dispatcher)
    finally:
        occupied.close()
        socket_path.unlink(missing_ok=True)
        socket_directory.rmdir()


def test_unix_server_handles_a_peer_bound_model_off_request() -> None:
    socket_directory = Path("/tmp") / f"a1vr-live-{os.getpid()}"
    socket_directory.mkdir(mode=0o700, exist_ok=True)
    socket_path = socket_directory / "voice.sock"
    socket_path.unlink(missing_ok=True)
    policy = RuntimePolicy(
        socket_path=socket_path,
        audit_path=socket_directory / "audit.jsonl",
        allowed_company_ids=frozenset({1}),
        caller_peer_uids=frozenset({os.getuid()}),
        operator_peer_uids=frozenset(),
        owner_peer_uids=frozenset(),
        executor_peer_uids=frozenset(),
    )
    dispatcher = GatewayDispatcher(policy=policy, orchestrator=ReceptionistOrchestrator())
    server = UnixServer(socket_path, dispatcher)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    request = {
        "protocol_version": 1,
        "request_id": "live-request-1",
        "company_id": 1,
        "role": "caller",
        "operation": "session.open",
        "payload": {
            "session_id": "live-session-1",
            "profile_id": "public-reception",
            "audience": "external_receptionist",
            "channel": "web",
            "language": "hy",
        },
    }
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2.0)
            client.connect(str(socket_path))
            client.sendall(json.dumps(request).encode("utf-8") + b"\n")
            response = json.loads(client.makefile("rb").readline())
        assert response["ok"] is True, response
        assert response["request_id"] == "live-request-1"
        assert response["result"]["language"] == "hy"
        assert response["result"]["state"] == "listening"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
        assert not thread.is_alive()
        socket_path.unlink(missing_ok=True)
        socket_directory.rmdir()
