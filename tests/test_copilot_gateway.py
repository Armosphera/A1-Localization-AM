"""Security and deterministic-routing tests for the Community copilot gateway."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services" / "a1_copilot_gateway"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_copilot_gateway import (  # noqa: E402
    AuthorizationError,
    ContractError,
    CopilotService,
    GatewayDispatcher,
    RuntimePolicy,
)
from a1_copilot_gateway.audit import AuditEvent, JsonlAuditSink  # noqa: E402
from a1_copilot_gateway.providers import SQLiteLegalProvider, UnavailableArmsoftProvider  # noqa: E402

from rag.engine.ate2_semantic_retrieval import (  # noqa: E402
    EXPECTED_DIMENSION,
    EXPECTED_MODEL_ID,
    EXPECTED_MODEL_REVISION,
)
from rag.engine.legal_rag_engine import create_index, inspect_index, load_corpus  # noqa: E402
from scripts.validate_translations import parse_po  # noqa: E402


class MemoryAudit:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> None:
        self.events.append(event)


class LegalFixture:
    available = True

    def answer(self, question: str):
        return {
            "refusal": False,
            "conclusion": "Grounded Armenian legal answer",
            "basis": ["Official source excerpt"],
            "citations": [
                {
                    "title": "Official act",
                    "source_url": "https://www.arlis.am/example",
                    "authority": "ARLIS",
                    "status": "active",
                }
            ],
            "question_length": len(question),
        }


class ArmsoftFixture:
    available = True

    def __init__(self) -> None:
        self.calls = []

    def call(self, action, payload, *, actor_id, company_id):
        self.calls.append((action, payload, actor_id, company_id))
        if action == "sync_now":
            return {
                "request_id": "sync-request-001",
                "queued": True,
                "created": True,
                "bulk_fetch_started_inline": False,
            }
        return {"action": action, "records": [], "passed": True}


@pytest.fixture
def runtime():
    audit = MemoryAudit()
    armsoft = ArmsoftFixture()
    policy = RuntimePolicy(
        allowed_company_ids=frozenset({7}),
        allowed_user_ids=frozenset({23, 24}),
        owner_user_ids=frozenset({23}),
        peer_uids=frozenset({501}),
        enabled_channels=frozenset({"odoo", "telegram"}),
    )
    service = CopilotService(
        policy=policy,
        legal=LegalFixture(),
        armsoft=armsoft,
        audit=audit,
    )
    return service, armsoft, audit


def request(**overrides):
    payload = {
        "request_id": "request-001",
        "actor_id": 23,
        "company_id": 7,
        "role": "owner",
        "channel": "odoo",
        "capability": "copilot.status",
        "payload": {},
        "peer_uid": 501,
    }
    payload.update(overrides)
    return payload


def test_model_off_status_and_citation_first_legal_answer(runtime):
    service, _, audit = runtime
    status = service.handle(**request())
    legal = service.handle(
        **request(
            request_id="request-legal-001",
            role="viewer",
            actor_id=24,
            capability="legal.answer",
            payload={"question": "What does Armenian tax law require?"},
        )
    )

    assert status["data"]["model_required"] is False
    assert status["model_used"] is False
    assert legal["citations"][0]["authority"] == "ARLIS"
    assert len(audit.events) == 2
    assert all(event.outcome == "allowed" for event in audit.events)


def test_legal_answer_without_citations_is_rejected(runtime):
    service, _, audit = runtime
    service.legal.answer = lambda question: {  # type: ignore[method-assign]
        "refusal": False,
        "conclusion": question,
        "citations": [],
    }
    with pytest.raises(ContractError, match="no citations"):
        service.handle(
            **request(
                request_id="request-legal-002",
                capability="legal.answer",
                payload={"question": "Give a grounded answer"},
            )
        )
    assert audit.events[-1].outcome == "denied"


@pytest.mark.parametrize(
    "override",
    [
        {"company_id": 8},
        {"actor_id": 25},
        {"peer_uid": 502},
        {"channel": "whatsapp"},
        {"role": "owner", "actor_id": 24},
    ],
)
def test_company_user_peer_channel_and_owner_boundaries_fail_closed(runtime, override):
    service, _, audit = runtime
    with pytest.raises(AuthorizationError):
        service.handle(**request(request_id="request-denied-001", **override))
    assert audit.events[-1].outcome == "denied"


def test_armsoft_queries_are_owner_only_and_bounded(runtime):
    service, armsoft, _ = runtime
    result = service.handle(
        **request(
            request_id="request-armsoft-001",
            capability="armsoft.trace_document",
            payload={"document_number": "B8030260210", "limit": 50, "locale": "hy_AM"},
        )
    )
    assert result["data"]["action"] == "trace_document"
    assert armsoft.calls[-1][1] == {
        "document_number": "B8030260210",
        "limit": 50,
        "locale": "hy_AM",
    }

    with pytest.raises(AuthorizationError, match="owner"):
        service.handle(
            **request(
                request_id="request-armsoft-002",
                actor_id=24,
                role="viewer",
                capability="armsoft.sync_status",
            )
        )
    with pytest.raises(ContractError, match="limit"):
        service.handle(
            **request(
                request_id="request-armsoft-003",
                capability="armsoft.unmapped_records",
                payload={"limit": 201},
            )
        )


def test_sync_task_requires_owner_confirmation_and_only_enqueues(runtime):
    service, armsoft, _ = runtime
    with pytest.raises(ContractError, match="confirmation"):
        service.handle(
            **request(
                request_id="request-sync-001",
                capability="task.armsoft_sync",
                payload={"confirm": False, "idempotency_key": "daily-2026-07-17"},
            )
        )
    result = service.handle(
        **request(
            request_id="request-sync-002",
            capability="task.armsoft_sync",
            payload={"confirm": True, "idempotency_key": "daily-2026-07-17"},
        )
    )
    assert result["data"]["queued"] is True
    assert result["data"]["bulk_fetch_started_inline"] is False
    assert armsoft.calls[-1][0] == "sync_now"


@pytest.mark.parametrize(
    "sensitive",
    [
        "mail me at owner@example.am",
        "account 1234 5678 9012 3456",
        "my password is enclosed",
    ],
)
def test_external_channels_reject_sensitive_prompt_content(runtime, sensitive):
    service, _, audit = runtime
    with pytest.raises(AuthorizationError, match="sensitive"):
        service.handle(
            **request(
                request_id="request-telegram-001",
                actor_id=24,
                role="viewer",
                channel="telegram",
                capability="legal.answer",
                payload={"question": f"Please explain {sensitive}"},
            )
        )
    assert audit.events[-1].reason_code == "AuthorizationError"


def test_audit_contains_hashes_and_no_prompt_or_result_values(runtime):
    service, _, audit = runtime
    prompt = "Explain the official Armenian tax rule"
    service.handle(
        **request(
            request_id="request-audit-001",
            capability="legal.answer",
            payload={"question": prompt},
        )
    )
    serialized = json.dumps(audit.events[-1].materialize(), sort_keys=True)
    assert prompt not in serialized
    assert "Grounded Armenian legal answer" not in serialized
    assert len(audit.events[-1].request_sha256) == 64
    assert len(audit.events[-1].result_sha256) == 64


def test_gateway_dispatcher_rejects_shape_drift_and_duplicate_context(runtime):
    service, _, _ = runtime
    dispatcher = GatewayDispatcher(service)
    envelope = {
        "protocol_version": 1,
        "request_id": "gateway-001",
        "actor_id": 23,
        "company_id": 7,
        "role": "owner",
        "channel": "odoo",
        "capability": "copilot.status",
        "payload": {},
    }
    result = dispatcher.dispatch(envelope, peer=501)
    assert result["data"]["model_used"] is False
    with pytest.raises(ContractError, match="shape"):
        dispatcher.dispatch({**envelope, "unexpected": True}, peer=501)
    with pytest.raises(ContractError, match="context"):
        dispatcher.dispatch({**envelope, "actor_id": True}, peer=501)


def test_runtime_policy_requires_explicit_identity_sets_and_defaults_to_odoo_only():
    env = {
        "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
        "A1_COPILOT_ALLOWED_USER_IDS": "23,24",
        "A1_COPILOT_OWNER_USER_IDS": "23",
        "A1_COPILOT_PEER_UIDS": str(os.getuid()),
    }
    policy = RuntimePolicy.from_env(env)
    assert policy.enabled_channels == frozenset({"odoo"})
    with pytest.raises(ContractError, match="must not be empty"):
        RuntimePolicy.from_env({**env, "A1_COPILOT_OWNER_USER_IDS": ""})
    with pytest.raises(ContractError, match="unsupported"):
        RuntimePolicy.from_env({**env, "A1_COPILOT_ENABLED_CHANNELS": "odoo,email"})


def test_runtime_policy_requires_hash_bound_legal_activation():
    env = {
        "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
        "A1_COPILOT_ALLOWED_USER_IDS": "23",
        "A1_COPILOT_OWNER_USER_IDS": "23",
        "A1_COPILOT_PEER_UIDS": str(os.getuid()),
        "A1_LEGAL_RAG_DB": "/var/lib/a1-suite/legal.sqlite3",
    }
    with pytest.raises(ContractError, match="must be explicit"):
        RuntimePolicy.from_env(env)
    with pytest.raises(ContractError, match="SHA256"):
        RuntimePolicy.from_env({**env, "A1_LEGAL_RAG_MODE": "evaluation"})
    with pytest.raises(ContractError, match="EXPECTED_INDEX_SHA256"):
        RuntimePolicy.from_env(
            {
                **env,
                "A1_LEGAL_RAG_MODE": "evaluation",
                "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
            }
        )
    with pytest.raises(ContractError, match="activation metadata is incomplete"):
        RuntimePolicy.from_env(
            {
                **env,
                "A1_LEGAL_RAG_MODE": "production",
                "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
                "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": "b" * 64,
            }
        )
    policy = RuntimePolicy.from_env(
        {
            **env,
            "A1_LEGAL_RAG_MODE": "evaluation",
            "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
            "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": "b" * 64,
        }
    )
    assert policy.legal_rag_mode == "evaluation"
    assert policy.legal_rag_production_approved is False


def test_runtime_policy_requires_complete_exact_semantic_activation():
    env = {
        "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
        "A1_COPILOT_ALLOWED_USER_IDS": "23",
        "A1_COPILOT_OWNER_USER_IDS": "23",
        "A1_COPILOT_PEER_UIDS": str(os.getuid()),
        "A1_LEGAL_RAG_DB": "/var/lib/a1-suite/legal.sqlite3",
        "A1_LEGAL_RAG_MODE": "evaluation",
        "A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256": "a" * 64,
        "A1_LEGAL_RAG_EXPECTED_INDEX_SHA256": "b" * 64,
        "A1_LEGAL_RAG_SEMANTIC_INDEX": "/var/lib/a1-suite/legal-semantic.sqlite3",
    }
    with pytest.raises(ContractError, match="mode must match"):
        RuntimePolicy.from_env(env)
    complete = {
        **env,
        "A1_LEGAL_RAG_SEMANTIC_MODE": "evaluation",
        "A1_LEGAL_RAG_SEMANTIC_EXPECTED_INDEX_SHA256": "c" * 64,
        "A1_LEGAL_RAG_ATE2_MODEL_DIR": "/opt/a1/models/ate2-large",
        "A1_LEGAL_RAG_ATE2_MODEL_LOCK": "/opt/a1/locks/ate2.json",
        "A1_LEGAL_RAG_ATE2_EXPECTED_LOCK_SHA256": "d" * 64,
    }
    policy = RuntimePolicy.from_env(complete)
    assert policy.legal_semantic_mode == "evaluation"
    assert policy.legal_semantic_model_dir == Path("/opt/a1/models/ate2-large")
    with pytest.raises(ContractError, match="direct Copilot production approval flags are forbidden"):
        RuntimePolicy.from_env({**complete, "A1_LEGAL_RAG_SEMANTIC_PRODUCTION_APPROVED": "true"})
    with pytest.raises(ContractError, match="paths must be absolute"):
        RuntimePolicy.from_env({**complete, "A1_LEGAL_RAG_ATE2_MODEL_DIR": "relative/model"})


def test_sqlite_legal_provider_rejects_hash_drift_and_synthetic_production(tmp_path):
    snapshot = load_corpus(
        ROOT / "rag/fixtures/legal_corpus_v1/manifest.json",
        ROOT / "data/governance/legal_rag_source_policy_v1.json",
    )
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    corpus_hash = inspect_index(database)["corpus_sha256"]
    index_hash = hashlib.sha256(database.read_bytes()).hexdigest()

    evaluation = SQLiteLegalProvider(
        database,
        expected_corpus_sha256=corpus_hash,
        expected_index_sha256=index_hash,
        mode="evaluation",
    )
    drifted = SQLiteLegalProvider(
        database,
        expected_corpus_sha256="0" * 64,
        expected_index_sha256=index_hash,
        mode="evaluation",
    )
    production = SQLiteLegalProvider(
        database,
        expected_corpus_sha256=corpus_hash,
        expected_index_sha256=index_hash,
        mode="production",
    )

    assert evaluation.available
    assert evaluation.answer("օրինակելի հաշվային պլան")["corpus_mode"] == "evaluation"
    assert not drifted.available
    assert not production.available

    database.chmod(0o640)
    assert not evaluation.available
    database.chmod(0o600)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE legal_documents SET title = title || ' changed' WHERE id = ?", ("arlis-coa-39n",))
        connection.commit()
    assert not evaluation.available


def test_gateway_reports_semantic_model_use_without_weakening_citations(tmp_path):
    snapshot = load_corpus(
        ROOT / "rag/fixtures/legal_corpus_v1/manifest.json",
        ROOT / "data/governance/legal_rag_source_policy_v1.json",
    )
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    corpus_hash = inspect_index(database)["corpus_sha256"]
    coa = next(document for document in snapshot.documents if document.id == "arlis-coa-39n")

    class SemanticFixture:
        available = True
        model_identity = {
            "dimension": EXPECTED_DIMENSION,
            "model_id": EXPECTED_MODEL_ID,
            "model_lock_sha256": "e" * 64,
            "model_revision": EXPECTED_MODEL_REVISION,
            "minimum_cosine_score": 0.6,
            "query_normalizer": "a1-eastern-armenian-latin-v2",
        }

        def binds_corpus(self, value):
            return value == corpus_hash

        def retrieve(self, question, *, corpus_sha256, limit):
            assert question and corpus_sha256 == corpus_hash and limit == 100
            return [{"content_sha256": coa.content_sha256, "document_id": coa.id, "score": 0.98}]

    legal = SQLiteLegalProvider(
        database,
        expected_corpus_sha256=corpus_hash,
        expected_index_sha256=hashlib.sha256(database.read_bytes()).hexdigest(),
        mode="evaluation",
        semantic_retriever=SemanticFixture(),
    )
    policy = RuntimePolicy(
        allowed_company_ids=frozenset({7}),
        allowed_user_ids=frozenset({23}),
        owner_user_ids=frozenset({23}),
        peer_uids=frozenset({501}),
        legal_rag_mode="evaluation",
        legal_semantic_mode="evaluation",
    )
    service = CopilotService(policy=policy, legal=legal, armsoft=UnavailableArmsoftProvider(), audit=MemoryAudit())
    result = service.handle(
        **request(
            request_id="request-semantic-001",
            capability="legal.answer",
            payload={"question": "orinakeli hashvayin plan"},
        )
    )

    assert result["model_used"] is True
    assert result["citations"][0]["document_id"] == "arlis-coa-39n"
    assert result["data"]["retrieval"]["semantic_used"] is True


def test_copilot_catalogs_cover_the_exact_source_graph_without_drafts():
    i18n_root = ROOT / "addons_a1" / "a1_suite_copilot" / "i18n"
    source_entries = parse_po(i18n_root / "a1_suite_copilot.pot")
    source_msgids = {entry.msgid for entry in source_entries}

    assert source_msgids
    for locale in ("hy", "ru"):
        entries = parse_po(i18n_root / f"{locale}.po")
        assert {entry.msgid for entry in entries} == source_msgids
        assert all(entry.msgstr.strip() for entry in entries)
        assert not any(entry.fuzzy for entry in entries)


def test_packaged_launcher_runs_model_off_preflight_from_an_unrelated_directory():
    launcher = SERVICE_ROOT / "bin/a1-copilot-gateway"
    completed = subprocess.run(
        [str(launcher), "--preflight"],
        cwd="/",
        env={
            "A1_COPILOT_ALLOWED_COMPANY_IDS": "7",
            "A1_COPILOT_ALLOWED_USER_IDS": "23",
            "A1_COPILOT_OWNER_USER_IDS": "23",
            "A1_COPILOT_PEER_UIDS": str(os.getuid()),
            "A1_COPILOT_ENABLED_CHANNELS": "odoo",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PATH": "/usr/bin:/bin",
        },
        capture_output=True,
        check=False,
        timeout=10,
    )

    assert completed.returncode == 0
    assert json.loads(completed.stdout) == {
        "armsoft_available": False,
        "external_channels_enabled": False,
        "legal_available": False,
        "model_required": False,
        "model_used": False,
        "schema_version": 1,
        "status": "PASS_MODEL_OFF_PREFLIGHT",
    }
    assert completed.stderr == b""


def test_audit_sink_rejects_symlinks_and_writes_owner_only(tmp_path):
    directory = tmp_path / "audit"
    directory.mkdir(mode=0o700)
    target = directory / "target.jsonl"
    target.write_text("protected\n", encoding="utf-8")
    target.chmod(0o600)
    link = directory / "audit.jsonl"
    sink = JsonlAuditSink(link)
    event = AuditEvent(
        request_id="audit-001",
        actor_id=23,
        company_id=7,
        channel="odoo",
        capability="copilot.status",
        outcome="allowed",
        request_sha256="0" * 64,
    )

    link.symlink_to(target)
    with pytest.raises(ContractError, match="cannot be appended"):
        sink.append(event)
    assert target.read_text(encoding="utf-8") == "protected\n"

    output = directory / "events.jsonl"
    JsonlAuditSink(output).append(event)
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert json.loads(output.read_text(encoding="utf-8"))["request_id"] == "audit-001"
