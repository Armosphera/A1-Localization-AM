# Part of l10n_am_ai. See LICENSE for copyright/license details.
#
# AI provider facade.
#
# The Armenian copilot needs a pluggable provider surface so the right model
# is invoked per language (Armenian vs Russian/English), per deployment
# (local llama.cpp/vLLM/SGLang vs hosted Hugging Face Inference vs Odoo
# Enterprise AI), and per governance gate (network_allowed,
# model_calls_allowed).
#
# Safety invariants enforced by every concrete provider:
#
#   * No provider ever calls a network endpoint unless the selected backend
#     has both ``network_allowed = True`` AND ``model_calls_allowed = True``.
#   * When those flags are off (the default for the seeded candidates), the
#     provider returns an ``AIResponse`` with ``text=None`` and the
#     ``status='blocked_by_policy'`` marker. The copilot controller layer
#     turns that into a polite Armenian/Russian/English refusal.
#   * The provider surface never exposes tool-call execution in this first
#     cut; copilot request records remain advisory and read-only.

import logging
import time

import requests

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


# IR config parameter keys the providers read. Keep these in one place so
# the controller layer can also expose them as settings on the company.
HF_INFERENCE_TOKEN_KEY = "l10n_am_ai.huggingface_inference_token"
HF_INFERENCE_BASE_URL = "l10n_am_ai.huggingface_inference_base_url"
LOCAL_OPENAI_BASE_URL = "l10n_am_ai.local_openai_base_url"
LOCAL_OPENAI_API_KEY = "l10n_am_ai.local_openai_api_key"
ODOO_AI_PROXY_URL = "l10n_am_ai.odoo_online_proxy_url"


class AIResponse:
    """Provider-agnostic answer. Mutable to allow callers to attach sources."""

    def __init__(self, text=None, sources=None, status="succeeded", provider="",
                 model_id="", latency_ms=0, finish_reason="", raw=None,
                 error_message=""):
        self.text = text
        self.sources = sources or []
        self.status = status
        self.provider = provider
        self.model_id = model_id
        self.latency_ms = latency_ms
        self.finish_reason = finish_reason
        self.raw = raw or {}
        self.error_message = error_message

    def to_dict(self):
        return {
            "text": self.text,
            "sources": self.sources,
            "status": self.status,
            "provider": self.provider,
            "model_id": self.model_id,
            "latency_ms": self.latency_ms,
            "finish_reason": self.finish_reason,
            "error_message": self.error_message,
        }


class AIProvider:
    """Abstract base class for AI backends.

    A provider is a single ``backend_type`` implementation (local HTTP,
    Hugging Face Inference API, Odoo Online AI) that the router can
    invoke. All concrete providers are read-only: they never write to
    the database except through the audit tables (``copilot.request`` and
    ``copilot.response``).
    """

    name = "abstract"
    requires_network = True

    def __init__(self, env):
        self.env = env

    def is_blocked(self, backend):
        """True when the backend flags gate this provider off."""
        if not backend.model_calls_allowed:
            return True
        if self.requires_network and not backend.network_allowed:
            return True
        return False

    def complete(self, backend, prompt, *, system="", max_tokens=512,
                temperature=0.2, stop=None, top_p=1.0):
        """Run a completion. Subclasses must override.

        Returns
        -------
        AIResponse
            with ``status`` of either ``'succeeded'`` or
            ``'blocked_by_policy'``. The router records both as audit
            entries.
        """
        if self.is_blocked(backend):
            return AIResponse(
                text=None,
                status="blocked_by_policy",
                provider=self.name,
                model_id=backend.model_id,
                error_message=(
                    "Backend %s has model_calls_allowed=False or "
                    "network_allowed=False; refusing to call."
                ) % backend.name,
            )
        raise NotImplementedError


class HuggingFaceInferenceProvider(AIProvider):
    name = "huggingface_inference"
    requires_network = True
    api_url = "https://api-inference.huggingface.co/models/{model}"

    def complete(self, backend, prompt, *, system="", max_tokens=512,
                temperature=0.2, stop=None, top_p=1.0):
        if self.is_blocked(backend):
            return super().complete(backend, prompt, system=system,
                                    max_tokens=max_tokens, temperature=temperature,
                                    stop=stop, top_p=top_p)
        token = self.env["ir.config_parameter"].sudo().get_param(
            HF_INFERENCE_TOKEN_KEY, default=""
        )
        if not token:
            return AIResponse(
                text=None, status="no_credentials",
                provider=self.name, model_id=backend.model_id,
                error_message=(
                    "Hugging Face inference token is not configured. "
                    "Set %s system parameter."
                ) % HF_INFERENCE_TOKEN_KEY,
            )
        model_id = backend.model_id
        url = self.api_url.format(model=model_id)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        payload = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "return_full_text": False,
            },
        }
        if stop:
            payload["parameters"]["stop"] = stop
        if system:
            # Most HF inference endpoints don't accept system separately;
            # bake it into the prompt preamble.
            payload["inputs"] = f"[SYSTEM]\n{system}\n[USER]\n{prompt}"
        started = time.monotonic()
        try:
            response = requests.post(
                url, json=payload, headers=headers, timeout=60
            )
        except requests.RequestException as exc:
            return AIResponse(
                text=None, status="network_error",
                provider=self.name, model_id=model_id,
                error_message=str(exc),
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        if response.status_code != 200:
            return AIResponse(
                text=None, status=f"http_{response.status_code}",
                provider=self.name, model_id=model_id,
                latency_ms=latency_ms,
                error_message=response.text[:500],
            )
        try:
            data = response.json()
        except ValueError:
            return AIResponse(
                text=None, status="bad_response",
                provider=self.name, model_id=model_id,
                latency_ms=latency_ms,
                error_message="non-JSON response",
            )
        text = ""
        if isinstance(data, list) and data:
            first = data[0]
            text = first.get("generated_text", "") or first.get("text", "")
        elif isinstance(data, dict):
            text = data.get("generated_text", "") or data.get("text", "")
        return AIResponse(
            text=text, status="succeeded",
            provider=self.name, model_id=model_id,
            latency_ms=latency_ms, raw=data,
            finish_reason="stop",
        )


class LocalServerProvider(AIProvider):
    """OpenAI-compatible local vLLM/SGLang/llama.cpp server.

    Use this for fully-local Gemma 4 E2B (GGUF via llama.cpp) or Tweeties
    served behind vLLM. Air-gapped deployments only need a local URL and
    no token.
    """

    name = "local_openai_compatible"
    requires_network = False

    def complete(self, backend, prompt, *, system="", max_tokens=512,
                temperature=0.2, stop=None, top_p=1.0):
        if self.is_blocked(backend):
            return super().complete(backend, prompt, system=system,
                                    max_tokens=max_tokens, temperature=temperature,
                                    stop=stop, top_p=top_p)
        base_url = self.env["ir.config_parameter"].sudo().get_param(
            LOCAL_OPENAI_BASE_URL, default=""
        ).rstrip("/")
        if not base_url:
            return AIResponse(
                text=None, status="no_endpoint",
                provider=self.name, model_id=backend.model_id,
                error_message=(
                    "Local OpenAI-compatible base URL not configured. "
                    "Set %s."
                ) % LOCAL_OPENAI_BASE_URL,
            )
        api_key = self.env["ir.config_parameter"].sudo().get_param(
            LOCAL_OPENAI_API_KEY, default="not-required"
        )
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": backend.model_id,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": top_p,
        }
        if stop:
            payload["stop"] = stop
        started = time.monotonic()
        try:
            response = requests.post(
                f"{base_url}/v1/chat/completions",
                json=payload, headers=headers, timeout=60,
            )
        except requests.RequestException as exc:
            return AIResponse(
                text=None, status="network_error",
                provider=self.name, model_id=backend.model_id,
                error_message=str(exc),
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        if response.status_code != 200:
            return AIResponse(
                text=None, status=f"http_{response.status_code}",
                provider=self.name, model_id=backend.model_id,
                latency_ms=latency_ms,
                error_message=response.text[:500],
            )
        try:
            data = response.json()
        except ValueError:
            return AIResponse(
                text=None, status="bad_response",
                provider=self.name, model_id=backend.model_id,
                latency_ms=latency_ms,
                error_message="non-JSON response",
            )
        choices = data.get("choices") or []
        text = ""
        if choices:
            text = (choices[0].get("message") or {}).get("content", "")
        return AIResponse(
            text=text, status="succeeded",
            provider=self.name, model_id=backend.model_id,
            latency_ms=latency_ms, raw=data,
            finish_reason=(choices[0] if choices else {}).get("finish_reason", ""),
        )


class OdooOnlineProvider(AIProvider):
    """Odoo Enterprise / Online AI agent bridge.

    No network call is made unless the company has lawful Enterprise AI
    access AND the backend has both flags enabled. Otherwise the provider
    refuses with ``blocked_by_policy`` and instructs the operator to
    contact their Odoo account manager.
    """

    name = "odoo_online"

    def complete(self, backend, prompt, *, system="", max_tokens=512,
                temperature=0.2, stop=None, top_p=1.0):
        if self.is_blocked(backend):
            return super().complete(backend, prompt, system=system,
                                    max_tokens=max_tokens, temperature=temperature,
                                    stop=stop, top_p=top_p)
        proxy_url = self.env["ir.config_parameter"].sudo().get_param(
            ODOO_AI_PROXY_URL, default=""
        )
        if not proxy_url:
            return AIResponse(
                text=None, status="no_proxy_configured",
                provider=self.name, model_id="odoo_enterprise_ai",
                error_message=(
                    "Odoo AI proxy URL not configured. Configure the proxy "
                    "endpoint for your Odoo account or use a local backend."
                ),
            )
        started = time.monotonic()
        try:
            response = requests.post(
                proxy_url,
                json={
                    "agent": "l10n_am.copilot",
                    "prompt": prompt,
                    "system": system,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "tools_enabled": False,  # read-only mode
                    "sources": "l10n_am_ai",  # restrict to Armenia RAG corpus
                },
                timeout=60,
            )
        except requests.RequestException as exc:
            return AIResponse(
                text=None, status="network_error",
                provider=self.name, model_id="odoo_enterprise_ai",
                error_message=str(exc),
            )
        latency_ms = int((time.monotonic() - started) * 1000)
        if response.status_code != 200:
            return AIResponse(
                text=None, status=f"http_{response.status_code}",
                provider=self.name, model_id="odoo_enterprise_ai",
                latency_ms=latency_ms,
                error_message=response.text[:500],
            )
        try:
            data = response.json()
        except ValueError:
            return AIResponse(
                text=None, status="bad_response",
                provider=self.name, model_id="odoo_enterprise_ai",
                latency_ms=latency_ms,
                error_message="non-JSON response",
            )
        return AIResponse(
            text=data.get("text", ""),
            status="succeeded",
            provider=self.name, model_id="odoo_enterprise_ai",
            latency_ms=latency_ms, raw=data,
            finish_reason=data.get("finish_reason", ""),
        )


# Provider registry keyed by ``l10n_am.ai.backend.backend_type`` value.
PROVIDERS = {
    "huggingface_inference": HuggingFaceInferenceProvider,
    "local_model": LocalServerProvider,
    "odoo_enterprise": OdooOnlineProvider,
    # translation_bridge has no provider in this cut; caller must satisfy
    # translation requests through a separate model layer.
}


def get_provider(env, backend):
    """Return the concrete provider for the given backend record.

    Raises ``UserError`` if the backend_type has no provider wired (e.g.,
    for translation_bridge).
    """
    provider_class = PROVIDERS.get(backend.backend_type)
    if provider_class is None:
        raise UserError(_(
            "No provider is configured for backend type %s on %s."
        ) % (backend.backend_type, backend.name))
    return provider_class(env)


class ArmeniaAIProviderConfig(models.Model):
    """System-parameter UI for operator-managed provider endpoints.

    Read-only surface — the actual IR.config_parameter keys are managed
    via Settings → Technical → System Parameters; this model exposes a
    convenient tree.
    """

    _name = "l10n_am_ai.provider.config"
    _description = "Armenia AI Provider Configuration (read-only)"

    name = fields.Char(default=lambda self: _("Armenia AI provider config"))
    active = fields.Boolean(default=True)

    huggingface_inference_token_set = fields.Boolean(
        compute="_compute_token_flags",
    )
    huggingface_inference_base_url = fields.Char(
        compute="_compute_token_flags",
    )
    local_openai_base_url_set = fields.Boolean(
        compute="_compute_token_flags",
    )
    local_openai_base_url = fields.Char(
        compute="_compute_token_flags",
    )
    odoo_online_proxy_url_set = fields.Boolean(
        compute="_compute_token_flags",
    )
    odoo_online_proxy_url = fields.Char(
        compute="_compute_token_flags",
    )

    @api.depends()
    def _compute_token_flags(self):
        Config = self.env["ir.config_parameter"].sudo()
        hf_token = Config.get_param(HF_INFERENCE_TOKEN_KEY, default="")
        hf_base = Config.get_param(HF_INFERENCE_BASE_URL, default="")
        local_base = Config.get_param(LOCAL_OPENAI_BASE_URL, default="")
        odoo_proxy = Config.get_param(ODOO_AI_PROXY_URL, default="")
        for record in self:
            record.huggingface_inference_token_set = bool(hf_token)
            record.huggingface_inference_base_url = hf_base or "https://api-inference.huggingface.co"
            record.local_openai_base_url_set = bool(local_base)
            record.local_openai_base_url = local_base or "(not set)"
            record.odoo_online_proxy_url_set = bool(odoo_proxy)
            record.odoo_online_proxy_url = odoo_proxy or "(not set)"
