from odoo import models


# Generated from release/module_policy.yml plus optional entries in
# addons_oca/pins.yml. scripts/validate_oca_module_policy.py enforces exact
# synchronization.
DISABLED_AUTO_INSTALL_MODULES = frozenset(
    {
        "auditlog",
        "barcodes_generator_abstract",
        "barcodes_generator_product",
        "base_revision",
        "fieldservice_calendar",
        "fieldservice_kanban_info",
        "fieldservice_portal",
        "fieldservice_project",
        "fieldservice_recurring",
        "fieldservice_stock",
        "fieldservice_timesheet",
        "helpdesk_product",
        "helpdesk_type",
        "mrp_account",
        "mrp_repair_order",
        "mrp_tag",
        "project_account",
        "project_key",
        "project_milestone_status",
        "project_mrp_account",
        "project_pivot",
        "project_stock_account",
        "project_task_code",
        "project_task_description_template",
        "purchase_edi_ubl_bis3",
        "purchase_order_type",
        "purchase_reception_status",
        "purchase_request",
        "purchase_request_tier_validation",
        "purchase_stock",
        "purchase_tier_validation",
        "quality_control_oca",
        "sale_delivery_state",
        "sale_edi_ubl",
        "sale_exception",
        "sale_order_revision",
        "sale_order_type",
        "sale_project_stock_account",
        "sale_stock",
        "sign_oca",
        "spreadsheet_dashboard_stock_account",
        "stock_account",
        "stock_inventory",
        "stock_no_negative",
        "stock_picking_tier_validation",
        "stock_request",
        "stock_request_purchase",
        "web_chatter_position",
    }
)


class IrModuleModule(models.Model):
    _inherit = "ir.module.module"

    def _auto_init(self):
        result = super()._auto_init()
        quoted_names = ", ".join(
            f"'{name}'" for name in sorted(DISABLED_AUTO_INSTALL_MODULES)
        )
        self.env.cr.execute(
            f"""
            CREATE OR REPLACE FUNCTION a1_force_module_auto_install_false()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                IF NEW.auto_install IS TRUE AND NEW.name IN ({quoted_names}) THEN
                    NEW.auto_install := FALSE;
                END IF;
                RETURN NEW;
            END;
            $$
            """
        )
        self.env.cr.execute(
            "DROP TRIGGER IF EXISTS a1_module_auto_install_guard "
            "ON ir_module_module"
        )
        self.env.cr.execute(
            """
            CREATE TRIGGER a1_module_auto_install_guard
            BEFORE INSERT OR UPDATE OF auto_install, name ON ir_module_module
            FOR EACH ROW
            EXECUTE FUNCTION a1_force_module_auto_install_false()
            """
        )
        self.env.cr.execute(
            f"""
            UPDATE ir_module_module
               SET auto_install = FALSE
             WHERE auto_install IS TRUE
               AND name IN ({quoted_names})
            """
        )
        self.invalidate_model(["auto_install"])
        return result

    def write(self, vals):
        if vals.get("auto_install") is True:
            restricted = self.filtered(
                lambda module: module.name in DISABLED_AUTO_INSTALL_MODULES
            )
            unrestricted = self - restricted
            result = True
            if unrestricted:
                result = super(IrModuleModule, unrestricted).write(vals)
            if restricted:
                safe_vals = dict(vals, auto_install=False)
                result = super(IrModuleModule, restricted).write(safe_vals) and result
            return result
        return super().write(vals)
