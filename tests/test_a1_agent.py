"""Planner, safety, and observation-contract tests for A1 Agent."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services" / "a1_agent"
sys.path.insert(0, str(SERVICE_ROOT))

from a1_agent import A1Agent, AgentContext, plan_message  # noqa: E402
from a1_agent.gateway_client import GatewayDenied, GatewayProtocolError, GatewayUnavailable  # noqa: E402


class FixtureGateway:
    def __init__(self) -> None:
        self.calls = []
        self.error = None

    def call(self, capability, payload, *, company_id, actor_id, role, channel):
        self.calls.append((capability, payload, company_id, actor_id, role, channel))
        if self.error:
            raise self.error("safe fixture error")
        citations = (
            [{"title": "ARLIS", "source_url": "https://www.arlis.am/example", "authority": "ARLIS"}]
            if capability == "legal.answer"
            else []
        )
        data = {"ready": True} if capability == "copilot.status" else {"records": [], "queued": True}
        return "request-fixture-001", {
            "schema_version": 1,
            "capability": capability,
            "model_used": False,
            "display_text": f"Completed {capability}",
            "citations": citations,
            "data": data,
        }


@pytest.fixture
def owner():
    return AgentContext(actor_id=23, company_id=7, role="owner", channel="odoo")


def test_multilingual_planner_routes_only_bounded_capabilities():
    assert plan_message("Ստուգիր Armsoft-ի համաժամացման վիճակը").capability == "armsoft.sync_status"
    assert plan_message("Show supplier payable balances").capability == "armsoft.supplier_balances"
    assert plan_message("Проверь сверку Armsoft").capability == "armsoft.reconcile"
    legal = plan_message("Ի՞նչ է պահանջում ՀՀ հարկային օրենքը")
    assert legal.capability == "legal.answer"
    assert legal.payload == {"question": "Ի՞նչ է պահանջում ՀՀ հարկային օրենքը"}
    arabic = plan_message("اعرض مستحقات الموردين")
    assert arabic.capability == "armsoft.supplier_balances"
    assert arabic.locale == "ar"


def test_document_trace_extracts_one_safe_identifier_and_requests_missing_input():
    plan = plan_message("Trace Armsoft document B8030260210 for 192000 AMD")
    assert plan.capability == "armsoft.trace_document"
    assert plan.payload["document_number"] == "B8030260210"
    missing = plan_message("Trace an Armsoft document")
    assert missing.state == "needs_input"
    assert missing.capability is None


def test_document_trace_rejects_amount_only_and_ambiguous_identifiers():
    amount_only = plan_message("Trace 192000 AMD")
    assert amount_only.state == "needs_input"
    assert amount_only.capability is None

    ambiguous = plan_message("Trace invoice A100 and document B200")
    assert ambiguous.state == "needs_input"
    assert ambiguous.capability is None
    assert "մեկ" not in ambiguous.summary  # English request receives English clarification.


def test_armenian_plans_and_results_remain_armenian(owner):
    plan = plan_message("Ցույց տուր մատակարարների պարտքերը")
    assert plan.locale == "hy_AM"
    assert "մատակարար" in plan.summary.casefold()
    gateway = FixtureGateway()
    response = A1Agent(gateway).handle("Ցույց տուր մատակարարների պարտքերը", context=owner)
    assert response.status == "success"
    assert "Բեռնվել է" in response.summary
    assert "ստուգեք" in response.next_actions[0]


def test_natural_language_sync_never_calls_a_tool(owner):
    gateway = FixtureGateway()
    response = A1Agent(gateway).handle("Sync Armsoft now", context=owner)
    assert response.status == "warning"
    assert response.plan["confirmation_required"] is True
    assert gateway.calls == []


def test_unrelated_sync_request_is_not_assumed_to_mean_armsoft(owner):
    gateway = FixtureGateway()
    response = A1Agent(gateway).handle("Sync the calendar now", context=owner)
    assert response.status == "warning"
    assert response.plan["intent"] == "unknown"
    assert response.plan["confirmation_required"] is False
    assert gateway.calls == []


def test_explicit_owner_sync_is_separate_idempotent_action(owner):
    gateway = FixtureGateway()
    response = A1Agent(gateway).confirm_armsoft_sync("manual-2026-07-19-001", context=owner)
    assert response.status == "success"
    assert gateway.calls[0][0] == "task.armsoft_sync"
    assert gateway.calls[0][1] == {"confirm": True, "idempotency_key": "manual-2026-07-19-001"}


def test_viewer_cannot_use_owner_armsoft_capability():
    gateway = FixtureGateway()
    viewer = AgentContext(actor_id=24, company_id=7, role="viewer", channel="odoo")
    response = A1Agent(gateway).handle("Show supplier balances", context=viewer)
    assert response.status == "error"
    assert response.error["code"] == "OwnerAccessRequired"
    assert gateway.calls == []


def test_success_observation_has_required_shape_and_hides_raw_payload(owner):
    gateway = FixtureGateway()
    question = "What does Armenian tax law require?"
    payload = A1Agent(gateway).handle(question, context=owner).materialize()
    assert {"status", "summary", "next_actions", "artifacts"} <= set(payload)
    assert payload["plan"]["capability"] == "legal.answer"
    assert payload["plan"]["payload_keys"] == ["question"]
    assert question not in json.dumps(payload["plan"])
    assert payload["model_used"] is False
    assert payload["artifacts"] == ["request_id:request-fixture-001", "https://www.arlis.am/example"]


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (GatewayUnavailable, "GatewayUnavailable"),
        (GatewayDenied, "GatewayDenied"),
        (GatewayProtocolError, "GatewayProtocolError"),
    ],
)
def test_failures_include_recovery_and_stop_contract(owner, failure, code):
    gateway = FixtureGateway()
    gateway.error = failure
    payload = A1Agent(gateway).handle("status", context=owner).materialize()
    assert payload["status"] == "error"
    assert payload["error"]["code"] == code
    assert payload["error"]["root_cause_hint"]
    assert payload["error"]["safe_retry"]
    assert payload["error"]["stop_condition"]


def test_help_is_model_off_and_does_not_call_gateway(owner):
    gateway = FixtureGateway()
    response = A1Agent(gateway).handle("Ի՞նչ կարող ես անել", context=owner)
    assert response.status == "success"
    assert response.model_used is False
    assert response.data["write_capabilities"] == []
    assert gateway.calls == []


def test_packaged_launcher_can_plan_from_unrelated_directory():
    completed = subprocess.run(
        [str(SERVICE_ROOT / "bin/a1-agent"), "--plan", "Trace document B8030260210", "--json"],
        cwd="/",
        env={"LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["status"] == "success"
    assert payload["plan"]["capability"] == "armsoft.trace_document"
    assert payload["model_used"] is False
    assert completed.stderr == b""
