# Part of l10n_am_ai. See LICENSE for copyright/license details.

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_ai")
class TestRouter(TransactionCase):
    """Verify the language-aware backend selection in the router."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Router = cls.env["l10n_am_ai.router"]
        cls.Backend = cls.env["l10n_am.ai.backend"]
        roles_to_mark = [
            "ai_backend_local_armenian_llm",
            "ai_backend_gemma4_e2b_local",
            "ai_backend_gemma4_e2b_huggingface",
            "ai_backend_gemma4_e4b_huggingface",
            "ai_backend_gemma4_31b_huggingface",
            "ai_backend_gemma4_e2b_gguf_local",
            "ai_backend_aya_fallback",
            "ai_backend_odoo_enterprise",
        ]
        for xml_id in roles_to_mark:
            backend = cls.env.ref("l10n_am_ai." + xml_id, raise_if_not_found=False)
            if backend:
                vals = {
                    "active": True,
                    "approval_status": "approved",
                    "model_calls_allowed": True,
                }
                if backend.backend_type in ("odoo_enterprise", "huggingface_inference"):
                    vals["network_allowed"] = True
                backend.write(vals)

    def test_router_armenian_prefers_tweeties(self):
        backend = self.Router.resolve_backend("hy", "Հարգելի, խնդրում ենք")
        self.assertTrue(backend, "Expected Armenian router to return a backend")
        self.assertEqual(backend.model_id, "Tweeties/tweety-7b-armenian-v24a")

    def test_router_armenian_falls_back_to_gemma4_e2b_when_tweeties_blocked(self):
        tweeties = self.env.ref("l10n_am_ai.ai_backend_local_armenian_llm")
        prior_active = tweeties.active
        tweeties.write({"active": False})
        backend = self.Router.resolve_backend("hy", "Հարգելի, խնդրում ենք")
        self.assertTrue(backend)
        self.assertTrue("gemma-4" in backend.model_id.lower())
        tweeties.write({"active": prior_active})

    def test_router_russian_prefers_aya(self):
        backend = self.Router.resolve_backend("ru", "Здравствуйте, подскажите")
        self.assertTrue(backend)
        self.assertEqual(backend.model_id, "CohereLabs/aya-expanse-8b")

    def test_router_english_prefers_gemma4(self):
        backend = self.Router.resolve_backend("en", "Hello, please")
        self.assertTrue(backend)
        self.assertTrue("gemma" in backend.model_id.lower())

    def test_router_returns_false_when_no_backend_is_ready(self):
        backends = self.Backend.search([])
        backends.write({"active": False})
        backend = self.Router.resolve_backend("hy", "Test")
        self.assertFalse(backend)
        backends.write({"active": True})

    def test_router_returns_false_when_only_inactive_backends(self):
        backends = self.Backend.search([])
        active_snapshot = {backend.id: backend.active for backend in backends}
        backends.write({"active": False})
        backend = self.Router.resolve_backend("hy", "Test")
        self.assertFalse(backend)
        for backend in backends:
            backend.write({"active": active_snapshot[backend.id]})

    def test_router_gemma4_backends_listed_in_preference(self):
        # Confirm the seeded Gemma 4 entries are listed in the LANGUAGE_PREFERENCE
        # exports for all three languages (E2B as a fast default; 31B / E4B as
        # bigger-context fallbacks).
        from odoo.addons.l10n_am_ai.models.ai_router import LANGUAGE_PREFERENCE
        all_ids = sum(LANGUAGE_PREFERENCE.values(), [])
        self.assertIn(
            "l10n_am_ai.ai_backend_gemma4_e2b_local", all_ids,
            "Gemma 4 E2B (local) should appear in router preference list")
        self.assertIn(
            "l10n_am_ai.ai_backend_gemma4_e2b_huggingface", all_ids,
            "Gemma 4 E2B (HF inference) should appear in router preference list")
        self.assertIn(
            "l10n_am_ai.ai_backend_gemma4_31b_huggingface", all_ids,
            "Gemma 4 31B should appear in router preference list (heavier fallback)")
