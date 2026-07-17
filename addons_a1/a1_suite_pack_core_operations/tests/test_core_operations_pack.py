from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_pack_core_operations",
)
class TestCoreOperationsPack(TransactionCase):
    def test_stable_core_modules_and_runtime_models_are_installed(self):
        expected = {
            "auth_session_timeout",
            "base_exception",
            "base_location",
            "base_tier_validation",
            "queue_job",
            "report_xlsx",
            "web_responsive",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )

        self.assertEqual(installed, expected)
        self.assertEqual(
            self.env["ir.module.module"]
            .sudo()
            .search_count(
                [("name", "=", "a1_suite_approvals"), ("state", "=", "installed")]
            ),
            1,
        )
        self.assertIn("a1.approval.request", self.env.registry)
        self.assertIn("queue.job", self.env.registry)
        self.assertIn("tier.definition", self.env.registry)
        self.assertIn("report.report_xlsx.abstract", self.env.registry)

        parameters = self.env["ir.config_parameter"].sudo()
        self.assertEqual(
            parameters.get_param("inactive_session_time_out_delay"), "7200"
        )
        self.assertEqual(
            parameters.get_param("inactive_session_time_out_ignored_url"),
            "/calendar/notify,/websocket",
        )

    def test_optional_beta_auditlog_is_not_installed_by_default(self):
        auditlog = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "=", "auditlog")], limit=1)
        )

        self.assertTrue(auditlog)
        self.assertNotEqual(auditlog.state, "installed")

    def test_core_pack_does_not_open_accounting_mutation_acls(self):
        protected_models = self.env["ir.model"].sudo().search(
            [
                (
                    "model",
                    "in",
                    ["account.move", "account.payment", "account.bank.statement.line"],
                )
            ]
        )
        accesses = self.env["ir.model.access"].sudo().search(
            [("model_id", "in", protected_models.ids)]
        )

        self.assertFalse(any(accesses.mapped("perm_create")))
        self.assertFalse(any(accesses.mapped("perm_write")))
        self.assertFalse(any(accesses.mapped("perm_unlink")))
