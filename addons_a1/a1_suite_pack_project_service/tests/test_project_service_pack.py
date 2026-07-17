from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged(
    "post_install",
    "-at_install",
    "a1_install",
    "a1_suite_pack_project_service",
)
class TestProjectServicePack(TransactionCase):
    def _native_finance_counts(self):
        return {
            model_name: self.env[model_name].sudo().search_count([])
            for model_name in (
                "account.move",
                "account.move.line",
                "account.payment",
                "product.value",
            )
            if model_name in self.env.registry
        }

    def test_stable_project_service_profile_is_installed(self):
        expected = {
            "base_territory",
            "fieldservice",
            "helpdesk_mgmt",
            "hr_timesheet",
            "project",
        }
        installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(expected)), ("state", "=", "installed")])
            .mapped("name")
        )

        self.assertEqual(installed, expected)
        self.assertIn("project.project", self.env.registry)
        self.assertIn("helpdesk.ticket", self.env.registry)
        self.assertIn("fsm.order", self.env.registry)
        self.assertIn("timesheet_ids", self.env["project.task"]._fields)

        excluded = {
            "fieldservice_portal",
            "fieldservice_recurring",
            "fieldservice_stock",
            "fieldservice_timesheet",
            "project_account",
            "project_stock_account",
        }
        unexpectedly_installed = set(
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", sorted(excluded)), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertFalse(unexpectedly_installed)

    def test_project_helpdesk_and_field_service_flows_do_not_create_finance(self):
        before = self._native_finance_counts()

        project = self.env["project.project"].create({"name": "A1 service project"})
        task = self.env["project.task"].create(
            {
                "name": "A1 customer task",
                "project_id": project.id,
                "date_deadline": fields.Date.today(),
            }
        )
        self.assertEqual(task.project_id, project)

        helpdesk_team = self.env["helpdesk.ticket.team"].create(
            {"name": "A1 support team"}
        )
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "A1 support request",
                "description": "Operational service request",
                "team_id": helpdesk_team.id,
            }
        )
        ticket.stage_id = self.env.ref("helpdesk_mgmt.helpdesk_ticket_stage_done")
        self.assertTrue(ticket.closed)

        partner = self.env["res.partner"].create({"name": "A1 service location"})
        field_team = self.env["fsm.team"].create({"name": "A1 field team"})
        location = self.env["fsm.location"].create(
            {
                "partner_id": partner.id,
                "owner_id": partner.id,
                "team_id": field_team.id,
            }
        )
        order = self.env["fsm.order"].create(
            {
                "location_id": location.id,
                "team_id": field_team.id,
                "request_early": fields.Datetime.now(),
            }
        )
        order.action_complete()
        self.assertEqual(
            order.stage_id, self.env.ref("fieldservice.fsm_stage_completed")
        )
        self.assertEqual(order.stage_id.stage_type, "order")

        self.assertEqual(self._native_finance_counts(), before)
