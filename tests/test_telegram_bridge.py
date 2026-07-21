"""Transport-filter, identity, audit, and cursor tests for the Telegram bridge."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "a1_agent"))
sys.path.insert(0, str(ROOT / "services" / "a1_telegram_bridge"))

from a1_agent import A1Agent  # noqa: E402
from a1_telegram_bridge import (  # noqa: E402
    Bridge,
    BridgePaths,
    Incoming,
    RegistryError,
    accept_update,
    load_registry,
)


class StubGateway:
    """Stands in for the Copilot Unix-socket gateway.

    Mirrors a1_agent.service.Gateway exactly: flat trusted-identity kwargs in,
    (request_id, data) tuple out.
    """

    def __init__(self, data=None, error=None):
        self.data = data if data is not None else {}
        self.error = error
        self.calls = []

    def call(self, capability, payload, *, company_id, actor_id, role, channel):
        self.calls.append({
            "capability": capability, "company_id": company_id,
            "actor_id": actor_id, "role": role, "channel": channel,
        })
        if self.error:
            raise self.error
        return ("req-test", self.data)


class StubTransport:
    def __init__(self, batches):
        self.batches = list(batches)
        self.sent = []
        self.fail_send = False

    def get_updates(self, offset):
        self.offset_seen = offset
        return self.batches.pop(0) if self.batches else []

    def send_message(self, chat_id, text):
        if self.fail_send:
            from a1_telegram_bridge import TransportError

            raise TransportError("send failed")
        self.sent.append((chat_id, text))


def _registry_file(tmp_path, entries):
    path = tmp_path / "identities.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path


def _bridge(tmp_path, transport, registry, gateway=None):
    return Bridge(
        transport,
        A1Agent(gateway or StubGateway()),
        registry,
        BridgePaths(offset_path=tmp_path / "offset", audit_path=tmp_path / "audit.jsonl"),
    )


# --- transport filtering ----------------------------------------------------

def test_group_messages_are_dropped_before_parsing():
    # A bot in a group receives every message; that is not a boundary this
    # bridge holds, so group traffic must never reach the agent.
    for chat_type in ("group", "supergroup", "channel"):
        update = {
            "update_id": 1,
            "message": {"chat": {"id": -100, "type": chat_type}, "text": "status"},
        }
        assert accept_update(update) is None


def test_private_text_is_accepted_and_trimmed():
    incoming = accept_update(
        {"update_id": 7, "message": {"chat": {"id": 42, "type": "private"}, "text": "  status  "}}
    )
    assert incoming == Incoming(update_id=7, chat_id=42, text="status")


def test_non_text_and_malformed_updates_are_ignored():
    for update in (
        {"update_id": 1, "message": {"chat": {"id": 1, "type": "private"}, "photo": []}},
        {"update_id": 1, "message": {"chat": {"id": 1, "type": "private"}, "text": "   "}},
        {"update_id": 1, "edited_message": {"chat": {"id": 1, "type": "private"}, "text": "x"}},
        {"message": {"chat": {"id": 1, "type": "private"}, "text": "x"}},
        "not-a-dict",
    ):
        assert accept_update(update) is None


# --- identity ---------------------------------------------------------------

def test_registry_rejects_unsafe_entries(tmp_path):
    for bad in (
        [{"channel": "telegram", "chat_id": 0, "actor_id": 2, "company_id": 1}],
        [{"channel": "telegram", "chat_id": 5, "actor_id": -1, "company_id": 1}],
        [{"channel": "telegram", "chat_id": 5, "actor_id": 2, "company_id": 1, "role": "admin"}],
        [{"channel": "telegram", "chat_id": 5, "actor_id": True, "company_id": 1}],
    ):
        with pytest.raises(RegistryError):
            load_registry(_registry_file(tmp_path, bad))


def test_registry_rejects_duplicate_chat_ids(tmp_path):
    entries = [
        {"channel": "telegram", "chat_id": 5, "actor_id": 2, "company_id": 1},
        {"channel": "telegram", "chat_id": 5, "actor_id": 3, "company_id": 1},
    ]
    with pytest.raises(RegistryError):
        load_registry(_registry_file(tmp_path, entries))


def test_registry_ignores_other_channels(tmp_path):
    entries = [
        {"channel": "whatsapp", "chat_id": 9, "actor_id": 2, "company_id": 1},
        {"channel": "telegram", "chat_id": 5, "actor_id": 2, "company_id": 1},
    ]
    assert list(load_registry(_registry_file(tmp_path, entries))) == [5]


def test_unregistered_chat_is_refused_without_reaching_the_agent(tmp_path):
    gateway = StubGateway()
    bridge = _bridge(tmp_path, StubTransport([]), {}, gateway)
    reply = bridge.handle(Incoming(update_id=1, chat_id=999, text="status"))
    assert "not registered" in reply
    assert gateway.calls == [], "an unregistered chat must never call a governed tool"


def test_identity_comes_from_registry_not_the_message(tmp_path):
    registry = load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7, "company_id": 3, "role": "viewer"},
    ]))
    gateway = StubGateway()
    bridge = _bridge(tmp_path, StubTransport([]), registry, gateway)
    bridge.handle(Incoming(update_id=1, chat_id=42, text="armsoft status"))
    assert gateway.calls, "a registered chat should reach a governed tool"
    call = gateway.calls[0]
    assert (call["actor_id"], call["company_id"], call["role"], call["channel"]) == (
        7, 3, "viewer", "telegram",
    )


# --- failure handling -------------------------------------------------------

def test_gateway_failure_is_not_leaked_to_the_chat(tmp_path):
    registry = load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7, "company_id": 3},
    ]))
    gateway = StubGateway(error=RuntimeError("socket /run/secret.sock refused"))
    bridge = _bridge(tmp_path, StubTransport([]), registry, gateway)
    reply = bridge.handle(Incoming(update_id=1, chat_id=42, text="armsoft status"))
    assert "secret.sock" not in reply and "Traceback" not in reply
    assert "Nothing was changed" in reply


# --- audit ------------------------------------------------------------------

def test_audit_records_digest_not_message_body(tmp_path):
    registry = load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7, "company_id": 3},
    ]))
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    secret = "Spayka owes us 682000 AMD"
    bridge.handle(Incoming(update_id=1, chat_id=42, text=secret))
    audit = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert secret not in audit and "682000" not in audit
    record = json.loads(audit.splitlines()[0])
    assert record["chat_id"] == 42 and len(record["message_sha256"]) == 64


# --- poll cursor ------------------------------------------------------------

def test_offset_is_monotonic_and_survives_restart(tmp_path):
    registry = load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7, "company_id": 3},
    ]))
    updates = [
        {"update_id": 11, "message": {"chat": {"id": 42, "type": "private"}, "text": "status"}},
        {"update_id": 10, "message": {"chat": {"id": 42, "type": "private"}, "text": "status"}},
    ]
    transport = StubTransport([updates])
    bridge = _bridge(tmp_path, transport, registry)
    assert bridge.poll_once() == 2
    assert (tmp_path / "offset").read_text(encoding="ascii").strip() == "12"

    restarted = _bridge(tmp_path, StubTransport([[]]), registry)
    restarted.poll_once()
    assert restarted._transport.offset_seen == 12


def test_ignored_updates_still_advance_the_cursor(tmp_path):
    transport = StubTransport([[
        {"update_id": 20, "message": {"chat": {"id": -1, "type": "group"}, "text": "hi"}},
    ]])
    bridge = _bridge(tmp_path, transport, {})
    assert bridge.poll_once() == 0
    assert (tmp_path / "offset").read_text(encoding="ascii").strip() == "21"


def test_failed_send_does_not_advance_the_cursor(tmp_path):
    registry = load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7, "company_id": 3},
    ]))
    transport = StubTransport([[
        {"update_id": 30, "message": {"chat": {"id": 42, "type": "private"}, "text": "status"}},
    ]])
    transport.fail_send = True
    bridge = _bridge(tmp_path, transport, registry)
    assert bridge.poll_once() == 0
    assert not (tmp_path / "offset").exists(), "an unsent reply must be retried"


# --- unified agent: layers, commands, voice ----------------------------------

from a1_telegram_bridge import engine as _engine  # noqa: E402


def _identity_registry(tmp_path, roles=("reporting", "tasks")):
    return load_registry(_registry_file(tmp_path, [
        {"channel": "telegram", "chat_id": 42, "actor_id": 7,
         "company_id": 3, "roles": list(roles)},
    ]))


def test_voice_updates_are_accepted_dm_only():
    voice = {"update_id": 9, "message": {
        "chat": {"id": 42, "type": "private"},
        "voice": {"file_id": "F1", "file_size": 1234}}}
    incoming = accept_update(voice)
    assert incoming.is_voice and incoming.voice_file_id == "F1"
    group_voice = {"update_id": 9, "message": {
        "chat": {"id": -1, "type": "group"},
        "voice": {"file_id": "F1"}}}
    assert accept_update(group_voice) is None


def test_lang_command_persists_and_validates(tmp_path, monkeypatch):
    registry = _identity_registry(tmp_path)
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    reply = bridge.handle(Incoming(update_id=1, chat_id=42, text="/lang ru"))
    assert "ru" in reply
    assert bridge._prefs.voice_lang(42) == "ru"
    reply = bridge.handle(Incoming(update_id=2, chat_id=42, text="/lang klingon"))
    assert "hy|ru|en|ar|auto" in reply


def test_reporting_commands_refuse_without_role_or_datasource(tmp_path):
    registry = _identity_registry(tmp_path, roles=("reporting",))
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    # engine.Odoo unconfigured in tests -> explicit refusal, no crash
    assert "կապված չէ" in bridge.handle(
        Incoming(update_id=1, chat_id=42, text="/report"))
    viewer = _identity_registry(tmp_path, roles=())
    bridge2 = _bridge(tmp_path, StubTransport([]), viewer)
    assert "իրավունք" in bridge2.handle(
        Incoming(update_id=2, chat_id=42, text="/report"))


def test_task_flow_stages_and_confirms(tmp_path, monkeypatch):
    registry = _identity_registry(tmp_path)
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    monkeypatch.setattr(_engine.Odoo, "configured", property(lambda self: True))
    monkeypatch.setattr(_engine, "create_task", lambda odoo, text: 77)
    staged = bridge.handle(Incoming(update_id=1, chat_id=42, text="/task check stock"))
    assert "Կոդ՝" in staged
    code = staged.split("Կոդ՝ ")[1].split()[0]
    done = bridge.handle(Incoming(update_id=2, chat_id=42, text=f"/confirm {code}"))
    assert "№77" in done
    # a second confirm of the same code must fail
    again = bridge.handle(Incoming(update_id=3, chat_id=42, text=f"/confirm {code}"))
    assert "չկա" in again or "անվավեր" in again


def test_freeform_falls_through_planner_to_llm(tmp_path, monkeypatch):
    registry = _identity_registry(tmp_path)
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    monkeypatch.setattr(_engine, "ask_with_fallback",
                        lambda ask, p, f, *a: "LLM-ANSWER")
    reply = bridge.handle(Incoming(update_id=1, chat_id=42,
                                   text="Ինչպե՞ս ես այսօր"))
    assert reply == "LLM-ANSWER"


def test_partner_question_routes_to_tool_layer_when_configured(tmp_path, monkeypatch):
    registry = _identity_registry(tmp_path)
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    monkeypatch.setattr(_engine.Odoo, "configured", property(lambda self: True))
    monkeypatch.setattr(_engine, "chat_with_tools",
                        lambda q, m, o, lang="hy": "TOOL-ANSWER")
    reply = bridge.handle(Incoming(update_id=1, chat_id=42,
                                   text="what does Spayka owe us"))
    assert reply == "TOOL-ANSWER"


def test_planner_capability_still_reaches_the_agent(tmp_path):
    registry = _identity_registry(tmp_path)
    gateway = StubGateway()
    bridge = _bridge(tmp_path, StubTransport([]), registry, gateway)
    bridge.handle(Incoming(update_id=1, chat_id=42, text="armsoft status"))
    assert gateway.calls, "deterministic layer must be consulted first"


def test_engine_reply_lang_and_partner_domain():
    assert _engine.resolve_reply_lang("auto", "ru") == "ru"
    assert _engine.resolve_reply_lang("auto", "ja") == "en"
    assert _engine.resolve_reply_lang("ar", "en") == "ar"
    rich = _engine.LedgerDialect({"reporting_enabled", "debit", "credit",
                                  "coa_account_id"})
    domain = _engine._counterparty_domain("Սպայկա", rich)
    terms = [d for d in domain if isinstance(d, tuple)
             and d[0] == "coa_account_id.account_code"]
    assert domain.count("|") == len(terms) - 1
    prefixes = {t[2].rstrip("%") for t in terms}
    # Tax balances are owed to or by the state, never the counterparty.
    for excluded in ("225", "226", "229", "524"):
        assert excluded not in prefixes


def test_ledger_dialect_adapts_to_either_schema():
    rich = _engine.LedgerDialect({"reporting_enabled", "debit", "credit",
                                  "coa_account_id"})
    assert rich.base_domain == [("reporting_enabled", "=", True)]
    assert (rich.debit, rich.credit) == ("debit", "credit")
    assert rich.account == "coa_account_id.account_code"

    wizard = _engine.LedgerDialect({"amount_debit", "amount_credit",
                                    "reporting_account_code", "partner_name"})
    # No supersession flag: superseded batches are never imported, so an
    # unfiltered domain is correct there rather than merely tolerated.
    assert wizard.base_domain == []
    assert (wizard.debit, wizard.credit) == ("amount_debit", "amount_credit")
    assert wizard.account == "reporting_account_code"


# --- ledger dialect TTL cache (upgrade under a live bridge) -----------------

def _clear_schema_cache():
    _engine._dialect = None
    _engine._dialect_at = None
    _engine._models = None
    _engine._models_at = None


def _fake_fields_odoo(monkeypatch, fields_provider, clock):
    """Wire a fake Odoo.execute that returns fields_get from *fields_provider*.

    *fields_provider* is a zero-arg callable returning the fields_get dict.
    *clock* is a one-element list of floats monkeypatched as ``_now``.
    Returns the list of (model, method) call records.
    """
    calls: list[tuple[str, str]] = []

    def execute(self, model, method, **kwargs):
        calls.append((model, method))
        if model == _engine.LEDGER and method == "fields_get":
            return fields_provider()
        raise AssertionError(f"unexpected execute({model!r}, {method!r})")

    monkeypatch.setattr(_engine.Odoo, "execute", execute)
    monkeypatch.setattr(_engine, "_now", lambda: clock[0])
    return calls


def test_ledger_dialect_within_ttl_probes_once(monkeypatch):
    _clear_schema_cache()
    clock = [1_000.0]
    fields = {"amount_debit": {"type": "float"},
              "amount_credit": {"type": "float"}}
    calls = _fake_fields_odoo(monkeypatch, lambda: fields, clock)
    monkeypatch.setenv("A1_BRIDGE_DIALECT_TTL_SECONDS", "300")

    odoo = _engine.Odoo()
    first = _engine.ledger_dialect(odoo)
    clock[0] = 1_100.0  # still within 300s
    second = _engine.ledger_dialect(odoo)

    assert first is second
    assert first.base_domain == []
    assert sum(1 for m, meth in calls if meth == "fields_get") == 1


def test_ledger_dialect_reprobes_after_ttl_and_picks_up_reporting_flag(
        monkeypatch):
    _clear_schema_cache()
    clock = [1_000.0]
    # Starts without reporting_enabled (pre-upgrade wizard schema).
    schema = [{"amount_debit": {"type": "float"},
               "amount_credit": {"type": "float"}}]
    calls = _fake_fields_odoo(monkeypatch, lambda: schema[0], clock)
    monkeypatch.setenv("A1_BRIDGE_DIALECT_TTL_SECONDS", "300")

    odoo = _engine.Odoo()
    before = _engine.ledger_dialect(odoo)
    assert before.base_domain == []
    assert before.reporting_flag is False

    # Addon upgrade lands reporting_enabled; TTL expires.
    schema[0] = {
        "reporting_enabled": {"type": "boolean"},
        "debit": {"type": "float"},
        "credit": {"type": "float"},
        "coa_account_id": {"type": "many2one"},
    }
    clock[0] = 1_000.0 + 301.0
    after = _engine.ledger_dialect(odoo)

    assert after.reporting_flag is True
    assert after.base_domain == [("reporting_enabled", "=", True)]
    assert sum(1 for m, meth in calls if meth == "fields_get") == 2


def test_ledger_execute_failure_invalidates_dialect_cache(monkeypatch):
    _clear_schema_cache()
    clock = [1_000.0]
    schema = [{"amount_debit": {"type": "float"},
               "amount_credit": {"type": "float"}}]
    fields_gets = {"n": 0}

    def json2(self, model, method, **kwargs):
        if model == _engine.LEDGER and method == "fields_get":
            fields_gets["n"] += 1
            return schema[0]
        if model == _engine.LEDGER and method == "search_count":
            raise RuntimeError("upgrade in progress")
        raise AssertionError(f"unexpected _json2({model!r}, {method!r})")

    monkeypatch.setattr(_engine.Odoo, "_json2", json2)
    monkeypatch.setattr(_engine, "_now", lambda: clock[0])
    monkeypatch.setenv("A1_BRIDGE_DIALECT_TTL_SECONDS", "300")

    odoo = _engine.Odoo()
    d1 = _engine.ledger_dialect(odoo)
    assert d1.base_domain == []
    assert fields_gets["n"] == 1
    assert _engine._dialect is not None
    assert _engine._dialect_at == clock[0]

    with pytest.raises(RuntimeError, match="upgrade"):
        odoo.execute(_engine.LEDGER, "search_count", domain=[])
    # Cache is marked stale so the next reader re-probes.
    assert _engine._dialect_at is None

    # Next dialect call re-probes even though wall-TTL has not expired.
    schema[0] = {
        "reporting_enabled": {"type": "boolean"},
        "debit": {"type": "float"},
        "credit": {"type": "float"},
    }
    d2 = _engine.ledger_dialect(odoo)
    assert fields_gets["n"] == 2
    assert d2.base_domain == [("reporting_enabled", "=", True)]
    assert _engine._dialect_at == clock[0]


def test_ledger_dialect_ttl_zero_probes_every_call(monkeypatch):
    _clear_schema_cache()
    clock = [1_000.0]
    fields = {"amount_debit": {"type": "float"},
              "amount_credit": {"type": "float"}}
    calls = _fake_fields_odoo(monkeypatch, lambda: fields, clock)
    monkeypatch.setenv("A1_BRIDGE_DIALECT_TTL_SECONDS", "0")

    odoo = _engine.Odoo()
    _engine.ledger_dialect(odoo)
    _engine.ledger_dialect(odoo)
    _engine.ledger_dialect(odoo)

    assert sum(1 for m, meth in calls if meth == "fields_get") == 3


def test_ledger_dialect_change_logs_only_on_flag_flip(monkeypatch, caplog):
    import logging

    _clear_schema_cache()
    clock = [1_000.0]
    schema = [{"amount_debit": {"type": "float"},
               "amount_credit": {"type": "float"}}]
    _fake_fields_odoo(monkeypatch, lambda: schema[0], clock)
    monkeypatch.setenv("A1_BRIDGE_DIALECT_TTL_SECONDS", "0")  # always re-probe

    odoo = _engine.Odoo()
    logger_name = _engine.log.name
    with caplog.at_level(logging.INFO, logger=logger_name):
        _engine.ledger_dialect(odoo)  # cold probe — no prior dialect
        change_msgs = [r for r in caplog.records
                       if "reporting_enabled" in r.getMessage()
                       and "re-probe changed" in r.getMessage()]
        assert change_msgs == []

        # Same schema again — re-probe but no flag change.
        caplog.clear()
        _engine.ledger_dialect(odoo)
        change_msgs = [r for r in caplog.records
                       if "re-probe changed" in r.getMessage()]
        assert change_msgs == []

        # Flag appears — exactly one change log line.
        schema[0] = {
            "reporting_enabled": {"type": "boolean"},
            "debit": {"type": "float"},
            "credit": {"type": "float"},
        }
        caplog.clear()
        _engine.ledger_dialect(odoo)
        change_msgs = [r for r in caplog.records
                       if "re-probe changed" in r.getMessage()]
        assert len(change_msgs) == 1
        assert "False → True" in change_msgs[0].getMessage()

        # Flag still present — no further change log.
        caplog.clear()
        _engine.ledger_dialect(odoo)
        change_msgs = [r for r in caplog.records
                       if "re-probe changed" in r.getMessage()]
        assert change_msgs == []


def test_counterparty_domain_uses_the_wizard_account_field():
    wizard = _engine.LedgerDialect({"amount_debit", "amount_credit",
                                    "reporting_account_code"})
    domain = _engine._counterparty_domain("Սպայկա", wizard)
    terms = [d for d in domain if isinstance(d, tuple)
             and d[0] == "reporting_account_code"]
    assert len(terms) == len(_engine.COUNTERPARTY_ACCOUNTS)
    assert domain.count("|") == len(terms) - 1
    assert not any(d[0] == "reporting_enabled"
                   for d in domain if isinstance(d, tuple))


def test_engine_tool_layer_discards_model_prose(monkeypatch):
    monkeypatch.setattr(_engine, "load_system_prompt", lambda: "sys")
    monkeypatch.setattr(_engine, "post_json", lambda *a, **k: {
        "message": {"content": "Սպայկան պարտք է 5 միլիոն։"}})
    out = _engine.chat_with_tools("ինչքան է պարտքը", "m", _engine.Odoo())
    assert out == _engine.routing_failed("hy") and "5 միլիոն" not in out


# --- cross-script counterparty names ---------------------------------------
# The ledger stores Armenian names only; users ask in three scripts and
# speech adds case endings. Each of these reached "not found" in production.

_LEDGER_NAMES = ["Սպայկա ՍՊԸ", "Ագրո Պրոգրես Գրուպ ՍՊԸ", "Արմոսֆերա ՍՊԸ"]


@pytest.mark.parametrize("query", [
    "Սպայկա",      # Armenian, as stored
    "Спайка",      # Russian nominative
    "спайки",      # Russian genitive — how speech renders it
    "Spayka",      # Latin transliteration
    "spayka llc",  # Latin with a legal form
])
def test_counterparty_matches_across_scripts(query):
    assert _engine.match_partner_name(query, _LEDGER_NAMES) == "Սպայկա ՍՊԸ"


def test_counterparty_match_does_not_invent_a_partner():
    assert _engine.match_partner_name("Կոկա Կոլա", _LEDGER_NAMES) == ""
    assert _engine.match_partner_name("Gazprom", _LEDGER_NAMES) == ""


def test_counterparty_match_ignores_too_short_a_query():
    assert _engine.match_partner_name("Սպ", _LEDGER_NAMES) == ""


# --- reply language ---------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Ինչքան է Սպայկայի պարտքը", "hy"),
    ("Покажи баланс спайки", "ru"),
    ("What does Spayka owe us", "en"),
    ("ما هو رصيد سبايكا", "ar"),
    ("", "en"),
])
def test_typed_message_language_follows_its_script(text, expected):
    assert _engine.detect_text_lang(text) == expected


def test_non_armenian_turns_lead_with_the_multilingual_model():
    # armenian-cfo answers in Armenian whatever the prompt says, so a
    # Russian question must not be sent to it first.
    assert _engine.model_for_language("hy")[0] == _engine.MODEL_PRIMARY
    for lang in ("ru", "en", "ar"):
        assert _engine.model_for_language(lang)[0] == _engine.MODEL_FALLBACK


def test_language_directive_names_the_language():
    assert "RUSSIAN" in _engine.language_directive("ru")
    assert _engine.language_directive("") == ""


@pytest.mark.parametrize("lang,expected", [
    ("hy", "մեր պարտքը"), ("ru", "мы должны"),
    ("en", "we owe"), ("ar", "علينا"),
])
def test_partner_verdict_is_written_in_the_asked_language(lang, expected):
    result = {"found": True, "partner": "Սպայկա ՍՊԸ", "balance": -682000.0,
              "debit": 0.0, "credit": 682000.0, "lines": 4}
    assert expected in _engine.format_partner_position(result, lang)


def test_partner_found_in_free_text_without_a_tool_call():
    # The tool model free-associates in Armenian instead of calling the tool.
    # A question already classified as a counterparty question must still
    # resolve, deterministically, from the names the ledger actually holds.
    names = ["Սպայկա ՍՊԸ", "Ագրո Պրոգրես Գրուպ ՍՊԸ"]
    assert _engine.partner_in_text(
        "Ինչքան է Սպայկայի պարտքը", names) == "Սպայկա ՍՊԸ"
    assert _engine.partner_in_text(
        "Покажи баланс спайки, пожалуйста", names) == "Սպայկա ՍՊԸ"
    assert _engine.partner_in_text(
        "what does Spayka owe us", names) == "Սպայկա ՍՊԸ"


def test_free_text_partner_match_never_invents_a_counterparty():
    names = ["Սպայկա ՍՊԸ", "Ագրո Պրոգրես Գրուպ ՍՊԸ"]
    assert _engine.partner_in_text("What does Gazprom owe us", names) == ""
    assert _engine.partner_in_text("покажи баланс", names) == ""


def test_routing_failure_speaks_the_asked_language():
    assert "журнал" in _engine.routing_failed("ru")
    assert "ledger" in _engine.routing_failed("en")
    assert "մատյանի" in _engine.routing_failed("hy")
    assert _engine.routing_failed("zz") == _engine.routing_failed("hy")


# --- selectable STT engine --------------------------------------------------

def test_stt_command_persists_and_lists(tmp_path):
    registry = _identity_registry(tmp_path)
    bridge = _bridge(tmp_path, StubTransport([]), registry)
    reply = bridge.handle(Incoming(update_id=1, chat_id=42, text="/stt chirp"))
    assert "chirp" in reply
    assert bridge._prefs.stt_engine(42) == "chirp"
    # bare/invalid shows the menu and the current choice, and states the rule
    reply = bridge.handle(Incoming(update_id=2, chat_id=42, text="/stt bogus"))
    assert "Whisper large-v3" in reply and "Chirp 3" in reply
    assert "Armenian is always local" in reply


def test_stt_engine_maps_to_sidecar_backend():
    assert _engine._ENGINE_TO_BACKEND["local"] == "local"
    assert _engine._ENGINE_TO_BACKEND["chirp"] == "remote"
    assert _engine._ENGINE_TO_BACKEND["auto"] == "auto"


def test_stt_engine_default_and_invalid_fall_back(tmp_path):
    store = _engine.PrefStore(tmp_path / "prefs.json")
    assert store.stt_engine(999) == _engine.STT_ENGINE_DEFAULT
    store.set_stt_engine(999, "nonsense")
    assert store.stt_engine(999) == _engine.STT_ENGINE_DEFAULT  # invalid ignored
    store.set_stt_engine(999, "chirp")
    assert store.stt_engine(999) == "chirp"


def test_transcribe_sends_backend_and_returns_it(monkeypatch):
    captured = {}

    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self):
            return b'{"text": "hi", "language": "en", "backend": "remote"}'

    def fake_urlopen(request, timeout=None):
        captured["url"] = request.full_url
        return _Resp()

    monkeypatch.setattr(_engine.urllib.request, "urlopen", fake_urlopen)
    text, lang, backend = _engine.transcribe(b"a", "en", "chirp")
    assert (text, lang, backend) == ("hi", "en", "remote")
    assert "backend=remote" in captured["url"]


def test_stt_badge_distinguishes_all_three_engines():
    assert _engine.stt_badge("remote", "ru") == "☁️ Chirp 3"
    assert _engine.stt_badge("local", "ru") == "🔒 Whisper large-v3 (local)"
    # Armenian never shows the cloud badge and is labelled as its own model.
    assert _engine.stt_badge("local", "hy") == "🔒 Armenian model (local)"
    assert _engine.stt_badge("local", "") == "🔒 Armenian model (local)"
