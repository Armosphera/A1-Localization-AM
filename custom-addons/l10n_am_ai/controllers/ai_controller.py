# Part of l10n_am_ai. See LICENSE for copyright/license details.
#
# HTTP controller for the Armenian copilot.
#
# Routes
# ------
#
#   POST  /l10n_am_ai/ask            — JSON in/out, single-turn ask.
#   GET   /l10n_am_ai/backend_status — readiness snapshot per backend.
#
# Safety
# ------
#
# Every ask creates one ``l10n_am.ai.copilot.request`` audit row. If no
# backend is ready, the response contains a polite refusal message in
# the requested language and the request is recorded with state
# ``blocked``. If a backend IS ready and the operator has enabled the
# ``model_calls_allowed`` flag, the provider is invoked and the response
# payload plus sources are persisted as ``l10n_am.ai.copilot.response``.

import json
import logging
import time
from datetime import datetime

from odoo import _, http
from odoo.http import request

from odoo.addons.l10n_am_ai.models.ai_provider import get_provider
from odoo.addons.l10n_am_ai.models.ai_source import detect_language
from odoo.addons.l10n_am_ai.models.ai_router import LANGUAGE_PREFERENCE

_logger = logging.getLogger(__name__)


REFUSAL_MESSAGES = {
    "hy": (
        "Հարգելի օգտատեր, Armenian AI օգնականը դեռևս միաֆյուզացված չէ որևէ "
        "հաստատված backend-ի հետ:\n\n"
        "Խնդրում ենք սեփականատիրոջ կողմից միաֆյուզացնել backend-ը (Tweeties, "
        "Gemma 4 E2B, Aya) և սահմանել `model_calls_allowed=True` ու նպատակահարմար "
        "`network_allowed=True`, ապա փորձել նորից:"
    ),
    "ru": (
        "Армянский AI-помощник пока не подключён к утверждённому провайдеру. "
        "Попросите владельца подключить бэкенд (Tweeties, Gemma 4 E2B или Aya) и "
        "установить флаги `model_calls_allowed=True` и (при необходимости) "
        "`network_allowed=True`, затем повторите попытку."
    ),
    "en": (
        "The Armenian AI copilot is not yet wired to an approved "
        "backend. Ask the owner to enable a backend (Tweeties, Gemma 4 "
        "E2B, or Aya) and turn on `model_calls_allowed` plus (if hosted) "
        "`network_allowed`, then try again."
    ),
}


def _now():
    return fields.Datetime.now()


from odoo import fields  # placed after the helper to keep import order tight


class ArmeniaAIController(http.Controller):
    @http.route("/l10n_am_ai/ask", type="jsonrpc", auth="user", methods=["POST"], csrf=False)
    def ask(self, **kwargs):
        request_model = request.env["l10n_am.ai.copilot.request"]
        response_model = request.env["l10n_am.ai.copilot.response"]
        source_model = request.env["l10n_am.ai.source"]
        router = request.env["l10n_am_ai.router"]

        question = (kwargs.get("question") or "").strip()
        language = kwargs.get("language") or "auto"
        topic = kwargs.get("topic") or "accounting"
        if not question:
            return {"error": "question is required"}

        detected = detect_language(question)
        request_vals = {
            "name": question[:80],
            "question": question,
            "requested_language": language,
            "requested_role": "generation",
            "topic": topic,
            "started_at": _now(),
        }
        # The model has readonly=state + has hashes computed by a separate
        # dispatch; we keep the question_hash explicit via create override
        # below (override defined on existing class).
        request_rec = request_model.sudo().create(request_vals)
        # Patch in detected_language and question_hash (created via direct
        # write — these are readonly=True on the model).
        request_rec.sudo().write({
            "detected_language": detected,
            "question_hash": __import__("hashlib").sha256(question.encode("utf-8")).hexdigest(),
        })

        backend = router.resolve_backend(language, question)
        if not backend:
            ready_sources = source_model.search([
                ("active", "=", True),
                ("readiness_status", "=", "ready"),
            ])
            ready_embedding = router.resolve_embedding_backend()
            refusal = REFUSAL_MESSAGES.get(detected, REFUSAL_MESSAGES["en"])
            request_rec.sudo().write({
                "state": "blocked",
                "policy_message": "no ready backend for language %s" % detected,
                "response_preview": refusal,
                "finished_at": _now(),
                "result_message": refusal,
                "ready_source_count": len(ready_sources),
                "ready_embedding_backend_count": 1 if ready_embedding else 0,
                "ready_generation_backend_count": 0,
                "model_calls_attempted": False,
                "crawl_attempted": False,
                "index_attempted": False,
                "accounting_record_mutation_attempted": False,
                "journal_posting_attempted": False,
                "filing_submission_attempted": False,
            })
            return {
                "request_id": request_rec.id,
                "state": "blocked",
                "text": refusal,
                "sources": [],
                "latency_ms": 0,
                "provider_used": "",
                "model_id_used": "",
                "model_calls_attempted": False,
                "network_used": False,
            }

        ready_sources = source_model.search([
            ("active", "=", True),
            ("readiness_status", "=", "ready"),
        ])
        ready_embedding = router.resolve_embedding_backend()
        sources_payload = [{
            "name": source.name,
            "source_type": source.source_type,
            "authority_rank": source.authority_rank,
            "url": source.url,
        } for source in ready_sources[:5]]

        provider = get_provider(request.env, backend)
        started_dt = datetime.now()
        response = provider.complete(
            backend,
            prompt=(
                f"You are an Armenian accounting and tax assistant. Answer the "
                f"following question in the user's detected language "
                f"({detected}).\n\n"
                f"Question: {question}"
            ),
            system=(
                "Cite your sources using [src=N] markers. If you don't know, "
                "say so explicitly. Never invent account codes or tax rates. "
                "Verify with arlis.am, petekamutner.am, datalex.am, "
                "or accountant.am."
            ),
            max_tokens=512,
            temperature=0.2,
        )
        finished_dt = datetime.now()
        latency_ms = int((finished_dt - started_dt).total_seconds() * 1000)

        # Determine final state from response.status
        if response.status == "succeeded":
            new_state = "ready"   # restricted tristate; succeeded == ready
            failure_kind = False
        elif response.status in ("blocked_by_policy", "no_credentials",
                                  "no_endpoint", "no_proxy_configured"):
            new_state = "blocked"
            failure_kind = False
        else:
            new_state = "blocked"   # map network errors to blocked-state for now
            failure_kind = True

        response_rec = response_model.sudo().create({
            "request_id": request_rec.id,
            "text": response.text or REFUSAL_MESSAGES.get(detected, REFUSAL_MESSAGES["en"]),
            "raw_response": response.to_dict(),
            "retrieved_chunk_count": len(ready_sources),
            "latency_ms": response.latency_ms or latency_ms,
            "model_id": response.model_id,
            "finish_reason": response.finish_reason,
        })
        request_rec.sudo().write({
            "state": new_state,
            "selected_backend_id": backend.id,
            "provider_used": response.provider,
            "model_id_used": response.model_id,
            "ready_source_count": len(ready_sources),
            "ready_embedding_backend_count": 1 if ready_embedding else 0,
            "ready_generation_backend_count": 1 if backend else 0,
            "model_calls_attempted": response.status not in (
                "blocked_by_policy",
                "no_credentials",
                "no_endpoint",
                "no_proxy_configured",
            ),
            "network_used": response.provider in ("huggingface_inference", "odoo_online") and response.status not in (
                "blocked_by_policy",
                "no_credentials",
                "no_proxy_configured",
            ),
            "crawl_attempted": False,
            "index_attempted": False,
            "accounting_record_mutation_attempted": False,
            "journal_posting_attempted": False,
            "filing_submission_attempted": False,
            "finished_at": _now(),
            "latency_ms": response.latency_ms or latency_ms,
            "response_id": response_rec.id,
            "result_message": response.error_message or "ok",
            "policy_message": (
                "Provider %s returned status=%s for backend %s; "
                "no Odoo record mutations were attempted."
            ) % (response.provider, response.status, backend.name),
            "selected_backend_summary": (
                "%s | %s | %s | %s"
                % (backend.name, backend.backend_type, backend.model_id, backend.readiness_status)
            ),
        })
        return {
            "request_id": request_rec.id,
            "state": request_rec.state,
            "text": response_rec.text,
            "sources": sources_payload,
            "latency_ms": response_rec.latency_ms,
            "provider_used": response.provider,
            "model_id_used": response.model_id,
            "model_calls_attempted": request_rec.model_calls_attempted,
            "network_used": request_rec.network_used,
        }

    @http.route("/l10n_am_ai/backend_status", type="jsonrpc", auth="user", methods=["GET"])
    def backend_status(self):
        Backend = request.env["l10n_am.ai.backend"]
        rows = Backend.search_read(
            [],
            ["sequence", "name", "backend_type", "role", "model_id",
             "active", "approval_status", "readiness_status", "readiness_message"],
        )
        return {"backends": rows}
