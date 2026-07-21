from odoo import SUPERUSER_ID, api
from odoo.exceptions import AccessError, MissingError
from odoo.tests import TransactionCase, tagged

from ..models.constants import PROTECTED_MUTATION_MODEL_NAMES


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_accounting_lockdown",
)
class TestAccountingLockdown(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")

    def _fresh_audit_count(self):
        with self.env.registry.cursor() as cursor:
            audit_env = api.Environment(cursor, SUPERUSER_ID, {})
            return audit_env["a1.lockdown.audit"].search_count([])

    def _latest_fresh_audit(self):
        with self.env.registry.cursor() as cursor:
            audit_env = api.Environment(cursor, SUPERUSER_ID, {})
            audit = audit_env["a1.lockdown.audit"].search(
                [], order="id desc", limit=1
            )
            self.assertTrue(audit)
            return audit.read(
                [
                    "model_name",
                    "operation",
                    "user_id",
                    "user_ref_id",
                    "user_login",
                    "company_id",
                    "company_ref_id",
                    "company_name",
                    "outcome",
                    "record_ids",
                    "attempt_size",
                    "source",
                    "request_path",
                ]
            )[0]

    def _assert_blocked_without_row_change(self, model_name, method, *args):
        model = self.env[model_name].with_user(self.admin)
        target = model if method == "create" else model.browse(-1)
        before = model.sudo().search_count([])
        audit_before = self._fresh_audit_count()

        # write/unlink probe a deliberately absent id, so a module that
        # overrides the same method and is loaded AFTER this one sits earlier
        # in the MRO and can reject the missing row before the guard is
        # reached: with `purchase` installed, account.move.write dereferences
        # line_ids.purchase_line_id.order_id and raises MissingError first.
        # Nothing is mutated on that path — the row does not exist — and every
        # reachable record still hits the guard, because those overrides call
        # super(). Accept it for the absent-id probe only; `create` needs no
        # existing row, so it stays strictly AccessError-and-audited.
        # Odoo's TransactionCase.assertRaises inspects the argument with
        # issubclass(), so it takes one class and not a tuple; handle the two
        # acceptable outcomes explicitly instead.
        guard_reached = True
        try:
            getattr(target, method)(*args)
        except AccessError:
            pass
        except MissingError:
            if method == "create":
                raise
            guard_reached = False
        else:
            self.fail(f"{model_name}.{method} was not blocked")

        self.assertEqual(model.sudo().search_count([]), before)
        if not guard_reached:
            self.assertEqual(
                self._fresh_audit_count(),
                audit_before,
                "a rejected absent id must not fabricate an audit row",
            )
            return
        self.assertEqual(self._fresh_audit_count(), audit_before + 1)
        audit = self._latest_fresh_audit()
        self.assertEqual(audit["model_name"], model_name)
        self.assertEqual(audit["operation"], method)
        self.assertEqual(audit["user_id"][0], self.admin.id)
        self.assertEqual(audit["user_ref_id"], self.admin.id)
        self.assertEqual(audit["outcome"], "blocked")

    def test_audit_survives_uncommitted_actor_and_company_records(self):
        transient_user = self.env["res.users"].create(
            {
                "name": "A1 Transient Audit Actor",
                "login": "a1-transient-audit-actor",
            }
        )
        transient_company = self.env["res.company"].create(
            {"name": "A1 Transient Audit Company"}
        )

        with self.assertRaises(AccessError):
            self.env["account.move"].with_user(transient_user).create({})
        user_audit = self._latest_fresh_audit()
        self.assertFalse(user_audit["user_id"])
        self.assertEqual(user_audit["user_ref_id"], transient_user.id)
        self.assertEqual(user_audit["user_login"], transient_user.login)

        with self.assertRaises(AccessError):
            self.env["account.move"].sudo().with_company(transient_company).create({})
        company_audit = self._latest_fresh_audit()
        self.assertFalse(company_audit["company_id"])
        self.assertEqual(company_audit["company_ref_id"], transient_company.id)
        self.assertEqual(company_audit["company_name"], transient_company.name)

    def test_create_write_unlink_are_blocked_for_every_transaction_model(self):
        for model_name in PROTECTED_MUTATION_MODEL_NAMES:
            with self.subTest(model=model_name, operation="create"):
                self._assert_blocked_without_row_change(model_name, "create", {})
            with self.subTest(model=model_name, operation="write"):
                self._assert_blocked_without_row_change(model_name, "write", {})
            with self.subTest(model=model_name, operation="unlink"):
                self._assert_blocked_without_row_change(model_name, "unlink")

    def test_accounting_bridges_cannot_be_reenabled_for_auto_install(self):
        guarded_stock = self.env["ir.module.module"].search(
            [("name", "=", "a1_suite_stock_account_lockdown")], limit=1
        )
        for module_name in ("mrp_account", "stock_account"):
            with self.subTest(module=module_name):
                module = self.env["ir.module.module"].search(
                    [("name", "=", module_name)], limit=1
                )
                self.assertTrue(module)

                module.write({"auto_install": True})

                self.assertFalse(module.auto_install)
                expected_state = (
                    "installed"
                    if module_name == "stock_account"
                    and guarded_stock.state == "installed"
                    else "uninstalled"
                )
                self.assertEqual(module.state, expected_state)

    def test_database_guard_blocks_bootstrap_module_metadata_refresh(self):
        for module_name in ("mrp_account", "stock_account"):
            with self.subTest(module=module_name):
                module = self.env["ir.module.module"].search(
                    [("name", "=", module_name)], limit=1
                )

                self.env.cr.execute(
                    "UPDATE ir_module_module SET auto_install = TRUE WHERE id = %s",
                    [module.id],
                )
                module.invalidate_recordset(["auto_install"])

                self.assertFalse(module.auto_install)

    def test_superuser_cannot_bypass_transaction_lock(self):
        before = self.env["account.move"].sudo().search_count([])
        with self.assertRaises(AccessError):
            self.env["account.move"].sudo().create({})
        self.assertEqual(self.env["account.move"].sudo().search_count([]), before)

    def test_accounting_actions_are_blocked_before_business_logic(self):
        blocked_actions = (
            ("account.move", "action_post", "post"),
            ("account.move.line", "reconcile", "reconcile"),
            ("account.payment.register", "action_create_payments", "payment"),
            ("account.move.reversal", "reverse_moves", "reverse"),
            ("account.automatic.entry.wizard", "do_action", "automatic_entry"),
            ("validate.account.move", "validate_move", "post"),
            ("account.resequence.wizard", "resequence", "resequence"),
            ("account.secure.entries.wizard", "action_secure_entries", "secure"),
            ("payment.refund.wizard", "action_refund", "payment"),
        )
        for model_name, method_name, operation in blocked_actions:
            with self.subTest(model=model_name, method=method_name):
                recordset = self.env[model_name].with_user(self.admin)
                if not recordset._transient:
                    recordset = recordset.browse(-1)
                audit_before = self._fresh_audit_count()
                with self.assertRaises(AccessError):
                    getattr(recordset, method_name)()
                self.assertEqual(self._fresh_audit_count(), audit_before + 1)
                audit = self._latest_fresh_audit()
                self.assertEqual(
                    (audit["model_name"], audit["operation"]),
                    (model_name, operation),
                )

    def test_audit_is_append_only_and_does_not_store_attempt_values(self):
        marker = "must-not-be-audited"
        with self.assertRaises(AccessError):
            self.env["account.move"].with_user(self.admin).create({"ref": marker})
        audit = self._latest_fresh_audit()

        self.assertEqual(audit["record_ids"], {"ids": [], "count": 0})
        self.assertEqual(audit["attempt_size"], 1)
        self.assertNotIn(marker, str(audit))
        with self.env.registry.cursor() as cursor:
            audit_env = api.Environment(cursor, SUPERUSER_ID, {})
            durable_audit = audit_env["a1.lockdown.audit"].browse(audit["id"])
            with self.assertRaises(AccessError):
                durable_audit.write({"attempt_size": 2})
            with self.assertRaises(AccessError):
                durable_audit.unlink()
        with self.assertRaises(AccessError):
            self.env["a1.lockdown.audit"].sudo().create(
                {
                    "user_id": self.admin.id,
                    "user_ref_id": self.admin.id,
                    "user_login": self.admin.login,
                    "company_id": self.env.company.id,
                    "company_ref_id": self.env.company.id,
                    "company_name": self.env.company.display_name,
                    "model_name": "account.move",
                    "operation": "create",
                    "record_ids": [],
                    "attempt_size": 1,
                    "source": "server",
                }
            )

    def test_accounting_menu_and_acl_mutations_are_disabled(self):
        self.assertFalse(self.env.ref("account.menu_finance").active)
        self.assertFalse(self.env.company.chart_template)
        for model_name in PROTECTED_MUTATION_MODEL_NAMES:
            with self.subTest(model=model_name):
                self.assertFalse(
                    self.env[model_name].sudo().search_count([]),
                    f"clean install created forbidden native finance rows in {model_name}",
                )
        protected_models = self.env["ir.model"].sudo().search(
            [("model", "in", list(PROTECTED_MUTATION_MODEL_NAMES))]
        )
        accesses = self.env["ir.model.access"].sudo().search(
            [("model_id", "in", protected_models.ids)]
        )
        self.assertTrue(accesses)
        self.assertFalse(any(accesses.mapped("perm_create")))
        self.assertFalse(any(accesses.mapped("perm_write")))
        self.assertFalse(any(accesses.mapped("perm_unlink")))

    def test_new_or_updated_acl_cannot_restore_accounting_mutations(self):
        model = self.env["ir.model"].sudo().search(
            [("model", "=", "account.account")], limit=1
        )
        access = self.env["ir.model.access"].sudo().create(
            {
                "name": "A1 synthetic protected ACL",
                "model_id": model.id,
                "group_id": self.env.ref("base.group_system").id,
                "perm_read": True,
                "perm_create": True,
                "perm_write": True,
                "perm_unlink": True,
            }
        )
        self.assertTrue(access.perm_read)
        self.assertFalse(access.perm_create)
        self.assertFalse(access.perm_write)
        self.assertFalse(access.perm_unlink)

        access.write(
            {"perm_create": True, "perm_write": True, "perm_unlink": True}
        )
        self.assertFalse(access.perm_create)
        self.assertFalse(access.perm_write)
        self.assertFalse(access.perm_unlink)
