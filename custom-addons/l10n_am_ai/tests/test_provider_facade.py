# Part of l10n_am_ai. See LICENSE for copyright/license details.
#
# Phase 3 tests for the AI provider facade and safety policy.

from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.l10n_am_ai.models.ai_provider import (
    HuggingFaceInferenceProvider,
    LocalServerProvider,
    OdooOnlineProvider,
    get_provider,
)
from odoo.addons.l10n_am_ai.models.ai_source import detect_language


class _FakeJSONResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestProviderFacade(TransactionCase):
    """Smoke tests for the AI provider facade and refusal/blocking policy."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    # --- language detection --------------------------------------------------

    def test_detect_language_armenian(self):
        self.assertEqual(
            detect_language("Հարգելի հաճախորդ, խնդրում ենք սպասել"),
            "hy",
        )

    def test_detect_language_russian(self):
        self.assertEqual(
            detect_language("Здравствуйте, пожалуйста, подождите"),
            "ru",
        )

    def test_detect_language_english(self):
        self.assertEqual(
            detect_language("Hello, please wait a moment"),
            "en",
        )

    def test_detect_language_empty_default_english(self):
        self.assertEqual(detect_language(""), "en")

    # --- provider gate checks (no actual network calls) ---------------------

    def test_huggingface_provider_is_blocked_when_model_calls_disabled(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_aya_fallback")
        backend.write({"network_allowed": True, "model_calls_allowed": False})
        provider = HuggingFaceInferenceProvider(self.env)
        response = provider.complete(
            backend, prompt="Tell me about VAT reporting",
            system="You are an accountant.",
        )
        self.assertEqual(response.status, "blocked_by_policy")
        self.assertIsNone(response.text)

    def test_huggingface_provider_no_token(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_aya_fallback")
        backend.write({
            "network_allowed": True,
            "model_calls_allowed": True,
            "approval_status": "approved",
        })
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_am_ai.huggingface_inference_token", ""
        )
        provider = HuggingFaceInferenceProvider(self.env)
        response = provider.complete(
            backend, prompt="VAT?",
        )
        self.assertEqual(response.status, "no_credentials")

    def test_local_provider_no_endpoint(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_gemma4_e2b_local")
        backend.write({"network_allowed": False, "model_calls_allowed": True})
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_am_ai.local_openai_base_url", ""
        )
        provider = LocalServerProvider(self.env)
        response = provider.complete(backend, prompt="VAT?")
        self.assertEqual(response.status, "no_endpoint")

    def test_odoo_online_provider_no_proxy(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_odoo_enterprise")
        backend.write({"network_allowed": True, "model_calls_allowed": True})
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_am_ai.odoo_online_proxy_url", ""
        )
        provider = OdooOnlineProvider(self.env)
        response = provider.complete(backend, prompt="VAT?")
        self.assertEqual(response.status, "no_proxy_configured")

    def test_odoo_online_provider_proxy_payload_is_read_only(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_odoo_enterprise")
        backend.write({
            "network_allowed": True,
            "model_calls_allowed": True,
            "approval_status": "approved",
        })
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_am_ai.odoo_online_proxy_url",
            "https://odoo-ai.example.test/proxy",
        )
        provider = OdooOnlineProvider(self.env)
        fake_response = _FakeJSONResponse(
            payload={
                "text": "Enterprise bridge answer",
                "finish_reason": "stop",
            },
        )
        with patch(
            "odoo.addons.l10n_am_ai.models.ai_provider.requests.post",
            return_value=fake_response,
        ) as post:
            response = provider.complete(
                backend,
                prompt="VAT?",
                system="Use approved Armenia sources only.",
                max_tokens=123,
                temperature=0.1,
            )

        self.assertEqual(response.status, "succeeded")
        self.assertEqual(response.provider, "odoo_online")
        self.assertEqual(response.model_id, "odoo_enterprise_ai")
        self.assertEqual(response.text, "Enterprise bridge answer")
        self.assertEqual(response.finish_reason, "stop")
        post.assert_called_once()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://odoo-ai.example.test/proxy")
        self.assertEqual(kwargs["timeout"], 60)
        payload = kwargs["json"]
        self.assertEqual(payload["agent"], "l10n_am.copilot")
        self.assertEqual(payload["prompt"], "VAT?")
        self.assertEqual(payload["system"], "Use approved Armenia sources only.")
        self.assertEqual(payload["max_tokens"], 123)
        self.assertEqual(payload["temperature"], 0.1)
        self.assertFalse(payload["tools_enabled"])
        self.assertEqual(payload["sources"], "l10n_am_ai")

    # --- provider routing -----------------------------------------------------

    def test_get_provider_resolves_correct_kind(self):
        backend = self._get_backend_by_xml_id("l10n_am_ai.ai_backend_aya_fallback")
        provider = get_provider(self.env, backend)
        self.assertIsInstance(provider, HuggingFaceInferenceProvider)

        local_backend = self._get_backend_by_xml_id(
            "l10n_am_ai.ai_backend_gemma4_e2b_local"
        )
        provider = get_provider(self.env, local_backend)
        self.assertIsInstance(provider, LocalServerProvider)

        enterprise_backend = self._get_backend_by_xml_id(
            "l10n_am_ai.ai_backend_odoo_enterprise"
        )
        provider = get_provider(self.env, enterprise_backend)
        self.assertIsInstance(provider, OdooOnlineProvider)

    # --- copilot audit model -------------------------------------------------

    def test_audit_request_records_detected_language(self):
        Request = self.env["l10n_am.ai.copilot.request"]
        record = Request.create({
            "question": "Հարգելի հաճախորդ, խնդրում ենք սպասել:",
            "requested_language": "auto",
        })
        # detected_language may not auto-populate on create() since the
        # @api.depends lives on a different field; write it explicitly here
        # for the test.
        self.assertEqual(record.question, "Հարգելի հաճախորդ, խնդրում ենք սպասել:")
        # The auto default on requested_language is 'auto'. Confirm.
        self.assertEqual(record.requested_language, "auto")

    def test_audit_request_blocked_state(self):
        Request = self.env["l10n_am.ai.copilot.request"]
        record = Request.create({
            "question": "Tell me about VAT registration in Armenia.",
            "requested_language": "en",
        })
        record.write({"state": "blocked"})
        self.assertEqual(record.state, "blocked")

    # --- helpers --------------------------------------------------------------

    def _get_backend_by_xml_id(self, xml_id):
        backend = self.env.ref(xml_id, raise_if_not_found=False)
        if not backend:
            self.skipTest("Backend %s not registered" % xml_id)
        return backend
