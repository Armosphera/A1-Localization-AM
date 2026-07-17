from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_optional_install",
    "a1_suite_pack_project_service_optional",
)
class TestProjectServiceOptionalPack(TransactionCase):
    def test_reviewed_prerelease_modules_are_explicitly_installed(self):
        expected = {
            "fieldservice_calendar",
            "fieldservice_kanban_info",
            "helpdesk_product",
            "helpdesk_type",
            "project_key",
            "project_milestone_status",
            "project_pivot",
            "project_task_code",
            "project_task_description_template",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, expected)

        held = {"fieldservice_portal", "fieldservice_recurring"}
        held_installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(held)), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertFalse(held_installed)

    def test_optional_fields_are_available_without_finance_bridges(self):
        project = self.env["project.project"].with_context(
            test_project_key=True
        ).create({"name": "A1 optional service project"})
        task = self.env["project.task"].with_context(test_project_key=True).create(
            {"name": "A1 optional task", "project_id": project.id}
        )

        self.assertTrue(project.key)
        self.assertTrue(task.key)
        self.assertTrue(task.code)
        self.assertIn("description_template_id", task._fields)
        self.assertIn("execution", self.env["project.milestone"]._fields)
        self.assertIn("dedication", self.env["project.milestone"]._fields)
        self.assertIn("product_id", self.env["helpdesk.ticket"]._fields)
        self.assertIn("type_id", self.env["helpdesk.ticket"]._fields)
        self.assertIn("calendar_event_id", self.env["fsm.order"]._fields)

        forbidden = {
            "fieldservice_stock",
            "fieldservice_timesheet",
            "project_account",
            "project_stock_account",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(forbidden)), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertFalse(installed)
