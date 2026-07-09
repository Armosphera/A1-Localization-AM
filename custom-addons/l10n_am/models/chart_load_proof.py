from odoo import _, api, fields, models


REQUIRED_CHART_CODES = ("1110", "1210", "1310", "3110", "6110", "7110")


class _RollbackChartLoadProof(Exception):
    def __init__(self, payload):
        super().__init__("rollback chart-load proof")
        self.payload = payload


class ArmeniaChartLoadProof(models.Model):
    _name = "l10n_am.chart.load.proof"
    _description = "Armenia Chart Load Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("Armenia chart load proof"))
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("passed", "Passed"),
            ("failed", "Failed"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    chart_template_code = fields.Char(required=True, default="am")
    run_at = fields.Datetime(readonly=True)
    module_version = fields.Char(readonly=True)
    smoke_company_name = fields.Char(readonly=True)
    country_code = fields.Char(readonly=True)
    fiscal_country_code = fields.Char(readonly=True)
    account_count = fields.Integer(readonly=True)
    tax_count = fields.Integer(readonly=True)
    required_codes_present = fields.Char(readonly=True)
    required_codes_missing = fields.Char(readonly=True)
    missing_required_code_count = fields.Integer(readonly=True)
    pos_receivable_code = fields.Char(readonly=True)
    sale_tax_name = fields.Char(readonly=True)
    purchase_tax_name = fields.Char(readonly=True)
    rollback_company_count_after = fields.Integer(readonly=True)
    rollback_confirmed = fields.Boolean(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True)
    proof_message = fields.Text(readonly=True)
    error_message = fields.Text(readonly=True)

    def action_run_rollback_proof(self):
        for proof in self:
            proof._run_rollback_proof()
        if len(self) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": _("Armenia Chart Load Proof"),
                "res_model": self._name,
                "view_mode": "form",
                "res_id": self.id,
                "target": "current",
            }
        return True

    @api.model
    def action_create_and_run(self):
        proof = self.create({
            "name": _("Armenia chart load proof %(time)s", time=fields.Datetime.now()),
            "chart_template_code": "am",
        })
        proof.action_run_rollback_proof()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia Chart Load Proof"),
            "res_model": self._name,
            "view_mode": "form",
            "res_id": proof.id,
            "target": "current",
        }

    def _run_rollback_proof(self):
        self.ensure_one()
        # The proof needs to read/write records scoped to a *temporary* company
        # the current user is not allowed in (multi-company record rules).
        # Run the load-and-rollback dance as superuser; the proof itself is
        # an admin-only audit action and the rollback step cleans up everything.
        return self.sudo()._run_rollback_proof_sudo()

    def _run_rollback_proof_sudo(self):
        self.ensure_one()
        now = fields.Datetime.now()
        company_name = f"AM Chart Load Proof Rollback {now}"
        module = self.env["ir.module.module"].search([("name", "=", "l10n_am")], limit=1)
        values = {
            "state": "failed",
            "run_at": now,
            "module_version": module.latest_version or "",
            "smoke_company_name": company_name,
            "journal_posting_attempted": False,
            "rollback_confirmed": False,
            "rollback_company_count_after": 0,
            "error_message": False,
        }

        try:
            try:
                with self.env.cr.savepoint():
                    payload = self._load_chart_inside_savepoint(company_name)
                    raise _RollbackChartLoadProof(payload)
            except _RollbackChartLoadProof as rollback:
                values.update(rollback.payload)

            self.env.cr.execute("select count(*) from res_company where name = %s", [company_name])
            rollback_company_count_after = self.env.cr.fetchone()[0]
            missing_count = values.get("missing_required_code_count", 0)
            rollback_confirmed = rollback_company_count_after == 0
            passed = (
                values.get("chart_template_code") == self.chart_template_code
                and values.get("country_code") == "AM"
                and values.get("fiscal_country_code") == "AM"
                and values.get("account_count", 0) >= 90
                and values.get("tax_count", 0) >= 4
                and missing_count == 0
                and values.get("pos_receivable_code") == "1310"
                and rollback_confirmed
            )
            values.update({
                "state": "passed" if passed else "failed",
                "rollback_company_count_after": rollback_company_count_after,
                "rollback_confirmed": rollback_confirmed,
                "proof_message": _(
                    "Loaded chart %(chart)s for temporary Armenia company, found %(accounts)s accounts "
                    "and %(taxes)s taxes, then rolled back temporary company count to %(count)s.",
                    chart=values.get("chart_template_code") or self.chart_template_code,
                    accounts=values.get("account_count", 0),
                    taxes=values.get("tax_count", 0),
                    count=rollback_company_count_after,
                ),
            })
        except Exception as exc:  # pragma: no cover - this branch stores operational failure evidence.
            self.env.cr.execute("select count(*) from res_company where name = %s", [company_name])
            values.update({
                "state": "failed",
                "rollback_company_count_after": self.env.cr.fetchone()[0],
                "error_message": str(exc),
                "proof_message": _("Chart-load proof failed before a passing rollback result was produced."),
            })

        self.write(values)
        return True

    def _load_chart_inside_savepoint(self, company_name):
        Company = self.env["res.company"]
        Account = self.env["account.account"]
        Tax = self.env["account.tax"]
        Chart = self.env["account.chart.template"]
        # Run with superuser so multi-company record rules don't block reads of
        # the temporary company's chart-template records (Tax, Account, etc.)
        # when the invoking user is restricted to a single company.
        Company = Company.sudo()
        Account = Account.sudo()
        Tax = Tax.sudo()
        Chart = Chart.sudo()

        company = Company.create({
            "name": company_name,
            "country_id": self.env.ref("base.am").id,
        })
        Chart.with_company(company).try_loading(
            self.chart_template_code,
            company,
            install_demo=False,
            force_create=True,
        )

        accounts = Account.search(Account._check_company_domain(company))
        taxes = Tax.search(Tax._check_company_domain(company))
        codes = {
            account.with_company(company).code
            for account in accounts
            if account.with_company(company).code
        }
        required_codes = set(REQUIRED_CHART_CODES)
        missing_codes = sorted(required_codes.difference(codes))
        present_codes = sorted(required_codes.intersection(codes))

        return {
            "chart_template_code": company.chart_template,
            "country_code": company.country_id.code,
            "fiscal_country_code": company.account_fiscal_country_id.code,
            "account_count": len(accounts),
            "tax_count": len(taxes),
            "required_codes_present": ", ".join(present_codes),
            "required_codes_missing": ", ".join(missing_codes),
            "missing_required_code_count": len(missing_codes),
            "pos_receivable_code": company.account_default_pos_receivable_account_id.with_company(company).code,
            "sale_tax_name": company.account_sale_tax_id.name,
            "purchase_tax_name": company.account_purchase_tax_id.name,
        }
