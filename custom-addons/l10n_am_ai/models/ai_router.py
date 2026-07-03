# Part of l10n_am_ai. See LICENSE for copyright/license details.
#
# AI router — picks the best backend for a given question.
#
# Routing preferences
# -------------------
#
# Armenian (hy) questions:
#   1. Tweeties/tweety-7b-armenian-v24a (local Armenian-tuned)
#   2. Gemma 4 E2B (multilingual fallback; Armenian is best-effort)
#   3. Aya Expanse 8B (no Armenian; does Russian/English only)
#   4. Odoo Enterprise AI (if subscription is active)
#
# Russian (ru) questions:
#   1. Aya Expanse 8B (Russian-tuned)
#   2. Tweeties/tweety-7b-armenian-v24a (multilingual; Russian ok)
#   3. Gemma 4 E2B
#   4. Odoo Enterprise AI
#
# English (en) questions:
#   1. Gemma 4 E2B (fast English)
#   2. Tweeties (multilingual)
#   3. Aya Expanse 8B
#   4. Odoo Enterprise AI
#
# Embedding / translation roles use dedicated backends directly:
#   * embedding:  Metric-AI/armenian-text-embeddings-2-base
#   * translation: facebook/nllb-200-distilled-600M
#
# Safety guarantees
# ----------------
#
# The router only considers backends whose ``readiness_status`` is
# ``'ready'``. That status is computed in the existing
# ``l10n_am_ai.backend._compute_readiness`` and requires
# ``model_calls_allowed=True`` (and for networked backends,
# ``network_allowed=True`` as well). Until the operator flips those
# flags, every backend returns ``'blocked_by_policy'`` and the
# copilot shows a polite refusal message in the requested language.

import logging

from odoo import _, api, fields, models

from odoo.addons.l10n_am_ai.models.ai_provider import (
    HuggingFaceInferenceProvider,
    LocalServerProvider,
    OdooOnlineProvider,
    get_provider,
)
from odoo.addons.l10n_am_ai.models.ai_source import detect_language

_logger = logging.getLogger(__name__)


# Preferred backend xml_ids per language. xml_ids match the records in
# data/ai_backends.xml so a copied/un-renamed fork can find them by
# developer-controlled identifiers.
LANGUAGE_PREFERENCE = {
    "hy": [
        "l10n_am_ai.ai_backend_local_armenian_llm",       # Tweeties 7B
        "l10n_am_ai.ai_backend_gemma4_e2b_local",         # local Gemma 4 E2B
        "l10n_am_ai.ai_backend_gemma4_e2b_huggingface",   # HF Gemma 4 E2B
        "l10n_am_ai.ai_backend_gemma4_e2b_gguf_local",    # llama.cpp Gemma 4 E2B GGUF
        "l10n_am_ai.ai_backend_gemma4_e4b_huggingface",   # fallback for context
        "l10n_am_ai.ai_backend_aya_fallback",             # last
        "l10n_am_ai.ai_backend_odoo_enterprise",
    ],
    "ru": [
        "l10n_am_ai.ai_backend_aya_fallback",             # Aya Expanse — Russian-tuned
        "l10n_am_ai.ai_backend_local_armenian_llm",       # Tweeties
        "l10n_am_ai.ai_backend_gemma4_e2b_huggingface",
        "l10n_am_ai.ai_backend_gemma4_e2b_local",
        "l10n_am_ai.ai_backend_gemma4_31b_huggingface",   # richer for math/regulation
        "l10n_am_ai.ai_backend_odoo_enterprise",
    ],
    "en": [
        "l10n_am_ai.ai_backend_gemma4_e2b_huggingface",
        "l10n_am_ai.ai_backend_gemma4_e2b_local",
        "l10n_am_ai.ai_backend_local_armenian_llm",
        "l10n_am_ai.ai_backend_aya_fallback",
        "l10n_am_ai.ai_backend_gemma4_31b_huggingface",
        "l10n_am_ai.ai_backend_gemma4_e4b_huggingface",
        "l10n_am_ai.ai_backend_odoo_enterprise",
    ],
}


class ArmeniaAIRouter(models.AbstractModel):
    _name = "l10n_am_ai.router"
    _description = "Armenia AI Copilot Router"

    @api.model
    def resolve_backend(self, language, question=None):
        """Return the highest-preference ``ready`` backend for the language.

        Returns ``False`` if no ready backend exists for the language.
        Caller is responsible for recording the audit decision.
        """
        language = (language or "auto").split("-")[0]
        if language == "auto":
            language = detect_language(question or "")
        language = language if language in LANGUAGE_PREFERENCE else "en"
        xml_ids = LANGUAGE_PREFERENCE[language]
        for xml_id in xml_ids:
            backend = self.env.ref(xml_id, raise_if_not_found=False)
            if not backend or not backend.active:
                continue
            if backend.readiness_status != "ready":
                continue
            return backend
        return False

    @api.model
    def resolve_embedding_backend(self):
        Backend = self.env["l10n_am.ai.backend"]
        candidates = Backend.search([
            ("role", "=", "embedding"),
            ("active", "=", True),
            ("readiness_status", "=", "ready"),
        ])
        return candidates[:1]

    @api.model
    def resolve_translation_backend(self):
        Backend = self.env["l10n_am.ai.backend"]
        candidates = Backend.search([
            ("role", "=", "translation"),
            ("active", "=", True),
            ("readiness_status", "=", "ready"),
        ])
        return candidates[:1]
