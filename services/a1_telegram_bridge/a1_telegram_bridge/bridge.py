"""Telegram <-> A1 Agent bridge: identity-bound, DM-only, and governed.

The deterministic A1 Agent and governed data tools always precede the optional
local conversational model. Model prose has no A1 data access and is never
accepted as a financial tool result.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from a1_agent import A1Agent, AgentContext
from a1_agent.planner import plan_message

from . import engine, webtools
from .registry import Identity
from .secure_state import (
    Pseudonymizer,
    SecureStateError,
    append_owner_line,
    atomic_write_owner,
    canonical_json,
    ensure_owner_directory,
    migrate_and_prune_audit,
    read_owner_file,
)
from .transport import Incoming, TelegramTransport, TransportError, accept_update

AUDIT_VERSION = 2


@dataclass(frozen=True)
class BridgePaths:
    offset_path: Path
    audit_path: Path
    audit_key_path: Path


def render(response) -> str:
    """Flatten an AgentResponse into the text a chat user should see."""
    lines = [response.summary]
    for citation in getattr(response, "citations", ()) or ():
        title = citation.get("title") or "Source"
        url = citation.get("source_url")
        lines.append(f"— {title}: {url}" if url else f"— {title}")
    for action in getattr(response, "next_actions", ()) or ():
        lines.append(f"→ {action}")
    return "\n".join(line for line in lines if line)


class Bridge:
    def __init__(
        self,
        transport: TelegramTransport,
        agent: A1Agent,
        registry: dict[int, Identity],
        paths: BridgePaths,
        *,
        audit_retention_days: int = 30,
        voice_enabled: bool = True,
    ) -> None:
        if not isinstance(voice_enabled, bool):
            raise SecureStateError("Telegram voice feature flag must be boolean")
        if paths.offset_path.parent != paths.audit_path.parent:
            raise SecureStateError("Telegram cursor and audit must share one protected state directory")
        ensure_owner_directory(paths.offset_path.parent)
        self._transport = transport
        self._agent = agent
        self._registry = registry
        self._paths = paths
        self._pseudonymizer = Pseudonymizer.from_file(paths.audit_key_path)
        migrate_and_prune_audit(
            paths.audit_path,
            pseudonymizer=self._pseudonymizer,
            retention_days=audit_retention_days,
        )
        self._offset = self._load_offset()
        self._odoo = engine.Odoo()
        self._prefs = engine.PrefStore(
            self._paths.offset_path.parent / "prefs.json",
            self._pseudonymizer,
        )
        self._pending: dict[str, dict] = {}
        self._voice_enabled = voice_enabled
        self._reply_voice: str = ""  # per-turn: speak the reply in this lang

    # --- durable poll cursor -------------------------------------------------

    def _load_offset(self) -> int:
        if not self._paths.offset_path.exists():
            return 0
        raw = read_owner_file(
            self._paths.offset_path,
            label="Telegram update cursor",
            maximum=64,
        )
        try:
            text = raw.decode("ascii")
            value = int(text.strip())
        except (UnicodeError, ValueError) as exc:
            raise SecureStateError("Telegram update cursor is invalid") from exc
        if value < 0 or raw != f"{value}\n".encode("ascii"):
            raise SecureStateError("Telegram update cursor is not canonical")
        return value

    def _save_offset(self, update_id: int) -> None:
        # Monotonic: a replayed or out-of-order update must never rewind the
        # cursor, or an already-served message gets served twice.
        nxt = max(self._offset, update_id + 1)
        if nxt == self._offset:
            return
        self._offset = nxt
        atomic_write_owner(
            self._paths.offset_path,
            f"{nxt}\n".encode("ascii"),
            label="Telegram update cursor",
        )

    # --- audit ---------------------------------------------------------------

    def _audit(self, chat_id: int, text: str, outcome: str) -> None:
        """Record that a turn happened, never what was said.

        Message bodies can carry counterparty names and amounts; the audit
        trail only needs to prove which identity was served and how it ended.
        """
        if not isinstance(outcome, str) or not 1 <= len(outcome) <= 96:
            raise SecureStateError("Telegram audit outcome is invalid")
        record = {
            "version": AUDIT_VERSION,
            "ts": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "chat_id_hmac": self._pseudonymizer.chat(chat_id),
            "message_hmac": self._pseudonymizer.message(text),
            "outcome": outcome,
        }
        append_owner_line(
            self._paths.audit_path,
            canonical_json(record),
            label="Telegram audit trail",
        )

    # --- one turn ------------------------------------------------------------

    def handle(self, incoming: Incoming) -> str:
        identity = self._registry.get(incoming.chat_id)
        self._reply_voice = ""
        if identity is None:
            # Unregistered chats get a flat refusal with no capability hints.
            self._audit(incoming.chat_id, incoming.text or "(voice)",
                        "unregistered")
            return "This chat is not registered for A1 Suite."
        text = incoming.text
        if incoming.is_voice:
            if not self._voice_enabled:
                self._audit(incoming.chat_id, "(voice)", "voice_disabled")
                self._safe_send(incoming.chat_id, "Ձայնը միացված չէ։ Ուղարկեք տեքստային հաղորդագրություն։")
                return ""
            text = self._voice_in(incoming, identity)
            if not text:
                return ""  # the user was already told why
        try:
            return self._route(incoming.chat_id, text, identity)
        except ValueError:
            self._audit(incoming.chat_id, text, "rejected")
            return "That request could not be read. Send a shorter plain-text message."
        except Exception:  # noqa: BLE001 — details must not reach the chat
            self._audit(incoming.chat_id, text, "error")
            return "A1 is temporarily unavailable. Nothing was changed."

    # --- voice in --------------------------------------------------------

    def _voice_in(self, incoming: Incoming, identity: Identity) -> str:
        pref = self._prefs.voice_lang(incoming.chat_id)
        chosen_engine = self._prefs.stt_engine(incoming.chat_id)
        try:
            audio = self._transport.file_bytes(incoming.voice_file_id)
            transcript, detected, backend = engine.transcribe(
                audio, pref, chosen_engine)
        except Exception:  # noqa: BLE001 — never crash the loop on audio
            self._audit(incoming.chat_id, "(voice)", "stt_error")
            self._safe_send(incoming.chat_id,
                            "Ձայնի ծառայությունը անհասանելի է։ Գրեք տեքստով։")
            return ""
        if not transcript:
            self._audit(incoming.chat_id, "(voice)", "stt_empty")
            self._safe_send(incoming.chat_id,
                            "Ձայնագրությունը չհասկացա։ Փորձեք նորից։")
            return ""
        guard = engine.stt_guard_result(transcript, detected)
        self._audit(incoming.chat_id, transcript,
                    f"guard:{guard.get('status', 'unavailable')}")
        if engine.stt_guard_blocks(guard):
            self._safe_send(incoming.chat_id,
                            "Ձայնի անվտանգության ստուգումը չհաստատեց տեքստը։")
            return ""
        self._reply_voice = engine.resolve_reply_lang(pref, detected)
        # Show which engine transcribed, so the choice is visible and a silent
        # cloud fallback — or the refusal to send Armenian to the cloud — is
        # legible. Armenian rides its own local fine-tune, not large-v3.
        self._safe_send(incoming.chat_id,
                        f"🎧 «{transcript}»  · {engine.stt_badge(backend, pref)}")
        return transcript

    def _safe_send(self, chat_id: int, text: str) -> None:
        with contextlib.suppress(TransportError):
            self._transport.send_message(chat_id, text)

    # --- layered routing ---------------------------------------------------

    def _route(self, chat_id: int, text: str, identity: Identity) -> str:
        command, argument = "", ""
        stripped = text.strip()
        if stripped.startswith("/"):
            head, _, tail = stripped[1:].partition(" ")
            command = head.split("@", 1)[0].lower()
            argument = tail.strip()
        # Voice sets the reply language from the preference and detection; a
        # typed message carries its own script. Commands must honour it too:
        # "/partner Спайка" and "Покажи баланс спайки" are the same question.
        lang = self._reply_voice or engine.detect_text_lang(
            argument or stripped)
        reply = self._engine_command(chat_id, command, argument, identity,
                                     lang) if command else None
        if reply is not None:
            self._audit(chat_id, text, f"cmd:{command}")
            return reply
        body = argument if command == "ask" else stripped
        # deterministic FX answers beat every model on speed and truth
        rate_answer = webtools.rate_report(body)
        if rate_answer is not None:
            self._audit(chat_id, text, "fx")
            return rate_answer
        # layer 1: the model-off planner and governed gateway capabilities
        plan = plan_message(body, locale=None if identity.locale == "auto"
                            else identity.locale)
        if getattr(plan, "capability", None):
            context = AgentContext(
                actor_id=identity.actor_id, company_id=identity.company_id,
                role=identity.role, channel="telegram")
            response = self._agent.handle(body, context=context,
                                          locale=identity.locale)
            if response.status != "error":
                self._audit(chat_id, text, f"agent:{response.status}")
                return render(response)
        # layer 2: governed data tools for counterparty questions
        if self._odoo.configured and engine.looks_like_partner_question(body):
            self._audit(chat_id, text, "tools")
            return engine.chat_with_tools(body, engine.MODEL_TOOLS,
                                         self._odoo, lang)
        # layer 3: local conversational models under the channel policy
        page_url = webtools.extract_allowed_url(body)
        self._audit(chat_id, text, "llm")
        primary, fallback = engine.model_for_language(lang)
        if page_url:
            return engine.ask_with_fallback(
                engine.ask_model_grounded, primary, fallback,
                body, page_url, lang)
        return engine.ask_with_fallback(
            engine.ask_model, primary, fallback, body, lang)

    def _engine_command(self, chat_id: int, command: str, argument: str,
                        identity: Identity, lang: str = "hy") -> str | None:
        """Engine-owned commands; None lets the caller route elsewhere."""
        roles = set(identity.roles)
        if command == "help":
            lines = ["Հասանելի հրամաններ / Your commands:",
                     "/ask <հարց> — հարցրու օգնականին",
                     "/status — վիճակ"]
            if self._voice_enabled:
                lines[2:2] = [
                    "/lang hy|ru|en|ar|auto — ձայնի լեզուն",
                    "/stt auto|local|chirp — ձայնի մոդել / STT engine",
                ]
            if "reporting" in roles:
                lines[1:1] = ["/report — ֆինանսական ամփոփ",
                              "/partner <անուն> — գործընկերոջ մնացորդը"]
            if "tasks" in roles:
                lines.append("/task <տեքստ> · /confirm <կոդ> · /cancel <կոդ>")
            return "\n".join(lines)
        if command == "lang":
            if not self._voice_enabled:
                return "Ձայնային գործառույթը միացված չէ։ / Voice is not enabled."
            choice = argument.strip().lower()
            if choice not in engine.VOICE_LANGS:
                return ("Ձայնի լեզուն / Voice language: "
                        f"{self._prefs.voice_lang(chat_id)}\n"
                        "Փոխել / change՝ /lang hy|ru|en|ar|auto")
            self._prefs.set_voice_lang(chat_id, choice)
            return f"✅ Ձայնի լեզուն՝ {choice}"
        if command in {"stt", "engine"}:
            if not self._voice_enabled:
                return "Ձայնային գործառույթը միացված չէ։ / Voice is not enabled."
            choice = argument.strip().lower()
            if choice not in engine.STT_ENGINES:
                current = self._prefs.stt_engine(chat_id)
                menu = "\n".join(
                    f"{'▸' if key == current else '  '} /stt {key} — "
                    f"{engine.STT_ENGINE_LABELS[key]}"
                    for key in engine.STT_ENGINES)
                return ("Ձայնի մոդել / Speech-to-text engine "
                        f"(now: {current}):\n{menu}\n"
                        "Հայերենը միշտ տեղական է / Armenian is always local.")
            self._prefs.set_stt_engine(chat_id, choice)
            return (f"✅ Ձայնի մոդել / STT engine՝ {choice} — "
                    f"{engine.STT_ENGINE_LABELS[choice]}")
        if command in {"report", "partner"}:
            if "reporting" not in roles:
                return "Այս հրամանի իրավունք չունեք։"
            if not self._odoo.configured:
                return "Տվյալների աղբյուրը կապված չէ։ / Data source not connected."
            if command == "report":
                return engine.build_report(self._odoo)
            if not argument:
                return "Գրեք գործընկերոջ անունը՝ /partner <անուն>"
            return engine.format_partner_position(
                engine.partner_position(self._odoo, argument), lang)
        if command in {"task", "confirm", "cancel"}:
            if "tasks" not in roles:
                return "Գրելու իրավունք չունեք։"
            if not self._odoo.configured:
                return "Տվյալների աղբյուրը կապված չէ։ / Data source not connected."
            now = time.time()
            if command == "task":
                if not argument:
                    return "Գրեք առաջադրանքը՝ /task <տեքստ>"
                code = secrets.token_hex(3)
                self._pending[code] = {"chat": chat_id, "text": argument,
                                       "created": now}
                return (f"✅ Առաջադրանքը գրանցվեց։ Կոդ՝ {code}\n"
                        f"Հաստատել՝ /confirm {code} · Չեղարկել՝ /cancel {code}\n"
                        "⏳ Կոդը վավեր է 10 րոպե։")
            code, problem = engine.resolve_confirmation(
                self._pending, chat_id, argument, now)
            if problem == "none":
                return "Սպասող առաջադրանք չկա։ Սկսեք՝ /task <տեքստ>"
            if problem == "multiple":
                live = engine.live_confirmations(self._pending, chat_id, now)
                return "Մի քանի սպասող կա. նշեք կոդը՝\n" + "\n".join(
                    f"/{command} {c} — «{e['text'][:40]}»"
                    for c, e in live.items())
            if problem == "invalid":
                return "Կոդը անվավեր է կամ ժամկետանց։"
            entry = self._pending.pop(code)
            if command == "cancel":
                return f"❌ Չեղարկվեց՝ «{entry['text'][:60]}»"
            task_id = engine.create_task(self._odoo, entry["text"])
            return (f"✅ Հաստատումը ընդունվեց, առաջադրանքը ստեղծվեց։ №{task_id}\n"
                    f"📝 «{entry['text'][:80]}»")
        if command == "ask":
            return None if argument else "Գրեք հարցը՝ /ask <հարց>"
        return None  # not an engine command; fall through to the layers

    def poll_once(self) -> int:
        """Serve one batch of updates. Returns the number of messages served."""
        try:
            updates = self._transport.get_updates(self._offset)
        except TransportError:
            time.sleep(3)
            return 0
        served = 0
        for update in updates:
            incoming = accept_update(update)
            if incoming is None:
                # Still advance past ignored updates or they replay forever.
                update_id = update.get("update_id") if isinstance(update, dict) else None
                if not isinstance(update_id, bool) and isinstance(update_id, int) and update_id >= 0:
                    self._save_offset(update_id)
                continue
            reply = self.handle(incoming)
            if not reply:
                self._save_offset(incoming.update_id)
                continue
            try:
                self._transport.send_message(incoming.chat_id, reply)
            except TransportError:
                # Do not advance: an unsent reply should be retried, and the
                # agent path is read-only so replay is safe. Stop this batch:
                # advancing a later update would permanently skip this one.
                break
            if self._reply_voice:
                try:
                    spoken = engine.synth_opus(reply, self._reply_voice)
                    if spoken:
                        payload, method, mime = spoken
                        self._transport.send_voice(
                            incoming.chat_id, payload, method, mime)
                except Exception:  # noqa: BLE001 — text already delivered
                    pass
            self._save_offset(incoming.update_id)
            served += 1
        return served

    def run_forever(self) -> None:
        while True:
            self.poll_once()
