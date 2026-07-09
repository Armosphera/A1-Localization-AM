import base64
import csv
import io
import json
import re
from datetime import timedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_is_zero


def _normalize_account_code(code):
    return "".join(str(code or "").split()).upper()


def _normalize_column_header(header):
    normalized = re.sub(r"[^\w]+", "_", str(header or "").strip().casefold(), flags=re.UNICODE)
    return normalized.strip("_")


COLUMN_FIELD_SELECTION = [
    ("account_code", "Account code"),
    ("account_name", "Account name"),
    ("opening_debit", "Opening debit"),
    ("opening_credit", "Opening credit"),
    ("period_debit", "Period debit"),
    ("period_credit", "Period credit"),
    ("closing_debit", "Closing debit"),
    ("closing_credit", "Closing credit"),
    ("posting_date", "Posting date"),
    ("entry_ref", "Entry reference"),
    ("journal_ref", "Journal reference"),
    ("document_ref", "Document reference"),
    ("partner_ref", "Partner reference"),
    ("line_label", "Line label"),
    ("debit", "Debit"),
    ("credit", "Credit"),
]


BASE_COLUMN_ALIASES = {
    "trial_balance": {
        "account_code": ["account_code", "code", "account", "account no", "account number"],
        "account_name": ["account_name", "name", "description", "account name"],
        "opening_debit": ["opening_debit", "beginning_debit", "opening debit"],
        "opening_credit": ["opening_credit", "beginning_credit", "opening credit"],
        "period_debit": ["period_debit", "debit", "turnover_debit", "debit turnover"],
        "period_credit": ["period_credit", "credit", "turnover_credit", "credit turnover"],
        "closing_debit": ["closing_debit", "ending_debit", "closing debit"],
        "closing_credit": ["closing_credit", "ending_credit", "closing credit"],
    },
    "general_ledger": {
        "posting_date": ["posting_date", "date", "transaction_date", "operation_date"],
        "entry_ref": ["entry_ref", "entry", "journal_entry", "move_ref", "transaction_ref"],
        "journal_ref": ["journal_ref", "journal", "journal_code", "register"],
        "document_ref": ["document_ref", "doc_ref", "document", "voucher", "voucher_no", "reference", "ref"],
        "partner_ref": ["partner_ref", "partner", "customer_supplier", "counterparty"],
        "account_code": ["account_code", "code", "account", "account no", "account number"],
        "account_name": ["account_name", "name", "description", "account name"],
        "line_label": ["line_label", "label", "description", "memo", "narration"],
        "debit": ["debit", "period_debit", "amount_debit"],
        "credit": ["credit", "period_credit", "amount_credit"],
    },
}


SOURCE_FAMILY_COLUMN_ALIASES = {
    "armenian_software": {
        "trial_balance": {
            "account_code": ["հաշիվ", "հաշվի կոդ", "հաշվեհամար"],
            "account_name": ["հաշվի անվանում", "անվանում", "նկարագրություն"],
            "opening_debit": ["սկզբնական դեբետ", "սկզբնական մնացորդ դեբետ"],
            "opening_credit": ["սկզբնական կրեդիտ", "սկզբնական մնացորդ կրեդիտ"],
            "period_debit": ["դեբետ", "շրջանառություն դեբետ", "դեբետ շրջանառություն"],
            "period_credit": ["կրեդիտ", "շրջանառություն կրեդիտ", "կրեդիտ շրջանառություն"],
            "closing_debit": ["վերջնական դեբետ", "վերջնական մնացորդ դեբետ"],
            "closing_credit": ["վերջնական կրեդիտ", "վերջնական մնացորդ կրեդիտ"],
        },
        "general_ledger": {
            "posting_date": ["ամսաթիվ", "գործարքի ամսաթիվ", "գործառնության ամսաթիվ"],
            "entry_ref": ["գրանցում", "մուտքագրում", "գործարք"],
            "journal_ref": ["մատյան", "ռեգիստր"],
            "document_ref": ["փաստաթուղթ", "փաստաթղթի համար", "հղում"],
            "partner_ref": ["գործընկեր", "կոնտրագենտ", "հաճախորդ մատակարար"],
            "account_code": ["հաշիվ", "հաշվի կոդ", "հաշվեհամար"],
            "account_name": ["հաշվի անվանում", "անվանում", "նկարագրություն"],
            "line_label": ["նկարագրություն", "մեկնաբանություն", "տող"],
            "debit": ["դեբետ", "գումար դեբետ"],
            "credit": ["կրեդիտ", "գումար կրեդիտ"],
        },
    },
    "one_c": {
        "trial_balance": {
            "account_code": ["Счет", "Код счета", "Счет учета"],
            "account_name": ["Наименование счета", "Наименование", "Описание"],
            "opening_debit": ["Сальдо начальное Дт", "Начальное сальдо Дт", "Начальный дебет"],
            "opening_credit": ["Сальдо начальное Кт", "Начальное сальдо Кт", "Начальный кредит"],
            "period_debit": ["Оборот Дт", "Обороты Дт", "Дебетовый оборот"],
            "period_credit": ["Оборот Кт", "Обороты Кт", "Кредитовый оборот"],
            "closing_debit": ["Сальдо конечное Дт", "Конечное сальдо Дт", "Конечный дебет"],
            "closing_credit": ["Сальдо конечное Кт", "Конечное сальдо Кт", "Конечный кредит"],
        },
        "general_ledger": {
            "posting_date": ["Дата", "Дата операции", "Дата проводки"],
            "entry_ref": ["Регистратор", "Операция", "Проводка"],
            "journal_ref": ["Журнал", "Регистр"],
            "document_ref": ["Документ", "Номер документа", "Ссылка"],
            "partner_ref": ["Контрагент", "Партнер", "Покупатель поставщик"],
            "account_code": ["Счет", "Код счета", "Счет учета"],
            "account_name": ["Наименование счета", "Наименование", "Описание"],
            "line_label": ["Содержание", "Комментарий", "Описание"],
            "debit": ["Дебет", "Сумма Дт", "Дт"],
            "credit": ["Кредит", "Сумма Кт", "Кт"],
        },
    },
    "uae": {
        "trial_balance": {
            "account_code": ["account code", "gl code", "ledger code"],
            "account_name": ["account name", "ledger name"],
            "opening_debit": ["opening dr", "opening debit"],
            "opening_credit": ["opening cr", "opening credit"],
            "period_debit": ["debit", "period dr", "movement dr"],
            "period_credit": ["credit", "period cr", "movement cr"],
            "closing_debit": ["closing dr", "closing debit"],
            "closing_credit": ["closing cr", "closing credit"],
        },
        "general_ledger": {
            "posting_date": ["posting date", "transaction date", "voucher date"],
            "entry_ref": ["journal no", "entry no", "transaction no"],
            "journal_ref": ["journal", "book", "register"],
            "document_ref": ["voucher no", "document no", "reference"],
            "partner_ref": ["customer supplier", "party", "counterparty"],
            "account_code": ["account code", "gl code", "ledger code"],
            "account_name": ["account name", "ledger name"],
            "line_label": ["description", "narration", "memo"],
            "debit": ["debit", "dr", "amount dr"],
            "credit": ["credit", "cr", "amount cr"],
        },
    },
}


SOURCE_INTAKE_OWNER_APPROVAL_CONTEXT_KEY = "l10n_am_external_source_intake_owner_approval"
SOURCE_INTAKE_OWNER_APPROVAL_PHRASE = "I approve this external source intake"
ARMOSPHERA_PRIVATE_EVIDENCE_LOCATION = "private/armosphera-llc-tb-gl/"
ARMOSPHERA_PRIVATE_PREFLIGHT_COMMAND_TEMPLATE = (
    'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
    '--trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" '
    '--period-start YYYY-MM-DD --period-end YYYY-MM-DD '
    '--json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"'
)
PRIVATE_EVIDENCE_DIRECTORY_COMMAND = 'mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"'
ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_JSON = "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json"
ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_MD = "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_JSON = "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_MD = "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_COMMAND = (
    "python3 tools/odoo_private_review_receipt_validate.py "
    "--receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json "
    "--json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json "
    "--markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md"
)
ARMOSPHERA_PILOT_PERIOD_RECOMMENDATION_PATH = (
    "docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.json"
)
ARMOSPHERA_RECOMMENDED_PERIOD_POLICY = "latest_fully_closed_calendar_month"
ARMOSPHERA_RECOMMENDED_PERIOD_STATUS = "recommended_closed_period_selected"
ARMOSPHERA_RECOMMENDED_PERIOD_LABEL = "2026-06"
ARMOSPHERA_RECOMMENDED_PERIOD_START = "2026-06-01"
ARMOSPHERA_RECOMMENDED_PERIOD_END = "2026-06-30"
ARMOSPHERA_RECOMMENDED_TB_FILENAME = "armosphera_llc_trial_balance_2026-06-30.csv"
ARMOSPHERA_RECOMMENDED_GL_FILENAME = "armosphera_llc_general_ledger_2026-06-30.csv"
ARMOSPHERA_RECOMMENDED_PRIVATE_PREFLIGHT_COMMAND = (
    'python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" '
    '--trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" '
    "--period-start 2026-06-01 --period-end 2026-06-30 "
    '--json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.json" '
    '--markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-2026-06-30.md"'
)


class ArmeniaExternalSourceQuestion(models.Model):
    _name = "l10n_am.external.source.question"
    _description = "Armenia External Finance Source Intake Question"
    _order = "source_family, import_mode, sequence, question_key"

    sequence = fields.Integer(default=100, required=True)
    active = fields.Boolean(default=True)
    source_family = fields.Selection(
        [
            ("all", "All source families"),
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="all",
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="both",
    )
    question_key = fields.Char(required=True, index=True)
    target_field = fields.Char(required=True)
    answer_kind = fields.Selection(
        [
            ("text", "Text"),
            ("selection", "Selection"),
            ("boolean", "Yes/No"),
            ("file_metadata", "File metadata"),
            ("headers", "Headers"),
        ],
        required=True,
        default="text",
    )
    required_for_profile = fields.Boolean(default=True)
    blocks_profile_creation = fields.Boolean(default=True)
    question = fields.Text(required=True)
    guidance = fields.Text()
    example_answer = fields.Text()
    safety_message = fields.Text(
        default=lambda self: _(
            "Answer capture only. Do not upload source rows, create mappings, confirm imports, "
            "post journals, or treat this as owner approval."
        )
    )


class ArmeniaExternalSourceAnswerTemplate(models.Model):
    _name = "l10n_am.external.source.answer.template"
    _description = "Armenia External Finance Source Intake Answer Template"
    _order = "source_family, import_mode, name"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="generic",
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="both",
    )
    schema_version = fields.Char(
        default="odoo_armenia_external_source_intake_answers.v1",
        readonly=True,
    )
    question_count = fields.Integer(compute="_compute_template_payload", readonly=True)
    required_question_count = fields.Integer(compute="_compute_template_payload", readonly=True)
    blocking_question_count = fields.Integer(compute="_compute_template_payload", readonly=True)
    family_guidance_count = fields.Integer(compute="_compute_template_payload", readonly=True)
    template_json = fields.Text(compute="_compute_template_payload", readonly=True)
    safety_message = fields.Text(
        default=lambda self: _(
            "Template only. Leave answer values blank until the operator fills them. "
            "Do not upload source rows, create source profiles, create mappings, confirm imports, "
            "publish reports, post journals, or treat this template as owner approval."
        )
    )
    notes = fields.Text()

    def _selection_label(self, field_name, value):
        selection = dict(self._fields[field_name].selection)
        return selection.get(value, value or "")

    def _get_template_questions(self):
        self.ensure_one()
        if self.import_mode == "both":
            import_modes = ("both", "trial_balance", "general_ledger")
        else:
            import_modes = ("both", self.import_mode)
        return self.env["l10n_am.external.source.question"].search([
            ("active", "=", True),
            ("source_family", "in", ("all", self.source_family)),
            ("import_mode", "in", import_modes),
        ])

    @api.depends("source_family", "import_mode", "schema_version", "safety_message")
    def _compute_template_payload(self):
        for template in self:
            questions = template._get_template_questions()
            required_questions = questions.filtered("required_for_profile")
            blocking_questions = questions.filtered("blocks_profile_creation")
            family_questions = questions.filtered(lambda question: question.source_family != "all")
            payload = {
                "schema": template.schema_version,
                "source_family": template.source_family,
                "source_family_label": template._selection_label("source_family", template.source_family),
                "import_mode": template.import_mode,
                "import_mode_label": template._selection_label("import_mode", template.import_mode),
                "safety": {
                    "status": "template_only",
                    "message": template.safety_message or "",
                    "creates_source_profile": False,
                    "imports_source_rows": False,
                    "creates_mappings": False,
                    "confirms_batches": False,
                    "publishes_reports": False,
                    "posts_journals": False,
                    "owner_approval": False,
                },
                "counts": {
                    "questions": len(questions),
                    "required_questions": len(required_questions),
                    "blocking_questions": len(blocking_questions),
                    "family_guidance_questions": len(family_questions),
                },
                "answers": [
                    {
                        "question_key": question.question_key,
                        "source_family": question.source_family,
                        "import_mode": question.import_mode,
                        "target_field": question.target_field,
                        "answer_kind": question.answer_kind,
                        "required_for_profile": bool(question.required_for_profile),
                        "blocks_profile_creation": bool(question.blocks_profile_creation),
                        "question": question.question,
                        "guidance": question.guidance or "",
                        "example_answer": question.example_answer or "",
                        "answer": None,
                    }
                    for question in questions
                ],
            }
            template.question_count = len(questions)
            template.required_question_count = len(required_questions)
            template.blocking_question_count = len(blocking_questions)
            template.family_guidance_count = len(family_questions)
            template.template_json = json.dumps(payload, ensure_ascii=False, indent=2)

    def action_open_questions(self):
        self.ensure_one()
        if self.import_mode == "both":
            import_modes = ("both", "trial_balance", "general_ledger")
        else:
            import_modes = ("both", self.import_mode)
        return {
            "type": "ir.actions.act_window",
            "name": _("Source Intake Questions"),
            "res_model": "l10n_am.external.source.question",
            "view_mode": "list,form",
            "domain": [
                ("active", "=", True),
                ("source_family", "in", ("all", self.source_family)),
                ("import_mode", "in", import_modes),
            ],
            "target": "current",
        }


class ArmeniaExternalOnboardingPackage(models.Model):
    _name = "l10n_am.external.onboarding.package"
    _description = "Armenia External Finance Onboarding Package"
    _order = "source_family, import_mode, name"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="generic",
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="both",
    )
    answer_template_id = fields.Many2one(
        "l10n_am.external.source.answer.template",
        required=True,
    )
    onboarding_status = fields.Selection(
        [
            ("ready_for_operator", "Ready for operator"),
            ("missing_template", "Missing template"),
        ],
        compute="_compute_package_payload",
        store=True,
        readonly=True,
    )
    question_count = fields.Integer(compute="_compute_package_payload", store=True, readonly=True)
    required_question_count = fields.Integer(compute="_compute_package_payload", store=True, readonly=True)
    blocking_question_count = fields.Integer(compute="_compute_package_payload", store=True, readonly=True)
    family_guidance_count = fields.Integer(compute="_compute_package_payload", store=True, readonly=True)
    trial_balance_template_header_count = fields.Integer(
        compute="_compute_package_payload", store=True, readonly=True,
    )
    general_ledger_template_header_count = fields.Integer(
        compute="_compute_package_payload", store=True, readonly=True,
    )
    trial_balance_template_csv = fields.Text(compute="_compute_package_payload", store=True, readonly=True)
    general_ledger_template_csv = fields.Text(compute="_compute_package_payload", store=True, readonly=True)
    package_json = fields.Text(compute="_compute_package_payload", store=True, readonly=True)
    creates_source_profile = fields.Boolean(default=False, readonly=True)
    imports_source_rows = fields.Boolean(default=False, readonly=True)
    creates_mappings = fields.Boolean(default=False, readonly=True)
    confirms_batches = fields.Boolean(default=False, readonly=True)
    publishes_reports = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    owner_approval = fields.Boolean(default=False, readonly=True)
    notes = fields.Text()

    def _selection_label(self, field_name, value):
        selection = dict(self._fields[field_name].selection)
        return selection.get(value, value or "")

    @api.depends(
        "source_family",
        "import_mode",
        "answer_template_id",
        "answer_template_id.active",
        "answer_template_id.source_family",
        "answer_template_id.import_mode",
        "answer_template_id.question_count",
        "answer_template_id.required_question_count",
        "answer_template_id.blocking_question_count",
        "answer_template_id.family_guidance_count",
        "answer_template_id.template_json",
        "creates_source_profile",
        "imports_source_rows",
        "creates_mappings",
        "confirms_batches",
        "publishes_reports",
        "posts_journals",
        "owner_approval",
    )
    def _compute_package_payload(self):
        for package in self:
            template = package.answer_template_id
            template_payload = {}
            if template and template.template_json:
                try:
                    template_payload = json.loads(template.template_json)
                except json.JSONDecodeError:
                    template_payload = {}
            counts = template_payload.get("counts", {}) if isinstance(template_payload, dict) else {}
            question_count = int((template.question_count if template else 0) or counts.get("questions", 0) or 0)
            required_count = int(
                (template.required_question_count if template else 0)
                or counts.get("required_questions", 0)
                or 0
            )
            blocking_count = int(
                (template.blocking_question_count if template else 0)
                or counts.get("blocking_questions", 0)
                or 0
            )
            family_count = int(
                (template.family_guidance_count if template else 0)
                or counts.get("family_guidance_questions", 0)
                or 0
            )
            ready = bool(
                template
                and template.active
                and template.source_family == package.source_family
                and template.import_mode == package.import_mode
                and question_count > 0
                and required_count > 0
            )
            safety = {
                "status": "onboarding_package_only",
                "creates_source_profile": bool(package.creates_source_profile),
                "imports_source_rows": bool(package.imports_source_rows),
                "creates_mappings": bool(package.creates_mappings),
                "confirms_batches": bool(package.confirms_batches),
                "publishes_reports": bool(package.publishes_reports),
                "posts_journals": bool(package.posts_journals),
                "owner_approval": bool(package.owner_approval),
            }
            trial_balance_headers = package._starter_headers("trial_balance")
            general_ledger_headers = package._starter_headers("general_ledger")
            trial_balance_template_csv = package._headers_to_csv(trial_balance_headers)
            general_ledger_template_csv = package._headers_to_csv(general_ledger_headers)
            payload = {
                "schema": "odoo_armenia_external_onboarding_package.v1",
                "name": package.name,
                "source_family": package.source_family,
                "source_family_label": package._selection_label("source_family", package.source_family),
                "import_mode": package.import_mode,
                "import_mode_label": package._selection_label("import_mode", package.import_mode),
                "status": "ready_for_operator" if ready else "missing_template",
                "safety": safety,
                "counts": {
                    "questions": question_count,
                    "required_questions": required_count,
                    "blocking_questions": blocking_count,
                    "family_guidance_questions": family_count,
                    "trial_balance_template_headers": len(trial_balance_headers),
                    "general_ledger_template_headers": len(general_ledger_headers),
                },
                "starter_templates": {
                    "trial_balance": {
                        "filename": package._starter_filename("trial_balance"),
                        "header_count": len(trial_balance_headers),
                        "headers": trial_balance_headers,
                        "csv": trial_balance_template_csv,
                        "imports_source_rows": False,
                    },
                    "general_ledger": {
                        "filename": package._starter_filename("general_ledger"),
                        "header_count": len(general_ledger_headers),
                        "headers": general_ledger_headers,
                        "csv": general_ledger_template_csv,
                        "imports_source_rows": False,
                    },
                },
                "next_actions": [
                    "Open the blank answer template and collect operator answers without source rows.",
                    "Share the starter TB/GL CSV headers with the source-system operator for a sanitized export sample.",
                    "Paste the filled JSON into Import Answer Template to create a source-intake packet only.",
                    "Owner-review and explicitly approve the source-intake packet before profile creation.",
                    "Create the source profile, prepare mappings, then import a real sample TB/GL file.",
                ],
                "answer_template": template_payload,
            }
            package.onboarding_status = payload["status"]
            package.question_count = question_count
            package.required_question_count = required_count
            package.blocking_question_count = blocking_count
            package.family_guidance_count = family_count
            package.trial_balance_template_header_count = len(trial_balance_headers)
            package.general_ledger_template_header_count = len(general_ledger_headers)
            package.trial_balance_template_csv = trial_balance_template_csv
            package.general_ledger_template_csv = general_ledger_template_csv
            package.package_json = json.dumps(payload, ensure_ascii=False, indent=2)

    def _starter_headers(self, import_kind):
        self.ensure_one()
        family_aliases = SOURCE_FAMILY_COLUMN_ALIASES.get(self.source_family, {}).get(import_kind, {})
        headers = []
        for normalized_field in BASE_COLUMN_ALIASES.get(import_kind, {}):
            candidates = family_aliases.get(normalized_field) or BASE_COLUMN_ALIASES[import_kind].get(normalized_field, [])
            if candidates:
                headers.append(candidates[0])
        return headers

    @staticmethod
    def _headers_to_csv(headers):
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(headers)
        return buffer.getvalue()

    def _starter_filename(self, import_kind):
        self.ensure_one()
        suffix = "trial_balance" if import_kind == "trial_balance" else "general_ledger"
        return "odoo_armenia_%s_%s_template.csv" % (self.source_family, suffix)

    def _starter_template_action(self, import_kind):
        self.ensure_one()
        if import_kind == "trial_balance":
            csv_text = self.trial_balance_template_csv
            label = _("Trial Balance Starter CSV")
        else:
            csv_text = self.general_ledger_template_csv
            label = _("General Ledger Starter CSV")
        encoded = base64.b64encode((csv_text or "").encode("utf-8-sig")).decode("ascii")
        return {
            "type": "ir.actions.act_url",
            "name": label,
            "url": "data:text/csv;charset=utf-8;base64,%s" % encoded,
            "target": "new",
        }

    def action_open_trial_balance_template_csv(self):
        return self._starter_template_action("trial_balance")

    def action_open_general_ledger_template_csv(self):
        return self._starter_template_action("general_ledger")

    def action_open_answer_template(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Source Answer Template"),
            "res_model": "l10n_am.external.source.answer.template",
            "res_id": self.answer_template_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_questions(self):
        self.ensure_one()
        return self.answer_template_id.action_open_questions()

    def action_import_answer_template(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Source Answer Template"),
            "res_model": "l10n_am.external.source.answer.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_template_id": self.answer_template_id.id,
                "default_answer_template_json": self.answer_template_id.template_json,
            },
        }


class ArmeniaExternalSourceProfile(models.Model):
    _name = "l10n_am.external.source.profile"
    _description = "Armenia External Finance Source Profile"

    BUILTIN_PROFILE_XML_IDS = (
        "l10n_am_external_finance.external_source_profile_generic_csv_excel",
        "l10n_am_external_finance.external_source_profile_armenian_software",
        "l10n_am_external_finance.external_source_profile_one_c",
        "l10n_am_external_finance.external_source_profile_uae",
    )

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="generic",
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="trial_balance",
    )
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        required=True,
        default="primary_external",
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        required=True,
        default="daily",
    )
    freshness_tolerance_days = fields.Integer(default=1)
    allow_odoo_journal_posting = fields.Boolean(
        default=False,
        help="Must remain disabled until a separate owner/accountant approval gate enables posting.",
    )
    latest_published_run_id = fields.Many2one(
        "l10n_am.external.import.run",
        compute="_compute_latest_published_import",
        store=True,
        readonly=True,
    )
    latest_published_period_end = fields.Date(
        compute="_compute_latest_published_import",
        store=True,
        readonly=True,
    )
    latest_published_at = fields.Datetime(
        compute="_compute_latest_published_import",
        store=True,
        readonly=True,
    )
    next_expected_import_date = fields.Date(compute="_compute_freshness", readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        compute="_compute_freshness",
        readonly=True,
    )
    source_of_record_ready = fields.Boolean(compute="_compute_freshness", readonly=True)
    freshness_message = fields.Text(compute="_compute_freshness", readonly=True)
    account_mapping_ids = fields.One2many("l10n_am.external.account.map", "profile_id")
    column_mapping_ids = fields.One2many("l10n_am.external.column.map", "profile_id")
    import_run_ids = fields.One2many("l10n_am.external.import.run", "profile_id")
    canonical_export_request_ids = fields.One2many(
        "l10n_am.external.canonical.export.request",
        "profile_id",
        readonly=True,
    )
    private_export_receipt_ids = fields.One2many(
        "l10n_am.external.private.export.receipt",
        "profile_id",
        readonly=True,
    )
    current_dataset_owner = fields.Char(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_description = fields.Char(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_receipt_status = fields.Selection(
        [
            ("waiting_for_private_exports", "Waiting for private exports"),
            ("waiting_for_complete_private_export_pair", "Waiting for complete export pair"),
            ("private_exports_ready_for_guarded_import_review", "Ready for guarded import review"),
            ("blocked_private_export_preflight_failed", "Blocked by private export preflight"),
        ],
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_next_action_code = fields.Selection(
        [
            ("export_canonical_pair", "Export canonical TB/GL pair"),
            ("run_private_preflight", "Run private export preflight"),
            ("run_odoo_pair_preflight", "Run Odoo pair preflight"),
            ("run_guarded_pair_import", "Run guarded pair import"),
            ("review_private_export_errors", "Review private export errors"),
            ("review_odoo_pair_preflight_errors", "Review Odoo pair preflight errors"),
        ],
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_required_file_count = fields.Integer(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_supplied_file_count = fields.Integer(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_missing_file_count = fields.Integer(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_private_evidence_location = fields.Char(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_ready_for_guarded_import_review = fields.Boolean(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_can_clear_freshness_gate = fields.Boolean(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_can_post_journals = fields.Boolean(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    current_dataset_safety_message = fields.Text(
        compute="_compute_current_dataset_rollup",
        store=True,
        readonly=True,
    )
    notes = fields.Text()

    @api.depends(
        "import_run_ids.report_publication_status",
        "import_run_ids.period_end",
        "import_run_ids.finished_at",
    )
    def _compute_latest_published_import(self):
        ImportRun = self.env["l10n_am.external.import.run"]
        for profile in self:
            latest_run = ImportRun.search(
                [
                    ("profile_id", "=", profile.id),
                    ("report_publication_status", "=", "published"),
                ],
                order="period_end desc, finished_at desc, id desc",
                limit=1,
            )
            profile.latest_published_run_id = latest_run
            profile.latest_published_period_end = latest_run.period_end if latest_run else False
            profile.latest_published_at = latest_run.finished_at if latest_run else False

    @api.depends(
        "source_of_record_role",
        "expected_import_frequency",
        "freshness_tolerance_days",
        "latest_published_period_end",
    )
    def _compute_freshness(self):
        for profile in self:
            if profile.source_of_record_role != "primary_external" or profile.expected_import_frequency == "on_demand":
                profile.freshness_status = "not_required"
                profile.source_of_record_ready = True
                profile.next_expected_import_date = False
                profile.freshness_message = _("Freshness gate is not required for this source profile.")
                continue

            if not profile.latest_published_period_end:
                profile.freshness_status = "missing"
                profile.source_of_record_ready = False
                profile.next_expected_import_date = False
                profile.freshness_message = _("No confirmed external dataset has been published for this source profile.")
                continue

            tolerance_days = max(profile.freshness_tolerance_days or 0, 0)
            latest_period_end = fields.Date.to_date(profile.latest_published_period_end)
            current_until = latest_period_end + timedelta(days=tolerance_days)
            today = fields.Date.context_today(profile)
            profile.next_expected_import_date = latest_period_end + timedelta(days=tolerance_days + 1)
            if current_until >= today:
                profile.freshness_status = "current"
                profile.source_of_record_ready = True
                profile.freshness_message = _("Latest confirmed external dataset is current for reporting.")
            else:
                profile.freshness_status = "stale"
                profile.source_of_record_ready = False
                profile.freshness_message = _(
                    "Latest confirmed external dataset is stale. Latest period end: %(date)s.",
                    date=profile.latest_published_period_end,
                )

    @api.constrains("freshness_tolerance_days")
    def _check_freshness_tolerance_days(self):
        for profile in self:
            if profile.freshness_tolerance_days < 0:
                raise ValidationError(_("Freshness tolerance days cannot be negative."))

    @api.depends(
        "private_export_receipt_ids.active",
        "private_export_receipt_ids.dataset_owner",
        "private_export_receipt_ids.import_mode",
        "private_export_receipt_ids.receipt_status",
        "private_export_receipt_ids.next_action_code",
        "private_export_receipt_ids.required_file_count",
        "private_export_receipt_ids.supplied_file_count",
        "private_export_receipt_ids.missing_file_count",
        "private_export_receipt_ids.private_evidence_location",
        "private_export_receipt_ids.can_proceed_to_guarded_import_review",
        "private_export_receipt_ids.can_clear_freshness_gate",
        "private_export_receipt_ids.can_post_journals",
        "private_export_receipt_ids.safety_message",
    )
    def _compute_current_dataset_rollup(self):
        for profile in self:
            receipt = profile._current_dataset_private_export_receipt()
            if not receipt:
                profile.current_dataset_owner = False
                profile.current_dataset_description = False
                profile.current_dataset_receipt_status = False
                profile.current_dataset_next_action_code = False
                profile.current_dataset_required_file_count = 0
                profile.current_dataset_supplied_file_count = 0
                profile.current_dataset_missing_file_count = 0
                profile.current_dataset_private_evidence_location = False
                profile.current_dataset_ready_for_guarded_import_review = False
                profile.current_dataset_can_clear_freshness_gate = False
                profile.current_dataset_can_post_journals = False
                profile.current_dataset_safety_message = False
                continue

            profile.current_dataset_owner = receipt.dataset_owner
            profile.current_dataset_description = _("%(owner)s trial balance and general ledger", owner=receipt.dataset_owner)
            profile.current_dataset_receipt_status = receipt.receipt_status
            profile.current_dataset_next_action_code = receipt.next_action_code
            profile.current_dataset_required_file_count = receipt.required_file_count
            profile.current_dataset_supplied_file_count = receipt.supplied_file_count
            profile.current_dataset_missing_file_count = receipt.missing_file_count
            profile.current_dataset_private_evidence_location = receipt.private_evidence_location
            profile.current_dataset_ready_for_guarded_import_review = receipt.can_proceed_to_guarded_import_review
            profile.current_dataset_can_clear_freshness_gate = receipt.can_clear_freshness_gate
            profile.current_dataset_can_post_journals = receipt.can_post_journals
            profile.current_dataset_safety_message = receipt.safety_message

    def _current_dataset_private_export_receipt(self):
        self.ensure_one()
        receipts = self.private_export_receipt_ids.filtered(
            lambda receipt: receipt.active and receipt.dataset_owner == "Armosphera LLC"
        )
        return receipts.sorted(lambda receipt: receipt.id, reverse=True)[:1]

    def _current_dataset_canonical_export_request(self):
        self.ensure_one()
        receipt = self._current_dataset_private_export_receipt()
        if receipt and receipt.canonical_export_request_id:
            return receipt.canonical_export_request_id
        requests = self.canonical_export_request_ids.filtered(
            lambda request: request.active and request.dataset_owner == "Armosphera LLC"
        )
        return requests.sorted(lambda request: request.id, reverse=True)[:1]

    def _get_import_kinds_for_column_maps(self):
        self.ensure_one()
        if self.import_mode == "both":
            return ["trial_balance", "general_ledger"]
        return [self.import_mode]

    @api.model
    def action_prepare_builtin_profiles(self):
        profiles = self.browse()
        for xml_id in self.BUILTIN_PROFILE_XML_IDS:
            profile = self.env.ref(xml_id, raise_if_not_found=False)
            if profile:
                profiles |= profile
        if profiles:
            profiles.action_prepare_column_mappings()
        return True

    def _get_default_column_aliases(self, import_kind):
        self.ensure_one()
        aliases_by_field = {}
        sources = [
            BASE_COLUMN_ALIASES.get(import_kind, {}),
            SOURCE_FAMILY_COLUMN_ALIASES.get(self.source_family, {}).get(import_kind, {}),
        ]
        for source in sources:
            for normalized_field, aliases in source.items():
                field_aliases = aliases_by_field.setdefault(normalized_field, [])
                seen = {_normalize_column_header(alias) for alias in field_aliases}
                for alias in aliases:
                    normalized_alias = _normalize_column_header(alias)
                    if normalized_alias and normalized_alias not in seen:
                        field_aliases.append(alias)
                        seen.add(normalized_alias)
        return aliases_by_field

    def _get_column_aliases(self, import_kind, normalized_fields):
        self.ensure_one()
        normalized_fields = [field for field in normalized_fields if field]
        if not normalized_fields:
            return []
        mappings = self.env["l10n_am.external.column.map"].search([
            ("profile_id", "=", self.id),
            ("import_kind", "=", import_kind),
            ("normalized_field", "in", normalized_fields),
            ("active", "=", True),
        ])
        return mappings.mapped("source_header")

    def action_prepare_column_mappings(self):
        ColumnMap = self.env["l10n_am.external.column.map"]
        for profile in self:
            existing = ColumnMap.search([("profile_id", "=", profile.id)])
            existing_keys = {
                (mapping.import_kind, mapping.normalized_field, mapping.source_header_norm)
                for mapping in existing
            }
            for import_kind in profile._get_import_kinds_for_column_maps():
                for normalized_field, aliases in profile._get_default_column_aliases(import_kind).items():
                    for alias in aliases:
                        normalized_alias = _normalize_column_header(alias)
                        key = (import_kind, normalized_field, normalized_alias)
                        if not normalized_alias or key in existing_keys:
                            continue
                        ColumnMap.create({
                            "profile_id": profile.id,
                            "import_kind": import_kind,
                            "normalized_field": normalized_field,
                            "source_header": alias,
                            "required": normalized_field in ("account_code", "posting_date", "document_ref"),
                        })
                        existing_keys.add(key)

        return {
            "type": "ir.actions.act_window",
            "name": _("External Column Mappings"),
            "res_model": "l10n_am.external.column.map",
            "view_mode": "list,form",
            "domain": [("profile_id", "in", self.ids)],
            "context": {"default_profile_id": self[:1].id},
            "target": "current",
        }

    def action_open_latest_published_run(self):
        self.ensure_one()
        if not self.latest_published_run_id:
            raise UserError(_("This source profile does not have a published import run yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Latest Published Import Run"),
            "res_model": "l10n_am.external.import.run",
            "res_id": self.latest_published_run_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_header_preflight_wizard(self):
        self.ensure_one()
        default_import_kind = self.import_mode if self.import_mode != "both" else "trial_balance"
        return {
            "type": "ir.actions.act_window",
            "name": _("External File Header Preflight"),
            "res_model": "l10n_am.external.file.header.preflight.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
                "default_import_kind": default_import_kind,
            },
        }

    def action_open_sample_preflight_wizard(self):
        self.ensure_one()
        default_import_kind = self.import_mode if self.import_mode != "both" else "trial_balance"
        return {
            "type": "ir.actions.act_window",
            "name": _("External File Sample Preflight"),
            "res_model": "l10n_am.external.file.sample.preflight.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
                "default_import_kind": default_import_kind,
            },
        }

    def action_open_pair_preflight_wizard(self):
        self.ensure_one()
        if self.import_mode != "both":
            raise UserError(_("Paired TB/GL preflight requires a source profile with import mode set to both."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External TB/GL Pair Preflight"),
            "res_model": "l10n_am.external.file.pair.preflight.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
            },
        }

    def action_open_pair_import_wizard(self):
        self.ensure_one()
        if self.import_mode != "both":
            raise UserError(_("Paired TB/GL import requires a source profile with import mode set to both."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External TB/GL Pair Import"),
            "res_model": "l10n_am.external.file.pair.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.id,
            },
        }

    def action_open_current_dataset_canonical_export_request(self):
        self.ensure_one()
        request = self._current_dataset_canonical_export_request()
        if not request:
            raise UserError(_("This source profile does not have an Armosphera canonical export request yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Dataset Export Request"),
            "res_model": "l10n_am.external.canonical.export.request",
            "res_id": request.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_current_dataset_private_export_receipt(self):
        self.ensure_one()
        receipt = self._current_dataset_private_export_receipt()
        if not receipt:
            raise UserError(_("This source profile does not have an Armosphera private export receipt yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Dataset Private Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": receipt.id,
            "view_mode": "form",
            "target": "current",
        }

    def _ensure_manual_import_allowed(self, import_kind):
        self.ensure_one()
        if import_kind not in self._get_import_kinds_for_column_maps():
            import_labels = dict(self._fields["import_mode"].selection)
            raise UserError(_(
                "This source profile is configured for %(profile_mode)s, not %(import_kind)s imports.",
                profile_mode=import_labels.get(self.import_mode, self.import_mode),
                import_kind=import_labels.get(import_kind, import_kind),
            ))
        if self.allow_odoo_journal_posting:
            raise UserError(_(
                "This read-only import wizard cannot run while Odoo journal posting is enabled on the source profile."
            ))

        if self.source_of_record_role != "primary_external" or self.expected_import_frequency == "on_demand":
            return True

        self.env.flush_all()
        checklist = self.env["l10n_am.external.daily.import.checklist.line"].sudo().search([
            ("profile_id", "=", self.id),
        ], limit=1)
        if not checklist:
            raise UserError(_(
                "Daily import is not safe for this source profile yet: no daily import checklist row is available."
            ))
        if not checklist.safe_to_import:
            raise UserError(_(
                "Daily import is not safe for this source profile yet (%(status)s): %(message)s",
                status=checklist.action_status or _("unknown"),
                message=checklist.action_message or _("Review the daily import checklist before importing."),
            ))
        return True

    @api.model
    def _cron_check_stale_profiles(self):
        """Daily cron entrypoint: re-evaluate freshness on every primary profile.

        Note: this method does NOT fetch source files, call external APIs,
        post journals, or copy report rows. It only invalidates the ORM cache
        on each primary profile so the next read of ``freshness_status``,
        ``source_of_record_ready``, ``next_expected_import_date``, and
        ``freshness_message`` is recomputed from the latest published run
        state.
        """
        profiles = self.search([
            ("source_of_record_role", "=", "primary_external"),
            ("active", "=", True),
        ])
        if profiles:
            profiles.invalidate_recordset()
        return True


class ArmeniaExternalCanonicalExportRequest(models.Model):
    _name = "l10n_am.external.canonical.export.request"
    _description = "Armenia External Canonical Export Request"
    _order = "dataset_owner, name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    dataset_owner = fields.Char(required=True, default="Armosphera LLC")
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="armenian_software",
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="both",
        readonly=True,
    )
    request_status = fields.Selection(
        [
            ("ready_for_source_system_export", "Ready for source-system export"),
            ("waiting_for_source_system_export", "Waiting for source-system export"),
            ("blocked_until_export_contract_review", "Blocked until export contract review"),
        ],
        required=True,
        default="ready_for_source_system_export",
        readonly=True,
    )
    production_status = fields.Selection(
        [
            ("blocked_until_private_exports_preflight_and_review_pass", "Blocked until private preflight and review pass"),
            ("development_request_ready", "Development request ready"),
            ("production_ready", "Production ready"),
        ],
        required=True,
        default="blocked_until_private_exports_preflight_and_review_pass",
        readonly=True,
    )
    canonical_export_request_path = fields.Char(readonly=True)
    trial_balance_template_path = fields.Char(readonly=True)
    general_ledger_template_path = fields.Char(readonly=True)
    private_evidence_location = fields.Char(readonly=True)
    private_preflight_command_template = fields.Text(readonly=True)
    trial_balance_filename_pattern = fields.Char(readonly=True)
    general_ledger_filename_pattern = fields.Char(readonly=True)
    pilot_period_recommendation_path = fields.Char(readonly=True)
    recommended_period_policy = fields.Char(readonly=True)
    recommended_period_status = fields.Char(readonly=True)
    recommended_period_label = fields.Char(readonly=True)
    recommended_period_start = fields.Date(readonly=True)
    recommended_period_end = fields.Date(readonly=True)
    trial_balance_recommended_file_name = fields.Char(readonly=True)
    general_ledger_recommended_file_name = fields.Char(readonly=True)
    period_prefilled_private_preflight_command = fields.Text(readonly=True)
    expected_file_format = fields.Char(default="CSV", readonly=True)
    expected_delimiter = fields.Char(default=",", readonly=True)
    expected_encoding = fields.Char(default="UTF-8", readonly=True)
    requires_closed_period = fields.Boolean(default=True, readonly=True)
    trial_balance_required_header_count = fields.Integer(default=8, readonly=True)
    general_ledger_required_header_count = fields.Integer(default=10, readonly=True)
    required_file_count = fields.Integer(default=2, readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_row_values = fields.Boolean(readonly=True)
    stores_numeric_totals = fields.Boolean(readonly=True)
    stores_partner_names = fields.Boolean(readonly=True)
    can_import_now = fields.Boolean(readonly=True)
    can_clear_freshness_gate = fields.Boolean(readonly=True)
    can_publish_reports = fields.Boolean(readonly=True)
    can_post_journals = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    notes = fields.Text(readonly=True)

    @api.constrains(
        "stores_source_rows",
        "stores_row_values",
        "stores_numeric_totals",
        "stores_partner_names",
        "can_import_now",
        "can_clear_freshness_gate",
        "can_publish_reports",
        "can_post_journals",
    )
    def _check_canonical_export_request_safety(self):
        for request in self:
            unsafe = [
                request.stores_source_rows,
                request.stores_row_values,
                request.stores_numeric_totals,
                request.stores_partner_names,
                request.can_import_now,
                request.can_clear_freshness_gate,
                request.can_publish_reports,
                request.can_post_journals,
            ]
            if any(unsafe):
                raise ValidationError(_(
                    "Canonical export requests are source-system handoffs only and cannot store "
                    "source rows, row values, amount totals, partner names, import readiness, "
                    "freshness clearance, report publication, or journal posting flags."
                ))

    @api.constrains(
        "required_file_count",
        "trial_balance_required_header_count",
        "general_ledger_required_header_count",
    )
    def _check_canonical_export_request_counts(self):
        for request in self:
            if (
                request.required_file_count < 0
                or request.trial_balance_required_header_count < 0
                or request.general_ledger_required_header_count < 0
            ):
                raise ValidationError(_("Canonical export request counters cannot be negative."))
            if request.import_mode == "both" and request.required_file_count < 2:
                raise ValidationError(_("Canonical TB/GL export requests require both files."))
            if (
                request.recommended_period_start
                and request.recommended_period_end
                and request.recommended_period_start > request.recommended_period_end
            ):
                raise ValidationError(_("Recommended pilot period start cannot be after the end date."))

    def action_open_source_profile(self):
        self.ensure_one()
        if not self.profile_id:
            raise UserError(_("This canonical export request is not linked to an external source profile."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_private_export_receipts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipts"),
            "res_model": "l10n_am.external.private.export.receipt",
            "view_mode": "list,form",
            "domain": [("canonical_export_request_id", "=", self.id)],
            "context": {"default_canonical_export_request_id": self.id},
            "target": "current",
        }


class ArmeniaExternalPrivateExportReceipt(models.Model):
    _name = "l10n_am.external.private.export.receipt"
    _description = "Armenia External Private Export Receipt"
    _order = "dataset_owner, name, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    dataset_owner = fields.Char(required=True, default="Armosphera LLC")
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    canonical_export_request_id = fields.Many2one(
        "l10n_am.external.canonical.export.request",
        readonly=True,
    )
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="armenian_software",
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="both",
        readonly=True,
    )
    receipt_status = fields.Selection(
        [
            ("waiting_for_private_exports", "Waiting for private exports"),
            ("waiting_for_complete_private_export_pair", "Waiting for complete export pair"),
            ("private_exports_ready_for_guarded_import_review", "Ready for guarded import review"),
            ("blocked_private_export_preflight_failed", "Blocked by private export preflight"),
        ],
        required=True,
        default="waiting_for_private_exports",
        readonly=True,
    )
    canonical_export_request_path = fields.Char(readonly=True)
    preflight_json_path = fields.Char(readonly=True)
    preflight_markdown_path = fields.Char(readonly=True)
    private_evidence_location = fields.Char(readonly=True)
    private_preflight_command_template = fields.Text(readonly=True)
    pilot_period_recommendation_path = fields.Char(readonly=True)
    recommended_period_policy = fields.Char(readonly=True)
    recommended_period_status = fields.Char(readonly=True)
    recommended_period_label = fields.Char(readonly=True)
    recommended_period_start = fields.Date(readonly=True)
    recommended_period_end = fields.Date(readonly=True)
    trial_balance_recommended_file_name = fields.Char(readonly=True)
    general_ledger_recommended_file_name = fields.Char(readonly=True)
    period_prefilled_private_preflight_command = fields.Text(readonly=True)
    public_receipt_bridge_path = fields.Char(readonly=True)
    public_receipt_bridge_markdown_path = fields.Char(readonly=True)
    public_receipt_validation_path = fields.Char(readonly=True)
    public_receipt_validation_markdown_path = fields.Char(readonly=True)
    public_receipt_validation_command_template = fields.Text(readonly=True)
    public_receipt_bridge_status = fields.Selection(
        [
            ("waiting_for_private_preflight", "Waiting for private preflight"),
            ("ready_for_public_validation", "Ready for public validation"),
            ("blocked_private_preflight_failed", "Blocked by private preflight"),
        ],
        default="waiting_for_private_preflight",
        readonly=True,
    )
    public_receipt_validation_route_status = fields.Selection(
        [
            ("waiting_for_private_preflight", "Waiting for private preflight"),
            ("run_public_bridge_validation", "Run public bridge validation"),
            ("public_validation_imported", "Public validation imported"),
            ("public_validation_invalid", "Public validation invalid"),
            ("blocked_private_preflight_failed", "Blocked by private preflight"),
        ],
        default="waiting_for_private_preflight",
        readonly=True,
    )
    public_receipt_route_next_action = fields.Text(readonly=True)
    public_validation_import_status = fields.Selection(
        [
            ("waiting_for_public_validation", "Waiting for public validation"),
            ("public_validation_missing_values", "Public validation missing values"),
            ("public_validation_ready_for_review", "Public validation ready for review"),
            ("public_validation_invalid", "Public validation invalid"),
        ],
        default="waiting_for_public_validation",
        readonly=True,
    )
    public_validation_status_code = fields.Char(readonly=True)
    public_validation_payload_hash = fields.Char(readonly=True)
    public_validation_validated_at = fields.Char(readonly=True)
    public_validation_receipt_count = fields.Integer(readonly=True)
    public_validation_matched_receipt_count = fields.Integer(readonly=True)
    public_validation_blocked_gate_count = fields.Integer(readonly=True)
    public_validation_expected_field_count = fields.Integer(readonly=True)
    public_validation_filled_field_count = fields.Integer(readonly=True)
    public_validation_missing_value_count = fields.Integer(readonly=True)
    public_validation_unknown_field_count = fields.Integer(readonly=True)
    public_validation_unsafe_key_count = fields.Integer(readonly=True)
    public_validation_ready_bundle_count = fields.Integer(readonly=True)
    public_validation_clearable_gate_count = fields.Integer(readonly=True)
    public_validation_production_ready = fields.Boolean(readonly=True)
    public_validation_next_action = fields.Text(readonly=True)
    public_validation_safety_message = fields.Text(readonly=True)
    private_evidence_directory_status = fields.Selection(
        [
            ("missing_private_evidence_directory", "Missing private evidence directory"),
            ("blocked_private_evidence_location_not_directory", "Private evidence location is not a directory"),
            ("waiting_for_canonical_pair_files", "Waiting for canonical pair files"),
            ("canonical_pair_candidates_present", "Canonical pair candidates present"),
        ],
        default="waiting_for_canonical_pair_files",
        readonly=True,
    )
    private_evidence_directory_next_action_code = fields.Selection(
        [
            ("create_private_evidence_directory", "Create private evidence directory"),
            ("replace_private_evidence_location_with_directory", "Replace location with directory"),
            ("place_canonical_private_exports", "Place canonical private exports"),
            ("run_private_preflight_with_explicit_paths", "Run private preflight with explicit paths"),
        ],
        default="place_canonical_private_exports",
        readonly=True,
    )
    private_evidence_directory_exists = fields.Boolean(readonly=True)
    private_evidence_directory_is_directory = fields.Boolean(readonly=True)
    private_evidence_directory_gitignored = fields.Boolean(readonly=True)
    private_evidence_directory_file_count = fields.Integer(readonly=True)
    canonical_trial_balance_candidate_count = fields.Integer(readonly=True)
    canonical_general_ledger_candidate_count = fields.Integer(readonly=True)
    canonical_pair_candidate_ready = fields.Boolean(readonly=True)
    private_evidence_directory_command = fields.Text(readonly=True)
    required_file_count = fields.Integer(default=2, readonly=True)
    supplied_file_count = fields.Integer(readonly=True)
    missing_file_count = fields.Integer(default=2, readonly=True)
    header_ready_count = fields.Integer(readonly=True)
    sample_ready_count = fields.Integer(readonly=True)
    can_proceed_to_guarded_import_review = fields.Boolean(readonly=True)
    can_import_now = fields.Boolean(readonly=True)
    can_clear_freshness_gate = fields.Boolean(readonly=True)
    can_publish_reports = fields.Boolean(readonly=True)
    can_post_journals = fields.Boolean(readonly=True)
    odoo_pair_preflight_status = fields.Selection(
        [
            ("waiting_for_odoo_pair_preflight", "Waiting for Odoo pair preflight"),
            ("odoo_pair_preflight_ready", "Odoo pair preflight ready"),
            ("blocked_odoo_pair_preflight_failed", "Blocked by Odoo pair preflight"),
        ],
        default="waiting_for_odoo_pair_preflight",
        readonly=True,
    )
    odoo_pair_preflight_ready = fields.Boolean(readonly=True)
    odoo_pair_preflight_header_ready_count = fields.Integer(readonly=True)
    odoo_pair_preflight_sample_ready_count = fields.Integer(readonly=True)
    odoo_pair_preflight_error_count = fields.Integer(readonly=True)
    odoo_pair_preflight_warning_count = fields.Integer(readonly=True)
    odoo_pair_preflight_summary = fields.Text(readonly=True)
    review_batch_ids = fields.One2many(
        "l10n_am.external.import.batch",
        "private_export_receipt_id",
        readonly=True,
    )
    private_export_request_line_ids = fields.One2many(
        "l10n_am.external.private.export.request.line",
        "receipt_id",
        readonly=True,
    )
    review_batch_count = fields.Integer(compute="_compute_review_batch_count", readonly=True)
    public_pending_receipt = fields.Boolean(default=True, readonly=True)
    reads_private_files = fields.Boolean(readonly=True)
    stores_full_private_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_file_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_row_values = fields.Boolean(readonly=True)
    stores_numeric_totals = fields.Boolean(readonly=True)
    stores_partner_names = fields.Boolean(readonly=True)
    next_action_code = fields.Selection(
        [
            ("export_canonical_pair", "Export canonical TB/GL pair"),
            ("run_private_preflight", "Run private export preflight"),
            ("run_odoo_pair_preflight", "Run Odoo pair preflight"),
            ("run_guarded_pair_import", "Run guarded pair import"),
            ("review_private_export_errors", "Review private export errors"),
            ("review_odoo_pair_preflight_errors", "Review Odoo pair preflight errors"),
        ],
        required=True,
        default="export_canonical_pair",
        readonly=True,
    )
    next_action = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    notes = fields.Text(readonly=True)

    @api.constrains(
        "can_import_now",
        "can_clear_freshness_gate",
        "can_publish_reports",
        "can_post_journals",
        "odoo_pair_preflight_ready",
        "stores_full_private_paths",
        "stores_source_rows",
        "stores_row_values",
        "stores_numeric_totals",
        "stores_partner_names",
    )
    def _check_private_receipt_safety(self):
        for receipt in self:
            unsafe = [
                receipt.can_import_now,
                receipt.can_clear_freshness_gate,
                receipt.can_publish_reports,
                receipt.can_post_journals,
                receipt.stores_full_private_paths,
                receipt.stores_source_rows,
                receipt.stores_row_values,
                receipt.stores_numeric_totals,
                receipt.stores_partner_names,
            ]
            if any(unsafe):
                raise ValidationError(_(
                    "Private export receipts are metadata-only evidence and cannot mark imports, "
                    "freshness, report publication, journal posting, rows, values, "
                    "amount totals, or partner names as stored/ready."
                ))
            if receipt.odoo_pair_preflight_ready and receipt.odoo_pair_preflight_status != "odoo_pair_preflight_ready":
                raise ValidationError(_("Odoo pair preflight readiness must match the ready status."))
            if receipt.odoo_pair_preflight_status == "odoo_pair_preflight_ready" and not receipt.odoo_pair_preflight_ready:
                raise ValidationError(_("Ready Odoo pair preflight receipts must set the readiness flag."))

    @api.constrains(
        "public_receipt_bridge_path",
        "public_receipt_bridge_markdown_path",
        "public_receipt_validation_path",
        "public_receipt_validation_markdown_path",
        "public_receipt_validation_command_template",
    )
    def _check_public_receipt_route_safety(self):
        for receipt in self:
            json_paths = [
                receipt.public_receipt_bridge_path,
                receipt.public_receipt_validation_path,
            ]
            markdown_paths = [
                receipt.public_receipt_bridge_markdown_path,
                receipt.public_receipt_validation_markdown_path,
            ]
            for path in json_paths:
                if path and not (path.startswith("docs/odoo-armenia-") and path.endswith(".json")):
                    raise ValidationError(_("Public receipt JSON routes must stay in docs/odoo-armenia-*.json."))
            for path in markdown_paths:
                if path and not (path.startswith("docs/odoo-armenia-") and path.endswith(".md")):
                    raise ValidationError(_("Public receipt Markdown routes must stay in docs/odoo-armenia-*.md."))
            command = receipt.public_receipt_validation_command_template or ""
            forbidden_fragments = ("$PRIVATE_TB_CSV", "$PRIVATE_GL_CSV", " private/")
            if any(fragment in command for fragment in forbidden_fragments):
                raise ValidationError(_("Public receipt validation commands cannot reference private file inputs."))

    @api.constrains(
        "public_validation_receipt_count",
        "public_validation_matched_receipt_count",
        "public_validation_blocked_gate_count",
        "public_validation_expected_field_count",
        "public_validation_filled_field_count",
        "public_validation_missing_value_count",
        "public_validation_unknown_field_count",
        "public_validation_unsafe_key_count",
        "public_validation_ready_bundle_count",
        "public_validation_clearable_gate_count",
        "public_validation_production_ready",
    )
    def _check_public_validation_safety(self):
        for receipt in self:
            counters = [
                receipt.public_validation_receipt_count,
                receipt.public_validation_matched_receipt_count,
                receipt.public_validation_blocked_gate_count,
                receipt.public_validation_expected_field_count,
                receipt.public_validation_filled_field_count,
                receipt.public_validation_missing_value_count,
                receipt.public_validation_unknown_field_count,
                receipt.public_validation_unsafe_key_count,
                receipt.public_validation_ready_bundle_count,
                receipt.public_validation_clearable_gate_count,
            ]
            if any(counter < 0 for counter in counters):
                raise ValidationError(_("Public validation counters cannot be negative."))
            if receipt.public_validation_filled_field_count > receipt.public_validation_expected_field_count:
                raise ValidationError(_("Public validation filled-field count cannot exceed expected fields."))
            if receipt.public_validation_ready_bundle_count > receipt.public_validation_receipt_count:
                raise ValidationError(_("Public validation ready bundles cannot exceed receipt count."))
            if receipt.public_validation_clearable_gate_count:
                raise ValidationError(_("Public validation import cannot clear owner, approval, or private-data gates."))
            if receipt.public_validation_production_ready:
                raise ValidationError(_("Public validation import cannot mark production ready."))

    @api.constrains(
        "private_evidence_directory_file_count",
        "canonical_trial_balance_candidate_count",
        "canonical_general_ledger_candidate_count",
        "canonical_pair_candidate_ready",
        "private_evidence_directory_status",
    )
    def _check_private_directory_status(self):
        for receipt in self:
            counters = [
                receipt.private_evidence_directory_file_count,
                receipt.canonical_trial_balance_candidate_count,
                receipt.canonical_general_ledger_candidate_count,
            ]
            if any(counter < 0 for counter in counters):
                raise ValidationError(_("Private evidence directory counters cannot be negative."))
            pair_candidates_present = (
                receipt.canonical_trial_balance_candidate_count > 0
                and receipt.canonical_general_ledger_candidate_count > 0
            )
            if receipt.canonical_pair_candidate_ready and not pair_candidates_present:
                raise ValidationError(_(
                    "Canonical pair candidate readiness requires both trial-balance and general-ledger candidates."
                ))
            if (
                receipt.private_evidence_directory_status == "canonical_pair_candidates_present"
                and not receipt.canonical_pair_candidate_ready
            ):
                raise ValidationError(_("Canonical pair directory status requires pair-candidate readiness."))

    @api.constrains("required_file_count", "supplied_file_count", "missing_file_count")
    def _check_private_receipt_counts(self):
        for receipt in self:
            if receipt.required_file_count < 0 or receipt.supplied_file_count < 0 or receipt.missing_file_count < 0:
                raise ValidationError(_("Private export receipt counters cannot be negative."))
            if receipt.supplied_file_count + receipt.missing_file_count != receipt.required_file_count:
                raise ValidationError(_("Private export receipt supplied/missing counts must match required files."))
            if (
                receipt.recommended_period_start
                and receipt.recommended_period_end
                and receipt.recommended_period_start > receipt.recommended_period_end
            ):
                raise ValidationError(_("Recommended pilot period start cannot be after the end date."))

    @api.constrains(
        "odoo_pair_preflight_header_ready_count",
        "odoo_pair_preflight_sample_ready_count",
        "odoo_pair_preflight_error_count",
        "odoo_pair_preflight_warning_count",
    )
    def _check_odoo_pair_preflight_counts(self):
        for receipt in self:
            counters = [
                receipt.odoo_pair_preflight_header_ready_count,
                receipt.odoo_pair_preflight_sample_ready_count,
                receipt.odoo_pair_preflight_error_count,
                receipt.odoo_pair_preflight_warning_count,
            ]
            if any(counter < 0 for counter in counters):
                raise ValidationError(_("Odoo pair preflight counters cannot be negative."))
            if receipt.odoo_pair_preflight_header_ready_count > receipt.required_file_count:
                raise ValidationError(_("Odoo pair preflight header-ready count cannot exceed required files."))
            if receipt.odoo_pair_preflight_sample_ready_count > receipt.required_file_count:
                raise ValidationError(_("Odoo pair preflight sample-ready count cannot exceed required files."))

    @api.depends("review_batch_ids")
    def _compute_review_batch_count(self):
        for receipt in self:
            receipt.review_batch_count = len(receipt.review_batch_ids)

    @api.model
    def action_prepare_armosphera_private_export_receipts(self):
        """Attach no-row private export receipts to real Armosphera intake profiles."""
        Profile = self.env["l10n_am.external.source.profile"].sudo()
        Request = self.env["l10n_am.external.canonical.export.request"].sudo()
        Receipt = self.sudo()
        profile_domain = [
            ("active", "=", True),
            ("source_family", "=", "armenian_software"),
            ("import_mode", "=", "both"),
            ("source_of_record_role", "=", "primary_external"),
        ]
        profiles = Profile.search(profile_domain).filtered(
            lambda profile: (
                "armosphera" in (profile.name or "").casefold()
                or bool(Request.search([
                    ("dataset_owner", "=", "Armosphera LLC"),
                    ("profile_id", "=", profile.id),
                ], limit=1))
                or bool(Receipt.search([
                    ("dataset_owner", "=", "Armosphera LLC"),
                    ("profile_id", "=", profile.id),
                ], limit=1))
            )
        )
        for profile in profiles:
            request = Request.search([
                ("dataset_owner", "=", "Armosphera LLC"),
                ("profile_id", "=", profile.id),
                ("source_family", "=", "armenian_software"),
                ("import_mode", "=", "both"),
            ], limit=1)
            request_values = self._armosphera_canonical_export_request_values(profile)
            if request:
                request.write({
                    key: value
                    for key, value in request_values.items()
                    if key not in ("name", "profile_id")
                })
            else:
                request = Request.create(request_values)

            receipt = Receipt.search([
                ("dataset_owner", "=", "Armosphera LLC"),
                ("profile_id", "=", profile.id),
                ("source_family", "=", "armenian_software"),
                ("import_mode", "=", "both"),
            ], limit=1)
            receipt_values = self._armosphera_private_export_receipt_values(profile, request)
            if receipt:
                receipt.write({
                    key: value
                    for key, value in receipt_values.items()
                    if key not in ("name", "profile_id")
                })
            else:
                Receipt.create(receipt_values)
        return True

    @api.model
    def _armosphera_canonical_export_request_values(self, profile):
        return {
            "name": _("Armosphera LLC canonical TB/GL export request - %(profile)s", profile=profile.name),
            "active": True,
            "dataset_owner": "Armosphera LLC",
            "profile_id": profile.id,
            "source_family": "armenian_software",
            "import_mode": "both",
            "request_status": "ready_for_source_system_export",
            "production_status": "blocked_until_private_exports_preflight_and_review_pass",
            "canonical_export_request_path": "docs/odoo-armenia-armosphera-canonical-export-request-latest.json",
            "trial_balance_template_path": "docs/odoo-armenia-armosphera-canonical-trial-balance-template.csv",
            "general_ledger_template_path": "docs/odoo-armenia-armosphera-canonical-general-ledger-template.csv",
            "private_evidence_location": ARMOSPHERA_PRIVATE_EVIDENCE_LOCATION,
            "private_preflight_command_template": ARMOSPHERA_PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
            "trial_balance_filename_pattern": "armosphera_llc_trial_balance_YYYY-MM-DD.csv",
            "general_ledger_filename_pattern": "armosphera_llc_general_ledger_YYYY-MM-DD.csv",
            "pilot_period_recommendation_path": ARMOSPHERA_PILOT_PERIOD_RECOMMENDATION_PATH,
            "recommended_period_policy": ARMOSPHERA_RECOMMENDED_PERIOD_POLICY,
            "recommended_period_status": ARMOSPHERA_RECOMMENDED_PERIOD_STATUS,
            "recommended_period_label": ARMOSPHERA_RECOMMENDED_PERIOD_LABEL,
            "recommended_period_start": ARMOSPHERA_RECOMMENDED_PERIOD_START,
            "recommended_period_end": ARMOSPHERA_RECOMMENDED_PERIOD_END,
            "trial_balance_recommended_file_name": ARMOSPHERA_RECOMMENDED_TB_FILENAME,
            "general_ledger_recommended_file_name": ARMOSPHERA_RECOMMENDED_GL_FILENAME,
            "period_prefilled_private_preflight_command": ARMOSPHERA_RECOMMENDED_PRIVATE_PREFLIGHT_COMMAND,
            "expected_file_format": "CSV",
            "expected_delimiter": ",",
            "expected_encoding": "UTF-8",
            "requires_closed_period": True,
            "trial_balance_required_header_count": 8,
            "general_ledger_required_header_count": 10,
            "required_file_count": 2,
            "stores_source_rows": False,
            "stores_row_values": False,
            "stores_numeric_totals": False,
            "stores_partner_names": False,
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "can_publish_reports": False,
            "can_post_journals": False,
            "next_action": _(
                "Export one trial balance CSV and one general ledger CSV for the recommended closed "
                "pilot period 2026-06-01 through 2026-06-30 from the source accounting system for "
                "this Armosphera source profile, then run the private export preflight before Odoo "
                "pair preflight/import review."
            ),
            "safety_message": _(
                "Read-only source-system export request. Stores template paths and header counts only; "
                "no source rows, row values, numeric totals, partner names, imports, report publication, "
                "freshness clearance, journals, external calls, or AI calls."
            ),
            "notes": _(
                "Auto-prepared for an owner-approved Armosphera source-intake profile. This is an operator "
                "checkpoint only, not approval and not an import."
            ),
        }

    @api.model
    def _armosphera_private_export_receipt_values(self, profile, request):
        return {
            "name": _("Armosphera LLC TB/GL private export receipt - %(profile)s", profile=profile.name),
            "active": True,
            "dataset_owner": "Armosphera LLC",
            "profile_id": profile.id,
            "canonical_export_request_id": request.id,
            "source_family": "armenian_software",
            "import_mode": "both",
            "receipt_status": "waiting_for_private_exports",
            "canonical_export_request_path": "docs/odoo-armenia-armosphera-canonical-export-request-latest.json",
            "preflight_json_path": "docs/odoo-armenia-armosphera-private-export-preflight-latest.json",
            "preflight_markdown_path": "docs/odoo-armenia-armosphera-private-export-preflight-latest.md",
            "private_evidence_location": ARMOSPHERA_PRIVATE_EVIDENCE_LOCATION,
            "private_preflight_command_template": ARMOSPHERA_PRIVATE_PREFLIGHT_COMMAND_TEMPLATE,
            "pilot_period_recommendation_path": ARMOSPHERA_PILOT_PERIOD_RECOMMENDATION_PATH,
            "recommended_period_policy": ARMOSPHERA_RECOMMENDED_PERIOD_POLICY,
            "recommended_period_status": ARMOSPHERA_RECOMMENDED_PERIOD_STATUS,
            "recommended_period_label": ARMOSPHERA_RECOMMENDED_PERIOD_LABEL,
            "recommended_period_start": ARMOSPHERA_RECOMMENDED_PERIOD_START,
            "recommended_period_end": ARMOSPHERA_RECOMMENDED_PERIOD_END,
            "trial_balance_recommended_file_name": ARMOSPHERA_RECOMMENDED_TB_FILENAME,
            "general_ledger_recommended_file_name": ARMOSPHERA_RECOMMENDED_GL_FILENAME,
            "period_prefilled_private_preflight_command": ARMOSPHERA_RECOMMENDED_PRIVATE_PREFLIGHT_COMMAND,
            "public_receipt_bridge_path": ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_JSON,
            "public_receipt_bridge_markdown_path": ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_MD,
            "public_receipt_validation_path": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_JSON,
            "public_receipt_validation_markdown_path": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_MD,
            "public_receipt_validation_command_template": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_COMMAND,
            "public_receipt_bridge_status": "waiting_for_private_preflight",
            "public_receipt_validation_route_status": "waiting_for_private_preflight",
            "public_receipt_route_next_action": _(
                "After the private preflight produces aggregate status, regenerate the public "
                "Armosphera bridge and validation artifacts, then import only the validation "
                "metadata into the private review receipt status surface."
            ),
            "public_validation_import_status": "waiting_for_public_validation",
            "public_validation_status_code": "",
            "public_validation_payload_hash": "",
            "public_validation_validated_at": "",
            "public_validation_receipt_count": 0,
            "public_validation_matched_receipt_count": 0,
            "public_validation_blocked_gate_count": 0,
            "public_validation_expected_field_count": 0,
            "public_validation_filled_field_count": 0,
            "public_validation_missing_value_count": 0,
            "public_validation_unknown_field_count": 0,
            "public_validation_unsafe_key_count": 0,
            "public_validation_ready_bundle_count": 0,
            "public_validation_clearable_gate_count": 0,
            "public_validation_production_ready": False,
            "public_validation_next_action": _(
                "Run the public aggregate receipt validation after private preflight metadata is ready."
            ),
            "public_validation_safety_message": _(
                "No public validation JSON has been imported yet."
            ),
            "private_evidence_directory_status": "waiting_for_canonical_pair_files",
            "private_evidence_directory_next_action_code": "place_canonical_private_exports",
            "private_evidence_directory_exists": True,
            "private_evidence_directory_is_directory": True,
            "private_evidence_directory_gitignored": True,
            "private_evidence_directory_file_count": 0,
            "canonical_trial_balance_candidate_count": 0,
            "canonical_general_ledger_candidate_count": 0,
            "canonical_pair_candidate_ready": False,
            "private_evidence_directory_command": PRIVATE_EVIDENCE_DIRECTORY_COMMAND,
            "required_file_count": 2,
            "supplied_file_count": 0,
            "missing_file_count": 2,
            "header_ready_count": 0,
            "sample_ready_count": 0,
            "can_proceed_to_guarded_import_review": False,
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "can_publish_reports": False,
            "can_post_journals": False,
            "odoo_pair_preflight_status": "waiting_for_odoo_pair_preflight",
            "odoo_pair_preflight_ready": False,
            "odoo_pair_preflight_header_ready_count": 0,
            "odoo_pair_preflight_sample_ready_count": 0,
            "odoo_pair_preflight_error_count": 0,
            "odoo_pair_preflight_warning_count": 0,
            "odoo_pair_preflight_summary": _("Odoo pair preflight has not run yet."),
            "public_pending_receipt": True,
            "reads_private_files": False,
            "stores_full_private_paths": False,
            "stores_private_file_names": False,
            "stores_private_file_hashes": False,
            "stores_source_rows": False,
            "stores_row_values": False,
            "stores_numeric_totals": False,
            "stores_partner_names": False,
            "next_action_code": "export_canonical_pair",
            "next_action": _(
                "Export a canonical Armosphera LLC trial balance CSV and general ledger CSV outside git "
                "for 2026-06-01 through 2026-06-30 for this source profile, then run the private "
                "export preflight tool with the matching closed period before Odoo pair preflight/import review."
            ),
            "safety_message": _(
                "Public pending receipt only. Stores no private file path, file name, hash, source rows, "
                "row values, numeric totals, or partner names. Does not import files, publish reports, "
                "clear freshness, post journals, call external services, or call AI models."
            ),
            "notes": _(
                "Auto-prepared for an owner-approved Armosphera source-intake profile. This is an operator "
                "checkpoint only, not approval and not an import."
            ),
        }

    def action_open_source_profile(self):
        self.ensure_one()
        if not self.profile_id:
            raise UserError(_("This private export receipt is not linked to an external source profile."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_canonical_export_request(self):
        self.ensure_one()
        if not self.canonical_export_request_id:
            raise UserError(_("This private export receipt is not linked to a canonical export request."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Canonical Export Request"),
            "res_model": "l10n_am.external.canonical.export.request",
            "res_id": self.canonical_export_request_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_pair_preflight_wizard(self):
        self.ensure_one()
        if not self.profile_id:
            raise UserError(_("This private export receipt is not linked to an external source profile."))
        action = self.profile_id.action_open_pair_preflight_wizard()
        context = dict(action.get("context") or {})
        context["default_private_export_receipt_id"] = self.id
        action["context"] = context
        return action

    def action_open_private_preflight_import_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Private Export Preflight Receipt"),
            "res_model": "l10n_am.external.private.export.receipt.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_receipt_id": self.id,
            },
        }

    def action_open_public_validation_import_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Public Receipt Validation"),
            "res_model": "l10n_am.external.public.receipt.validation.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_receipt_id": self.id,
            },
        }

    def action_open_private_export_request_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export File Requests"),
            "res_model": "l10n_am.external.private.export.request.line",
            "view_mode": "list,form",
            "domain": [("receipt_id", "=", self.id)],
            "context": {
                "default_receipt_id": self.id,
            },
            "target": "current",
        }

    def action_open_pair_import_wizard(self):
        self.ensure_one()
        if not self.can_proceed_to_guarded_import_review:
            raise UserError(_(
                "The private export pair is not ready for guarded import review yet. "
                "Run private export preflight and Odoo pair preflight first."
            ))
        if not self.odoo_pair_preflight_ready:
            raise UserError(_(
                "The Odoo TB/GL pair preflight is not ready yet. Run the Odoo pair preflight "
                "from this receipt before opening guarded import review."
            ))
        action = self.profile_id.action_open_pair_import_wizard()
        context = dict(action.get("context") or {})
        context["default_private_export_receipt_id"] = self.id
        action["context"] = context
        return action

    def action_open_review_batches(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Review Batches"),
            "res_model": "l10n_am.external.import.batch",
            "view_mode": "list,form",
            "domain": [("private_export_receipt_id", "=", self.id)],
            "context": {
                "default_profile_id": self.profile_id.id,
                "default_private_export_receipt_id": self.id,
            },
            "target": "current",
        }


class ArmeniaExternalPrivateExportRequestLine(models.Model):
    _name = "l10n_am.external.private.export.request.line"
    _description = "Armenia External Private Export File Request Line"
    _auto = False
    _order = "dataset_owner, receipt_id, import_kind"

    receipt_id = fields.Many2one("l10n_am.external.private.export.receipt", readonly=True)
    canonical_export_request_id = fields.Many2one("l10n_am.external.canonical.export.request", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    dataset_owner = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    expected_file_name_pattern = fields.Char(readonly=True)
    expected_file_name = fields.Char(readonly=True)
    recommended_period_label = fields.Char(readonly=True)
    recommended_period_start = fields.Date(readonly=True)
    recommended_period_end = fields.Date(readonly=True)
    required_header_count = fields.Integer(readonly=True)
    expected_file_format = fields.Char(readonly=True)
    expected_delimiter = fields.Char(readonly=True)
    expected_encoding = fields.Char(readonly=True)
    requires_closed_period = fields.Boolean(readonly=True)
    receipt_status = fields.Selection(
        [
            ("waiting_for_private_exports", "Waiting for private exports"),
            ("waiting_for_complete_private_export_pair", "Waiting for complete export pair"),
            ("private_exports_ready_for_guarded_import_review", "Ready for guarded import review"),
            ("blocked_private_export_preflight_failed", "Blocked by private export preflight"),
        ],
        readonly=True,
    )
    receipt_next_action_code = fields.Char(readonly=True)
    slot_status = fields.Selection(
        [
            ("pending_private_export", "Pending private export"),
            ("private_pair_incomplete", "Private pair incomplete"),
            ("ready_for_guarded_import_review", "Ready for guarded import review"),
            ("blocked_private_export_preflight_failed", "Blocked by private export preflight"),
        ],
        readonly=True,
    )
    supplied_file_count = fields.Integer(readonly=True)
    missing_file_count = fields.Integer(readonly=True)
    header_ready_count = fields.Integer(readonly=True)
    sample_ready_count = fields.Integer(readonly=True)
    slot_specific_status_known = fields.Boolean(readonly=True)
    supplied_file = fields.Boolean(readonly=True)
    header_ready = fields.Boolean(readonly=True)
    sample_ready = fields.Boolean(readonly=True)
    can_proceed_to_guarded_import_review = fields.Boolean(readonly=True)
    odoo_pair_preflight_status = fields.Selection(
        [
            ("waiting_for_odoo_pair_preflight", "Waiting for Odoo pair preflight"),
            ("odoo_pair_preflight_ready", "Odoo pair preflight ready"),
            ("blocked_odoo_pair_preflight_failed", "Blocked by Odoo pair preflight"),
        ],
        readonly=True,
    )
    odoo_pair_preflight_ready = fields.Boolean(readonly=True)
    line_next_action_code = fields.Selection(
        [
            ("export_private_file", "Export private file"),
            ("complete_private_export_pair", "Complete private export pair"),
            ("run_private_preflight", "Run private preflight"),
            ("review_private_export_errors", "Review private export errors"),
            ("run_odoo_pair_preflight", "Run Odoo pair preflight"),
            ("review_odoo_pair_preflight_errors", "Review Odoo pair preflight errors"),
            ("run_guarded_pair_import", "Run guarded pair import"),
        ],
        readonly=True,
    )
    line_next_action_message = fields.Char(readonly=True)
    safe_to_open_pair_preflight = fields.Boolean(readonly=True)
    safe_to_open_pair_import = fields.Boolean(readonly=True)
    reads_private_files = fields.Boolean(readonly=True)
    stores_full_private_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_file_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_row_values = fields.Boolean(readonly=True)
    stores_numeric_totals = fields.Boolean(readonly=True)
    stores_partner_names = fields.Boolean(readonly=True)
    creates_import_runs = fields.Boolean(readonly=True)
    creates_import_batches = fields.Boolean(readonly=True)
    creates_import_lines = fields.Boolean(readonly=True)
    can_import_now = fields.Boolean(readonly=True)
    can_clear_freshness_gate = fields.Boolean(readonly=True)
    can_publish_reports = fields.Boolean(readonly=True)
    can_post_journals = fields.Boolean(readonly=True)
    automatic_fetch_enabled = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_private_export_request_line AS (
                WITH slots AS (
                    SELECT *
                    FROM (VALUES
                        (1, 'trial_balance'::varchar),
                        (2, 'general_ledger'::varchar)
                    ) AS slot(sequence, import_kind)
                ),
                lines AS (
                    SELECT
                        receipt.id * 10 + slot.sequence AS id,
                        receipt.id AS receipt_id,
                        receipt.canonical_export_request_id,
                        receipt.profile_id,
                        profile.company_id,
                        receipt.dataset_owner,
                        receipt.source_family,
                        receipt.import_mode,
                        slot.import_kind,
                        CASE
                            WHEN slot.import_kind = 'trial_balance'
                            THEN request.trial_balance_filename_pattern
                            ELSE request.general_ledger_filename_pattern
                        END AS expected_file_name_pattern,
                        CASE
                            WHEN slot.import_kind = 'trial_balance'
                            THEN request.trial_balance_recommended_file_name
                            ELSE request.general_ledger_recommended_file_name
                        END AS expected_file_name,
                        receipt.recommended_period_label,
                        receipt.recommended_period_start,
                        receipt.recommended_period_end,
                        CASE
                            WHEN slot.import_kind = 'trial_balance'
                            THEN request.trial_balance_required_header_count
                            ELSE request.general_ledger_required_header_count
                        END AS required_header_count,
                        request.expected_file_format,
                        request.expected_delimiter,
                        request.expected_encoding,
                        request.requires_closed_period,
                        receipt.receipt_status,
                        receipt.next_action_code AS receipt_next_action_code,
                        CASE
                            WHEN receipt.receipt_status = 'waiting_for_private_exports'
                            THEN 'pending_private_export'
                            WHEN receipt.receipt_status = 'waiting_for_complete_private_export_pair'
                            THEN 'private_pair_incomplete'
                            WHEN receipt.receipt_status = 'private_exports_ready_for_guarded_import_review'
                            THEN 'ready_for_guarded_import_review'
                            ELSE 'blocked_private_export_preflight_failed'
                        END AS slot_status,
                        receipt.supplied_file_count,
                        receipt.missing_file_count,
                        receipt.header_ready_count,
                        receipt.sample_ready_count,
                        receipt.receipt_status IN (
                            'waiting_for_private_exports',
                            'private_exports_ready_for_guarded_import_review',
                            'blocked_private_export_preflight_failed'
                        ) AS slot_specific_status_known,
                        receipt.receipt_status = 'private_exports_ready_for_guarded_import_review' AS supplied_file,
                        receipt.receipt_status = 'private_exports_ready_for_guarded_import_review' AS header_ready,
                        receipt.receipt_status = 'private_exports_ready_for_guarded_import_review' AS sample_ready,
                        receipt.can_proceed_to_guarded_import_review,
                        receipt.odoo_pair_preflight_status,
                        receipt.odoo_pair_preflight_ready,
                        CASE
                            WHEN receipt.next_action_code = 'export_canonical_pair'
                            THEN 'export_private_file'
                            WHEN receipt.next_action_code = 'run_private_preflight'
                            THEN 'run_private_preflight'
                            WHEN receipt.next_action_code = 'review_private_export_errors'
                            THEN 'review_private_export_errors'
                            WHEN receipt.next_action_code = 'review_odoo_pair_preflight_errors'
                            THEN 'review_odoo_pair_preflight_errors'
                            WHEN receipt.can_proceed_to_guarded_import_review
                                 AND NOT receipt.odoo_pair_preflight_ready
                            THEN 'run_odoo_pair_preflight'
                            WHEN receipt.can_proceed_to_guarded_import_review
                                 AND receipt.odoo_pair_preflight_ready
                                 AND receipt.next_action_code = 'run_guarded_pair_import'
                            THEN 'run_guarded_pair_import'
                            WHEN receipt.receipt_status = 'waiting_for_complete_private_export_pair'
                            THEN 'complete_private_export_pair'
                            ELSE 'review_private_export_errors'
                        END AS line_next_action_code,
                        CASE
                            WHEN receipt.next_action_code = 'export_canonical_pair'
                            THEN 'Export this private CSV outside git using the expected filename pattern, then run the private preflight with the closed period.'
                            WHEN receipt.next_action_code = 'run_private_preflight'
                            THEN 'Run the private export preflight receipt outside git before Odoo pair preflight.'
                            WHEN receipt.next_action_code = 'review_private_export_errors'
                            THEN 'Review private preflight errors and regenerate the private TB/GL export pair.'
                            WHEN receipt.next_action_code = 'review_odoo_pair_preflight_errors'
                            THEN 'Review Odoo pair preflight errors, fix the private export pair, and rerun pair preflight.'
                            WHEN receipt.can_proceed_to_guarded_import_review
                                 AND NOT receipt.odoo_pair_preflight_ready
                            THEN 'Run Odoo TB/GL pair preflight from the private export receipt.'
                            WHEN receipt.can_proceed_to_guarded_import_review
                                 AND receipt.odoo_pair_preflight_ready
                                 AND receipt.next_action_code = 'run_guarded_pair_import'
                            THEN 'Open guarded TB/GL pair import review; it creates draft external review batches only.'
                            WHEN receipt.receipt_status = 'waiting_for_complete_private_export_pair'
                            THEN 'Complete the missing private export file, then rerun the private preflight.'
                            ELSE 'Review the private export receipt status before continuing.'
                        END AS line_next_action_message
                    FROM l10n_am_external_private_export_receipt receipt
                    JOIN l10n_am_external_source_profile profile
                        ON profile.id = receipt.profile_id
                    LEFT JOIN l10n_am_external_canonical_export_request request
                        ON request.id = receipt.canonical_export_request_id
                    JOIN slots slot ON true
                    WHERE receipt.active
                      AND receipt.import_mode = 'both'
                )
                SELECT
                    *,
                    can_proceed_to_guarded_import_review AS safe_to_open_pair_preflight,
                    (
                        can_proceed_to_guarded_import_review
                        AND odoo_pair_preflight_ready
                        AND receipt_next_action_code = 'run_guarded_pair_import'
                    ) AS safe_to_open_pair_import,
                    false AS reads_private_files,
                    false AS stores_full_private_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_file_hashes,
                    false AS stores_source_rows,
                    false AS stores_row_values,
                    false AS stores_numeric_totals,
                    false AS stores_partner_names,
                    false AS creates_import_runs,
                    false AS creates_import_batches,
                    false AS creates_import_lines,
                    false AS can_import_now,
                    false AS can_clear_freshness_gate,
                    false AS can_publish_reports,
                    false AS can_post_journals,
                    false AS automatic_fetch_enabled
                FROM lines
            )
        """)

    def action_open_receipt(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": self.receipt_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_canonical_export_request(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Canonical Export Request"),
            "res_model": "l10n_am.external.canonical.export.request",
            "res_id": self.canonical_export_request_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_source_profile(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_pair_readiness(self):
        self.ensure_one()
        pair_line = self.env["l10n_am.external.daily.import.pair.line"].search([
            ("profile_id", "=", self.profile_id.id),
        ], limit=1)
        if not pair_line:
            raise UserError(_("No daily TB/GL pair readiness row is available for this file request."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Daily TB/GL Pair Readiness"),
            "res_model": "l10n_am.external.daily.import.pair.line",
            "res_id": pair_line.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_pair_preflight_wizard(self):
        self.ensure_one()
        if not self.safe_to_open_pair_preflight:
            raise UserError(_(
                "This private export file request is not ready for Odoo TB/GL pair preflight yet: %(message)s",
                message=self.line_next_action_message or _("review the file request status"),
            ))
        return self.receipt_id.action_open_pair_preflight_wizard()

    def action_open_pair_import_wizard(self):
        self.ensure_one()
        if not self.safe_to_open_pair_import:
            raise UserError(_(
                "This private export file request is not ready for guarded TB/GL pair import review yet: %(message)s",
                message=self.line_next_action_message or _("review the file request status"),
            ))
        return self.receipt_id.action_open_pair_import_wizard()


class ArmeniaExternalPrivateExportHandoffLine(models.Model):
    _name = "l10n_am.external.private.export.handoff.line"
    _description = "Armenia External Private Export Handoff Line"
    _auto = False
    _order = "dataset_owner, profile_id, id"

    receipt_id = fields.Many2one("l10n_am.external.private.export.receipt", readonly=True)
    canonical_export_request_id = fields.Many2one("l10n_am.external.canonical.export.request", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    pair_line_id = fields.Many2one("l10n_am.external.daily.import.pair.line", readonly=True)
    dataset_owner = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    receipt_status = fields.Char(readonly=True)
    receipt_next_action_code = fields.Char(readonly=True)
    receipt_next_action = fields.Text(readonly=True)
    recommended_period_label = fields.Char(readonly=True)
    recommended_period_start = fields.Date(readonly=True)
    recommended_period_end = fields.Date(readonly=True)
    trial_balance_recommended_file_name = fields.Char(readonly=True)
    general_ledger_recommended_file_name = fields.Char(readonly=True)
    public_receipt_bridge_path = fields.Char(readonly=True)
    public_receipt_validation_path = fields.Char(readonly=True)
    public_receipt_validation_command_template = fields.Text(readonly=True)
    public_receipt_bridge_status = fields.Char(readonly=True)
    public_receipt_validation_route_status = fields.Char(readonly=True)
    public_receipt_route_next_action = fields.Text(readonly=True)
    public_validation_import_status = fields.Char(readonly=True)
    public_validation_status_code = fields.Char(readonly=True)
    public_validation_filled_field_count = fields.Integer(readonly=True)
    public_validation_missing_value_count = fields.Integer(readonly=True)
    public_validation_unsafe_key_count = fields.Integer(readonly=True)
    public_validation_ready_bundle_count = fields.Integer(readonly=True)
    public_validation_clearable_gate_count = fields.Integer(readonly=True)
    public_validation_production_ready = fields.Boolean(readonly=True)
    public_validation_next_action = fields.Text(readonly=True)
    pair_next_action_code = fields.Char(readonly=True)
    pair_next_action_message = fields.Char(readonly=True)
    freshness_status = fields.Char(readonly=True)
    reporting_readiness_status = fields.Char(readonly=True)
    reporting_ready = fields.Boolean(readonly=True)
    required_file_count = fields.Integer(readonly=True)
    supplied_file_count = fields.Integer(readonly=True)
    missing_file_count = fields.Integer(readonly=True)
    header_ready_count = fields.Integer(readonly=True)
    sample_ready_count = fields.Integer(readonly=True)
    private_evidence_directory_status = fields.Char(readonly=True)
    private_evidence_directory_next_action_code = fields.Char(readonly=True)
    private_evidence_directory_exists = fields.Boolean(readonly=True)
    private_evidence_directory_is_directory = fields.Boolean(readonly=True)
    private_evidence_directory_gitignored = fields.Boolean(readonly=True)
    private_evidence_directory_file_count = fields.Integer(readonly=True)
    canonical_trial_balance_candidate_count = fields.Integer(readonly=True)
    canonical_general_ledger_candidate_count = fields.Integer(readonly=True)
    canonical_pair_candidate_ready = fields.Boolean(readonly=True)
    private_file_request_count = fields.Integer(readonly=True)
    pending_file_request_count = fields.Integer(readonly=True)
    ready_file_request_count = fields.Integer(readonly=True)
    pair_contracts_ready = fields.Boolean(readonly=True)
    pair_manual_upload_ready = fields.Boolean(readonly=True)
    private_export_pair_ready = fields.Boolean(readonly=True)
    odoo_pair_preflight_ready = fields.Boolean(readonly=True)
    review_batch_count = fields.Integer(readonly=True)
    safe_to_open_pair_preflight = fields.Boolean(readonly=True)
    safe_to_open_pair_import = fields.Boolean(readonly=True)
    reads_private_files = fields.Boolean(readonly=True)
    stores_full_private_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_file_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_row_values = fields.Boolean(readonly=True)
    stores_numeric_totals = fields.Boolean(readonly=True)
    stores_partner_names = fields.Boolean(readonly=True)
    creates_import_runs = fields.Boolean(readonly=True)
    creates_import_batches = fields.Boolean(readonly=True)
    creates_import_lines = fields.Boolean(readonly=True)
    can_import_now = fields.Boolean(readonly=True)
    can_clear_freshness_gate = fields.Boolean(readonly=True)
    can_publish_reports = fields.Boolean(readonly=True)
    can_post_journals = fields.Boolean(readonly=True)
    automatic_fetch_enabled = fields.Boolean(readonly=True)
    network_fetch_attempted = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    unsafe_handoff = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_private_export_handoff_line AS (
                SELECT
                    receipt.id,
                    receipt.id AS receipt_id,
                    receipt.canonical_export_request_id,
                    receipt.profile_id,
                    pair_line.id AS pair_line_id,
                    receipt.dataset_owner,
                    receipt.source_family,
                    receipt.import_mode,
                    receipt.receipt_status::varchar,
                    receipt.next_action_code::varchar AS receipt_next_action_code,
                    receipt.next_action AS receipt_next_action,
                    receipt.recommended_period_label,
                    receipt.recommended_period_start,
                    receipt.recommended_period_end,
                    receipt.trial_balance_recommended_file_name,
                    receipt.general_ledger_recommended_file_name,
                    receipt.public_receipt_bridge_path,
                    receipt.public_receipt_validation_path,
                    receipt.public_receipt_validation_command_template,
                    receipt.public_receipt_bridge_status::varchar,
                    receipt.public_receipt_validation_route_status::varchar,
                    receipt.public_receipt_route_next_action,
                    receipt.public_validation_import_status::varchar,
                    receipt.public_validation_status_code,
                    receipt.public_validation_filled_field_count,
                    receipt.public_validation_missing_value_count,
                    receipt.public_validation_unsafe_key_count,
                    receipt.public_validation_ready_bundle_count,
                    receipt.public_validation_clearable_gate_count,
                    receipt.public_validation_production_ready,
                    receipt.public_validation_next_action,
                    coalesce(pair_line.pair_next_action_code, '')::varchar AS pair_next_action_code,
                    coalesce(pair_line.pair_next_action_message, '')::varchar AS pair_next_action_message,
                    coalesce(pair_line.freshness_status, '')::varchar AS freshness_status,
                    coalesce(pair_line.reporting_readiness_status, '')::varchar AS reporting_readiness_status,
                    coalesce(pair_line.reporting_ready, false) AS reporting_ready,
                    receipt.required_file_count,
                    receipt.supplied_file_count,
                    receipt.missing_file_count,
                    receipt.header_ready_count,
                    receipt.sample_ready_count,
                    receipt.private_evidence_directory_status::varchar,
                    receipt.private_evidence_directory_next_action_code::varchar,
                    receipt.private_evidence_directory_exists,
                    receipt.private_evidence_directory_is_directory,
                    receipt.private_evidence_directory_gitignored,
                    receipt.private_evidence_directory_file_count,
                    receipt.canonical_trial_balance_candidate_count,
                    receipt.canonical_general_ledger_candidate_count,
                    receipt.canonical_pair_candidate_ready,
                    receipt.required_file_count AS private_file_request_count,
                    CASE
                        WHEN receipt.receipt_status IN (
                            'waiting_for_private_exports',
                            'waiting_for_complete_private_export_pair'
                        )
                        THEN receipt.missing_file_count
                        ELSE 0
                    END AS pending_file_request_count,
                    CASE
                        WHEN receipt.receipt_status = 'private_exports_ready_for_guarded_import_review'
                        THEN receipt.required_file_count
                        ELSE 0
                    END AS ready_file_request_count,
                    coalesce(pair_line.pair_contracts_ready, false) AS pair_contracts_ready,
                    coalesce(pair_line.pair_manual_upload_ready, false) AS pair_manual_upload_ready,
                    receipt.can_proceed_to_guarded_import_review AS private_export_pair_ready,
                    receipt.odoo_pair_preflight_ready,
                    coalesce(batch_counts.review_batch_count, 0)::integer AS review_batch_count,
                    coalesce(pair_line.safe_to_open_pair_preflight, false) AS safe_to_open_pair_preflight,
                    coalesce(pair_line.safe_to_open_pair_import, false) AS safe_to_open_pair_import,
                    receipt.reads_private_files,
                    receipt.stores_full_private_paths,
                    receipt.stores_private_file_names,
                    receipt.stores_private_file_hashes,
                    receipt.stores_source_rows,
                    receipt.stores_row_values,
                    receipt.stores_numeric_totals,
                    receipt.stores_partner_names,
                    false AS creates_import_runs,
                    false AS creates_import_batches,
                    false AS creates_import_lines,
                    receipt.can_import_now,
                    receipt.can_clear_freshness_gate,
                    receipt.can_publish_reports,
                    receipt.can_post_journals,
                    coalesce(pair_line.automatic_fetch_enabled, false) AS automatic_fetch_enabled,
                    coalesce(pair_line.network_fetch_attempted, false) AS network_fetch_attempted,
                    coalesce(pair_line.stores_credentials, false) AS stores_credentials,
                    coalesce(pair_line.creates_odoo_accounting_records, false) AS creates_odoo_accounting_records,
                    (
                        receipt.stores_full_private_paths
                        or receipt.stores_source_rows
                        or receipt.stores_row_values
                        or receipt.stores_numeric_totals
                        or receipt.stores_partner_names
                        or receipt.can_import_now
                        or receipt.can_clear_freshness_gate
                        or receipt.can_publish_reports
                        or receipt.can_post_journals
                        or coalesce(pair_line.automatic_fetch_enabled, false)
                        or coalesce(pair_line.network_fetch_attempted, false)
                        or coalesce(pair_line.stores_credentials, false)
                        or coalesce(pair_line.creates_odoo_accounting_records, false)
                        or coalesce(pair_line.posts_journals, false)
                        or coalesce(pair_line.clears_external_freshness_gate, false)
                    ) AS unsafe_handoff
                FROM l10n_am_external_private_export_receipt receipt
                LEFT JOIN LATERAL (
                    SELECT count(*)::integer AS review_batch_count
                    FROM l10n_am_external_import_batch batch
                    WHERE batch.private_export_receipt_id = receipt.id
                ) batch_counts ON true
                LEFT JOIN l10n_am_external_daily_import_pair_line pair_line
                    ON pair_line.profile_id = receipt.profile_id
                WHERE receipt.active
            )
        """)

    def action_open_receipt(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": self.receipt_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_private_export_request_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export File Requests"),
            "res_model": "l10n_am.external.private.export.request.line",
            "view_mode": "list,form",
            "domain": [("receipt_id", "=", self.receipt_id.id)],
            "target": "current",
        }

    def action_open_pair_readiness(self):
        self.ensure_one()
        if not self.pair_line_id:
            raise UserError(_("No paired TB/GL readiness row is linked to this private export handoff."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Daily TB/GL Pair Readiness"),
            "res_model": "l10n_am.external.daily.import.pair.line",
            "res_id": self.pair_line_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaExternalAdapterContract(models.Model):
    _name = "l10n_am.external.adapter.contract"
    _description = "Armenia External Finance Adapter Contract"
    _order = "source_family, import_kind, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
    )
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
    )
    contract_status = fields.Selection(
        [
            ("manual_upload_ready", "Guarded manual upload ready"),
            ("connector_contract_required", "Connector contract required"),
            ("disabled", "Disabled"),
        ],
        required=True,
        default="manual_upload_ready",
    )
    delivery_method = fields.Selection(
        [
            ("manual_upload", "Manual upload"),
            ("shared_folder", "Shared folder"),
            ("sftp", "SFTP"),
            ("api", "API"),
            ("email", "Email"),
        ],
        required=True,
        default="manual_upload",
    )
    file_format = fields.Selection(
        [
            ("csv", "CSV"),
            ("xlsx", "Excel"),
            ("xml", "XML"),
            ("json", "JSON"),
            ("api", "API response"),
        ],
        required=True,
        default="csv",
    )
    import_wizard_model = fields.Char(required=True)
    required_header_count = fields.Integer(required=True)
    supports_daily_import = fields.Boolean(default=True, readonly=True)
    supports_manual_upload = fields.Boolean(default=True, readonly=True)
    automatic_fetch_enabled = fields.Boolean(readonly=True)
    network_fetch_attempted = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    clears_external_freshness_gate = fields.Boolean(readonly=True)
    safety_message = fields.Text(readonly=True)
    next_action = fields.Text(readonly=True)

    _source_family_import_kind_unique = models.Constraint(
        "UNIQUE(source_family, import_kind)",
        "Each external source family can only have one adapter contract per import kind.",
    )

    @api.constrains(
        "automatic_fetch_enabled",
        "network_fetch_attempted",
        "stores_credentials",
        "creates_odoo_accounting_records",
        "posts_journals",
        "clears_external_freshness_gate",
    )
    def _check_adapter_contract_safety(self):
        for contract in self:
            if (
                contract.automatic_fetch_enabled
                or contract.network_fetch_attempted
                or contract.stores_credentials
                or contract.creates_odoo_accounting_records
                or contract.posts_journals
                or contract.clears_external_freshness_gate
            ):
                raise ValidationError(_(
                    "External adapter contracts are guarded manual-upload contracts only. "
                    "They cannot enable automatic fetch, store credentials, create Odoo "
                    "accounting records, post journals, or clear freshness gates."
                ))

    @api.constrains("required_header_count")
    def _check_required_header_count(self):
        for contract in self:
            if contract.required_header_count <= 0:
                raise ValidationError(_("Adapter contracts must declare at least one required header."))


class ArmeniaExternalSourceIntake(models.Model):
    _name = "l10n_am.external.source.intake"
    _description = "Armenia External Finance Source Intake"
    _order = "readiness_status, source_family, name"

    name = fields.Char(required=True, default=lambda self: _("External finance source intake"))
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True, copy=False)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
        default="armenian_software",
    )
    vendor_name = fields.Char()
    software_name = fields.Char()
    software_version = fields.Char()
    operator_role = fields.Char()
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
        default="trial_balance",
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        required=True,
        default="daily",
    )
    freshness_tolerance_days = fields.Integer(default=1)
    delivery_method = fields.Selection(
        [
            ("manual_upload", "Manual upload"),
            ("shared_folder", "Shared folder"),
            ("sftp", "SFTP"),
            ("api", "API"),
            ("email", "Email"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    file_format = fields.Selection(
        [
            ("csv", "CSV"),
            ("xlsx", "Excel"),
            ("xml", "XML"),
            ("json", "JSON"),
            ("api", "API response"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    encoding = fields.Char(default="utf-8")
    delimiter = fields.Char()
    date_format = fields.Char()
    language = fields.Selection(
        [
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
            ("mixed", "Mixed"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    has_sample_file = fields.Boolean()
    sample_file_name = fields.Char()
    sample_file_checksum = fields.Char()
    header_row_status = fields.Selection(
        [
            ("yes", "Yes"),
            ("no", "No"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    account_code_sample = fields.Char()
    account_code_pattern = fields.Char()
    currency_source = fields.Selection(
        [
            ("single_company_currency", "Single company currency"),
            ("per_row", "Per row"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    chart_alignment_status = fields.Selection(
        [
            ("unknown", "Unknown"),
            ("needs_mapping", "Needs mapping"),
            ("odoo_equivalent", "Odoo equivalent"),
            ("synthetic_reporting", "Synthetic reporting"),
        ],
        required=True,
        default="unknown",
    )
    trial_balance_headers = fields.Text()
    general_ledger_headers = fields.Text()
    approval_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("answers_collected", "Answers collected"),
            ("owner_approved", "Owner approved"),
            ("blocked", "Blocked"),
        ],
        required=True,
        default="draft",
    )
    readiness_status = fields.Selection(
        [
            ("profile_created", "Profile created"),
            ("ready_for_profile", "Ready for profile"),
            ("needs_owner_review", "Needs owner review"),
            ("missing_answers", "Missing answers"),
            ("blocked_by_owner", "Blocked by owner"),
        ],
        compute="_compute_readiness",
        store=True,
        readonly=True,
    )
    missing_answer_count = fields.Integer(compute="_compute_readiness", store=True, readonly=True)
    missing_answer_summary = fields.Text(compute="_compute_readiness", store=True, readonly=True)
    profile_creation_allowed = fields.Boolean(compute="_compute_readiness", store=True, readonly=True)
    notes = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(SOURCE_INTAKE_OWNER_APPROVAL_CONTEXT_KEY):
            for vals in vals_list:
                if vals.get("approval_status") == "owner_approved":
                    raise UserError(_("Use the owner approval wizard to approve a source intake."))
        return super().create(vals_list)

    def write(self, vals):
        if (
            vals.get("approval_status") == "owner_approved"
            and not self.env.context.get(SOURCE_INTAKE_OWNER_APPROVAL_CONTEXT_KEY)
        ):
            raise UserError(_("Use the owner approval wizard to approve a source intake."))
        return super().write(vals)

    @api.depends(
        "profile_id",
        "software_name",
        "import_mode",
        "expected_import_frequency",
        "freshness_tolerance_days",
        "delivery_method",
        "file_format",
        "delimiter",
        "language",
        "has_sample_file",
        "header_row_status",
        "account_code_sample",
        "currency_source",
        "chart_alignment_status",
        "trial_balance_headers",
        "general_ledger_headers",
        "approval_status",
    )
    def _compute_readiness(self):
        for intake in self:
            missing = []
            if not intake.software_name:
                missing.append(_("software name"))
            if intake.delivery_method == "unknown":
                missing.append(_("delivery method"))
            if intake.file_format == "unknown":
                missing.append(_("file format"))
            if intake.file_format == "csv" and not intake.delimiter:
                missing.append(_("CSV delimiter"))
            if intake.language == "unknown":
                missing.append(_("export language"))
            if not intake.has_sample_file:
                missing.append(_("sample export file"))
            if intake.header_row_status == "unknown":
                missing.append(_("header-row answer"))
            if not intake.account_code_sample:
                missing.append(_("sample account code"))
            if intake.currency_source == "unknown":
                missing.append(_("currency source"))
            if intake.chart_alignment_status == "unknown":
                missing.append(_("chart alignment answer"))
            if intake.import_mode in ("trial_balance", "both") and not intake.trial_balance_headers:
                missing.append(_("trial-balance headers"))
            if intake.import_mode in ("general_ledger", "both") and not intake.general_ledger_headers:
                missing.append(_("general-ledger headers"))
            if intake.expected_import_frequency != "on_demand" and intake.freshness_tolerance_days < 0:
                missing.append(_("non-negative freshness tolerance"))

            intake.missing_answer_count = len(missing)
            intake.missing_answer_summary = ", ".join(str(item) for item in missing)
            if intake.profile_id:
                intake.readiness_status = "profile_created"
            elif intake.approval_status == "blocked":
                intake.readiness_status = "blocked_by_owner"
            elif missing:
                intake.readiness_status = "missing_answers"
            elif intake.approval_status == "owner_approved":
                intake.readiness_status = "ready_for_profile"
            else:
                intake.readiness_status = "needs_owner_review"
            intake.profile_creation_allowed = intake.readiness_status == "ready_for_profile"

    @api.constrains("freshness_tolerance_days")
    def _check_freshness_tolerance_days(self):
        for intake in self:
            if intake.freshness_tolerance_days < 0:
                raise ValidationError(_("Freshness tolerance days cannot be negative."))

    def action_create_source_profile(self):
        self.ensure_one()
        if not self.profile_creation_allowed:
            raise UserError(_("Source profile creation requires all required answers and owner approval."))
        profile = self.env["l10n_am.external.source.profile"].create({
            "name": self.software_name or self.name,
            "company_id": self.company_id.id,
            "source_family": self.source_family,
            "import_mode": self.import_mode,
            "source_of_record_role": "primary_external",
            "expected_import_frequency": self.expected_import_frequency,
            "freshness_tolerance_days": self.freshness_tolerance_days,
            "allow_odoo_journal_posting": False,
            "notes": "\n".join(filter(None, [
                _("Created from source intake: %(name)s", name=self.display_name),
                _("Vendor: %(vendor)s", vendor=self.vendor_name or ""),
                _("Software version: %(version)s", version=self.software_version or ""),
                _("Delivery method: %(method)s", method=self.delivery_method),
                _("File format: %(format)s", format=self.file_format),
                _("Sample file: %(file)s", file=self.sample_file_name or ""),
                self.notes or "",
            ])),
        })
        self.profile_id = profile.id
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": profile.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_owner_approval_wizard(self):
        self.ensure_one()
        if self.profile_id:
            raise UserError(_("This intake already has a source profile."))
        if self.missing_answer_count:
            raise UserError(_("Owner approval requires all required source answers first."))
        if self.approval_status == "blocked":
            raise UserError(_("Blocked source intakes cannot be owner-approved."))
        if self.approval_status == "owner_approved":
            raise UserError(_("This source intake is already owner-approved."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Approve Source Intake"),
            "res_model": "l10n_am.external.source.intake.approval.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_intake_id": self.id,
            },
        }

    def _approve_from_wizard(self, reviewer_name, decision_notes=None):
        self.ensure_one()
        if self.profile_id:
            raise UserError(_("This intake already has a source profile."))
        if self.missing_answer_count:
            raise UserError(_("Owner approval requires all required source answers first."))
        if self.approval_status == "blocked":
            raise UserError(_("Blocked source intakes cannot be owner-approved."))
        if self.approval_status == "owner_approved":
            return True
        approval_note = _("Owner-approved source intake by %(reviewer)s.", reviewer=reviewer_name)
        if decision_notes:
            approval_note = "%s\n%s" % (approval_note, decision_notes)
        notes = "\n".join(filter(None, [self.notes or "", approval_note]))
        self.with_context(**{SOURCE_INTAKE_OWNER_APPROVAL_CONTEXT_KEY: True}).write({
            "approval_status": "owner_approved",
            "notes": notes,
        })
        return True

    def action_open_source_profile(self):
        self.ensure_one()
        if not self.profile_id:
            raise UserError(_("No source profile has been created from this intake yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaExternalSourceIntakeProof(models.Model):
    _name = "l10n_am.external.source.intake.proof"
    _description = "Armenia External Finance Source Intake Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("External source intake proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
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
    answer_templates_used = fields.Integer(readonly=True)
    temporary_intakes_created = fields.Integer(readonly=True)
    owner_approved_intakes = fields.Integer(readonly=True)
    ready_for_profile_intakes = fields.Integer(readonly=True)
    profile_created_intakes = fields.Integer(readonly=True)
    missing_answer_intakes = fields.Integer(readonly=True)
    temporary_profiles_created = fields.Integer(readonly=True)
    profiles_with_column_maps = fields.Integer(readonly=True)
    column_maps_created = fields.Integer(readonly=True)
    trial_balance_column_maps_created = fields.Integer(readonly=True)
    general_ledger_column_maps_created = fields.Integer(readonly=True)
    unsafe_profiles = fields.Integer(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    source_profile_count_delta = fields.Integer(readonly=True)
    source_intake_count_delta = fields.Integer(readonly=True)
    column_map_count_delta = fields.Integer(readonly=True)
    account_map_count_delta = fields.Integer(readonly=True)
    import_run_count_delta = fields.Integer(readonly=True)
    import_batch_count_delta = fields.Integer(readonly=True)
    import_line_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    @api.model
    def action_run_source_intake_proof(self):
        proof = self.sudo().create({
            "name": _("External source intake proof %(date)s", date=fields.Datetime.now()),
            "run_at": fields.Datetime.now(),
            "company_id": self.env.company.id,
        })
        try:
            proof._execute_source_intake_proof()
        except Exception as exc:
            proof.write({
                "state": "failed",
                "result_message": _("Source intake proof failed: %(error)s", error=str(exc)),
            })
            raise
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Intake Proof"),
            "res_model": proof._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_run_again(self):
        return self.env[self._name].action_run_source_intake_proof()

    def _execute_source_intake_proof(self):
        self.ensure_one()
        before = self._snapshot_counts()
        temp_intakes = self.env["l10n_am.external.source.intake"].sudo().browse()
        temp_profiles = self.env["l10n_am.external.source.profile"].sudo().browse()
        templates_used = self.env["l10n_am.external.source.answer.template"].sudo().browse()

        try:
            for template_xml_id in (
                "l10n_am_external_finance.source_answer_template_armenian_software",
                "l10n_am_external_finance.source_answer_template_one_c",
                "l10n_am_external_finance.source_answer_template_uae",
                "l10n_am_external_finance.source_answer_template_generic",
            ):
                template = self.env.ref(template_xml_id)
                templates_used |= template
                wizard = self.env["l10n_am.external.source.answer.import.wizard"].sudo().create({
                    "template_id": template.id,
                    "answer_template_json": self._filled_template_payload(template),
                })
                action = wizard.action_create_source_intake()
                intake = self.env["l10n_am.external.source.intake"].sudo().browse(action["res_id"])
                temp_intakes |= intake
                self.env["l10n_am.external.source.intake.approval.wizard"].sudo().create({
                    "intake_id": intake.id,
                    "reviewer_name": "TEMP source intake proof",
                    "approval_phrase": SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
                    "safety_acknowledged": True,
                    "decision_notes": "Temporary proof approval. Must not be treated as real owner approval.",
                }).action_approve_source_intake()
                intake.action_create_source_profile()
                temp_profiles |= intake.profile_id
                intake.profile_id.action_prepare_column_mappings()

            self.env.flush_all()
            column_maps = self.env["l10n_am.external.column.map"].sudo().search([
                ("profile_id", "in", temp_profiles.ids),
            ])
            write_values = {
                "answer_templates_used": len(templates_used),
                "temporary_intakes_created": len(temp_intakes),
                "owner_approved_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.approval_status == "owner_approved")
                ),
                "ready_for_profile_intakes": len(
                    temp_intakes.filtered(
                        lambda intake: intake.approval_status == "owner_approved"
                        and not intake.missing_answer_count
                    )
                ),
                "profile_created_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.readiness_status == "profile_created")
                ),
                "missing_answer_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.missing_answer_count)
                ),
                "temporary_profiles_created": len(temp_profiles),
                "profiles_with_column_maps": len(
                    temp_profiles.filtered(lambda profile: bool(profile.column_mapping_ids))
                ),
                "column_maps_created": len(column_maps),
                "trial_balance_column_maps_created": len(
                    column_maps.filtered(lambda mapping: mapping.import_kind == "trial_balance")
                ),
                "general_ledger_column_maps_created": len(
                    column_maps.filtered(lambda mapping: mapping.import_kind == "general_ledger")
                ),
                "unsafe_profiles": len(
                    temp_profiles.filtered(lambda profile: profile.allow_odoo_journal_posting)
                ),
            }
        finally:
            temp_intakes.unlink()
            temp_profiles.unlink()

        after = self._snapshot_counts()
        cleanup_deltas = {
            "source_profile_count_delta": after["source_profiles"] - before["source_profiles"],
            "source_intake_count_delta": after["source_intakes"] - before["source_intakes"],
            "column_map_count_delta": after["column_maps"] - before["column_maps"],
            "account_map_count_delta": after["account_maps"] - before["account_maps"],
            "import_run_count_delta": after["import_runs"] - before["import_runs"],
            "import_batch_count_delta": after["import_batches"] - before["import_batches"],
            "import_line_count_delta": after["import_lines"] - before["import_lines"],
            "account_move_count_delta": after["account_moves"] - before["account_moves"],
            "account_move_line_count_delta": after["account_move_lines"] - before["account_move_lines"],
        }
        cleanup_confirmed = all(delta == 0 for delta in cleanup_deltas.values())
        proof_ok = (
            cleanup_confirmed
            and write_values["answer_templates_used"] >= 4
            and write_values["temporary_intakes_created"] >= 4
            and write_values["owner_approved_intakes"] >= 4
            and write_values["profile_created_intakes"] >= 4
            and write_values["missing_answer_intakes"] == 0
            and write_values["temporary_profiles_created"] >= 4
            and write_values["profiles_with_column_maps"] >= 4
            and write_values["column_maps_created"] >= 200
            and write_values["trial_balance_column_maps_created"] >= 80
            and write_values["general_ledger_column_maps_created"] >= 100
            and write_values["unsafe_profiles"] == 0
        )
        self.write({
            **write_values,
            **cleanup_deltas,
            "cleanup_confirmed": cleanup_confirmed,
            "journal_posting_attempted": False,
            "state": "passed" if proof_ok else "failed",
            "result_message": _(
                "Source intake proof %(state)s. Temporary intakes, profiles, and column maps were deleted: %(cleanup)s.",
                state="passed" if proof_ok else "failed",
                cleanup=cleanup_confirmed,
            ),
        })
        if not proof_ok:
            raise UserError(_("External source intake proof failed. Open the proof record for counters."))
        return True

    def _snapshot_counts(self):
        return {
            "source_profiles": self.env["l10n_am.external.source.profile"].sudo().search_count([]),
            "source_intakes": self.env["l10n_am.external.source.intake"].sudo().search_count([]),
            "column_maps": self.env["l10n_am.external.column.map"].sudo().search_count([]),
            "account_maps": self.env["l10n_am.external.account.map"].sudo().search_count([]),
            "import_runs": self.env["l10n_am.external.import.run"].sudo().search_count([]),
            "import_batches": self.env["l10n_am.external.import.batch"].sudo().search_count([]),
            "import_lines": self.env["l10n_am.external.import.line"].sudo().search_count([]),
            "account_moves": self.env["account.move"].sudo().search_count([]),
            "account_move_lines": self.env["account.move.line"].sudo().search_count([]),
        }

    def _filled_template_payload(self, template):
        payload = json.loads(template.template_json)
        answers = self._proof_answers(template.source_family)
        for row in payload.get("answers", []):
            row["answer"] = answers.get(row.get("question_key"))
        return json.dumps(payload, ensure_ascii=False)

    def _proof_answers(self, source_family):
        language = {
            "armenian_software": "hy",
            "one_c": "ru",
            "uae": "en",
            "generic": "mixed",
        }.get(source_family, "mixed")
        account_code = {
            "one_c": "01.01",
            "uae": "1000",
        }.get(source_family, "1110")
        tb_headers, gl_headers = self._proof_headers(source_family)
        answers = {
            "software_name": "TEMP intake proof %s" % source_family,
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "csv_delimiter": ",",
            "export_language": language,
            "sample_export_file": {
                "provided": True,
                "file_name": "temp_%s_export.csv" % source_family,
                "checksum": "temp-source-intake-proof-%s-%s" % (self.id, source_family),
            },
            "header_row_status": "yes",
            "account_code_sample": account_code,
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "trial_balance_headers": tb_headers,
            "general_ledger_headers": gl_headers,
            "freshness_tolerance_days": 1,
            "armenian_software_export_menu": "TEMP proof trial balance and general ledger export",
            "one_c_report_name": "TEMP proof оборотно-сальдовая ведомость and карточка счета",
            "uae_tax_currency_columns": "TEMP proof VAT code and company-currency columns only",
            "generic_workbook_sheet": "TEMP proof Trial Balance and General Ledger sheets",
        }
        return answers

    def _proof_headers(self, source_family):
        if source_family == "armenian_software":
            return (
                "հաշիվ, հաշվի անվանում, սկզբնական դեբետ, սկզբնական կրեդիտ, "
                "դեբետ, կրեդիտ, վերջնական դեբետ, վերջնական կրեդիտ",
                "ամսաթիվ, փաստաթուղթ, մատյան, գործընկեր, հաշիվ, հաշվի անվանում, "
                "նկարագրություն, դեբետ, կրեդիտ",
            )
        if source_family == "one_c":
            return (
                "Счет, Наименование счета, Сальдо начальное Дт, Сальдо начальное Кт, "
                "Оборот Дт, Оборот Кт, Сальдо конечное Дт, Сальдо конечное Кт",
                "Дата, Документ, Журнал, Контрагент, Счет, Наименование счета, "
                "Содержание, Дебет, Кредит",
            )
        if source_family == "uae":
            return (
                "Account Code, Account Name, Opening Dr, Opening Cr, Movement Dr, "
                "Movement Cr, Closing Dr, Closing Cr",
                "Posting Date, Voucher No, Journal, Party, GL Code, Account Name, "
                "Narration, Debit, Credit",
            )
        return (
            "Account Code, Account Name, Opening Debit, Opening Credit, Period Debit, "
            "Period Credit, Closing Debit, Closing Credit",
            "Date, Document, Journal, Partner, Account Code, Account Name, Label, Debit, Credit",
        )


class ArmeniaExternalColumnMap(models.Model):
    _name = "l10n_am.external.column.map"
    _description = "Armenia External Finance Column Mapping"
    _order = "profile_id, import_kind, normalized_field, source_header"
    _rec_name = "source_header"

    active = fields.Boolean(default=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
        default="trial_balance",
    )
    normalized_field = fields.Selection(COLUMN_FIELD_SELECTION, required=True)
    source_header = fields.Char(required=True)
    source_header_norm = fields.Char(compute="_compute_source_header_norm", store=True, index=True)
    required = fields.Boolean()
    notes = fields.Text()

    _column_header_unique = models.Constraint(
        "UNIQUE(profile_id, import_kind, normalized_field, source_header_norm)",
        "Each source header can only be mapped once per normalized field and import kind.",
    )

    @api.depends("source_header")
    def _compute_source_header_norm(self):
        for mapping in self:
            mapping.source_header_norm = _normalize_column_header(mapping.source_header)

    @api.constrains("source_header")
    def _check_source_header(self):
        for mapping in self:
            if not _normalize_column_header(mapping.source_header):
                raise ValidationError(_("Source header is required."))


class ArmeniaExternalAccountMap(models.Model):
    _name = "l10n_am.external.account.map"
    _description = "Armenia External Finance Account Mapping"
    _order = "profile_id, external_account_code"
    _rec_name = "external_account_code"

    active = fields.Boolean(default=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    external_account_code = fields.Char(required=True, index=True)
    external_account_code_norm = fields.Char(compute="_compute_external_account_code_norm", store=True, index=True)
    external_account_name = fields.Char()
    mapping_status = fields.Selection(
        [
            ("unmapped", "Unmapped"),
            ("mapped", "Mapped to Odoo account"),
            ("ignored", "Ignored for reporting"),
            ("synthetic", "Synthetic reporting account"),
        ],
        required=True,
        default="unmapped",
    )
    account_id = fields.Many2one("account.account")
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        required=True,
        default="unclassified",
    )
    statement_subsection = fields.Char()
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        required=True,
        default="not_applicable",
    )
    notes = fields.Text()

    _external_account_code_unique = models.Constraint(
        "UNIQUE(profile_id, external_account_code_norm)",
        "Each external account code can only be mapped once per source profile.",
    )

    @api.depends("external_account_code")
    def _compute_external_account_code_norm(self):
        for mapping in self:
            mapping.external_account_code_norm = _normalize_account_code(mapping.external_account_code)

    @api.constrains("external_account_code")
    def _check_external_account_code(self):
        for mapping in self:
            if not _normalize_account_code(mapping.external_account_code):
                raise ValidationError(_("External account code is required."))

    @api.constrains("mapping_status", "account_id")
    def _check_mapping_status(self):
        for mapping in self:
            if mapping.mapping_status == "mapped" and not mapping.account_id:
                raise ValidationError(_("Mapped external accounts must point to an Odoo account."))
            if mapping.mapping_status != "mapped" and mapping.account_id:
                raise ValidationError(_("Only mapped external accounts can point to an Odoo account."))


class ArmeniaExternalOpeningStatementCase(models.Model):
    _name = "l10n_am.external.opening.statement.case"
    _description = "Armenia External Finance Opening and Statement Case"
    _order = "sequence, key"
    _rec_name = "name"

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    key = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    case_family = fields.Selection(
        [
            ("opening_balance", "Opening balance"),
            ("current_period_activity", "Current-period activity"),
            ("statement_consumer", "Statement consumer"),
            ("analysis_ratio_trend", "Analysis, ratio, and trend"),
            ("dashboard", "Dashboard"),
        ],
        required=True,
    )
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        required=True,
    )
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        required=True,
    )
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        required=True,
        default="unclassified",
    )
    statement_subsection = fields.Char()
    target_model = fields.Char(required=True)
    proof_gate_name = fields.Char(required=True)
    opening_balance_policy = fields.Text(required=True)
    current_period_policy = fields.Text(required=True)
    statement_output_text = fields.Text(required=True)
    expected_consumer_text = fields.Text(required=True)
    target_model_text = fields.Text(required=True)
    safety_message = fields.Text(required=True)
    metadata_only = fields.Boolean(default=True, readonly=True)
    synthetic_only = fields.Boolean(default=True, readonly=True)
    review_only = fields.Boolean(default=True, readonly=True)
    uses_private_data = fields.Boolean(default=False, readonly=True)
    imports_files = fields.Boolean(default=False, readonly=True)
    stores_source_rows = fields.Boolean(default=False, readonly=True)
    stores_amounts_or_totals = fields.Boolean(default=False, readonly=True)
    creates_import_runs = fields.Boolean(default=False, readonly=True)
    confirms_batches = fields.Boolean(default=False, readonly=True)
    publishes_reports = fields.Boolean(default=False, readonly=True)
    creates_odoo_accounting_records = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    calls_external_services = fields.Boolean(default=False, readonly=True)
    calls_ai_models = fields.Boolean(default=False, readonly=True)
    clears_external_freshness_gate = fields.Boolean(default=False, readonly=True)
    clears_owner_gates = fields.Boolean(default=False, readonly=True)
    production_ready = fields.Boolean(default=False, readonly=True)

    _case_key_unique = models.Constraint(
        "UNIQUE(key)",
        "Each external opening/statement case key must be unique.",
    )

    @api.constrains(
        "key",
        "name",
        "target_model",
        "proof_gate_name",
        "opening_balance_policy",
        "current_period_policy",
        "statement_output_text",
        "expected_consumer_text",
        "target_model_text",
        "safety_message",
    )
    def _check_required_text(self):
        for case in self:
            required_values = [
                case.key,
                case.name,
                case.target_model,
                case.proof_gate_name,
                case.opening_balance_policy,
                case.current_period_policy,
                case.statement_output_text,
                case.expected_consumer_text,
                case.target_model_text,
                case.safety_message,
            ]
            if any(not str(value or "").strip() for value in required_values):
                raise ValidationError(_("Opening/statement cases require complete review metadata."))

    @api.constrains(
        "metadata_only",
        "synthetic_only",
        "review_only",
        "uses_private_data",
        "imports_files",
        "stores_source_rows",
        "stores_amounts_or_totals",
        "creates_import_runs",
        "confirms_batches",
        "publishes_reports",
        "creates_odoo_accounting_records",
        "posts_journals",
        "calls_external_services",
        "calls_ai_models",
        "clears_external_freshness_gate",
        "clears_owner_gates",
        "production_ready",
    )
    def _check_safety_flags(self):
        for case in self:
            unsafe_flags = [
                case.uses_private_data,
                case.imports_files,
                case.stores_source_rows,
                case.stores_amounts_or_totals,
                case.creates_import_runs,
                case.confirms_batches,
                case.publishes_reports,
                case.creates_odoo_accounting_records,
                case.posts_journals,
                case.calls_external_services,
                case.calls_ai_models,
                case.clears_external_freshness_gate,
                case.clears_owner_gates,
                case.production_ready,
            ]
            if not case.metadata_only or not case.synthetic_only or not case.review_only or any(unsafe_flags):
                raise ValidationError(_("Opening/statement cases must remain synthetic, review-only metadata."))


class ArmeniaExternalImportRun(models.Model):
    _name = "l10n_am.external.import.run"
    _description = "Armenia External Finance Import Run"
    _order = "started_at desc, id desc"

    name = fields.Char(required=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
    )
    run_type = fields.Selection(
        [
            ("manual_upload", "Manual upload"),
            ("scheduled_placeholder", "Scheduled placeholder"),
            ("api_placeholder", "API placeholder"),
        ],
        required=True,
        default="manual_upload",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("parsed", "Parsed"),
            ("failed", "Failed"),
        ],
        string="Run State",
        required=True,
        default="draft",
    )
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    started_at = fields.Datetime(required=True, default=fields.Datetime.now)
    finished_at = fields.Datetime(readonly=True)
    source_file_name = fields.Char()
    source_checksum = fields.Char(index=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True, ondelete="set null")
    batch_state = fields.Selection(related="batch_id.state", string="Batch State", readonly=True)
    validation_status = fields.Selection(related="batch_id.validation_status", readonly=True)
    mapping_coverage_status = fields.Selection(related="batch_id.mapping_coverage_status", readonly=True)
    classification_coverage_status = fields.Selection(related="batch_id.classification_coverage_status", readonly=True)
    gl_document_balance_status = fields.Selection(related="batch_id.gl_document_balance_status", readonly=True)
    row_count = fields.Integer(related="batch_id.row_count", readonly=True)
    currency_id = fields.Many2one(related="batch_id.currency_id", readonly=True)
    total_debit = fields.Monetary(related="batch_id.total_debit", currency_field="currency_id", readonly=True)
    total_credit = fields.Monetary(related="batch_id.total_credit", currency_field="currency_id", readonly=True)
    balance_difference = fields.Monetary(
        related="batch_id.balance_difference",
        currency_field="currency_id",
        readonly=True,
    )
    report_publication_status = fields.Selection(
        [
            ("pending", "Pending batch"),
            ("blocked", "Blocked"),
            ("published", "Published to reports"),
        ],
        compute="_compute_report_publication_status",
        store=True,
    )
    result_message = fields.Text(related="batch_id.validation_message", readonly=True)

    @api.depends("state", "batch_id", "batch_id.state")
    def _compute_report_publication_status(self):
        for run in self:
            if not run.batch_id:
                run.report_publication_status = "blocked" if run.state == "failed" else "pending"
            elif run.batch_id.state == "confirmed":
                run.report_publication_status = "published"
            else:
                run.report_publication_status = "blocked"

    def action_open_batch(self):
        self.ensure_one()
        if not self.batch_id:
            raise UserError(_("This import run does not have a parsed batch yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Import Batch"),
            "res_model": "l10n_am.external.import.batch",
            "res_id": self.batch_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaExternalImportBatch(models.Model):
    _name = "l10n_am.external.import.batch"
    _description = "Armenia External Finance Import Batch"
    _order = "import_date desc, id desc"

    name = fields.Char(required=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True, ondelete="restrict")
    run_id = fields.Many2one("l10n_am.external.import.run", readonly=True, ondelete="set null")
    private_export_receipt_id = fields.Many2one(
        "l10n_am.external.private.export.receipt",
        readonly=True,
        ondelete="set null",
    )
    pair_import_group_key = fields.Char(readonly=True, index=True)
    company_id = fields.Many2one(related="profile_id.company_id", store=True, readonly=True)
    import_date = fields.Date(required=True, default=fields.Date.context_today)
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("reviewed", "Reviewed"),
            ("confirmed", "Confirmed read-only"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="draft",
    )
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
        default="trial_balance",
    )
    source_file_name = fields.Char()
    source_checksum = fields.Char(index=True)
    row_count = fields.Integer(readonly=True)
    total_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    total_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    balance_difference = fields.Monetary(currency_field="currency_id", readonly=True)
    gl_document_count = fields.Integer(readonly=True)
    gl_unbalanced_document_count = fields.Integer(readonly=True)
    gl_document_balance_status = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("pending", "Pending"),
            ("complete", "Complete"),
            ("incomplete", "Incomplete"),
        ],
        required=True,
        default="not_applicable",
        readonly=True,
    )
    mapped_line_count = fields.Integer(readonly=True)
    unmapped_line_count = fields.Integer(readonly=True)
    ignored_line_count = fields.Integer(readonly=True)
    synthetic_line_count = fields.Integer(readonly=True)
    classified_line_count = fields.Integer(readonly=True)
    unclassified_line_count = fields.Integer(readonly=True)
    classification_coverage_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("complete", "Complete"),
            ("incomplete", "Incomplete"),
        ],
        required=True,
        default="pending",
        readonly=True,
    )
    mapping_coverage_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("complete", "Complete"),
            ("incomplete", "Incomplete"),
        ],
        required=True,
        default="pending",
        readonly=True,
    )
    review_queue_status = fields.Selection(
        [
            ("needs_validation", "Needs validation"),
            ("needs_account_mapping", "Needs account mapping"),
            ("needs_statement_classification", "Needs statement classification"),
            ("needs_gl_document_balance", "Needs GL document balance"),
            ("ready_for_review", "Ready for review"),
            ("ready_for_read_only_confirmation", "Ready for read-only confirmation"),
            ("blocked_by_posting_enabled", "Blocked by Odoo posting enabled"),
            ("confirmed_read_only", "Confirmed read-only"),
            ("rejected", "Rejected"),
        ],
        compute="_compute_review_queue",
        store=True,
        readonly=True,
    )
    review_next_action_code = fields.Selection(
        [
            ("recompute_validation", "Recompute validation"),
            ("prepare_account_mappings", "Prepare account mappings"),
            ("classify_statement_sections", "Classify statement sections"),
            ("fix_gl_document_groups", "Fix GL document groups"),
            ("mark_reviewed", "Mark reviewed"),
            ("disable_posting_before_confirmation", "Disable posting before confirmation"),
            ("confirm_read_only", "Confirm read-only"),
            ("none", "No action"),
        ],
        compute="_compute_review_queue",
        store=True,
        readonly=True,
    )
    review_next_action_message = fields.Char(compute="_compute_review_queue", store=True, readonly=True)
    ready_for_review_signoff = fields.Boolean(compute="_compute_review_queue", store=True, readonly=True)
    ready_for_read_only_confirmation = fields.Boolean(compute="_compute_review_queue", store=True, readonly=True)
    validation_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("balanced", "Balanced"),
            ("unbalanced", "Unbalanced"),
            ("error", "Error"),
        ],
        required=True,
        default="pending",
        readonly=True,
    )
    validation_basis = fields.Char(readonly=True)
    validation_message = fields.Text(readonly=True)
    currency_id = fields.Many2one("res.currency", required=True, default=lambda self: self.env.company.currency_id)
    line_ids = fields.One2many("l10n_am.external.import.line", "batch_id")

    _source_checksum_unique = models.Constraint(
        "UNIQUE(profile_id, period_start, period_end, source_checksum)",
        "This source file checksum was already imported for the same profile and period.",
    )

    @api.constrains("period_start", "period_end")
    def _check_period(self):
        for batch in self:
            if batch.period_start and batch.period_end and batch.period_start > batch.period_end:
                raise ValidationError(_("The period start must be on or before the period end."))

    @api.constrains("private_export_receipt_id", "profile_id")
    def _check_private_export_receipt_profile(self):
        for batch in self:
            receipt = batch.private_export_receipt_id
            if not receipt:
                continue
            if receipt.profile_id != batch.profile_id:
                raise ValidationError(_("Private export receipt review batches must use the receipt source profile."))
            if receipt.import_mode != "both":
                raise ValidationError(_("Private export receipt review batches require a paired TB/GL receipt."))

    def _get_amount_basis(self, line):
        self.ensure_one()
        if self.import_kind == "general_ledger":
            return line.period_debit or 0.0, line.period_credit or 0.0, "general_ledger"
        if line.period_debit or line.period_credit:
            return line.period_debit or 0.0, line.period_credit or 0.0, "period"
        return line.closing_debit or 0.0, line.closing_credit or 0.0, "closing"

    def _get_account_mappings_by_code(self, account_codes):
        self.ensure_one()
        normalized_codes = [_normalize_account_code(code) for code in account_codes]
        normalized_codes = [code for code in normalized_codes if code]
        if not normalized_codes:
            return {}

        mappings = self.env["l10n_am.external.account.map"].search([
            ("profile_id", "=", self.profile_id.id),
            ("external_account_code_norm", "in", list(set(normalized_codes))),
        ])
        return {mapping.external_account_code_norm: mapping for mapping in mappings}

    def _get_mapping_summary(self):
        self.ensure_one()
        summary = {
            "mapped": 0,
            "unmapped": 0,
            "ignored": 0,
            "synthetic": 0,
            "classified": 0,
            "unclassified": 0,
        }
        mappings_by_code = self._get_account_mappings_by_code(self.line_ids.mapped("account_code"))
        for line in self.line_ids:
            mapping = mappings_by_code.get(_normalize_account_code(line.account_code))
            status = mapping.mapping_status if mapping else "unmapped"
            summary[status] += 1
            if mapping and mapping.statement_section != "unclassified":
                summary["classified"] += 1
            else:
                summary["unclassified"] += 1
        return summary

    def _get_gl_document_summary(self):
        self.ensure_one()
        if self.import_kind != "general_ledger":
            return {
                "document_count": 0,
                "unbalanced_document_count": 0,
                "status": "not_applicable",
            }

        precision = self.currency_id.rounding or 0.01
        groups = {}
        for line in self.line_ids:
            key = (
                line.entry_ref or line.document_ref or "",
                line.document_ref or "",
                line.posting_date or False,
                line.partner_ref or "",
            )
            if key not in groups:
                groups[key] = {"debit": 0.0, "credit": 0.0}
            groups[key]["debit"] += line.period_debit or 0.0
            groups[key]["credit"] += line.period_credit or 0.0

        unbalanced_count = sum(
            1
            for amounts in groups.values()
            if not float_is_zero(amounts["debit"] - amounts["credit"], precision_rounding=precision)
        )
        if not groups:
            status = "pending"
        elif unbalanced_count:
            status = "incomplete"
        else:
            status = "complete"

        return {
            "document_count": len(groups),
            "unbalanced_document_count": unbalanced_count,
            "status": status,
        }

    @api.depends(
        "state",
        "validation_status",
        "mapping_coverage_status",
        "classification_coverage_status",
        "gl_document_balance_status",
        "import_kind",
        "profile_id.allow_odoo_journal_posting",
    )
    def _compute_review_queue(self):
        for batch in self:
            review_ready = (
                batch.validation_status == "balanced"
                and batch.mapping_coverage_status == "complete"
                and batch.classification_coverage_status == "complete"
                and (
                    batch.import_kind != "general_ledger"
                    or batch.gl_document_balance_status == "complete"
                )
            )
            confirm_ready = (
                review_ready
                and batch.state == "reviewed"
                and not batch.profile_id.allow_odoo_journal_posting
            )

            if batch.state == "rejected":
                status = "rejected"
                action = "none"
                message = _("This external import batch was rejected.")
            elif batch.state == "confirmed":
                status = "confirmed_read_only"
                action = "none"
                message = _("This external import batch is confirmed for read-only reporting.")
            elif batch.validation_status != "balanced":
                status = "needs_validation"
                action = "recompute_validation"
                message = _("Resolve balance, traceability, or parser validation before review.")
            elif batch.mapping_coverage_status != "complete":
                status = "needs_account_mapping"
                action = "prepare_account_mappings"
                message = _("Prepare or complete external account mappings before review.")
            elif batch.classification_coverage_status != "complete":
                status = "needs_statement_classification"
                action = "classify_statement_sections"
                message = _("Classify mapped external accounts into statement sections before review.")
            elif batch.import_kind == "general_ledger" and batch.gl_document_balance_status != "complete":
                status = "needs_gl_document_balance"
                action = "fix_gl_document_groups"
                message = _("Fix unbalanced general-ledger document groups before review.")
            elif batch.state == "reviewed" and batch.profile_id.allow_odoo_journal_posting:
                status = "blocked_by_posting_enabled"
                action = "disable_posting_before_confirmation"
                message = _("Disable Odoo journal posting on the source profile before read-only confirmation.")
            elif batch.state == "reviewed":
                status = "ready_for_read_only_confirmation"
                action = "confirm_read_only"
                message = _("Ready for read-only confirmation; this still does not post Odoo journal entries.")
            else:
                status = "ready_for_review"
                action = "mark_reviewed"
                message = _("Ready for reviewer signoff; confirmation remains a separate read-only step.")

            batch.review_queue_status = status
            batch.review_next_action_code = action
            batch.review_next_action_message = message
            batch.ready_for_review_signoff = review_ready and batch.state == "draft"
            batch.ready_for_read_only_confirmation = confirm_ready

    def action_recompute_validation(self):
        for batch in self:
            total_debit = total_credit = 0.0
            basis_seen = set()
            for line in batch.line_ids:
                debit, credit, basis = batch._get_amount_basis(line)
                total_debit += debit
                total_credit += credit
                basis_seen.add(basis)

            difference = total_debit - total_credit
            precision = batch.currency_id.rounding or 0.01
            if not batch.line_ids:
                status = "error"
                message = _("No import lines were parsed.")
            elif batch.import_kind == "general_ledger" and any(not line.posting_date or not line.document_ref for line in batch.line_ids):
                status = "error"
                missing_date_count = len(batch.line_ids.filtered(lambda line: not line.posting_date))
                missing_document_count = len(batch.line_ids.filtered(lambda line: not line.document_ref))
                message = _(
                    "General ledger imports require date and document traceability. Missing dates: %(dates)s. Missing document references: %(documents)s.",
                    dates=missing_date_count,
                    documents=missing_document_count,
                )
            elif float_is_zero(difference, precision_rounding=precision):
                status = "balanced"
                if batch.import_kind == "general_ledger":
                    message = _("The imported general ledger balances and has required traceability.")
                else:
                    message = _("The imported trial balance balances.")
            else:
                status = "unbalanced"
                if batch.import_kind == "general_ledger":
                    message = _("The imported general ledger does not balance. Review the source export or traceability.")
                else:
                    message = _("The imported trial balance does not balance. Review the source export or account mapping.")

            mapping_summary = batch._get_mapping_summary()
            if not batch.line_ids:
                mapping_coverage_status = "pending"
            elif mapping_summary["unmapped"]:
                mapping_coverage_status = "incomplete"
                message = _(
                    "%(message)s Mapping is incomplete: %(count)s imported line(s) are unmapped.",
                    message=message,
                    count=mapping_summary["unmapped"],
                )
            else:
                mapping_coverage_status = "complete"

            if not batch.line_ids:
                classification_coverage_status = "pending"
            elif mapping_summary["unclassified"]:
                classification_coverage_status = "incomplete"
                message = _(
                    "%(message)s Statement classification is incomplete: %(count)s imported line(s) are unclassified.",
                    message=message,
                    count=mapping_summary["unclassified"],
                )
            else:
                classification_coverage_status = "complete"

            gl_document_summary = batch._get_gl_document_summary()
            if batch.import_kind == "general_ledger" and gl_document_summary["unbalanced_document_count"]:
                status = "unbalanced"
                message = _(
                    "%(message)s GL document diagnostics found %(count)s unbalanced document group(s).",
                    message=message,
                    count=gl_document_summary["unbalanced_document_count"],
                )

            batch.write({
                "row_count": len(batch.line_ids),
                "total_debit": total_debit,
                "total_credit": total_credit,
                "balance_difference": difference,
                "gl_document_count": gl_document_summary["document_count"],
                "gl_unbalanced_document_count": gl_document_summary["unbalanced_document_count"],
                "gl_document_balance_status": gl_document_summary["status"],
                "mapped_line_count": mapping_summary["mapped"],
                "unmapped_line_count": mapping_summary["unmapped"],
                "ignored_line_count": mapping_summary["ignored"],
                "synthetic_line_count": mapping_summary["synthetic"],
                "classified_line_count": mapping_summary["classified"],
                "unclassified_line_count": mapping_summary["unclassified"],
                "classification_coverage_status": classification_coverage_status,
                "mapping_coverage_status": mapping_coverage_status,
                "validation_status": status,
                "validation_basis": ", ".join(sorted(basis_seen)) or False,
                "validation_message": message,
            })
        return True

    def action_prepare_account_mappings(self):
        self.ensure_one()
        mappings_by_code = self._get_account_mappings_by_code(self.line_ids.mapped("account_code"))
        created_codes = set()
        for line in self.line_ids:
            normalized_code = _normalize_account_code(line.account_code)
            if not normalized_code or normalized_code in mappings_by_code or normalized_code in created_codes:
                continue
            self.env["l10n_am.external.account.map"].create({
                "profile_id": self.profile_id.id,
                "external_account_code": line.account_code,
                "external_account_name": line.account_name,
                "mapping_status": "unmapped",
            })
            created_codes.add(normalized_code)

        self.action_recompute_validation()
        return {
            "type": "ir.actions.act_window",
            "name": _("External Account Mappings"),
            "res_model": "l10n_am.external.account.map",
            "view_mode": "list,form",
            "domain": [("profile_id", "=", self.profile_id.id)],
            "context": {"default_profile_id": self.profile_id.id},
            "target": "current",
        }

    def action_mark_reviewed(self):
        for batch in self:
            batch.action_recompute_validation()
            if batch.validation_status != "balanced":
                raise UserError(_("Only balanced external import batches can be marked as reviewed."))
            if batch.mapping_coverage_status != "complete":
                raise UserError(_("Only fully mapped external import batches can be marked as reviewed."))
            if batch.classification_coverage_status != "complete":
                raise UserError(_("Only fully classified external import batches can be marked as reviewed."))
            if batch.import_kind == "general_ledger" and batch.gl_document_balance_status != "complete":
                raise UserError(_("Only general-ledger batches with balanced document diagnostics can be marked as reviewed."))
            batch.state = "reviewed"
        return True

    def action_confirm_read_only(self):
        for batch in self:
            batch.action_recompute_validation()
            if batch.validation_status != "balanced":
                raise UserError(_("Only balanced external import batches can be confirmed."))
            if batch.mapping_coverage_status != "complete":
                raise UserError(_("Only fully mapped external import batches can be confirmed."))
            if batch.classification_coverage_status != "complete":
                raise UserError(_("Only fully classified external import batches can be confirmed."))
            if batch.import_kind == "general_ledger" and batch.gl_document_balance_status != "complete":
                raise UserError(_("Only general-ledger batches with balanced document diagnostics can be confirmed."))
            if batch.profile_id.allow_odoo_journal_posting:
                raise UserError(_("Read-only confirmation is blocked while Odoo journal posting is enabled on the source profile."))
            batch.state = "confirmed"
        return True

    def action_reject(self):
        self.write({"state": "rejected"})
        return True


class ArmeniaExternalImportLine(models.Model):
    _name = "l10n_am.external.import.line"
    _description = "Armenia External Finance Import Line"
    _order = "batch_id, source_sequence, id"

    batch_id = fields.Many2one("l10n_am.external.import.batch", required=True, ondelete="cascade")
    source_sequence = fields.Integer()
    account_code = fields.Char(required=True, index=True)
    account_name = fields.Char()
    entry_ref = fields.Char()
    journal_ref = fields.Char()
    line_label = fields.Char()
    partner_ref = fields.Char()
    document_ref = fields.Char()
    posting_date = fields.Date()
    opening_debit = fields.Monetary(currency_field="currency_id")
    opening_credit = fields.Monetary(currency_field="currency_id")
    period_debit = fields.Monetary(currency_field="currency_id")
    period_credit = fields.Monetary(currency_field="currency_id")
    closing_debit = fields.Monetary(currency_field="currency_id")
    closing_credit = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(related="batch_id.currency_id", store=True, readonly=True)
    raw_payload = fields.Json()
    mapping_id = fields.Many2one("l10n_am.external.account.map", compute="_compute_mapping")
    mapping_status = fields.Selection(
        [
            ("unmapped", "Unmapped"),
            ("mapped", "Mapped to Odoo account"),
            ("ignored", "Ignored for reporting"),
            ("synthetic", "Synthetic reporting account"),
        ],
        compute="_compute_mapping",
        string="Mapping Status",
    )
    mapped_account_id = fields.Many2one(
        "account.account",
        compute="_compute_mapping",
        string="Mapped Odoo Account",
    )
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        compute="_compute_mapping",
        string="Statement Section",
    )
    statement_subsection = fields.Char(compute="_compute_mapping", string="Statement Subsection")
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        compute="_compute_mapping",
        string="Normal Balance",
    )

    @api.depends("batch_id.profile_id", "account_code")
    def _compute_mapping(self):
        batches = self.mapped("batch_id")
        mapping_cache = {}
        for batch in batches:
            mapping_cache[batch.id] = batch._get_account_mappings_by_code(
                self.filtered(lambda line: line.batch_id == batch).mapped("account_code")
            )

        for line in self:
            mapping = mapping_cache.get(line.batch_id.id, {}).get(_normalize_account_code(line.account_code))
            line.mapping_id = mapping
            line.mapping_status = mapping.mapping_status if mapping else "unmapped"
            line.mapped_account_id = mapping.account_id if mapping and mapping.mapping_status == "mapped" else False
            line.statement_section = mapping.statement_section if mapping else "unclassified"
            line.statement_subsection = mapping.statement_subsection if mapping else False
            line.normal_balance = mapping.normal_balance if mapping else "not_applicable"


class ArmeniaExternalPipelineProof(models.Model):
    _name = "l10n_am.external.pipeline.proof"
    _description = "Armenia External Finance Sample Pipeline Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("External finance sample pipeline proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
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
    currency_id = fields.Many2one("res.currency", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    previous_period_end = fields.Date(readonly=True)
    temporary_profiles_created = fields.Integer(readonly=True)
    temporary_runs_created = fields.Integer(readonly=True)
    temporary_batches_created = fields.Integer(readonly=True)
    temporary_lines_created = fields.Integer(readonly=True)
    temporary_mappings_created = fields.Integer(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    profile_count_delta = fields.Integer(readonly=True)
    run_count_delta = fields.Integer(readonly=True)
    batch_count_delta = fields.Integer(readonly=True)
    line_count_delta = fields.Integer(readonly=True)
    mapping_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    trial_balance_batches_confirmed = fields.Integer(readonly=True)
    general_ledger_batches_confirmed = fields.Integer(readonly=True)
    trial_balance_report_rows = fields.Integer(readonly=True)
    general_ledger_report_rows = fields.Integer(readonly=True)
    gl_document_groups = fields.Integer(readonly=True)
    gl_unbalanced_document_groups = fields.Integer(readonly=True)
    statement_summary_rows = fields.Integer(readonly=True)
    reporting_ready_rows = fields.Integer(readonly=True)
    balance_sheet_rows = fields.Integer(readonly=True)
    balance_sheet_presentation_rows = fields.Integer(readonly=True)
    profit_loss_rows = fields.Integer(readonly=True)
    financial_analysis_metric_rows = fields.Integer(readonly=True)
    financial_ratio_rows = fields.Integer(readonly=True)
    financial_trend_rows = fields.Integer(readonly=True)
    finance_dashboard_rows = fields.Integer(readonly=True)
    finance_dashboard_ready_rows = fields.Integer(readonly=True)
    external_source_only_confirmed = fields.Boolean(readonly=True)
    statement_consumer_confirmed = fields.Boolean(readonly=True)
    balance_sheet_presentation_confirmed = fields.Boolean(readonly=True)
    analysis_consumer_confirmed = fields.Boolean(readonly=True)
    ratio_consumer_confirmed = fields.Boolean(readonly=True)
    trend_consumer_confirmed = fields.Boolean(readonly=True)
    dashboard_consumer_confirmed = fields.Boolean(readonly=True)
    total_assets_amount = fields.Float(readonly=True)
    total_liabilities_amount = fields.Float(readonly=True)
    equity_before_current_result_amount = fields.Float(readonly=True)
    current_period_result_amount = fields.Float(readonly=True)
    equity_including_current_result_amount = fields.Float(readonly=True)
    balance_gap_after_current_result_amount = fields.Float(readonly=True)
    current_ratio_value = fields.Float(readonly=True)
    debt_to_equity_value = fields.Float(readonly=True)
    net_profit_margin_value = fields.Float(readonly=True)
    trend_rows_with_previous_value = fields.Integer(readonly=True)
    trend_rows_with_delta = fields.Integer(readonly=True)
    balance_sheet_balance_check_ok = fields.Boolean(readonly=True)
    result_message = fields.Text(readonly=True)

    @api.model
    def action_run_sample_pipeline_proof(self):
        proof = self.sudo().create({
            "name": _("External finance sample pipeline proof %(date)s", date=fields.Datetime.now()),
            "run_at": fields.Datetime.now(),
            "company_id": self.env.company.id,
            "currency_id": self.env.company.currency_id.id,
        })
        try:
            proof._execute_sample_pipeline_proof()
        except Exception as exc:
            proof.write({
                "state": "failed",
                "result_message": _("Sample pipeline proof failed: %(error)s", error=str(exc)),
            })
            raise
        return {
            "type": "ir.actions.act_window",
            "name": _("External Finance Pipeline Proof"),
            "res_model": proof._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_run_again(self):
        return self.env[self._name].action_run_sample_pipeline_proof()

    def _execute_sample_pipeline_proof(self):
        self.ensure_one()
        before = self._snapshot_counts()
        temp_profiles = self.env["l10n_am.external.source.profile"].sudo().browse()
        temp_mappings = self.env["l10n_am.external.account.map"].sudo().browse()
        temp_runs = self.env["l10n_am.external.import.run"].sudo().browse()
        temp_batches = self.env["l10n_am.external.import.batch"].sudo().browse()

        current_period_end = fields.Date.context_today(self)
        previous_period_end = current_period_end - timedelta(days=1)
        try:
            tb_profile = self._create_temp_profile("trial_balance")
            gl_profile = self._create_temp_profile("general_ledger")
            temp_profiles |= tb_profile | gl_profile

            temp_mappings |= self._create_sample_mappings(tb_profile)
            temp_mappings |= self._create_sample_mappings(gl_profile)

            previous_run, previous_batch = self._create_sample_batch(
                tb_profile,
                "trial_balance",
                previous_period_end,
                previous_period_end,
                "previous",
                self._trial_balance_lines("previous"),
            )
            current_run, current_batch = self._create_sample_batch(
                tb_profile,
                "trial_balance",
                current_period_end,
                current_period_end,
                "current",
                self._trial_balance_lines("current"),
            )
            gl_run, gl_batch = self._create_sample_batch(
                gl_profile,
                "general_ledger",
                current_period_end,
                current_period_end,
                "current",
                self._general_ledger_lines(current_period_end),
            )
            temp_runs |= previous_run | current_run | gl_run
            temp_batches |= previous_batch | current_batch | gl_batch

            self.env.flush_all()
            profile_ids = temp_profiles.ids
            view_counts = self._collect_view_counts(profile_ids)
            statement_package = self._collect_statement_package_metrics(current_batch, profile_ids)
            gl_diagnostics = self.env["l10n_am.external.general.ledger.document.diagnostic"].sudo().search([
                ("profile_id", "in", profile_ids),
            ])
            write_values = {
                "period_start": current_period_end,
                "period_end": current_period_end,
                "previous_period_end": previous_period_end,
                "temporary_profiles_created": len(temp_profiles),
                "temporary_runs_created": len(temp_runs),
                "temporary_batches_created": len(temp_batches),
                "temporary_lines_created": len(temp_batches.mapped("line_ids")),
                "temporary_mappings_created": len(temp_mappings),
                "trial_balance_batches_confirmed": len(
                    temp_batches.filtered(lambda batch: batch.import_kind == "trial_balance" and batch.state == "confirmed")
                ),
                "general_ledger_batches_confirmed": len(
                    temp_batches.filtered(lambda batch: batch.import_kind == "general_ledger" and batch.state == "confirmed")
                ),
                "gl_document_groups": len(gl_diagnostics),
                "gl_unbalanced_document_groups": len(
                    gl_diagnostics.filtered(lambda row: row.document_balance_status != "balanced")
                ),
                **view_counts,
                **statement_package,
            }
        finally:
            temp_batches.unlink()
            temp_runs.unlink()
            temp_mappings.unlink()
            temp_profiles.unlink()

        after = self._snapshot_counts()
        cleanup_deltas = {
            "profile_count_delta": after["profiles"] - before["profiles"],
            "run_count_delta": after["runs"] - before["runs"],
            "batch_count_delta": after["batches"] - before["batches"],
            "line_count_delta": after["lines"] - before["lines"],
            "mapping_count_delta": after["mappings"] - before["mappings"],
            "account_move_count_delta": after["account_moves"] - before["account_moves"],
            "account_move_line_count_delta": after["account_move_lines"] - before["account_move_lines"],
        }
        cleanup_confirmed = all(delta == 0 for delta in cleanup_deltas.values())
        external_source_only_confirmed = (
            cleanup_confirmed
            and cleanup_deltas["account_move_count_delta"] == 0
            and cleanup_deltas["account_move_line_count_delta"] == 0
            and not self.journal_posting_attempted
        )
        proof_ok = (
            cleanup_confirmed
            and external_source_only_confirmed
            and write_values["trial_balance_batches_confirmed"] >= 2
            and write_values["general_ledger_batches_confirmed"] >= 1
            and write_values["trial_balance_report_rows"] > 0
            and write_values["general_ledger_report_rows"] > 0
            and write_values["statement_summary_rows"] > 0
            and write_values["reporting_ready_rows"] >= 2
            and write_values["balance_sheet_rows"] > 0
            and write_values["profit_loss_rows"] > 0
            and write_values["financial_analysis_metric_rows"] > 0
            and write_values["financial_ratio_rows"] > 0
            and write_values["financial_trend_rows"] > 0
            and write_values["finance_dashboard_rows"] >= 2
            and write_values["finance_dashboard_ready_rows"] > 0
            and write_values["statement_consumer_confirmed"]
            and write_values["balance_sheet_presentation_confirmed"]
            and write_values["analysis_consumer_confirmed"]
            and write_values["ratio_consumer_confirmed"]
            and write_values["trend_consumer_confirmed"]
            and write_values["dashboard_consumer_confirmed"]
            and write_values["balance_sheet_balance_check_ok"]
            and float_is_zero(write_values["balance_gap_after_current_result_amount"], precision_digits=2)
            and write_values["total_assets_amount"] > 0
            and write_values["current_period_result_amount"] > 0
            and write_values["current_ratio_value"] > 0
            and write_values["trend_rows_with_previous_value"] > 0
            and write_values["trend_rows_with_delta"] > 0
            and write_values["gl_unbalanced_document_groups"] == 0
        )
        self.write({
            **write_values,
            **cleanup_deltas,
            "cleanup_confirmed": cleanup_confirmed,
            "external_source_only_confirmed": external_source_only_confirmed,
            "journal_posting_attempted": False,
            "state": "passed" if proof_ok else "failed",
            "result_message": _(
                "Sample external TB/GL statement package proof %(state)s. Temporary records were deleted: %(cleanup)s.",
                state="passed" if proof_ok else "failed",
                cleanup=cleanup_confirmed,
            ),
        })
        if not proof_ok:
            raise UserError(_("External finance sample pipeline proof failed. Open the proof record for counters."))
        return True

    def _snapshot_counts(self):
        return {
            "profiles": self.env["l10n_am.external.source.profile"].sudo().search_count([]),
            "runs": self.env["l10n_am.external.import.run"].sudo().search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].sudo().search_count([]),
            "lines": self.env["l10n_am.external.import.line"].sudo().search_count([]),
            "mappings": self.env["l10n_am.external.account.map"].sudo().search_count([]),
            "account_moves": self.env["account.move"].sudo().search_count([]),
            "account_move_lines": self.env["account.move.line"].sudo().search_count([]),
        }

    def _create_temp_profile(self, import_mode):
        label = "TB" if import_mode == "trial_balance" else "GL"
        return self.env["l10n_am.external.source.profile"].sudo().create({
            "name": "TEMP pipeline proof %s %s" % (self.id, label),
            "company_id": self.company_id.id,
            "source_family": "generic",
            "import_mode": import_mode,
            "source_of_record_role": "primary_external",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "allow_odoo_journal_posting": False,
            "notes": "Temporary sample-pipeline proof profile. Must be deleted by the proof action.",
        })

    def _create_sample_mappings(self, profile):
        AccountMap = self.env["l10n_am.external.account.map"].sudo()
        rows = [
            ("1110", "Cash", "asset_current", "Cash and bank", "debit"),
            ("1210", "Receivables", "asset_current", "Trade receivables", "debit"),
            ("1510", "Equipment", "asset_non_current", "Property and equipment", "debit"),
            ("5210", "Trade payables", "liability_current", "Trade payables", "credit"),
            ("3110", "Equity", "equity", "Owner equity", "credit"),
            ("6110", "Revenue", "income", "Revenue", "credit"),
            ("7110", "Operating expenses", "expense", "Operating expenses", "debit"),
        ]
        mappings = AccountMap.browse()
        for code, name, section, subsection, normal_balance in rows:
            mappings |= AccountMap.create({
                "profile_id": profile.id,
                "external_account_code": code,
                "external_account_name": name,
                "mapping_status": "synthetic",
                "statement_section": section,
                "statement_subsection": subsection,
                "normal_balance": normal_balance,
                "notes": "Temporary sample-pipeline proof mapping.",
            })
        return mappings

    def _create_sample_batch(self, profile, import_kind, period_start, period_end, suffix, line_values):
        started_at = fields.Datetime.now()
        Run = self.env["l10n_am.external.import.run"].sudo()
        Batch = self.env["l10n_am.external.import.batch"].sudo()
        run = Run.create({
            "name": "TEMP %s proof run %s %s" % (import_kind, suffix, self.id),
            "profile_id": profile.id,
            "import_kind": import_kind,
            "run_type": "manual_upload",
            "state": "draft",
            "period_start": period_start,
            "period_end": period_end,
            "started_at": started_at,
            "source_file_name": "sample_%s_%s.csv" % (import_kind, suffix),
            "source_checksum": "proof-%s-%s-%s" % (self.id, import_kind, suffix),
        })
        batch = Batch.create({
            "name": "TEMP %s proof batch %s %s" % (import_kind, suffix, self.id),
            "profile_id": profile.id,
            "run_id": run.id,
            "import_kind": import_kind,
            "period_start": period_start,
            "period_end": period_end,
            "source_file_name": run.source_file_name,
            "source_checksum": run.source_checksum,
            "currency_id": self.company_id.currency_id.id,
            "state": "draft",
            "line_ids": [(0, 0, values) for values in line_values],
        })
        batch.action_recompute_validation()
        batch.action_confirm_read_only()
        run.write({
            "batch_id": batch.id,
            "state": "parsed",
            "finished_at": fields.Datetime.now(),
        })
        return run, batch

    def _trial_balance_lines(self, period):
        if period == "previous":
            rows = [
                ("1110", "Cash", 4000.0, 0.0),
                ("1210", "Receivables", 1500.0, 0.0),
                ("1510", "Equipment", 2500.0, 0.0),
                ("5210", "Trade payables", 0.0, 1200.0),
                ("3110", "Equity", 0.0, 5300.0),
                ("6110", "Revenue", 0.0, 2000.0),
                ("7110", "Operating expenses", 500.0, 0.0),
            ]
        else:
            rows = [
                ("1110", "Cash", 5000.0, 0.0),
                ("1210", "Receivables", 2000.0, 0.0),
                ("1510", "Equipment", 3000.0, 0.0),
                ("5210", "Trade payables", 0.0, 1500.0),
                ("3110", "Equity", 0.0, 6000.0),
                ("6110", "Revenue", 0.0, 3000.0),
                ("7110", "Operating expenses", 500.0, 0.0),
            ]
        return [
            {
                "source_sequence": index,
                "account_code": code,
                "account_name": name,
                "period_debit": debit,
                "period_credit": credit,
                "closing_debit": debit,
                "closing_credit": credit,
                "raw_payload": {"proof": True, "period": period},
            }
            for index, (code, name, debit, credit) in enumerate(rows, start=1)
        ]

    def _general_ledger_lines(self, posting_date):
        rows = [
            ("GL-001", "1210", "Receivables", 3000.0, 0.0, "Customer invoice"),
            ("GL-001", "6110", "Revenue", 0.0, 3000.0, "Customer invoice"),
            ("GL-002", "7110", "Operating expenses", 500.0, 0.0, "Vendor bill"),
            ("GL-002", "5210", "Trade payables", 0.0, 500.0, "Vendor bill"),
            ("GL-003", "1110", "Cash", 2000.0, 0.0, "Customer receipt"),
            ("GL-003", "1210", "Receivables", 0.0, 2000.0, "Customer receipt"),
        ]
        return [
            {
                "source_sequence": index,
                "posting_date": posting_date,
                "entry_ref": document_ref,
                "document_ref": document_ref,
                "journal_ref": "TEMP",
                "partner_ref": "Sample counterparty",
                "account_code": code,
                "account_name": name,
                "period_debit": debit,
                "period_credit": credit,
                "line_label": label,
                "raw_payload": {"proof": True},
            }
            for index, (document_ref, code, name, debit, credit, label) in enumerate(rows, start=1)
        ]

    def _collect_view_counts(self, profile_ids):
        domain = [("profile_id", "in", profile_ids)]
        return {
            "trial_balance_report_rows": self.env["l10n_am.external.trial.balance.report.line"].sudo().search_count(domain),
            "general_ledger_report_rows": self.env["l10n_am.external.general.ledger.report.line"].sudo().search_count(domain),
            "statement_summary_rows": self.env["l10n_am.external.financial.statement.summary.line"].sudo().search_count(domain),
            "reporting_ready_rows": self.env["l10n_am.external.reporting.readiness.line"].sudo().search_count(
                domain + [("reporting_ready", "=", True)]
            ),
            "balance_sheet_rows": self.env["l10n_am.external.balance.sheet.line"].sudo().search_count(domain),
            "balance_sheet_presentation_rows": self.env["l10n_am.external.balance.sheet.presentation.line"].sudo().search_count(domain),
            "profit_loss_rows": self.env["l10n_am.external.profit.loss.line"].sudo().search_count(domain),
            "financial_analysis_metric_rows": self.env["l10n_am.external.financial.analysis.metric"].sudo().search_count(domain),
            "financial_ratio_rows": self.env["l10n_am.external.financial.ratio"].sudo().search_count(domain),
            "financial_trend_rows": self.env["l10n_am.external.financial.trend.line"].sudo().search_count(domain),
        }

    def _collect_statement_package_metrics(self, current_batch, profile_ids):
        presentation_domain = [("batch_id", "=", current_batch.id)]
        analysis_domain = [("batch_id", "=", current_batch.id)]
        balance_sheet_rows = self.env["l10n_am.external.balance.sheet.line"].sudo().search_count(presentation_domain)
        profit_loss_rows = self.env["l10n_am.external.profit.loss.line"].sudo().search_count(presentation_domain)
        presentation_rows = self.env["l10n_am.external.balance.sheet.presentation.line"].sudo().search(presentation_domain)
        analysis_rows = self.env["l10n_am.external.financial.analysis.metric"].sudo().search(analysis_domain)
        ratio_rows = self.env["l10n_am.external.financial.ratio"].sudo().search(analysis_domain)
        trend_rows = self.env["l10n_am.external.financial.trend.line"].sudo().search([
            ("profile_id", "=", current_batch.profile_id.id),
            ("import_kind", "=", current_batch.import_kind),
        ])
        dashboard_rows = self.env["l10n_am.external.finance.dashboard"].sudo().search([
            ("profile_id", "in", profile_ids),
        ])

        presentation_by_code = {row.line_code: row for row in presentation_rows}
        analysis_by_code = {row.metric_code: row for row in analysis_rows}

        def metric_amount(code):
            row = analysis_by_code.get(code)
            return row.amount_value if row else 0.0

        def metric_ratio(code):
            row = analysis_by_code.get(code)
            return row.ratio_value if row else 0.0

        balance_check = presentation_by_code.get("balance_gap_after_current_result")
        trend_with_previous = trend_rows.filtered(lambda row: row.previous_period_end)
        trend_with_delta = trend_with_previous.filtered(
            lambda row: row.delta_amount or row.delta_ratio
        )
        ready_dashboard_rows = dashboard_rows.filtered(lambda row: row.reporting_ready)

        return {
            "finance_dashboard_rows": len(dashboard_rows),
            "finance_dashboard_ready_rows": len(ready_dashboard_rows),
            "statement_consumer_confirmed": balance_sheet_rows > 0 and profit_loss_rows > 0,
            "balance_sheet_presentation_confirmed": bool(
                presentation_rows
                and balance_check
                and balance_check.line_status == "ok"
            ),
            "analysis_consumer_confirmed": len(analysis_rows) >= 10,
            "ratio_consumer_confirmed": len(ratio_rows) >= 3,
            "trend_consumer_confirmed": len(trend_with_previous) >= 10,
            "dashboard_consumer_confirmed": len(ready_dashboard_rows) > 0,
            "total_assets_amount": metric_amount("total_assets"),
            "total_liabilities_amount": metric_amount("total_liabilities"),
            "equity_before_current_result_amount": metric_amount("total_equity"),
            "current_period_result_amount": metric_amount("current_period_result"),
            "equity_including_current_result_amount": metric_amount("equity_with_current_result"),
            "balance_gap_after_current_result_amount": metric_amount("balance_gap_after_current_result"),
            "current_ratio_value": metric_ratio("current_ratio"),
            "debt_to_equity_value": metric_ratio("debt_to_equity"),
            "net_profit_margin_value": metric_ratio("net_profit_margin"),
            "trend_rows_with_previous_value": len(trend_with_previous),
            "trend_rows_with_delta": len(trend_with_delta),
            "balance_sheet_balance_check_ok": bool(
                balance_check
                and balance_check.line_status == "ok"
                and float_is_zero(balance_check.amount_value, precision_digits=2)
            ),
        }


class ArmeniaExternalDailyChecklistProof(models.Model):
    _name = "l10n_am.external.daily.checklist.proof"
    _description = "Armenia External Finance Daily Checklist Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("External daily checklist proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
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
    temporary_profiles_created = fields.Integer(readonly=True)
    temporary_intakes_created = fields.Integer(readonly=True)
    checklist_rows = fields.Integer(readonly=True)
    complete_source_answers_rows = fields.Integer(readonly=True)
    owner_review_rows = fields.Integer(readonly=True)
    import_first_dataset_rows = fields.Integer(readonly=True)
    safe_to_import_rows = fields.Integer(readonly=True)
    package_backed_rows = fields.Integer(readonly=True)
    unsafe_rows = fields.Integer(readonly=True)
    missing_answer_intakes = fields.Integer(readonly=True)
    owner_review_intakes = fields.Integer(readonly=True)
    ready_for_profile_intakes = fields.Integer(readonly=True)
    profile_created_intakes = fields.Integer(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    source_profile_count_delta = fields.Integer(readonly=True)
    source_intake_count_delta = fields.Integer(readonly=True)
    import_run_count_delta = fields.Integer(readonly=True)
    import_batch_count_delta = fields.Integer(readonly=True)
    import_line_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    @api.model
    def action_run_daily_checklist_proof(self):
        proof = self.sudo().create({
            "name": _("External daily checklist proof %(date)s", date=fields.Datetime.now()),
            "run_at": fields.Datetime.now(),
            "company_id": self.env.company.id,
        })
        try:
            proof._execute_daily_checklist_proof()
        except Exception as exc:
            proof.write({
                "state": "failed",
                "result_message": _("Daily checklist proof failed: %(error)s", error=str(exc)),
            })
            raise
        return {
            "type": "ir.actions.act_window",
            "name": _("External Daily Checklist Proof"),
            "res_model": proof._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_run_again(self):
        return self.env[self._name].action_run_daily_checklist_proof()

    def _execute_daily_checklist_proof(self):
        self.ensure_one()
        before = self._snapshot_counts()
        temp_profiles = self.env["l10n_am.external.source.profile"].sudo().browse()
        temp_intakes = self.env["l10n_am.external.source.intake"].sudo().browse()
        temp_checklist_profiles = self.env["l10n_am.external.source.profile"].sudo().browse()

        try:
            proof_cases = [
                ("armenian_software", "missing_answers"),
                ("one_c", "needs_owner_review"),
                ("uae", "ready_for_profile"),
                ("generic", "profile_created"),
            ]
            for source_family, target_state in proof_cases:
                profile = self._create_temp_checklist_profile(source_family, target_state)
                temp_profiles |= profile
                temp_checklist_profiles |= profile
                intake = self._create_temp_intake(source_family, target_state)
                temp_intakes |= intake
                if target_state == "profile_created":
                    intake.action_create_source_profile()
                    temp_profiles |= intake.profile_id

            self.env.flush_all()
            checklist_rows = self.env["l10n_am.external.daily.import.checklist.line"].sudo().search([
                ("profile_id", "in", temp_checklist_profiles.ids),
            ])
            write_values = {
                "temporary_profiles_created": len(temp_profiles),
                "temporary_intakes_created": len(temp_intakes),
                "checklist_rows": len(checklist_rows),
                "complete_source_answers_rows": len(
                    checklist_rows.filtered(lambda row: row.action_status == "complete_source_answers")
                ),
                "owner_review_rows": len(
                    checklist_rows.filtered(lambda row: row.action_status == "owner_review_source_intake")
                ),
                "import_first_dataset_rows": len(
                    checklist_rows.filtered(lambda row: row.action_status == "import_first_dataset")
                ),
                "safe_to_import_rows": len(checklist_rows.filtered("safe_to_import")),
                "package_backed_rows": len(
                    checklist_rows.filtered(lambda row: row.onboarding_package_id and row.has_starter_csv)
                ),
                "unsafe_rows": len(
                    checklist_rows.filtered(lambda row: row.action_status == "unsafe_configuration" or row.allow_odoo_journal_posting)
                ),
                "missing_answer_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.readiness_status == "missing_answers")
                ),
                "owner_review_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.readiness_status == "needs_owner_review")
                ),
                "ready_for_profile_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.readiness_status == "ready_for_profile")
                ),
                "profile_created_intakes": len(
                    temp_intakes.filtered(lambda intake: intake.readiness_status == "profile_created")
                ),
            }
        finally:
            temp_intakes.unlink()
            temp_profiles.unlink()

        after = self._snapshot_counts()
        cleanup_deltas = {
            "source_profile_count_delta": after["source_profiles"] - before["source_profiles"],
            "source_intake_count_delta": after["source_intakes"] - before["source_intakes"],
            "import_run_count_delta": after["import_runs"] - before["import_runs"],
            "import_batch_count_delta": after["import_batches"] - before["import_batches"],
            "import_line_count_delta": after["import_lines"] - before["import_lines"],
            "account_move_count_delta": after["account_moves"] - before["account_moves"],
            "account_move_line_count_delta": after["account_move_lines"] - before["account_move_lines"],
        }
        cleanup_confirmed = all(delta == 0 for delta in cleanup_deltas.values())
        proof_ok = (
            cleanup_confirmed
            and write_values["temporary_profiles_created"] >= 5
            and write_values["temporary_intakes_created"] >= 4
            and write_values["checklist_rows"] >= 4
            and write_values["complete_source_answers_rows"] >= 1
            and write_values["owner_review_rows"] >= 1
            and write_values["import_first_dataset_rows"] >= 2
            and write_values["safe_to_import_rows"] >= 2
            and write_values["package_backed_rows"] >= 4
            and write_values["unsafe_rows"] == 0
            and write_values["missing_answer_intakes"] >= 1
            and write_values["owner_review_intakes"] >= 1
            and write_values["ready_for_profile_intakes"] >= 1
            and write_values["profile_created_intakes"] >= 1
        )
        self.write({
            **write_values,
            **cleanup_deltas,
            "cleanup_confirmed": cleanup_confirmed,
            "journal_posting_attempted": False,
            "state": "passed" if proof_ok else "failed",
            "result_message": _(
                "Daily checklist proof %(state)s. Temporary source answers and profiles were deleted: %(cleanup)s.",
                state="passed" if proof_ok else "failed",
                cleanup=cleanup_confirmed,
            ),
        })
        if not proof_ok:
            raise UserError(_("External daily checklist proof failed. Open the proof record for counters."))
        return True

    def _snapshot_counts(self):
        return {
            "source_profiles": self.env["l10n_am.external.source.profile"].sudo().search_count([]),
            "source_intakes": self.env["l10n_am.external.source.intake"].sudo().search_count([]),
            "import_runs": self.env["l10n_am.external.import.run"].sudo().search_count([]),
            "import_batches": self.env["l10n_am.external.import.batch"].sudo().search_count([]),
            "import_lines": self.env["l10n_am.external.import.line"].sudo().search_count([]),
            "account_moves": self.env["account.move"].sudo().search_count([]),
            "account_move_lines": self.env["account.move.line"].sudo().search_count([]),
        }

    def _create_temp_checklist_profile(self, source_family, target_state):
        return self.env["l10n_am.external.source.profile"].sudo().create({
            "name": "TEMP checklist proof %s %s" % (self.id, target_state),
            "company_id": self.company_id.id,
            "source_family": source_family,
            "import_mode": "both",
            "source_of_record_role": "primary_external",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "allow_odoo_journal_posting": False,
            "notes": "Temporary daily-checklist proof profile. Must be deleted by the proof action.",
        })

    def _create_temp_intake(self, source_family, target_state):
        values = {
            "name": "TEMP checklist proof intake %s %s" % (self.id, target_state),
            "company_id": self.company_id.id,
            "source_family": source_family,
            "import_mode": "both",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "approval_status": "answers_collected",
            "notes": "Temporary daily-checklist proof intake. Must be deleted by the proof action.",
        }
        if target_state != "missing_answers":
            values.update(self._complete_intake_answers(source_family))
        intake = self.env["l10n_am.external.source.intake"].sudo().create(values)
        if target_state in ("ready_for_profile", "profile_created"):
            self.env["l10n_am.external.source.intake.approval.wizard"].sudo().create({
                "intake_id": intake.id,
                "reviewer_name": "TEMP daily checklist proof",
                "approval_phrase": SOURCE_INTAKE_OWNER_APPROVAL_PHRASE,
                "safety_acknowledged": True,
                "decision_notes": "Temporary proof approval. Must not be treated as real owner approval.",
            }).action_approve_source_intake()
        return intake

    def _complete_intake_answers(self, source_family):
        language = {
            "armenian_software": "hy",
            "one_c": "ru",
            "uae": "en",
            "generic": "mixed",
        }.get(source_family, "mixed")
        return {
            "software_name": "TEMP checklist proof %s" % source_family,
            "software_version": "proof",
            "operator_role": "Accountant",
            "delivery_method": "manual_upload",
            "file_format": "csv",
            "encoding": "utf-8",
            "delimiter": ",",
            "date_format": "%Y-%m-%d",
            "language": language,
            "has_sample_file": True,
            "sample_file_name": "temp_checklist_proof.csv",
            "sample_file_checksum": "temp-checklist-proof-%s-%s" % (self.id, source_family),
            "header_row_status": "yes",
            "account_code_sample": "1110",
            "account_code_pattern": "4-digit numeric",
            "currency_source": "single_company_currency",
            "chart_alignment_status": "needs_mapping",
            "trial_balance_headers": "account_code,account_name,opening_debit,opening_credit,period_debit,period_credit,closing_debit,closing_credit",
            "general_ledger_headers": "posting_date,document_ref,entry_ref,journal_ref,partner_ref,account_code,account_name,debit,credit,line_label",
        }


class ArmeniaExternalSourceRecordBlockerProof(models.Model):
    _name = "l10n_am.external.source.record.blocker.proof"
    _description = "Armenia External Source Record Blocker Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("External source record blocker proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company, readonly=True)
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
    primary_source_profile_rows = fields.Integer(readonly=True)
    checklist_rows = fields.Integer(readonly=True)
    collect_first_source_answers_rows = fields.Integer(readonly=True)
    complete_source_answers_rows = fields.Integer(readonly=True)
    owner_review_rows = fields.Integer(readonly=True)
    import_first_dataset_rows = fields.Integer(readonly=True)
    import_due_rows = fields.Integer(readonly=True)
    review_statement_summary_rows = fields.Integer(readonly=True)
    ready_rows = fields.Integer(readonly=True)
    operator_action_rows = fields.Integer(readonly=True)
    not_operator_action_rows = fields.Integer(readonly=True)
    answer_needed_rows = fields.Integer(readonly=True)
    import_needed_rows = fields.Integer(readonly=True)
    safe_to_import_rows = fields.Integer(readonly=True)
    package_backed_rows = fields.Integer(readonly=True)
    unsafe_rows = fields.Integer(readonly=True)
    source_intake_rows = fields.Integer(readonly=True)
    ready_source_intake_rows = fields.Integer(readonly=True)
    profile_created_source_intake_rows = fields.Integer(readonly=True)
    missing_answer_source_intake_rows = fields.Integer(readonly=True)
    freshness_missing_rows = fields.Integer(readonly=True)
    freshness_stale_rows = fields.Integer(readonly=True)
    freshness_current_rows = fields.Integer(readonly=True)
    reporting_ready_rows = fields.Integer(readonly=True)
    source_profile_count_delta = fields.Integer(readonly=True)
    source_intake_count_delta = fields.Integer(readonly=True)
    import_run_count_delta = fields.Integer(readonly=True)
    import_batch_count_delta = fields.Integer(readonly=True)
    import_line_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    @api.model
    def action_run_source_record_blocker_proof(self):
        proof = self.sudo().create({
            "name": _("External source record blocker proof %(date)s", date=fields.Datetime.now()),
            "run_at": fields.Datetime.now(),
            "company_id": self.env.company.id,
        })
        try:
            proof._execute_source_record_blocker_proof()
        except Exception as exc:
            proof.write({
                "state": "failed",
                "result_message": _("Source record blocker proof failed: %(error)s", error=str(exc)),
            })
            raise
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Record Blocker Proof"),
            "res_model": proof._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_run_again(self):
        return self.env[self._name].action_run_source_record_blocker_proof()

    def _execute_source_record_blocker_proof(self):
        self.ensure_one()
        before = self._snapshot_counts()
        company_domain = [("company_id", "=", self.company_id.id)]
        primary_domain = company_domain + [
            ("source_of_record_role", "=", "primary_external"),
            ("active", "=", True),
        ]
        profiles = self.env["l10n_am.external.source.profile"].sudo().search(primary_domain)
        checklist_rows = self.env["l10n_am.external.daily.import.checklist.line"].sudo().search([
            ("company_id", "=", self.company_id.id),
            ("source_of_record_role", "=", "primary_external"),
        ])
        source_intakes = self.env["l10n_am.external.source.intake"].sudo().search(company_domain)
        operator_action_statuses = {
            "collect_first_source_answers",
            "complete_source_answers",
            "owner_review_source_intake",
            "import_first_dataset",
            "import_due",
            "review_statement_summary",
            "ready",
        }
        operator_action_rows = checklist_rows.filtered(
            lambda row: row.action_status in operator_action_statuses
        )
        unsafe_rows = checklist_rows.filtered(
            lambda row: row.action_status == "unsafe_configuration" or row.allow_odoo_journal_posting
        )
        write_values = {
            "primary_source_profile_rows": len(profiles),
            "checklist_rows": len(checklist_rows),
            "collect_first_source_answers_rows": len(
                checklist_rows.filtered(lambda row: row.action_status == "collect_first_source_answers")
            ),
            "complete_source_answers_rows": len(
                checklist_rows.filtered(lambda row: row.action_status == "complete_source_answers")
            ),
            "owner_review_rows": len(
                checklist_rows.filtered(lambda row: row.action_status == "owner_review_source_intake")
            ),
            "import_first_dataset_rows": len(
                checklist_rows.filtered(lambda row: row.action_status == "import_first_dataset")
            ),
            "import_due_rows": len(checklist_rows.filtered(lambda row: row.action_status == "import_due")),
            "review_statement_summary_rows": len(
                checklist_rows.filtered(lambda row: row.action_status == "review_statement_summary")
            ),
            "ready_rows": len(checklist_rows.filtered(lambda row: row.action_status == "ready")),
            "operator_action_rows": len(operator_action_rows),
            "not_operator_action_rows": len(checklist_rows - operator_action_rows),
            "answer_needed_rows": len(checklist_rows.filtered("answer_needed")),
            "import_needed_rows": len(checklist_rows.filtered("import_needed")),
            "safe_to_import_rows": len(checklist_rows.filtered("safe_to_import")),
            "package_backed_rows": len(
                checklist_rows.filtered(lambda row: row.onboarding_package_id and row.has_starter_csv)
            ),
            "unsafe_rows": len(unsafe_rows),
            "source_intake_rows": len(source_intakes),
            "ready_source_intake_rows": len(
                source_intakes.filtered(lambda intake: intake.readiness_status == "ready_for_profile")
            ),
            "profile_created_source_intake_rows": len(
                source_intakes.filtered(lambda intake: intake.readiness_status == "profile_created")
            ),
            "missing_answer_source_intake_rows": len(
                source_intakes.filtered(lambda intake: intake.readiness_status == "missing_answers")
            ),
            "freshness_missing_rows": len(
                checklist_rows.filtered(lambda row: row.freshness_status == "missing")
            ),
            "freshness_stale_rows": len(
                checklist_rows.filtered(lambda row: row.freshness_status == "stale")
            ),
            "freshness_current_rows": len(
                checklist_rows.filtered(lambda row: row.freshness_status == "current")
            ),
            "reporting_ready_rows": len(checklist_rows.filtered("reporting_ready")),
        }
        after = self._snapshot_counts()
        cleanup_deltas = {
            "source_profile_count_delta": after["source_profiles"] - before["source_profiles"],
            "source_intake_count_delta": after["source_intakes"] - before["source_intakes"],
            "import_run_count_delta": after["import_runs"] - before["import_runs"],
            "import_batch_count_delta": after["import_batches"] - before["import_batches"],
            "import_line_count_delta": after["import_lines"] - before["import_lines"],
            "account_move_count_delta": after["account_moves"] - before["account_moves"],
            "account_move_line_count_delta": after["account_move_lines"] - before["account_move_lines"],
        }
        cleanup_confirmed = all(delta == 0 for delta in cleanup_deltas.values())
        proof_ok = (
            cleanup_confirmed
            and write_values["primary_source_profile_rows"] > 0
            and write_values["checklist_rows"] >= write_values["primary_source_profile_rows"]
            and write_values["package_backed_rows"] >= write_values["primary_source_profile_rows"]
            and write_values["operator_action_rows"] == write_values["checklist_rows"]
            and write_values["not_operator_action_rows"] == 0
            and write_values["unsafe_rows"] == 0
        )
        self.write({
            **write_values,
            **cleanup_deltas,
            "cleanup_confirmed": cleanup_confirmed,
            "journal_posting_attempted": False,
            "state": "passed" if proof_ok else "failed",
            "result_message": _(
                "Source record blocker proof %(state)s. Current external-source rows are explicit, package-backed, and read-only: %(cleanup)s.",
                state="passed" if proof_ok else "failed",
                cleanup=cleanup_confirmed,
            ),
        })
        if not proof_ok:
            raise UserError(_("External source record blocker proof failed. Open the proof record for counters."))
        return True

    def _snapshot_counts(self):
        return {
            "source_profiles": self.env["l10n_am.external.source.profile"].sudo().search_count([]),
            "source_intakes": self.env["l10n_am.external.source.intake"].sudo().search_count([]),
            "import_runs": self.env["l10n_am.external.import.run"].sudo().search_count([]),
            "import_batches": self.env["l10n_am.external.import.batch"].sudo().search_count([]),
            "import_lines": self.env["l10n_am.external.import.line"].sudo().search_count([]),
            "account_moves": self.env["account.move"].sudo().search_count([]),
            "account_move_lines": self.env["account.move.line"].sudo().search_count([]),
        }


class ArmeniaExternalTrialBalanceReportLine(models.Model):
    _name = "l10n_am.external.trial.balance.report.line"
    _description = "Armenia External Trial Balance Reporting Line"
    _auto = False
    _order = "period_end desc, account_code"

    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    account_code = fields.Char(readonly=True)
    account_name = fields.Char(readonly=True)
    mapping_status = fields.Selection(
        [
            ("unmapped", "Unmapped"),
            ("mapped", "Mapped to Odoo account"),
            ("ignored", "Ignored for reporting"),
            ("synthetic", "Synthetic reporting account"),
        ],
        readonly=True,
    )
    account_id = fields.Many2one("account.account", readonly=True)
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        readonly=True,
    )
    opening_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    opening_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_balance = fields.Monetary(currency_field="currency_id", readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_trial_balance_report_line AS (
                SELECT
                    line.id AS id,
                    line.batch_id AS batch_id,
                    batch.profile_id AS profile_id,
                    batch.company_id AS company_id,
                    batch.period_start AS period_start,
                    batch.period_end AS period_end,
                    batch.currency_id AS currency_id,
                    line.account_code AS account_code,
                    line.account_name AS account_name,
                    COALESCE(mapping.mapping_status, 'unmapped') AS mapping_status,
                    CASE
                        WHEN mapping.mapping_status = 'mapped' THEN mapping.account_id
                        ELSE NULL
                    END AS account_id,
                    COALESCE(mapping.statement_section, 'unclassified') AS statement_section,
                    mapping.statement_subsection AS statement_subsection,
                    COALESCE(mapping.normal_balance, 'not_applicable') AS normal_balance,
                    line.opening_debit AS opening_debit,
                    line.opening_credit AS opening_credit,
                    line.period_debit AS period_debit,
                    line.period_credit AS period_credit,
                    COALESCE(line.period_debit, 0) - COALESCE(line.period_credit, 0) AS period_balance,
                    line.closing_debit AS closing_debit,
                    line.closing_credit AS closing_credit,
                    COALESCE(line.closing_debit, 0) - COALESCE(line.closing_credit, 0) AS closing_balance
                FROM l10n_am_external_import_line line
                JOIN l10n_am_external_import_batch batch ON batch.id = line.batch_id
                LEFT JOIN l10n_am_external_account_map mapping
                    ON mapping.profile_id = batch.profile_id
                    AND mapping.external_account_code_norm = regexp_replace(upper(coalesce(line.account_code, '')), '\s+', '', 'g')
                WHERE batch.state = 'confirmed'
                    AND batch.import_kind = 'trial_balance'
            )
        """)


class ArmeniaExternalGeneralLedgerReportLine(models.Model):
    _name = "l10n_am.external.general.ledger.report.line"
    _description = "Armenia External General Ledger Reporting Line"
    _auto = False
    _order = "posting_date desc, document_ref, id"

    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    posting_date = fields.Date(readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    entry_ref = fields.Char(readonly=True)
    journal_ref = fields.Char(readonly=True)
    document_ref = fields.Char(readonly=True)
    partner_ref = fields.Char(readonly=True)
    line_label = fields.Char(readonly=True)
    account_code = fields.Char(readonly=True)
    account_name = fields.Char(readonly=True)
    mapping_status = fields.Selection(
        [
            ("unmapped", "Unmapped"),
            ("mapped", "Mapped to Odoo account"),
            ("ignored", "Ignored for reporting"),
            ("synthetic", "Synthetic reporting account"),
        ],
        readonly=True,
    )
    account_id = fields.Many2one("account.account", readonly=True)
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        readonly=True,
    )
    debit = fields.Monetary(currency_field="currency_id", readonly=True)
    credit = fields.Monetary(currency_field="currency_id", readonly=True)
    balance = fields.Monetary(currency_field="currency_id", readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_general_ledger_report_line AS (
                SELECT
                    line.id AS id,
                    line.batch_id AS batch_id,
                    batch.profile_id AS profile_id,
                    batch.company_id AS company_id,
                    batch.period_start AS period_start,
                    batch.period_end AS period_end,
                    line.posting_date AS posting_date,
                    batch.currency_id AS currency_id,
                    line.entry_ref AS entry_ref,
                    line.journal_ref AS journal_ref,
                    line.document_ref AS document_ref,
                    line.partner_ref AS partner_ref,
                    line.line_label AS line_label,
                    line.account_code AS account_code,
                    line.account_name AS account_name,
                    COALESCE(mapping.mapping_status, 'unmapped') AS mapping_status,
                    CASE
                        WHEN mapping.mapping_status = 'mapped' THEN mapping.account_id
                        ELSE NULL
                    END AS account_id,
                    COALESCE(mapping.statement_section, 'unclassified') AS statement_section,
                    mapping.statement_subsection AS statement_subsection,
                    COALESCE(mapping.normal_balance, 'not_applicable') AS normal_balance,
                    line.period_debit AS debit,
                    line.period_credit AS credit,
                    COALESCE(line.period_debit, 0) - COALESCE(line.period_credit, 0) AS balance
                FROM l10n_am_external_import_line line
                JOIN l10n_am_external_import_batch batch ON batch.id = line.batch_id
                LEFT JOIN l10n_am_external_account_map mapping
                    ON mapping.profile_id = batch.profile_id
                    AND mapping.external_account_code_norm = regexp_replace(upper(coalesce(line.account_code, '')), '\s+', '', 'g')
                WHERE batch.state = 'confirmed'
                    AND batch.import_kind = 'general_ledger'
            )
        """)


class ArmeniaExternalFinancialStatementSummaryLine(models.Model):
    _name = "l10n_am.external.financial.statement.summary.line"
    _description = "Armenia External Financial Statement Summary Line"
    _auto = False
    _order = "period_end desc, import_kind, statement_section, statement_subsection"

    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    statement_section = fields.Selection(
        [
            ("unclassified", "Unclassified"),
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
            ("off_balance", "Off-balance"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        readonly=True,
    )
    line_count = fields.Integer(readonly=True)
    opening_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    opening_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    opening_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_opening_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    period_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_closing_balance = fields.Monetary(currency_field="currency_id", readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_financial_statement_summary_line AS (
                WITH summary AS (
                    SELECT
                        min(line.id) AS id,
                        line.batch_id AS batch_id,
                        batch.profile_id AS profile_id,
                        batch.company_id AS company_id,
                        batch.period_start AS period_start,
                        batch.period_end AS period_end,
                        batch.import_kind AS import_kind,
                        batch.currency_id AS currency_id,
                        COALESCE(mapping.statement_section, 'unclassified') AS statement_section,
                        mapping.statement_subsection AS statement_subsection,
                        COALESCE(mapping.normal_balance, 'not_applicable') AS normal_balance,
                        count(line.id)::integer AS line_count,
                        sum(CASE
                            WHEN batch.import_kind = 'general_ledger' THEN 0
                            ELSE COALESCE(line.opening_debit, 0)
                        END) AS opening_debit,
                        sum(CASE
                            WHEN batch.import_kind = 'general_ledger' THEN 0
                            ELSE COALESCE(line.opening_credit, 0)
                        END) AS opening_credit,
                        sum(COALESCE(line.period_debit, 0)) AS period_debit,
                        sum(COALESCE(line.period_credit, 0)) AS period_credit,
                        sum(CASE
                            WHEN batch.import_kind = 'general_ledger' THEN COALESCE(line.period_debit, 0)
                            ELSE COALESCE(line.closing_debit, 0)
                        END) AS closing_debit,
                        sum(CASE
                            WHEN batch.import_kind = 'general_ledger' THEN COALESCE(line.period_credit, 0)
                            ELSE COALESCE(line.closing_credit, 0)
                        END) AS closing_credit
                    FROM l10n_am_external_import_line line
                    JOIN l10n_am_external_import_batch batch ON batch.id = line.batch_id
                    LEFT JOIN l10n_am_external_account_map mapping
                        ON mapping.profile_id = batch.profile_id
                        AND mapping.external_account_code_norm = regexp_replace(upper(coalesce(line.account_code, '')), '\s+', '', 'g')
                    WHERE batch.state = 'confirmed'
                        AND COALESCE(mapping.mapping_status, 'unmapped') != 'ignored'
                    GROUP BY
                        line.batch_id,
                        batch.profile_id,
                        batch.company_id,
                        batch.period_start,
                        batch.period_end,
                        batch.import_kind,
                        batch.currency_id,
                        COALESCE(mapping.statement_section, 'unclassified'),
                        mapping.statement_subsection,
                        COALESCE(mapping.normal_balance, 'not_applicable')
                )
                SELECT
                    id,
                    batch_id,
                    profile_id,
                    company_id,
                    period_start,
                    period_end,
                    import_kind,
                    currency_id,
                    statement_section,
                    statement_subsection,
                    normal_balance,
                    line_count,
                    opening_debit,
                    opening_credit,
                    opening_debit - opening_credit AS opening_balance,
                    CASE
                        WHEN normal_balance = 'credit' THEN opening_credit - opening_debit
                        ELSE opening_debit - opening_credit
                    END AS natural_opening_balance,
                    period_debit,
                    period_credit,
                    period_debit - period_credit AS period_balance,
                    CASE
                        WHEN normal_balance = 'credit' THEN period_credit - period_debit
                        ELSE period_debit - period_credit
                    END AS natural_period_balance,
                    closing_debit,
                    closing_credit,
                    closing_debit - closing_credit AS closing_balance,
                    CASE
                        WHEN normal_balance = 'credit' THEN closing_credit - closing_debit
                        ELSE closing_debit - closing_credit
                    END AS natural_closing_balance
                FROM summary
            )
        """)


class ArmeniaExternalReportingReadinessLine(models.Model):
    _name = "l10n_am.external.reporting.readiness.line"
    _description = "Armenia External Reporting Readiness Line"
    _auto = False
    _order = "source_of_record_ready, reporting_ready, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    freshness_tolerance_days = fields.Integer(readonly=True)
    latest_published_run_id = fields.Many2one("l10n_am.external.import.run", readonly=True)
    latest_published_batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    latest_published_period_end = fields.Date(readonly=True)
    latest_published_at = fields.Datetime(readonly=True)
    next_expected_import_date = fields.Date(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    source_of_record_ready = fields.Boolean(readonly=True)
    statement_summary_line_count = fields.Integer(readonly=True)
    trial_balance_report_row_count = fields.Integer(readonly=True)
    general_ledger_report_row_count = fields.Integer(readonly=True)
    statement_summary_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    readiness_message = fields.Char(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_reporting_readiness_line AS (
                WITH profile_status AS (
                    SELECT
                        profile.id,
                        profile.id AS profile_id,
                        profile.company_id,
                        profile.source_family,
                        profile.import_mode,
                        profile.source_of_record_role,
                        profile.expected_import_frequency,
                        greatest(coalesce(profile.freshness_tolerance_days, 0), 0)::integer AS freshness_tolerance_days,
                        latest_run.id AS latest_published_run_id,
                        latest_run.batch_id AS latest_published_batch_id,
                        latest_run.period_end AS latest_published_period_end,
                        latest_run.finished_at AS latest_published_at,
                        CASE
                            WHEN profile.source_of_record_role != 'primary_external'
                                OR profile.expected_import_frequency = 'on_demand'
                                OR latest_run.period_end IS NULL
                            THEN NULL
                            ELSE latest_run.period_end + (greatest(coalesce(profile.freshness_tolerance_days, 0), 0)::integer + 1)
                        END AS next_expected_import_date,
                        CASE
                            WHEN profile.source_of_record_role != 'primary_external'
                                OR profile.expected_import_frequency = 'on_demand'
                            THEN 'not_required'
                            WHEN latest_run.period_end IS NULL
                            THEN 'missing'
                            WHEN latest_run.period_end >= (
                                current_date - greatest(coalesce(profile.freshness_tolerance_days, 0), 0)::integer
                            )
                            THEN 'current'
                            ELSE 'stale'
                        END AS freshness_status,
                        CASE
                            WHEN profile.source_of_record_role != 'primary_external'
                                OR profile.expected_import_frequency = 'on_demand'
                            THEN true
                            WHEN latest_run.period_end IS NULL
                            THEN false
                            ELSE latest_run.period_end >= (
                                current_date - greatest(coalesce(profile.freshness_tolerance_days, 0), 0)::integer
                            )
                        END AS source_of_record_ready
                    FROM l10n_am_external_source_profile profile
                    LEFT JOIN LATERAL (
                        SELECT
                            run.id,
                            run.batch_id,
                            run.period_end,
                            run.finished_at
                        FROM l10n_am_external_import_run run
                        JOIN l10n_am_external_import_batch batch ON batch.id = run.batch_id
                        WHERE run.profile_id = profile.id
                            AND run.state = 'parsed'
                            AND batch.state = 'confirmed'
                        ORDER BY run.period_end DESC, run.finished_at DESC, run.id DESC
                        LIMIT 1
                    ) latest_run ON true
                ),
                summary_counts AS (
                    SELECT
                        batch_id,
                        count(id)::integer AS statement_summary_line_count,
                        coalesce(sum(closing_balance), 0.0) AS statement_summary_balance,
                        max(currency_id) AS currency_id
                    FROM l10n_am_external_financial_statement_summary_line
                    GROUP BY batch_id
                ),
                tb_counts AS (
                    SELECT
                        batch_id,
                        count(id)::integer AS trial_balance_report_row_count,
                        max(currency_id) AS currency_id
                    FROM l10n_am_external_trial_balance_report_line
                    GROUP BY batch_id
                ),
                gl_counts AS (
                    SELECT
                        batch_id,
                        count(id)::integer AS general_ledger_report_row_count,
                        max(currency_id) AS currency_id
                    FROM l10n_am_external_general_ledger_report_line
                    GROUP BY batch_id
                ),
                report_counts AS (
                    SELECT
                        status.id,
                        coalesce(summary.statement_summary_line_count, 0)::integer AS statement_summary_line_count,
                        coalesce(summary.statement_summary_balance, 0.0) AS statement_summary_balance,
                        coalesce(tb.trial_balance_report_row_count, 0)::integer AS trial_balance_report_row_count,
                        coalesce(gl.general_ledger_report_row_count, 0)::integer AS general_ledger_report_row_count,
                        coalesce(summary.currency_id, tb.currency_id, gl.currency_id, company.currency_id) AS currency_id
                    FROM profile_status status
                    JOIN res_company company ON company.id = status.company_id
                    LEFT JOIN summary_counts summary ON summary.batch_id = status.latest_published_batch_id
                    LEFT JOIN tb_counts tb ON tb.batch_id = status.latest_published_batch_id
                    LEFT JOIN gl_counts gl ON gl.batch_id = status.latest_published_batch_id
                )
                SELECT
                    status.id,
                    status.profile_id,
                    status.company_id,
                    status.source_family,
                    status.import_mode,
                    status.source_of_record_role,
                    status.expected_import_frequency,
                    status.freshness_tolerance_days,
                    status.latest_published_run_id,
                    status.latest_published_batch_id,
                    status.latest_published_period_end,
                    status.latest_published_at,
                    status.next_expected_import_date,
                    status.freshness_status,
                    status.source_of_record_ready,
                    counts.statement_summary_line_count,
                    counts.trial_balance_report_row_count,
                    counts.general_ledger_report_row_count,
                    counts.statement_summary_balance,
                    counts.currency_id,
                    CASE
                        WHEN status.freshness_status = 'not_required' THEN 'not_required'
                        WHEN status.freshness_status = 'missing' THEN 'missing_source_data'
                        WHEN status.freshness_status = 'stale' THEN 'stale_source_data'
                        WHEN counts.statement_summary_line_count = 0 THEN 'missing_statement_summary'
                        ELSE 'ready'
                    END AS reporting_readiness_status,
                    CASE
                        WHEN status.freshness_status = 'not_required' THEN true
                        WHEN status.source_of_record_ready AND counts.statement_summary_line_count > 0 THEN true
                        ELSE false
                    END AS reporting_ready,
                    CASE
                        WHEN status.freshness_status = 'not_required' THEN 'Freshness gate is not required for this source profile.'
                        WHEN status.freshness_status = 'missing' THEN 'No confirmed external dataset has been published for this source profile.'
                        WHEN status.freshness_status = 'stale' THEN 'Latest confirmed external dataset is stale for reporting.'
                        WHEN counts.statement_summary_line_count = 0 THEN 'Latest confirmed dataset has no financial statement summary rows.'
                        ELSE 'External source data is current and statement summary rows are available.'
                    END AS readiness_message
                FROM profile_status status
                JOIN report_counts counts ON counts.id = status.id
            )
        """)


class ArmeniaExternalDailyImportChecklistLine(models.Model):
    _name = "l10n_am.external.daily.import.checklist.line"
    _description = "Armenia External Daily Import Checklist Line"
    _auto = False
    _order = "action_status, source_family, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    latest_published_period_end = fields.Date(readonly=True)
    next_expected_import_date = fields.Date(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    onboarding_package_id = fields.Many2one("l10n_am.external.onboarding.package", readonly=True)
    onboarding_status = fields.Selection(
        [
            ("ready_for_operator", "Ready for operator"),
            ("missing_template", "Missing template"),
        ],
        readonly=True,
    )
    trial_balance_template_header_count = fields.Integer(readonly=True)
    general_ledger_template_header_count = fields.Integer(readonly=True)
    has_starter_csv = fields.Boolean(readonly=True)
    source_intake_count = fields.Integer(readonly=True)
    ready_source_intake_count = fields.Integer(readonly=True)
    profile_created_source_intake_count = fields.Integer(readonly=True)
    missing_answer_source_intake_count = fields.Integer(readonly=True)
    action_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_first_source_answers", "Collect first source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("import_first_dataset", "Import first dataset"),
            ("import_due", "Import due"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    action_message = fields.Char(readonly=True)
    import_needed = fields.Boolean(readonly=True)
    answer_needed = fields.Boolean(readonly=True)
    owner_review_needed = fields.Boolean(readonly=True)
    safe_to_import = fields.Boolean(readonly=True)
    allow_odoo_journal_posting = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_daily_import_checklist_line AS (
                WITH profile_rows AS (
                    SELECT
                        profile.id,
                        profile.id AS profile_id,
                        profile.company_id,
                        profile.source_family,
                        profile.import_mode,
                        profile.source_of_record_role,
                        profile.expected_import_frequency,
                        profile.allow_odoo_journal_posting,
                        readiness.latest_published_period_end,
                        readiness.next_expected_import_date,
                        readiness.freshness_status,
                        readiness.reporting_readiness_status,
                        readiness.reporting_ready,
                        package.id AS onboarding_package_id,
                        package.onboarding_status,
                        coalesce(package.trial_balance_template_header_count, 0)::integer AS trial_balance_template_header_count,
                        coalesce(package.general_ledger_template_header_count, 0)::integer AS general_ledger_template_header_count,
                        (
                            coalesce(package.trial_balance_template_csv, '') <> ''
                            AND coalesce(package.general_ledger_template_csv, '') <> ''
                        ) AS has_starter_csv,
                        coalesce(intake_counts.source_intake_count, 0)::integer AS source_intake_count,
                        coalesce(intake_counts.ready_source_intake_count, 0)::integer AS ready_source_intake_count,
                        coalesce(intake_counts.profile_created_source_intake_count, 0)::integer AS profile_created_source_intake_count,
                        coalesce(intake_counts.missing_answer_source_intake_count, 0)::integer AS missing_answer_source_intake_count
                    FROM l10n_am_external_source_profile profile
                    LEFT JOIN l10n_am_external_reporting_readiness_line readiness
                        ON readiness.profile_id = profile.id
                    LEFT JOIN LATERAL (
                        SELECT package.*
                        FROM l10n_am_external_onboarding_package package
                        WHERE package.active
                          AND package.source_family = profile.source_family
                          AND package.import_mode IN (profile.import_mode, 'both')
                        ORDER BY
                            CASE WHEN package.import_mode = profile.import_mode THEN 0 ELSE 1 END,
                            package.id
                        LIMIT 1
                    ) package ON true
                    LEFT JOIN LATERAL (
                        SELECT
                            count(*)::integer AS source_intake_count,
                            count(*) filter (where intake.readiness_status = 'ready_for_profile')::integer AS ready_source_intake_count,
                            count(*) filter (where intake.readiness_status = 'profile_created')::integer AS profile_created_source_intake_count,
                            count(*) filter (where intake.readiness_status = 'missing_answers')::integer AS missing_answer_source_intake_count
                        FROM l10n_am_external_source_intake intake
                        WHERE intake.source_family = profile.source_family
                          AND intake.import_mode IN (profile.import_mode, 'both')
                    ) intake_counts ON true
                    WHERE profile.active
                ),
                checklist AS (
                    SELECT
                        *,
                        CASE
                            WHEN source_of_record_role != 'primary_external'
                                OR expected_import_frequency = 'on_demand'
                            THEN 'not_required'
                            WHEN allow_odoo_journal_posting
                            THEN 'unsafe_configuration'
                            WHEN onboarding_package_id IS NULL
                                OR onboarding_status != 'ready_for_operator'
                                OR NOT has_starter_csv
                            THEN 'missing_onboarding_package'
                            WHEN source_intake_count = 0
                            THEN 'collect_first_source_answers'
                            WHEN missing_answer_source_intake_count > 0
                            THEN 'complete_source_answers'
                            WHEN ready_source_intake_count = 0
                                AND profile_created_source_intake_count = 0
                            THEN 'owner_review_source_intake'
                            WHEN coalesce(freshness_status, 'missing') = 'missing'
                            THEN 'import_first_dataset'
                            WHEN freshness_status = 'stale'
                            THEN 'import_due'
                            WHEN reporting_readiness_status = 'missing_statement_summary'
                            THEN 'review_statement_summary'
                            ELSE 'ready'
                        END AS action_status
                    FROM profile_rows
                )
                SELECT
                    id,
                    profile_id,
                    company_id,
                    source_family,
                    import_mode,
                    source_of_record_role,
                    expected_import_frequency,
                    latest_published_period_end,
                    next_expected_import_date,
                    coalesce(freshness_status, 'missing') AS freshness_status,
                    coalesce(reporting_readiness_status, 'missing_source_data') AS reporting_readiness_status,
                    coalesce(reporting_ready, false) AS reporting_ready,
                    onboarding_package_id,
                    onboarding_status,
                    trial_balance_template_header_count,
                    general_ledger_template_header_count,
                    has_starter_csv,
                    source_intake_count,
                    ready_source_intake_count,
                    profile_created_source_intake_count,
                    missing_answer_source_intake_count,
                    action_status,
                    CASE
                        WHEN action_status = 'not_required'
                        THEN 'No daily external-source import is required for this profile.'
                        WHEN action_status = 'unsafe_configuration'
                        THEN 'Disable Odoo journal posting before using the read-only external-source lane.'
                        WHEN action_status = 'missing_onboarding_package'
                        THEN 'Restore the source onboarding package and starter CSV templates before requesting source exports.'
                        WHEN action_status = 'collect_first_source_answers'
                        THEN 'Open the onboarding package, collect the first source answer template, and create a source-intake packet.'
                        WHEN action_status = 'complete_source_answers'
                        THEN 'Complete the missing required source answers before owner review.'
                        WHEN action_status = 'owner_review_source_intake'
                        THEN 'Owner review is required before the first real source profile/import can proceed.'
                        WHEN action_status = 'import_first_dataset'
                        THEN 'Import the first approved trial-balance/general-ledger dataset for this source.'
                        WHEN action_status = 'import_due'
                        THEN 'Import a fresh external dataset; the latest confirmed source data is stale.'
                        WHEN action_status = 'review_statement_summary'
                        THEN 'Review account mappings/classifications so confirmed source data can produce statement summary rows.'
                        ELSE 'External source data is current and reporting-ready.'
                    END AS action_message,
                    action_status IN ('import_first_dataset', 'import_due') AS import_needed,
                    action_status IN ('collect_first_source_answers', 'complete_source_answers') AS answer_needed,
                    action_status = 'owner_review_source_intake' AS owner_review_needed,
                    action_status IN ('import_first_dataset', 'import_due')
                        AND NOT allow_odoo_journal_posting
                        AND onboarding_status = 'ready_for_operator'
                        AND has_starter_csv AS safe_to_import,
                    allow_odoo_journal_posting
                FROM checklist
            )
        """)


class ArmeniaExternalFirstSourceRequestLine(models.Model):
    _name = "l10n_am.external.first.source.request.line"
    _description = "Armenia External First Source Answer Request"
    _auto = False
    _order = "request_status, source_family, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    action_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_first_source_answers", "Collect first source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("import_first_dataset", "Import first dataset"),
            ("import_due", "Import due"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    request_status = fields.Selection(
        [
            ("collect_answers", "Collect answers"),
            ("complete_answers", "Complete answers"),
            ("owner_review", "Owner review"),
            ("import_ready", "Import ready"),
            ("not_ready", "Not ready"),
            ("not_required", "Not required"),
        ],
        readonly=True,
    )
    request_message = fields.Char(readonly=True)
    onboarding_package_id = fields.Many2one("l10n_am.external.onboarding.package", readonly=True)
    answer_template_id = fields.Many2one("l10n_am.external.source.answer.template", readonly=True)
    question_count = fields.Integer(readonly=True)
    required_question_count = fields.Integer(readonly=True)
    blocking_question_count = fields.Integer(readonly=True)
    family_guidance_count = fields.Integer(readonly=True)
    trial_balance_template_header_count = fields.Integer(readonly=True)
    general_ledger_template_header_count = fields.Integer(readonly=True)
    required_answer_fields = fields.Text(readonly=True)
    has_answer_template = fields.Boolean(readonly=True)
    has_starter_csv = fields.Boolean(readonly=True)
    answer_needed = fields.Boolean(readonly=True)
    owner_review_needed = fields.Boolean(readonly=True)
    import_needed = fields.Boolean(readonly=True)
    safe_to_import = fields.Boolean(readonly=True)
    creates_source_profile = fields.Boolean(readonly=True)
    imports_source_rows = fields.Boolean(readonly=True)
    creates_mappings = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    owner_approval = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_first_source_request_line AS (
                WITH question_fields AS (
                    SELECT
                        checklist.profile_id,
                        string_agg(question.target_field, ', ' ORDER BY question.sequence, question.question_key) AS required_answer_fields
                    FROM l10n_am_external_daily_import_checklist_line checklist
                    JOIN l10n_am_external_source_question question
                        ON question.active
                       AND question.required_for_profile
                       AND question.source_family IN ('all', checklist.source_family)
                       AND (
                            (
                                checklist.import_mode = 'both'
                                AND question.import_mode IN ('both', 'trial_balance', 'general_ledger')
                            )
                            OR (
                                checklist.import_mode != 'both'
                                AND question.import_mode IN ('both', checklist.import_mode)
                            )
                       )
                    GROUP BY checklist.profile_id
                )
                SELECT
                    checklist.profile_id AS id,
                    checklist.profile_id,
                    checklist.company_id,
                    checklist.source_family,
                    checklist.import_mode,
                    checklist.expected_import_frequency,
                    checklist.action_status,
                    CASE
                        WHEN checklist.action_status = 'collect_first_source_answers'
                        THEN 'collect_answers'
                        WHEN checklist.action_status = 'complete_source_answers'
                        THEN 'complete_answers'
                        WHEN checklist.action_status = 'owner_review_source_intake'
                        THEN 'owner_review'
                        WHEN checklist.action_status IN ('import_first_dataset', 'import_due', 'review_statement_summary', 'ready')
                        THEN 'import_ready'
                        WHEN checklist.action_status = 'not_required'
                        THEN 'not_required'
                        ELSE 'not_ready'
                    END AS request_status,
                    CASE
                        WHEN checklist.action_status = 'collect_first_source_answers'
                        THEN 'Collect the first filled source-answer JSON before creating a source-intake packet.'
                        WHEN checklist.action_status = 'complete_source_answers'
                        THEN 'Complete the missing required answers before owner review.'
                        WHEN checklist.action_status = 'owner_review_source_intake'
                        THEN 'Review and approve the filled source-intake packet with the guarded approval wizard.'
                        WHEN checklist.action_status IN ('import_first_dataset', 'import_due')
                        THEN 'Approved source metadata exists; collect the first safe TB/GL source export.'
                        WHEN checklist.action_status = 'review_statement_summary'
                        THEN 'Confirmed source data exists; review statement classifications before reporting.'
                        WHEN checklist.action_status = 'ready'
                        THEN 'The external source is current and reporting-ready.'
                        WHEN checklist.action_status = 'missing_onboarding_package'
                        THEN 'Restore the onboarding package before requesting operator answers.'
                        WHEN checklist.action_status = 'unsafe_configuration'
                        THEN 'Disable Odoo journal posting before using this external source lane.'
                        ELSE 'No first-source answer request is required.'
                    END AS request_message,
                    checklist.onboarding_package_id,
                    package.answer_template_id,
                    coalesce(package.question_count, 0)::integer AS question_count,
                    coalesce(package.required_question_count, 0)::integer AS required_question_count,
                    coalesce(package.blocking_question_count, 0)::integer AS blocking_question_count,
                    coalesce(package.family_guidance_count, 0)::integer AS family_guidance_count,
                    checklist.trial_balance_template_header_count,
                    checklist.general_ledger_template_header_count,
                    coalesce(question_fields.required_answer_fields, '') AS required_answer_fields,
                    package.answer_template_id IS NOT NULL AS has_answer_template,
                    checklist.has_starter_csv,
                    checklist.answer_needed,
                    checklist.owner_review_needed,
                    checklist.import_needed,
                    checklist.safe_to_import,
                    false AS creates_source_profile,
                    false AS imports_source_rows,
                    false AS creates_mappings,
                    false AS confirms_batches,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS owner_approval
                FROM l10n_am_external_daily_import_checklist_line checklist
                LEFT JOIN l10n_am_external_onboarding_package package
                    ON package.id = checklist.onboarding_package_id
                LEFT JOIN question_fields
                    ON question_fields.profile_id = checklist.profile_id
                WHERE checklist.source_of_record_role = 'primary_external'
            )
        """)

    def action_open_answer_template(self):
        self.ensure_one()
        if not self.answer_template_id:
            raise UserError(_("No source answer template is linked to this request."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Source Answer Template"),
            "res_model": "l10n_am.external.source.answer.template",
            "res_id": self.answer_template_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_onboarding_package(self):
        self.ensure_one()
        if not self.onboarding_package_id:
            raise UserError(_("No onboarding package is linked to this request."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Source Onboarding Package"),
            "res_model": "l10n_am.external.onboarding.package",
            "res_id": self.onboarding_package_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_questions(self):
        self.ensure_one()
        if not self.answer_template_id:
            raise UserError(_("No source answer template is linked to this request."))
        return self.answer_template_id.action_open_questions()

    def action_import_answer_template(self):
        self.ensure_one()
        if not self.onboarding_package_id:
            raise UserError(_("No onboarding package is linked to this request."))
        return self.onboarding_package_id.action_import_answer_template()


class ArmeniaExternalDailyImportRunbookLine(models.Model):
    _name = "l10n_am.external.daily.import.runbook.line"
    _description = "Armenia External Daily Import Runbook Line"
    _auto = False
    _order = "safe_to_import, next_action_code, source_family, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_name = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    freshness_tolerance_days = fields.Integer(readonly=True)
    checklist_action_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_first_source_answers", "Collect first source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("import_first_dataset", "Import first dataset"),
            ("import_due", "Import due"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    checklist_action_message = fields.Char(readonly=True)
    checklist_safe_to_import = fields.Boolean(readonly=True)
    checklist_answer_needed = fields.Boolean(readonly=True)
    checklist_owner_review_needed = fields.Boolean(readonly=True)
    checklist_import_needed = fields.Boolean(readonly=True)
    first_source_request_status = fields.Selection(
        [
            ("collect_answers", "Collect answers"),
            ("complete_answers", "Complete answers"),
            ("owner_review", "Owner review"),
            ("import_ready", "Import ready"),
            ("not_ready", "Not ready"),
            ("not_required", "Not required"),
        ],
        readonly=True,
    )
    first_source_request_message = fields.Char(readonly=True)
    first_source_safe_to_import = fields.Boolean(readonly=True)
    source_intake_count = fields.Integer(readonly=True)
    ready_source_intake_count = fields.Integer(readonly=True)
    profile_created_source_intake_count = fields.Integer(readonly=True)
    missing_answer_source_intake_count = fields.Integer(readonly=True)
    onboarding_package_id = fields.Many2one("l10n_am.external.onboarding.package", readonly=True)
    package_status = fields.Selection(
        [
            ("ready_for_operator", "Ready for operator"),
            ("missing_template", "Missing template"),
        ],
        readonly=True,
    )
    answer_template_id = fields.Many2one("l10n_am.external.source.answer.template", readonly=True)
    has_answer_template = fields.Boolean(readonly=True)
    has_starter_csv = fields.Boolean(readonly=True)
    trial_balance_template_header_count = fields.Integer(readonly=True)
    general_ledger_template_header_count = fields.Integer(readonly=True)
    latest_published_run_id = fields.Many2one("l10n_am.external.import.run", readonly=True)
    latest_published_period_end = fields.Date(readonly=True)
    latest_published_at = fields.Datetime(readonly=True)
    next_expected_import_date = fields.Date(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    source_of_record_ready = fields.Boolean(readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    statement_summary_line_count = fields.Integer(readonly=True)
    trial_balance_report_row_count = fields.Integer(readonly=True)
    general_ledger_report_row_count = fields.Integer(readonly=True)
    allow_odoo_journal_posting = fields.Boolean(readonly=True)
    external_source_only = fields.Boolean(readonly=True)
    safe_to_import = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    next_action_code = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_first_source_answers", "Collect first source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("import_first_dataset", "Import first dataset"),
            ("refresh_stale_dataset", "Refresh stale dataset"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    next_action_message = fields.Char(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_daily_import_runbook_line AS (
                SELECT
                    checklist.profile_id AS id,
                    checklist.profile_id,
                    checklist.company_id,
                    profile.name AS source_name,
                    checklist.source_family,
                    checklist.import_mode,
                    checklist.source_of_record_role,
                    checklist.expected_import_frequency,
                    greatest(coalesce(profile.freshness_tolerance_days, 0), 0)::integer AS freshness_tolerance_days,
                    checklist.action_status AS checklist_action_status,
                    checklist.action_message AS checklist_action_message,
                    checklist.safe_to_import AS checklist_safe_to_import,
                    checklist.answer_needed AS checklist_answer_needed,
                    checklist.owner_review_needed AS checklist_owner_review_needed,
                    checklist.import_needed AS checklist_import_needed,
                    request.request_status AS first_source_request_status,
                    request.request_message AS first_source_request_message,
                    coalesce(request.safe_to_import, false) AS first_source_safe_to_import,
                    checklist.source_intake_count,
                    checklist.ready_source_intake_count,
                    checklist.profile_created_source_intake_count,
                    checklist.missing_answer_source_intake_count,
                    checklist.onboarding_package_id,
                    checklist.onboarding_status AS package_status,
                    request.answer_template_id,
                    coalesce(request.has_answer_template, false) AS has_answer_template,
                    checklist.has_starter_csv,
                    checklist.trial_balance_template_header_count,
                    checklist.general_ledger_template_header_count,
                    readiness.latest_published_run_id,
                    readiness.latest_published_period_end,
                    readiness.latest_published_at,
                    readiness.next_expected_import_date,
                    checklist.freshness_status,
                    coalesce(readiness.source_of_record_ready, false) AS source_of_record_ready,
                    checklist.reporting_readiness_status,
                    checklist.reporting_ready,
                    coalesce(readiness.statement_summary_line_count, 0)::integer AS statement_summary_line_count,
                    coalesce(readiness.trial_balance_report_row_count, 0)::integer AS trial_balance_report_row_count,
                    coalesce(readiness.general_ledger_report_row_count, 0)::integer AS general_ledger_report_row_count,
                    checklist.allow_odoo_journal_posting,
                    true AS external_source_only,
                    (
                        checklist.safe_to_import
                        AND coalesce(request.safe_to_import, false)
                        AND checklist.action_status IN ('import_first_dataset', 'import_due')
                        AND NOT checklist.allow_odoo_journal_posting
                    ) AS safe_to_import,
                    false AS creates_odoo_accounting_records,
                    false AS posts_journals,
                    false AS confirms_batches,
                    CASE
                        WHEN checklist.action_status = 'import_due'
                        THEN 'refresh_stale_dataset'
                        ELSE checklist.action_status
                    END AS next_action_code,
                    CASE
                        WHEN checklist.action_status = 'not_required'
                        THEN 'No daily external-source import is required for this profile.'
                        WHEN checklist.action_status = 'unsafe_configuration'
                        THEN 'Disable Odoo journal posting before any external-source operation.'
                        WHEN checklist.action_status = 'missing_onboarding_package'
                        THEN 'Restore the source onboarding package and starter CSV templates.'
                        WHEN checklist.action_status = 'collect_first_source_answers'
                        THEN 'Collect the first filled source-answer JSON before any daily import attempt.'
                        WHEN checklist.action_status = 'complete_source_answers'
                        THEN 'Complete the missing source answers before owner review.'
                        WHEN checklist.action_status = 'owner_review_source_intake'
                        THEN 'Owner approval is required before this source can be used for daily imports.'
                        WHEN checklist.action_status = 'import_first_dataset'
                        THEN 'Safe to parse the first approved TB/GL export into external import review rows; Odoo journal posting remains blocked.'
                        WHEN checklist.action_status = 'import_due'
                        THEN 'Import a fresh external dataset because the latest confirmed source data is stale.'
                        WHEN checklist.action_status = 'review_statement_summary'
                        THEN 'Review mappings/classifications so confirmed source data can feed statements.'
                        ELSE 'External source data is current and reporting-ready.'
                    END AS next_action_message
                FROM l10n_am_external_daily_import_checklist_line checklist
                JOIN l10n_am_external_source_profile profile
                    ON profile.id = checklist.profile_id
                LEFT JOIN l10n_am_external_first_source_request_line request
                    ON request.profile_id = checklist.profile_id
                LEFT JOIN l10n_am_external_reporting_readiness_line readiness
                    ON readiness.profile_id = checklist.profile_id
                WHERE checklist.source_of_record_role = 'primary_external'
            )
        """)


class ArmeniaExternalDailyImportSlaLine(models.Model):
    _name = "l10n_am.external.daily.import.sla.line"
    _description = "Armenia External Daily Import SLA Line"
    _auto = False
    _order = "import_due_today desc, days_overdue desc, sla_status, source_family, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_name = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    daily_schedule_active = fields.Boolean(readonly=True)
    latest_published_period_end = fields.Date(readonly=True)
    latest_published_at = fields.Datetime(readonly=True)
    next_expected_import_date = fields.Date(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    source_of_record_ready = fields.Boolean(readonly=True)
    reporting_ready = fields.Boolean(readonly=True)
    runbook_next_action_code = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_first_source_answers", "Collect first source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("import_first_dataset", "Import first dataset"),
            ("refresh_stale_dataset", "Refresh stale dataset"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    runbook_next_action_message = fields.Char(readonly=True)
    safe_to_import = fields.Boolean(readonly=True)
    sla_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_setup", "Missing setup"),
            ("collect_answers", "Collect answers"),
            ("owner_review", "Owner review"),
            ("first_import_waiting", "First import waiting"),
            ("refresh_due", "Refresh due"),
            ("review_statement_summary", "Review statement summary"),
            ("reporting_ready", "Reporting ready"),
        ],
        readonly=True,
    )
    sla_message = fields.Char(readonly=True)
    import_due_today = fields.Boolean(readonly=True)
    days_overdue = fields.Integer(readonly=True)
    source_intake_count = fields.Integer(readonly=True)
    ready_source_intake_count = fields.Integer(readonly=True)
    adapter_row_count = fields.Integer(readonly=True)
    manual_upload_ready_count = fields.Integer(readonly=True)
    collect_answers_adapter_count = fields.Integer(readonly=True)
    unsafe_adapter_count = fields.Integer(readonly=True)
    pair_row_count = fields.Integer(readonly=True)
    pair_waiting_private_export_count = fields.Integer(readonly=True)
    pair_preflight_ready_count = fields.Integer(readonly=True)
    pair_import_ready_count = fields.Integer(readonly=True)
    published_pair_ready_count = fields.Integer(readonly=True)
    external_source_only = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    creates_import_runs = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    clears_freshness_gate = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_daily_import_sla_line AS (
                WITH import_kind_rows AS (
                    SELECT 'trial_balance'::varchar AS import_kind, 1::integer AS ordinal
                    UNION ALL
                    SELECT 'general_ledger'::varchar AS import_kind, 2::integer AS ordinal
                ),
                adapter_summary AS (
                    SELECT
                        runbook.profile_id,
                        count(*)::integer AS adapter_row_count,
                        count(*) FILTER (
                            WHERE runbook.safe_to_import
                              AND coalesce(intake.delivery_method, 'unknown') = 'manual_upload'
                              AND coalesce(contract.supports_manual_upload, false)
                              AND contract.contract_status = 'manual_upload_ready'
                              AND NOT coalesce(contract.automatic_fetch_enabled, false)
                        )::integer
                            AS manual_upload_ready_count,
                        count(*) FILTER (
                            WHERE coalesce(runbook.source_intake_count, 0) = 0
                               OR runbook.next_action_code = 'collect_first_source_answers'
                        )::integer
                            AS collect_answers_adapter_count,
                        count(*) FILTER (
                            WHERE runbook.next_action_code = 'unsafe_configuration'
                               OR coalesce(contract.automatic_fetch_enabled, false)
                               OR coalesce(contract.network_fetch_attempted, false)
                               OR coalesce(contract.creates_odoo_accounting_records, false)
                               OR coalesce(contract.posts_journals, false)
                               OR coalesce(contract.stores_credentials, false)
                        )::integer AS unsafe_adapter_count
                    FROM l10n_am_external_daily_import_runbook_line runbook
                    JOIN l10n_am_external_source_profile profile
                        ON profile.id = runbook.profile_id
                    JOIN import_kind_rows kind
                        ON profile.import_mode = 'both'
                        OR profile.import_mode = kind.import_kind
                    LEFT JOIN l10n_am_external_adapter_contract contract
                        ON contract.active
                       AND contract.source_family = profile.source_family
                       AND contract.import_kind = kind.import_kind
                    LEFT JOIN LATERAL (
                        SELECT intake.*
                        FROM l10n_am_external_source_intake intake
                        WHERE intake.profile_id = profile.id
                        ORDER BY intake.id DESC
                        LIMIT 1
                    ) intake ON true
                    GROUP BY runbook.profile_id
                ),
                latest_receipt AS (
                    SELECT DISTINCT ON (receipt.profile_id)
                        receipt.profile_id,
                        receipt.next_action_code,
                        receipt.can_proceed_to_guarded_import_review,
                        receipt.odoo_pair_preflight_ready
                    FROM l10n_am_external_private_export_receipt receipt
                    WHERE receipt.active
                    ORDER BY receipt.profile_id, receipt.id DESC
                ),
                latest_trial_balance AS (
                    SELECT DISTINCT ON (batch.profile_id)
                        batch.profile_id,
                        batch.period_end
                    FROM l10n_am_external_import_batch batch
                    WHERE batch.import_kind = 'trial_balance'
                      AND batch.state = 'confirmed'
                    ORDER BY batch.profile_id, batch.period_end DESC, batch.id DESC
                ),
                latest_general_ledger AS (
                    SELECT DISTINCT ON (batch.profile_id)
                        batch.profile_id,
                        batch.period_end
                    FROM l10n_am_external_import_batch batch
                    WHERE batch.import_kind = 'general_ledger'
                      AND batch.state = 'confirmed'
                    ORDER BY batch.profile_id, batch.period_end DESC, batch.id DESC
                ),
                pair_summary AS (
                    SELECT
                        profile.id AS profile_id,
                        1::integer AS pair_row_count,
                        CASE
                            WHEN receipt.next_action_code = 'export_canonical_pair'
                            THEN 1
                            ELSE 0
                        END AS pair_waiting_private_export_count,
                        CASE
                            WHEN coalesce(receipt.can_proceed_to_guarded_import_review, false)
                                 AND NOT coalesce(receipt.odoo_pair_preflight_ready, false)
                            THEN 1
                            ELSE 0
                        END AS pair_preflight_ready_count,
                        CASE
                            WHEN coalesce(receipt.can_proceed_to_guarded_import_review, false)
                                 AND coalesce(receipt.odoo_pair_preflight_ready, false)
                            THEN 1
                            ELSE 0
                        END AS pair_import_ready_count,
                        CASE
                            WHEN tb.period_end IS NOT NULL
                                 AND gl.period_end IS NOT NULL
                                 AND tb.period_end = gl.period_end
                            THEN 1
                            ELSE 0
                        END AS published_pair_ready_count
                    FROM l10n_am_external_source_profile profile
                    LEFT JOIN latest_receipt receipt
                        ON receipt.profile_id = profile.id
                    LEFT JOIN latest_trial_balance tb
                        ON tb.profile_id = profile.id
                    LEFT JOIN latest_general_ledger gl
                        ON gl.profile_id = profile.id
                    WHERE profile.active
                      AND profile.source_of_record_role = 'primary_external'
                      AND profile.import_mode = 'both'
                )
                SELECT
                    runbook.profile_id AS id,
                    runbook.profile_id,
                    runbook.company_id,
                    runbook.source_name,
                    runbook.source_family,
                    runbook.import_mode,
                    runbook.source_of_record_role,
                    runbook.expected_import_frequency,
                    (runbook.expected_import_frequency = 'daily') AS daily_schedule_active,
                    runbook.latest_published_period_end,
                    runbook.latest_published_at,
                    runbook.next_expected_import_date,
                    runbook.freshness_status,
                    runbook.reporting_readiness_status,
                    runbook.source_of_record_ready,
                    runbook.reporting_ready,
                    runbook.next_action_code AS runbook_next_action_code,
                    runbook.next_action_message AS runbook_next_action_message,
                    runbook.safe_to_import,
                    CASE
                        WHEN runbook.next_action_code = 'not_required'
                        THEN 'not_required'
                        WHEN runbook.next_action_code = 'unsafe_configuration'
                        THEN 'unsafe_configuration'
                        WHEN runbook.next_action_code = 'missing_onboarding_package'
                        THEN 'missing_setup'
                        WHEN runbook.next_action_code IN (
                            'collect_first_source_answers',
                            'complete_source_answers'
                        )
                        THEN 'collect_answers'
                        WHEN runbook.next_action_code = 'owner_review_source_intake'
                        THEN 'owner_review'
                        WHEN runbook.next_action_code = 'import_first_dataset'
                        THEN 'first_import_waiting'
                        WHEN runbook.next_action_code = 'refresh_stale_dataset'
                        THEN 'refresh_due'
                        WHEN runbook.next_action_code = 'review_statement_summary'
                        THEN 'review_statement_summary'
                        WHEN runbook.next_action_code = 'ready'
                             OR runbook.reporting_ready
                        THEN 'reporting_ready'
                        ELSE 'missing_setup'
                    END AS sla_status,
                    CASE
                        WHEN runbook.next_action_code = 'not_required'
                        THEN 'No scheduled external import is required for this source.'
                        WHEN runbook.next_action_code = 'unsafe_configuration'
                        THEN 'Configuration is unsafe; disable Odoo journal posting before any source-of-record work.'
                        WHEN runbook.next_action_code = 'missing_onboarding_package'
                        THEN 'Restore the onboarding package, answer template, and starter CSV contract.'
                        WHEN runbook.next_action_code IN (
                            'collect_first_source_answers',
                            'complete_source_answers'
                        )
                        THEN 'Collect or complete the first-source answer packet before the daily import SLA starts.'
                        WHEN runbook.next_action_code = 'owner_review_source_intake'
                        THEN 'Owner review is required before this source can become a daily import lane.'
                        WHEN runbook.next_action_code = 'import_first_dataset'
                        THEN 'First approved TB/GL dataset is waiting; use the guarded adapter or pair queue.'
                        WHEN runbook.next_action_code = 'refresh_stale_dataset'
                        THEN 'A fresh external dataset is due before downstream reporting can rely on this source.'
                        WHEN runbook.next_action_code = 'review_statement_summary'
                        THEN 'Source data exists; review statement mappings before reporting activation.'
                        ELSE 'External source data is current and reporting-ready.'
                    END AS sla_message,
                    (
                        runbook.expected_import_frequency = 'daily'
                        AND runbook.next_expected_import_date IS NOT NULL
                        AND runbook.next_expected_import_date <= current_date
                        AND NOT coalesce(runbook.reporting_ready, false)
                    ) AS import_due_today,
                    CASE
                        WHEN runbook.expected_import_frequency = 'daily'
                             AND runbook.next_expected_import_date IS NOT NULL
                             AND runbook.next_expected_import_date < current_date
                             AND NOT coalesce(runbook.reporting_ready, false)
                        THEN greatest(current_date - runbook.next_expected_import_date, 0)::integer
                        ELSE 0
                    END AS days_overdue,
                    runbook.source_intake_count,
                    runbook.ready_source_intake_count,
                    coalesce(adapter.adapter_row_count, 0)::integer AS adapter_row_count,
                    coalesce(adapter.manual_upload_ready_count, 0)::integer AS manual_upload_ready_count,
                    coalesce(adapter.collect_answers_adapter_count, 0)::integer
                        AS collect_answers_adapter_count,
                    coalesce(adapter.unsafe_adapter_count, 0)::integer AS unsafe_adapter_count,
                    coalesce(pair.pair_row_count, 0)::integer AS pair_row_count,
                    coalesce(pair.pair_waiting_private_export_count, 0)::integer
                        AS pair_waiting_private_export_count,
                    coalesce(pair.pair_preflight_ready_count, 0)::integer
                        AS pair_preflight_ready_count,
                    coalesce(pair.pair_import_ready_count, 0)::integer AS pair_import_ready_count,
                    coalesce(pair.published_pair_ready_count, 0)::integer AS published_pair_ready_count,
                    true AS external_source_only,
                    false AS imports_files,
                    false AS creates_import_runs,
                    false AS confirms_batches,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS calls_external_services,
                    false AS stores_credentials,
                    false AS clears_freshness_gate
                FROM l10n_am_external_daily_import_runbook_line runbook
                LEFT JOIN adapter_summary adapter
                    ON adapter.profile_id = runbook.profile_id
                LEFT JOIN pair_summary pair
                    ON pair.profile_id = runbook.profile_id
            )
        """)

    def action_open_runbook(self):
        self.ensure_one()
        runbook = self.env["l10n_am.external.daily.import.runbook.line"].search([
            ("profile_id", "=", self.profile_id.id),
        ], limit=1)
        if not runbook:
            raise UserError(_("No daily import runbook row is linked to this SLA row."))
        action = self.env.ref(
            "l10n_am_external_finance.external_daily_import_runbook_line_action"
        ).read()[0]
        action.update({
            "res_id": runbook.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        })
        return action

    def action_open_adapter_queue(self):
        self.ensure_one()
        action = self.env.ref(
            "l10n_am_external_finance.external_daily_import_adapter_line_action"
        ).read()[0]
        action.update({
            "domain": [("profile_id", "=", self.profile_id.id)],
            "context": {"search_default_group_import_kind": 1},
        })
        return action

    def action_open_pair_readiness(self):
        self.ensure_one()
        action = self.env.ref(
            "l10n_am_external_finance.external_daily_import_pair_line_action"
        ).read()[0]
        action.update({
            "domain": [("profile_id", "=", self.profile_id.id)],
            "context": {"search_default_group_profile": 1},
        })
        return action


class ArmeniaExternalDailyImportAdapterLine(models.Model):
    _name = "l10n_am.external.daily.import.adapter.line"
    _description = "Armenia External Daily Import Adapter Line"
    _auto = False
    _order = "next_action_code, source_family, import_kind, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_name = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    import_wizard_model = fields.Char(readonly=True)
    source_of_record_role = fields.Selection(
        [
            ("primary_external", "Primary external source of record"),
            ("parallel_reference", "Parallel reference source"),
            ("not_source", "Not a source of record"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    suggested_period_start = fields.Date(readonly=True)
    suggested_period_end = fields.Date(readonly=True)
    delivery_method = fields.Selection(
        [
            ("manual_upload", "Manual upload"),
            ("shared_folder", "Shared folder"),
            ("sftp", "SFTP"),
            ("api", "API"),
            ("email", "Email"),
            ("unknown", "Unknown"),
        ],
        readonly=True,
    )
    file_format = fields.Selection(
        [
            ("csv", "CSV"),
            ("xlsx", "Excel"),
            ("xml", "XML"),
            ("json", "JSON"),
            ("api", "API response"),
            ("unknown", "Unknown"),
        ],
        readonly=True,
    )
    adapter_kind = fields.Selection(
        [
            ("pending_source_answers", "Pending source answers"),
            ("manual_upload", "Manual upload"),
            ("shared_folder", "Shared folder"),
            ("sftp", "SFTP"),
            ("api", "API"),
            ("email", "Email"),
        ],
        readonly=True,
    )
    checklist_action_status = fields.Char(readonly=True)
    runbook_next_action_code = fields.Char(readonly=True)
    next_action_code = fields.Selection(
        [
            ("collect_source_answers", "Collect source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("manual_upload_ready", "Manual upload ready"),
            ("connector_contract_required", "Connector contract required"),
            ("review_statement_summary", "Review statement summary"),
            ("ready", "Ready"),
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
        ],
        readonly=True,
    )
    next_action_message = fields.Char(readonly=True)
    onboarding_package_id = fields.Many2one("l10n_am.external.onboarding.package", readonly=True)
    has_answer_template = fields.Boolean(readonly=True)
    has_starter_csv = fields.Boolean(readonly=True)
    source_intake_count = fields.Integer(readonly=True)
    ready_source_intake_count = fields.Integer(readonly=True)
    profile_created_source_intake_count = fields.Integer(readonly=True)
    latest_published_period_end = fields.Date(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    adapter_contract_id = fields.Many2one("l10n_am.external.adapter.contract", readonly=True)
    adapter_contract_status = fields.Selection(
        [
            ("manual_upload_ready", "Guarded manual upload ready"),
            ("connector_contract_required", "Connector contract required"),
            ("disabled", "Disabled"),
        ],
        readonly=True,
    )
    adapter_contract_required_header_count = fields.Integer(readonly=True)
    adapter_contract_manual_upload_ready = fields.Boolean(readonly=True)
    adapter_contract_automatic_fetch_enabled = fields.Boolean(readonly=True)
    safe_to_prepare_file = fields.Boolean(readonly=True)
    connector_contract_required = fields.Boolean(readonly=True)
    automatic_fetch_enabled = fields.Boolean(readonly=True)
    network_fetch_attempted = fields.Boolean(readonly=True)
    creates_import_run = fields.Boolean(readonly=True)
    creates_import_batch = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_daily_import_adapter_line AS (
                WITH import_kind_rows AS (
                    SELECT 'trial_balance'::varchar AS import_kind, 1::integer AS ordinal
                    UNION ALL
                    SELECT 'general_ledger'::varchar AS import_kind, 2::integer AS ordinal
                ),
                profile_rows AS (
                    SELECT
                        profile.*,
                        kind.import_kind,
                        kind.ordinal
                    FROM l10n_am_external_source_profile profile
                    JOIN import_kind_rows kind
                      ON profile.import_mode = 'both'
                      OR profile.import_mode = kind.import_kind
                    WHERE profile.active
                      AND profile.source_of_record_role = 'primary_external'
                )
                SELECT
                    (profile.id * 10 + profile.ordinal) AS id,
                    profile.id AS profile_id,
                    profile.company_id,
                    profile.name AS source_name,
                    profile.source_family,
                    profile.import_kind,
                    profile.import_mode,
                    CASE
                        WHEN profile.import_kind = 'trial_balance'
                        THEN 'l10n_am.external.trial.balance.import.wizard'
                        ELSE 'l10n_am.external.general.ledger.import.wizard'
                    END AS import_wizard_model,
                    profile.source_of_record_role,
                    profile.expected_import_frequency,
                    CASE
                        WHEN profile.expected_import_frequency = 'daily'
                        THEN current_date - 1
                        ELSE current_date
                    END AS suggested_period_start,
                    CASE
                        WHEN profile.expected_import_frequency = 'daily'
                        THEN current_date - 1
                        ELSE current_date
                    END AS suggested_period_end,
                    coalesce(intake.delivery_method, 'unknown') AS delivery_method,
                    coalesce(intake.file_format, 'unknown') AS file_format,
                    CASE
                        WHEN coalesce(runbook.source_intake_count, 0) = 0
                        THEN 'pending_source_answers'
                        WHEN coalesce(intake.delivery_method, 'unknown') IN ('manual_upload', 'shared_folder', 'sftp', 'api', 'email')
                        THEN intake.delivery_method
                        ELSE 'pending_source_answers'
                    END AS adapter_kind,
                    runbook.checklist_action_status,
                    runbook.next_action_code AS runbook_next_action_code,
                    CASE
                        WHEN runbook.next_action_code = 'unsafe_configuration'
                        THEN 'unsafe_configuration'
                        WHEN runbook.next_action_code = 'not_required'
                        THEN 'not_required'
                        WHEN coalesce(runbook.source_intake_count, 0) = 0
                            OR runbook.next_action_code = 'collect_first_source_answers'
                        THEN 'collect_source_answers'
                        WHEN runbook.next_action_code = 'complete_source_answers'
                        THEN 'complete_source_answers'
                        WHEN runbook.next_action_code = 'owner_review_source_intake'
                        THEN 'owner_review_source_intake'
                        WHEN runbook.next_action_code = 'review_statement_summary'
                        THEN 'review_statement_summary'
                        WHEN runbook.next_action_code = 'ready'
                        THEN 'ready'
                        WHEN runbook.safe_to_import
                            AND coalesce(intake.delivery_method, 'unknown') = 'manual_upload'
                        THEN 'manual_upload_ready'
                        WHEN runbook.safe_to_import
                            AND coalesce(intake.delivery_method, 'unknown') IN ('shared_folder', 'sftp', 'api', 'email')
                        THEN 'connector_contract_required'
                        ELSE 'collect_source_answers'
                    END AS next_action_code,
                    CASE
                        WHEN runbook.next_action_code = 'unsafe_configuration'
                        THEN 'Disable Odoo journal posting before configuring a daily import adapter.'
                        WHEN runbook.next_action_code = 'not_required'
                        THEN 'No daily adapter row is required for this source profile.'
                        WHEN coalesce(runbook.source_intake_count, 0) = 0
                            OR runbook.next_action_code = 'collect_first_source_answers'
                        THEN 'Collect first-source answers before preparing a daily TB/GL adapter.'
                        WHEN runbook.next_action_code = 'complete_source_answers'
                        THEN 'Complete the missing source answers before adapter setup.'
                        WHEN runbook.next_action_code = 'owner_review_source_intake'
                        THEN 'Owner approval is required before this source can feed daily imports.'
                        WHEN runbook.next_action_code = 'review_statement_summary'
                        THEN 'Review statement mappings before relying on this dataset for reporting.'
                        WHEN runbook.next_action_code = 'ready'
                        THEN 'The latest external data is reporting-ready.'
                        WHEN runbook.safe_to_import
                            AND coalesce(intake.delivery_method, 'unknown') = 'manual_upload'
                        THEN 'Manual upload can open the guarded import wizard; it still creates only external review rows.'
                        WHEN runbook.safe_to_import
                            AND coalesce(intake.delivery_method, 'unknown') IN ('shared_folder', 'sftp', 'api', 'email')
                        THEN 'A connector contract is required before automatic fetch is enabled.'
                        ELSE 'Collect first-source answers before preparing a daily TB/GL adapter.'
                    END AS next_action_message,
                    runbook.onboarding_package_id,
                    runbook.has_answer_template,
                    runbook.has_starter_csv,
                    runbook.source_intake_count,
                    runbook.ready_source_intake_count,
                    runbook.profile_created_source_intake_count,
                    runbook.latest_published_period_end,
                    runbook.freshness_status,
                    runbook.reporting_ready,
                    contract.id AS adapter_contract_id,
                    contract.contract_status AS adapter_contract_status,
                    coalesce(contract.required_header_count, 0)::integer AS adapter_contract_required_header_count,
                    coalesce(contract.supports_manual_upload, false)
                        AND contract.contract_status = 'manual_upload_ready'
                        AND NOT coalesce(contract.automatic_fetch_enabled, false)
                    AS adapter_contract_manual_upload_ready,
                    coalesce(contract.automatic_fetch_enabled, false) AS adapter_contract_automatic_fetch_enabled,
                    (
                        runbook.safe_to_import
                        AND coalesce(intake.delivery_method, 'unknown') = 'manual_upload'
                        AND coalesce(contract.supports_manual_upload, false)
                        AND contract.contract_status = 'manual_upload_ready'
                        AND NOT coalesce(contract.automatic_fetch_enabled, false)
                    ) AS safe_to_prepare_file,
                    (
                        runbook.safe_to_import
                        AND coalesce(intake.delivery_method, 'unknown') IN ('shared_folder', 'sftp', 'api', 'email')
                    ) AS connector_contract_required,
                    false AS automatic_fetch_enabled,
                    false AS network_fetch_attempted,
                    false AS creates_import_run,
                    false AS creates_import_batch,
                    false AS posts_journals,
                    false AS stores_credentials
                FROM profile_rows profile
                JOIN l10n_am_external_daily_import_runbook_line runbook
                    ON runbook.profile_id = profile.id
                LEFT JOIN l10n_am_external_adapter_contract contract
                    ON contract.active
                   AND contract.source_family = profile.source_family
                   AND contract.import_kind = profile.import_kind
                LEFT JOIN LATERAL (
                    SELECT intake.*
                    FROM l10n_am_external_source_intake intake
                    WHERE intake.profile_id = profile.id
                    ORDER BY intake.id DESC
                    LIMIT 1
                ) intake ON true
            )
        """)

    def action_open_manual_import_wizard(self):
        self.ensure_one()
        if not self.safe_to_prepare_file:
            raise UserError(_(
                "This daily import adapter is not ready for manual upload yet: %(message)s",
                message=self.next_action_message or _("review the adapter queue"),
            ))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Daily Import"),
            "res_model": self.import_wizard_model,
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_profile_id": self.profile_id.id,
                "default_period_start": self.suggested_period_start,
                "default_period_end": self.suggested_period_end,
            },
        }

    def action_open_adapter_contract(self):
        self.ensure_one()
        if not self.adapter_contract_id:
            raise UserError(_("No source adapter contract is linked to this daily adapter row."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Adapter Contract"),
            "res_model": "l10n_am.external.adapter.contract",
            "res_id": self.adapter_contract_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaExternalDailyImportPairLine(models.Model):
    _name = "l10n_am.external.daily.import.pair.line"
    _description = "Armenia External Daily TB/GL Pair Readiness Line"
    _auto = False
    _order = "pair_next_action_code, source_family, profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_name = fields.Char(readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    suggested_period_start = fields.Date(readonly=True)
    suggested_period_end = fields.Date(readonly=True)
    runbook_next_action_code = fields.Char(readonly=True)
    checklist_action_status = fields.Char(readonly=True)
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    trial_balance_adapter_id = fields.Many2one("l10n_am.external.daily.import.adapter.line", readonly=True)
    general_ledger_adapter_id = fields.Many2one("l10n_am.external.daily.import.adapter.line", readonly=True)
    trial_balance_contract_id = fields.Many2one("l10n_am.external.adapter.contract", readonly=True)
    general_ledger_contract_id = fields.Many2one("l10n_am.external.adapter.contract", readonly=True)
    trial_balance_required_header_count = fields.Integer(readonly=True)
    general_ledger_required_header_count = fields.Integer(readonly=True)
    trial_balance_manual_upload_ready = fields.Boolean(readonly=True)
    general_ledger_manual_upload_ready = fields.Boolean(readonly=True)
    pair_contracts_ready = fields.Boolean(readonly=True)
    pair_manual_upload_ready = fields.Boolean(readonly=True)
    latest_private_export_receipt_id = fields.Many2one(
        "l10n_am.external.private.export.receipt",
        readonly=True,
    )
    private_receipt_status = fields.Selection(
        [
            ("waiting_for_private_exports", "Waiting for private exports"),
            ("waiting_for_complete_private_export_pair", "Waiting for complete export pair"),
            ("private_exports_ready_for_guarded_import_review", "Ready for guarded import review"),
            ("blocked_private_export_preflight_failed", "Blocked by private export preflight"),
        ],
        readonly=True,
    )
    private_receipt_next_action_code = fields.Char(readonly=True)
    private_export_pair_ready = fields.Boolean(readonly=True)
    private_evidence_directory_status = fields.Selection(
        [
            ("missing_private_evidence_directory", "Missing private evidence directory"),
            ("blocked_private_evidence_location_not_directory", "Private evidence location is not a directory"),
            ("waiting_for_canonical_pair_files", "Waiting for canonical pair files"),
            ("canonical_pair_candidates_present", "Canonical pair candidates present"),
        ],
        readonly=True,
    )
    private_evidence_directory_next_action_code = fields.Selection(
        [
            ("create_private_evidence_directory", "Create private evidence directory"),
            ("replace_private_evidence_location_with_directory", "Replace location with directory"),
            ("place_canonical_private_exports", "Place canonical private exports"),
            ("run_private_preflight_with_explicit_paths", "Run private preflight with explicit paths"),
        ],
        readonly=True,
    )
    private_evidence_directory_exists = fields.Boolean(readonly=True)
    private_evidence_directory_is_directory = fields.Boolean(readonly=True)
    private_evidence_directory_gitignored = fields.Boolean(readonly=True)
    private_evidence_directory_file_count = fields.Integer(readonly=True)
    canonical_trial_balance_candidate_count = fields.Integer(readonly=True)
    canonical_general_ledger_candidate_count = fields.Integer(readonly=True)
    canonical_pair_candidate_ready = fields.Boolean(readonly=True)
    odoo_pair_preflight_status = fields.Selection(
        [
            ("waiting_for_odoo_pair_preflight", "Waiting for Odoo pair preflight"),
            ("odoo_pair_preflight_ready", "Odoo pair preflight ready"),
            ("blocked_odoo_pair_preflight_failed", "Blocked by Odoo pair preflight"),
        ],
        readonly=True,
    )
    odoo_pair_preflight_ready = fields.Boolean(readonly=True)
    private_review_batch_count = fields.Integer(readonly=True)
    latest_trial_balance_batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    latest_general_ledger_batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    latest_trial_balance_period_end = fields.Date(readonly=True)
    latest_general_ledger_period_end = fields.Date(readonly=True)
    published_pair_period_end = fields.Date(readonly=True)
    published_pair_batch_count = fields.Integer(readonly=True)
    published_pair_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_pair", "Missing TB/GL pair"),
            ("missing_trial_balance", "Missing trial balance"),
            ("missing_general_ledger", "Missing general ledger"),
            ("period_mismatch", "Period mismatch"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    published_pair_ready = fields.Boolean(readonly=True)
    pair_next_action_code = fields.Selection(
        [
            ("not_required", "Not required"),
            ("unsafe_configuration", "Unsafe configuration"),
            ("missing_onboarding_package", "Missing onboarding package"),
            ("collect_source_answers", "Collect source answers"),
            ("complete_source_answers", "Complete source answers"),
            ("owner_review_source_intake", "Owner review source intake"),
            ("pair_contract_review", "Review pair contracts"),
            ("export_canonical_pair", "Export canonical TB/GL pair"),
            ("run_private_preflight", "Run private export preflight"),
            ("review_private_export_errors", "Review private export errors"),
            ("run_pair_preflight", "Run pair preflight"),
            ("review_odoo_pair_preflight_errors", "Review Odoo pair preflight errors"),
            ("run_guarded_pair_import", "Run guarded pair import"),
            ("review_statement_summary", "Review statement summary"),
            ("review_published_pair", "Review published TB/GL pair"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    pair_next_action_message = fields.Char(readonly=True)
    safe_to_open_pair_preflight = fields.Boolean(readonly=True)
    safe_to_open_pair_import = fields.Boolean(readonly=True)
    automatic_fetch_enabled = fields.Boolean(readonly=True)
    network_fetch_attempted = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    clears_external_freshness_gate = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_daily_import_pair_line AS (
                WITH latest_receipt AS (
                    SELECT DISTINCT ON (receipt.profile_id)
                        receipt.id,
                        receipt.profile_id,
                        receipt.receipt_status,
                        receipt.next_action_code,
                        receipt.can_proceed_to_guarded_import_review,
                        receipt.private_evidence_directory_status,
                        receipt.private_evidence_directory_next_action_code,
                        receipt.private_evidence_directory_exists,
                        receipt.private_evidence_directory_is_directory,
                        receipt.private_evidence_directory_gitignored,
                        receipt.private_evidence_directory_file_count,
                        receipt.canonical_trial_balance_candidate_count,
                        receipt.canonical_general_ledger_candidate_count,
                        receipt.canonical_pair_candidate_ready,
                        receipt.odoo_pair_preflight_status,
                        receipt.odoo_pair_preflight_ready,
                        coalesce(batch_counts.review_batch_count, 0)::integer AS review_batch_count
                    FROM l10n_am_external_private_export_receipt receipt
                    LEFT JOIN LATERAL (
                        SELECT count(*)::integer AS review_batch_count
                        FROM l10n_am_external_import_batch batch
                        WHERE batch.private_export_receipt_id = receipt.id
                    ) batch_counts ON true
                    WHERE receipt.active
                    ORDER BY receipt.profile_id, receipt.id DESC
                ),
                latest_confirmed_trial_balance AS (
                    SELECT DISTINCT ON (batch.profile_id)
                        batch.profile_id,
                        run.id AS run_id,
                        batch.id AS batch_id,
                        batch.period_end,
                        run.finished_at
                    FROM l10n_am_external_import_run run
                    JOIN l10n_am_external_import_batch batch
                        ON batch.id = run.batch_id
                    WHERE run.import_kind = 'trial_balance'
                      AND run.state = 'parsed'
                      AND batch.state = 'confirmed'
                    ORDER BY
                        batch.profile_id,
                        batch.period_end DESC,
                        run.finished_at DESC NULLS LAST,
                        run.id DESC
                ),
                latest_confirmed_general_ledger AS (
                    SELECT DISTINCT ON (batch.profile_id)
                        batch.profile_id,
                        run.id AS run_id,
                        batch.id AS batch_id,
                        batch.period_end,
                        run.finished_at
                    FROM l10n_am_external_import_run run
                    JOIN l10n_am_external_import_batch batch
                        ON batch.id = run.batch_id
                    WHERE run.import_kind = 'general_ledger'
                      AND run.state = 'parsed'
                      AND batch.state = 'confirmed'
                    ORDER BY
                        batch.profile_id,
                        batch.period_end DESC,
                        run.finished_at DESC NULLS LAST,
                        run.id DESC
                ),
                pair_rows AS (
                    SELECT
                        runbook.profile_id AS id,
                        runbook.profile_id,
                        runbook.company_id,
                        runbook.source_name,
                        runbook.source_family,
                        runbook.import_mode,
                        runbook.expected_import_frequency,
                        coalesce(tb.suggested_period_start, gl.suggested_period_start) AS suggested_period_start,
                        coalesce(tb.suggested_period_end, gl.suggested_period_end) AS suggested_period_end,
                        runbook.next_action_code AS runbook_next_action_code,
                        runbook.checklist_action_status,
                        runbook.freshness_status,
                        runbook.reporting_readiness_status,
                        runbook.reporting_ready,
                        tb.id AS trial_balance_adapter_id,
                        gl.id AS general_ledger_adapter_id,
                        tb.adapter_contract_id AS trial_balance_contract_id,
                        gl.adapter_contract_id AS general_ledger_contract_id,
                        coalesce(tb.adapter_contract_required_header_count, 0)::integer AS trial_balance_required_header_count,
                        coalesce(gl.adapter_contract_required_header_count, 0)::integer AS general_ledger_required_header_count,
                        coalesce(tb.adapter_contract_manual_upload_ready, false) AS trial_balance_manual_upload_ready,
                        coalesce(gl.adapter_contract_manual_upload_ready, false) AS general_ledger_manual_upload_ready,
                        (
                            tb.adapter_contract_id IS NOT NULL
                            AND gl.adapter_contract_id IS NOT NULL
                            AND coalesce(tb.adapter_contract_manual_upload_ready, false)
                            AND coalesce(gl.adapter_contract_manual_upload_ready, false)
                            AND NOT coalesce(tb.adapter_contract_automatic_fetch_enabled, false)
                            AND NOT coalesce(gl.adapter_contract_automatic_fetch_enabled, false)
                        ) AS pair_contracts_ready,
                        (
                            runbook.safe_to_import
                            AND tb.safe_to_prepare_file
                            AND gl.safe_to_prepare_file
                        ) AS pair_manual_upload_ready,
                        receipt.id AS latest_private_export_receipt_id,
                        receipt.receipt_status AS private_receipt_status,
                        receipt.next_action_code AS private_receipt_next_action_code,
                        coalesce(receipt.can_proceed_to_guarded_import_review, false) AS private_export_pair_ready,
                        receipt.private_evidence_directory_status,
                        receipt.private_evidence_directory_next_action_code,
                        coalesce(receipt.private_evidence_directory_exists, false) AS private_evidence_directory_exists,
                        coalesce(receipt.private_evidence_directory_is_directory, false) AS private_evidence_directory_is_directory,
                        coalesce(receipt.private_evidence_directory_gitignored, false) AS private_evidence_directory_gitignored,
                        coalesce(receipt.private_evidence_directory_file_count, 0)::integer AS private_evidence_directory_file_count,
                        coalesce(receipt.canonical_trial_balance_candidate_count, 0)::integer AS canonical_trial_balance_candidate_count,
                        coalesce(receipt.canonical_general_ledger_candidate_count, 0)::integer AS canonical_general_ledger_candidate_count,
                        coalesce(receipt.canonical_pair_candidate_ready, false) AS canonical_pair_candidate_ready,
                        receipt.odoo_pair_preflight_status,
                        coalesce(receipt.odoo_pair_preflight_ready, false) AS odoo_pair_preflight_ready,
                        coalesce(receipt.review_batch_count, 0)::integer AS private_review_batch_count,
                        published_tb.batch_id AS latest_trial_balance_batch_id,
                        published_gl.batch_id AS latest_general_ledger_batch_id,
                        published_tb.period_end AS latest_trial_balance_period_end,
                        published_gl.period_end AS latest_general_ledger_period_end,
                        CASE
                            WHEN published_tb.period_end = published_gl.period_end
                            THEN published_tb.period_end
                            ELSE NULL
                        END AS published_pair_period_end,
                        (
                            CASE WHEN published_tb.batch_id IS NOT NULL THEN 1 ELSE 0 END
                            + CASE WHEN published_gl.batch_id IS NOT NULL THEN 1 ELSE 0 END
                        )::integer AS published_pair_batch_count,
                        CASE
                            WHEN runbook.import_mode != 'both'
                            THEN 'not_required'
                            WHEN published_tb.batch_id IS NULL
                             AND published_gl.batch_id IS NULL
                            THEN 'missing_pair'
                            WHEN published_tb.batch_id IS NULL
                            THEN 'missing_trial_balance'
                            WHEN published_gl.batch_id IS NULL
                            THEN 'missing_general_ledger'
                            WHEN published_tb.period_end != published_gl.period_end
                            THEN 'period_mismatch'
                            ELSE 'ready'
                        END AS published_pair_status,
                        coalesce(
                            published_tb.batch_id IS NOT NULL
                            AND published_gl.batch_id IS NOT NULL
                            AND published_tb.period_end = published_gl.period_end,
                            false
                        ) AS published_pair_ready
                    FROM l10n_am_external_daily_import_runbook_line runbook
                    LEFT JOIN l10n_am_external_daily_import_adapter_line tb
                        ON tb.profile_id = runbook.profile_id
                       AND tb.import_kind = 'trial_balance'
                    LEFT JOIN l10n_am_external_daily_import_adapter_line gl
                        ON gl.profile_id = runbook.profile_id
                       AND gl.import_kind = 'general_ledger'
                    LEFT JOIN latest_receipt receipt
                        ON receipt.profile_id = runbook.profile_id
                    LEFT JOIN latest_confirmed_trial_balance published_tb
                        ON published_tb.profile_id = runbook.profile_id
                    LEFT JOIN latest_confirmed_general_ledger published_gl
                        ON published_gl.profile_id = runbook.profile_id
                    WHERE runbook.source_of_record_role = 'primary_external'
                )
                SELECT
                    *,
                    CASE
                        WHEN import_mode != 'both'
                        THEN 'not_required'
                        WHEN runbook_next_action_code = 'unsafe_configuration'
                        THEN 'unsafe_configuration'
                        WHEN runbook_next_action_code = 'missing_onboarding_package'
                        THEN 'missing_onboarding_package'
                        WHEN runbook_next_action_code = 'collect_first_source_answers'
                        THEN 'collect_source_answers'
                        WHEN runbook_next_action_code = 'complete_source_answers'
                        THEN 'complete_source_answers'
                        WHEN runbook_next_action_code = 'owner_review_source_intake'
                        THEN 'owner_review_source_intake'
                        WHEN runbook_next_action_code = 'review_statement_summary'
                        THEN 'review_statement_summary'
                        WHEN runbook_next_action_code = 'ready'
                         AND published_pair_status != 'ready'
                        THEN 'review_published_pair'
                        WHEN runbook_next_action_code = 'ready'
                        THEN 'ready'
                        WHEN NOT pair_contracts_ready
                        THEN 'pair_contract_review'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code IN ('export_canonical_pair', 'run_private_preflight')
                        THEN private_receipt_next_action_code
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'review_private_export_errors'
                        THEN 'review_private_export_errors'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'review_odoo_pair_preflight_errors'
                        THEN 'review_odoo_pair_preflight_errors'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_export_pair_ready
                            AND NOT odoo_pair_preflight_ready
                        THEN 'run_pair_preflight'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_export_pair_ready
                            AND odoo_pair_preflight_ready
                            AND private_receipt_next_action_code = 'run_guarded_pair_import'
                        THEN 'run_guarded_pair_import'
                        WHEN pair_manual_upload_ready
                        THEN 'run_pair_preflight'
                        ELSE 'collect_source_answers'
                    END AS pair_next_action_code,
                    CASE
                        WHEN import_mode != 'both'
                        THEN 'This source profile is not configured for paired TB/GL import.'
                        WHEN runbook_next_action_code = 'unsafe_configuration'
                        THEN 'Disable Odoo journal posting before any paired external-source operation.'
                        WHEN runbook_next_action_code = 'missing_onboarding_package'
                        THEN 'Restore the onboarding package and starter CSV templates before paired import preparation.'
                        WHEN runbook_next_action_code = 'collect_first_source_answers'
                        THEN 'Collect first-source answers before preparing a daily TB/GL pair.'
                        WHEN runbook_next_action_code = 'complete_source_answers'
                        THEN 'Complete missing source answers before owner review and paired import preparation.'
                        WHEN runbook_next_action_code = 'owner_review_source_intake'
                        THEN 'Owner approval is required before this source can feed daily paired imports.'
                        WHEN runbook_next_action_code = 'review_statement_summary'
                        THEN 'Review statement mappings before relying on this paired dataset for reporting.'
                        WHEN runbook_next_action_code = 'ready'
                         AND published_pair_status != 'ready'
                        THEN 'Confirm both trial-balance and general-ledger batches for the same period before treating this paired source as complete.'
                        WHEN runbook_next_action_code = 'ready'
                        THEN 'The latest external paired data is reporting-ready.'
                        WHEN NOT pair_contracts_ready
                        THEN 'Review the trial-balance and general-ledger adapter contracts before paired import preparation.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'export_canonical_pair'
                        THEN 'Export the canonical private trial-balance and general-ledger files before Odoo pair preflight.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'run_private_preflight'
                        THEN 'Run private export preflight before Odoo pair preflight or guarded import review.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'review_private_export_errors'
                        THEN 'Review private export preflight errors and regenerate the source-system TB/GL pair.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_receipt_next_action_code = 'review_odoo_pair_preflight_errors'
                        THEN 'Review Odoo pair preflight errors, fix the source exports, and rerun pair preflight.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_export_pair_ready
                            AND NOT odoo_pair_preflight_ready
                        THEN 'Run Odoo TB/GL pair preflight from the private export receipt.'
                        WHEN latest_private_export_receipt_id IS NOT NULL
                            AND private_export_pair_ready
                            AND odoo_pair_preflight_ready
                            AND private_receipt_next_action_code = 'run_guarded_pair_import'
                        THEN 'Open guarded TB/GL pair import review; it creates draft external review batches only.'
                        WHEN pair_manual_upload_ready
                        THEN 'Run TB/GL pair preflight before opening guarded import review.'
                        ELSE 'Collect first-source answers before preparing a daily TB/GL pair.'
                    END AS pair_next_action_message,
                    (
                        pair_manual_upload_ready
                        AND (
                            latest_private_export_receipt_id IS NULL
                            OR private_export_pair_ready
                        )
                    ) AS safe_to_open_pair_preflight,
                    (
                        pair_manual_upload_ready
                        AND (
                            latest_private_export_receipt_id IS NULL
                            OR (
                                private_export_pair_ready
                                AND odoo_pair_preflight_ready
                                AND private_receipt_next_action_code = 'run_guarded_pair_import'
                            )
                        )
                    ) AS safe_to_open_pair_import,
                    false AS automatic_fetch_enabled,
                    false AS network_fetch_attempted,
                    false AS stores_credentials,
                    false AS creates_odoo_accounting_records,
                    false AS posts_journals,
                    false AS clears_external_freshness_gate
                FROM pair_rows
            )
        """)

    def action_open_pair_preflight_wizard(self):
        self.ensure_one()
        if not self.safe_to_open_pair_preflight:
            raise UserError(_(
                "This TB/GL pair is not ready for preflight yet: %(message)s",
                message=self.pair_next_action_message or _("review the pair readiness row"),
            ))
        if self.latest_private_export_receipt_id:
            return self.latest_private_export_receipt_id.action_open_pair_preflight_wizard()
        return self.profile_id.action_open_pair_preflight_wizard()

    def action_open_pair_import_wizard(self):
        self.ensure_one()
        if not self.safe_to_open_pair_import:
            raise UserError(_(
                "This TB/GL pair is not ready for guarded import review yet: %(message)s",
                message=self.pair_next_action_message or _("review the pair readiness row"),
            ))
        if self.latest_private_export_receipt_id:
            return self.latest_private_export_receipt_id.action_open_pair_import_wizard()
        return self.profile_id.action_open_pair_import_wizard()

    def action_open_private_export_receipt(self):
        self.ensure_one()
        if not self.latest_private_export_receipt_id:
            raise UserError(_("No private export receipt is linked to this pair readiness row."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": self.latest_private_export_receipt_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_source_profile(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Profile"),
            "res_model": "l10n_am.external.source.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_canonical_export_request(self):
        self.ensure_one()
        if not self.latest_private_export_receipt_id:
            raise UserError(_("No private export receipt is linked to this pair readiness row."))
        return self.latest_private_export_receipt_id.action_open_canonical_export_request()

    def action_open_private_export_request_lines(self):
        self.ensure_one()
        if not self.latest_private_export_receipt_id:
            raise UserError(_("No private export receipt is linked to this pair readiness row."))
        return self.latest_private_export_receipt_id.action_open_private_export_request_lines()


class ArmeniaExternalBalanceSheetLine(models.Model):
    _name = "l10n_am.external.balance.sheet.line"
    _description = "Armenia External Balance Sheet Line"
    _auto = False
    _order = "period_end desc, statement_section, statement_subsection, id"

    readiness_id = fields.Many2one("l10n_am.external.reporting.readiness.line", readonly=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    statement_section = fields.Selection(
        [
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        readonly=True,
    )
    line_count = fields.Integer(readonly=True)
    opening_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_opening_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    closing_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_closing_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_balance_sheet_line AS (
                SELECT
                    summary.id AS id,
                    readiness.id AS readiness_id,
                    summary.batch_id AS batch_id,
                    summary.profile_id AS profile_id,
                    summary.company_id AS company_id,
                    summary.period_start AS period_start,
                    summary.period_end AS period_end,
                    summary.import_kind AS import_kind,
                    summary.currency_id AS currency_id,
                    summary.statement_section AS statement_section,
                    summary.statement_subsection AS statement_subsection,
                    summary.normal_balance AS normal_balance,
                    summary.line_count AS line_count,
                    summary.opening_balance AS opening_balance,
                    summary.natural_opening_balance AS natural_opening_balance,
                    summary.period_balance AS period_balance,
                    summary.natural_period_balance AS natural_period_balance,
                    summary.closing_balance AS closing_balance,
                    summary.natural_closing_balance AS natural_closing_balance,
                    readiness.reporting_readiness_status AS reporting_readiness_status,
                    readiness.reporting_ready AS reporting_ready
                FROM l10n_am_external_financial_statement_summary_line summary
                JOIN l10n_am_external_reporting_readiness_line readiness
                    ON readiness.profile_id = summary.profile_id
                    AND readiness.latest_published_batch_id = summary.batch_id
                    AND readiness.reporting_ready
                WHERE summary.statement_section IN (
                    'asset_current',
                    'asset_non_current',
                    'liability_current',
                    'liability_non_current',
                    'equity'
                )
            )
        """)


class ArmeniaExternalProfitLossLine(models.Model):
    _name = "l10n_am.external.profit.loss.line"
    _description = "Armenia External Profit and Loss Line"
    _auto = False
    _order = "period_end desc, statement_section, statement_subsection, id"

    readiness_id = fields.Many2one("l10n_am.external.reporting.readiness.line", readonly=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    statement_section = fields.Selection(
        [
            ("income", "Income"),
            ("cost_of_sales", "Cost of sales"),
            ("expense", "Expenses"),
            ("tax_vat", "VAT and tax"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    normal_balance = fields.Selection(
        [
            ("not_applicable", "Not applicable"),
            ("debit", "Debit"),
            ("credit", "Credit"),
        ],
        readonly=True,
    )
    line_count = fields.Integer(readonly=True)
    period_debit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_credit = fields.Monetary(currency_field="currency_id", readonly=True)
    period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    natural_period_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_profit_loss_line AS (
                SELECT
                    summary.id AS id,
                    readiness.id AS readiness_id,
                    summary.batch_id AS batch_id,
                    summary.profile_id AS profile_id,
                    summary.company_id AS company_id,
                    summary.period_start AS period_start,
                    summary.period_end AS period_end,
                    summary.import_kind AS import_kind,
                    summary.currency_id AS currency_id,
                    summary.statement_section AS statement_section,
                    summary.statement_subsection AS statement_subsection,
                    summary.normal_balance AS normal_balance,
                    summary.line_count AS line_count,
                    summary.period_debit AS period_debit,
                    summary.period_credit AS period_credit,
                    summary.period_balance AS period_balance,
                    summary.natural_period_balance AS natural_period_balance,
                    readiness.reporting_readiness_status AS reporting_readiness_status,
                    readiness.reporting_ready AS reporting_ready
                FROM l10n_am_external_financial_statement_summary_line summary
                JOIN l10n_am_external_reporting_readiness_line readiness
                    ON readiness.profile_id = summary.profile_id
                    AND readiness.latest_published_batch_id = summary.batch_id
                    AND readiness.reporting_ready
                WHERE summary.statement_section IN (
                    'income',
                    'cost_of_sales',
                    'expense',
                    'tax_vat'
                )
            )
        """)


class ArmeniaExternalFinancialAnalysisMetric(models.Model):
    _name = "l10n_am.external.financial.analysis.metric"
    _description = "Armenia External Financial Analysis Metric"
    _auto = False
    _order = "period_end desc, sequence, id"

    sequence = fields.Integer(readonly=True)
    readiness_id = fields.Many2one("l10n_am.external.reporting.readiness.line", readonly=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    metric_group = fields.Selection(
        [
            ("scale", "Scale"),
            ("liquidity", "Liquidity"),
            ("leverage", "Leverage"),
            ("profitability", "Profitability"),
            ("reconciliation", "Reconciliation"),
        ],
        readonly=True,
    )
    metric_code = fields.Char(readonly=True)
    metric_label = fields.Char(readonly=True)
    value_type = fields.Selection(
        [
            ("amount", "Amount"),
            ("ratio", "Ratio"),
        ],
        readonly=True,
    )
    amount_value = fields.Monetary(currency_field="currency_id", readonly=True)
    ratio_value = fields.Float(readonly=True)
    numerator = fields.Monetary(currency_field="currency_id", readonly=True)
    denominator = fields.Monetary(currency_field="currency_id", readonly=True)
    metric_status = fields.Selection(
        [
            ("ok", "OK"),
            ("missing_denominator", "Missing denominator"),
        ],
        readonly=True,
    )
    metric_message = fields.Char(readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_financial_analysis_metric AS (
                WITH ready_summary AS (
                    SELECT
                        readiness.id AS readiness_id,
                        summary.batch_id,
                        summary.profile_id,
                        summary.company_id,
                        summary.period_start,
                        summary.period_end,
                        summary.import_kind,
                        summary.currency_id,
                        summary.statement_section,
                        summary.natural_closing_balance,
                        summary.natural_period_balance,
                        readiness.reporting_readiness_status,
                        readiness.reporting_ready
                    FROM l10n_am_external_financial_statement_summary_line summary
                    JOIN l10n_am_external_reporting_readiness_line readiness
                        ON readiness.profile_id = summary.profile_id
                        AND readiness.latest_published_batch_id = summary.batch_id
                        AND readiness.reporting_ready
                ),
                aggregates AS (
                    SELECT
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready,
                        sum(CASE WHEN statement_section = 'asset_current' THEN natural_closing_balance ELSE 0 END) AS current_assets,
                        sum(CASE WHEN statement_section = 'asset_non_current' THEN natural_closing_balance ELSE 0 END) AS non_current_assets,
                        sum(CASE WHEN statement_section IN ('asset_current', 'asset_non_current') THEN natural_closing_balance ELSE 0 END) AS total_assets,
                        sum(CASE WHEN statement_section = 'liability_current' THEN natural_closing_balance ELSE 0 END) AS current_liabilities,
                        sum(CASE WHEN statement_section = 'liability_non_current' THEN natural_closing_balance ELSE 0 END) AS non_current_liabilities,
                        sum(CASE WHEN statement_section IN ('liability_current', 'liability_non_current') THEN natural_closing_balance ELSE 0 END) AS total_liabilities,
                        sum(CASE WHEN statement_section = 'equity' THEN natural_closing_balance ELSE 0 END) AS total_equity,
                        sum(CASE WHEN statement_section = 'income' THEN natural_period_balance ELSE 0 END) AS total_income,
                        sum(CASE WHEN statement_section = 'cost_of_sales' THEN natural_period_balance ELSE 0 END) AS total_cost_of_sales,
                        sum(CASE WHEN statement_section = 'expense' THEN natural_period_balance ELSE 0 END) AS total_expenses,
                        sum(CASE WHEN statement_section = 'tax_vat' THEN natural_period_balance ELSE 0 END) AS total_tax_vat
                    FROM ready_summary
                    GROUP BY
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready
                ),
                prepared AS (
                    SELECT
                        *,
                        total_income - total_cost_of_sales - total_expenses - total_tax_vat AS net_profit,
                        current_assets - current_liabilities AS working_capital,
                        total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat AS equity_with_current_result,
                        total_liabilities + total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat AS liabilities_equity_with_current_result,
                        total_assets - (
                            total_liabilities + total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat
                        ) AS balance_gap_after_current_result
                    FROM aggregates
                )
                SELECT
                    readiness_id * 100 + sequence AS id,
                    sequence,
                    readiness_id,
                    batch_id,
                    profile_id,
                    company_id,
                    period_start,
                    period_end,
                    import_kind,
                    currency_id,
                    metric_group,
                    metric_code,
                    metric_label,
                    value_type,
                    amount_value,
                    ratio_value,
                    numerator,
                    denominator,
                    metric_status,
                    metric_message,
                    reporting_readiness_status,
                    reporting_ready
                FROM (
                    SELECT
                        10 AS sequence,
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        'scale' AS metric_group,
                        'total_assets' AS metric_code,
                        'Total assets' AS metric_label,
                        'amount' AS value_type,
                        total_assets AS amount_value,
                        NULL::numeric AS ratio_value,
                        total_assets AS numerator,
                        NULL::numeric AS denominator,
                        'ok' AS metric_status,
                        'Total report-ready current and non-current assets.' AS metric_message,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        20, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'total_liabilities', 'Total liabilities', 'amount',
                        total_liabilities, NULL::numeric, total_liabilities, NULL::numeric, 'ok',
                        'Total report-ready current and non-current liabilities.',
                        reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        30, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'total_equity', 'Equity before current result', 'amount',
                        total_equity, NULL::numeric, total_equity, NULL::numeric, 'ok',
                        'Equity sections before adding the current-period result.',
                        reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        40, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'profitability', 'current_period_result', 'Current-period result', 'amount',
                        net_profit, NULL::numeric, net_profit, NULL::numeric, 'ok',
                        'Income less cost of sales, expenses, and VAT/tax sections.',
                        reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        50, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'equity_with_current_result', 'Equity including current result', 'amount',
                        equity_with_current_result, NULL::numeric, equity_with_current_result, NULL::numeric, 'ok',
                        'Equity plus current-period result for balance-sheet bridge checks.',
                        reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        60, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'liquidity', 'working_capital', 'Working capital', 'amount',
                        working_capital, NULL::numeric, current_assets, current_liabilities, 'ok',
                        'Current assets less current liabilities.',
                        reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        70, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'liquidity', 'current_ratio', 'Current ratio', 'ratio',
                        NULL::numeric,
                        CASE WHEN current_liabilities = 0 THEN NULL::numeric ELSE current_assets / current_liabilities END,
                        current_assets,
                        current_liabilities,
                        CASE WHEN current_liabilities = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        CASE WHEN current_liabilities = 0 THEN 'Current liabilities are zero; ratio is not available.' ELSE 'Current assets divided by current liabilities.' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        80, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'leverage', 'debt_to_equity', 'Debt to equity', 'ratio',
                        NULL::numeric,
                        CASE WHEN equity_with_current_result = 0 THEN NULL::numeric ELSE total_liabilities / equity_with_current_result END,
                        total_liabilities,
                        equity_with_current_result,
                        CASE WHEN equity_with_current_result = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        CASE WHEN equity_with_current_result = 0 THEN 'Equity including current result is zero; ratio is not available.' ELSE 'Total liabilities divided by equity including current-period result.' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        90, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'profitability', 'net_profit_margin', 'Net profit margin', 'ratio',
                        NULL::numeric,
                        CASE WHEN total_income = 0 THEN NULL::numeric ELSE net_profit / total_income END,
                        net_profit,
                        total_income,
                        CASE WHEN total_income = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        CASE WHEN total_income = 0 THEN 'Income is zero; margin is not available.' ELSE 'Current-period result divided by income.' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        100, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'reconciliation', 'balance_gap_after_current_result', 'Balance gap after current result', 'amount',
                        balance_gap_after_current_result,
                        NULL::numeric,
                        total_assets,
                        liabilities_equity_with_current_result,
                        'ok',
                        'Assets less liabilities, equity, and current-period result.',
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                ) metrics
            )
        """)


class ArmeniaExternalFinancialTrendLine(models.Model):
    _name = "l10n_am.external.financial.trend.line"
    _description = "Armenia External Financial Trend Line"
    _auto = False
    _order = "period_end desc, sequence, id"

    sequence = fields.Integer(readonly=True)
    readiness_id = fields.Many2one("l10n_am.external.reporting.readiness.line", readonly=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    previous_period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    metric_group = fields.Selection(
        [
            ("scale", "Scale"),
            ("liquidity", "Liquidity"),
            ("leverage", "Leverage"),
            ("profitability", "Profitability"),
            ("reconciliation", "Reconciliation"),
        ],
        readonly=True,
    )
    metric_code = fields.Char(readonly=True)
    metric_label = fields.Char(readonly=True)
    value_type = fields.Selection(
        [
            ("amount", "Amount"),
            ("ratio", "Ratio"),
        ],
        readonly=True,
    )
    amount_value = fields.Monetary(currency_field="currency_id", readonly=True)
    previous_amount_value = fields.Monetary(currency_field="currency_id", readonly=True)
    delta_amount = fields.Monetary(currency_field="currency_id", readonly=True)
    ratio_value = fields.Float(readonly=True)
    previous_ratio_value = fields.Float(readonly=True)
    delta_ratio = fields.Float(readonly=True)
    percent_change = fields.Float(readonly=True)
    metric_status = fields.Selection(
        [
            ("ok", "OK"),
            ("missing_denominator", "Missing denominator"),
        ],
        readonly=True,
    )
    trend_status = fields.Selection(
        [
            ("baseline", "Baseline"),
            ("up", "Up"),
            ("down", "Down"),
            ("flat", "Flat"),
            ("not_available", "Not available"),
        ],
        readonly=True,
    )
    trend_message = fields.Char(readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_financial_trend_line AS (
                WITH ready_historical_summary AS (
                    SELECT
                        readiness.id AS readiness_id,
                        readiness.latest_published_period_end,
                        summary.batch_id,
                        summary.profile_id,
                        summary.company_id,
                        summary.period_start,
                        summary.period_end,
                        summary.import_kind,
                        summary.currency_id,
                        summary.statement_section,
                        summary.natural_closing_balance,
                        summary.natural_period_balance,
                        readiness.reporting_readiness_status,
                        readiness.reporting_ready
                    FROM l10n_am_external_financial_statement_summary_line summary
                    JOIN l10n_am_external_reporting_readiness_line readiness
                        ON readiness.profile_id = summary.profile_id
                        AND readiness.reporting_ready
                        AND summary.period_end <= readiness.latest_published_period_end
                ),
                aggregates AS (
                    SELECT
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready,
                        sum(CASE WHEN statement_section = 'asset_current' THEN natural_closing_balance ELSE 0 END) AS current_assets,
                        sum(CASE WHEN statement_section = 'asset_non_current' THEN natural_closing_balance ELSE 0 END) AS non_current_assets,
                        sum(CASE WHEN statement_section IN ('asset_current', 'asset_non_current') THEN natural_closing_balance ELSE 0 END) AS total_assets,
                        sum(CASE WHEN statement_section = 'liability_current' THEN natural_closing_balance ELSE 0 END) AS current_liabilities,
                        sum(CASE WHEN statement_section = 'liability_non_current' THEN natural_closing_balance ELSE 0 END) AS non_current_liabilities,
                        sum(CASE WHEN statement_section IN ('liability_current', 'liability_non_current') THEN natural_closing_balance ELSE 0 END) AS total_liabilities,
                        sum(CASE WHEN statement_section = 'equity' THEN natural_closing_balance ELSE 0 END) AS total_equity,
                        sum(CASE WHEN statement_section = 'income' THEN natural_period_balance ELSE 0 END) AS total_income,
                        sum(CASE WHEN statement_section = 'cost_of_sales' THEN natural_period_balance ELSE 0 END) AS total_cost_of_sales,
                        sum(CASE WHEN statement_section = 'expense' THEN natural_period_balance ELSE 0 END) AS total_expenses,
                        sum(CASE WHEN statement_section = 'tax_vat' THEN natural_period_balance ELSE 0 END) AS total_tax_vat
                    FROM ready_historical_summary
                    GROUP BY
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready
                ),
                prepared AS (
                    SELECT
                        *,
                        total_income - total_cost_of_sales - total_expenses - total_tax_vat AS net_profit,
                        current_assets - current_liabilities AS working_capital,
                        total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat AS equity_with_current_result,
                        total_liabilities + total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat AS liabilities_equity_with_current_result,
                        total_assets - (
                            total_liabilities + total_equity + total_income - total_cost_of_sales - total_expenses - total_tax_vat
                        ) AS balance_gap_after_current_result
                    FROM aggregates
                ),
                metrics AS (
                    SELECT
                        10 AS sequence,
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        'scale' AS metric_group,
                        'total_assets' AS metric_code,
                        'Total assets' AS metric_label,
                        'amount' AS value_type,
                        total_assets AS amount_value,
                        NULL::numeric AS ratio_value,
                        'ok' AS metric_status,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        20, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'total_liabilities', 'Total liabilities', 'amount',
                        total_liabilities, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        30, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'total_equity', 'Equity before current result', 'amount',
                        total_equity, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        40, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'profitability', 'current_period_result', 'Current-period result', 'amount',
                        net_profit, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        50, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'scale', 'equity_with_current_result', 'Equity including current result', 'amount',
                        equity_with_current_result, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        60, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'liquidity', 'working_capital', 'Working capital', 'amount',
                        working_capital, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        70, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'liquidity', 'current_ratio', 'Current ratio', 'ratio',
                        NULL::numeric,
                        CASE WHEN current_liabilities = 0 THEN NULL::numeric ELSE current_assets / current_liabilities END,
                        CASE WHEN current_liabilities = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        80, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'leverage', 'debt_to_equity', 'Debt to equity', 'ratio',
                        NULL::numeric,
                        CASE WHEN equity_with_current_result = 0 THEN NULL::numeric ELSE total_liabilities / equity_with_current_result END,
                        CASE WHEN equity_with_current_result = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        90, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'profitability', 'net_profit_margin', 'Net profit margin', 'ratio',
                        NULL::numeric,
                        CASE WHEN total_income = 0 THEN NULL::numeric ELSE net_profit / total_income END,
                        CASE WHEN total_income = 0 THEN 'missing_denominator' ELSE 'ok' END,
                        reporting_readiness_status,
                        reporting_ready
                    FROM prepared
                    UNION ALL
                    SELECT
                        100, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                        'reconciliation', 'balance_gap_after_current_result', 'Balance gap after current result', 'amount',
                        balance_gap_after_current_result, NULL::numeric, 'ok', reporting_readiness_status, reporting_ready
                    FROM prepared
                ),
                windowed AS (
                    SELECT
                        metrics.*,
                        lag(period_end) OVER trend_window AS previous_period_end,
                        lag(amount_value) OVER trend_window AS previous_amount_value,
                        lag(ratio_value) OVER trend_window AS previous_ratio_value
                    FROM metrics
                    WINDOW trend_window AS (
                        PARTITION BY profile_id, import_kind, metric_code
                        ORDER BY period_end, batch_id
                    )
                )
                SELECT
                    row_number() OVER (
                        ORDER BY profile_id, import_kind, metric_code, period_end, batch_id
                    )::integer AS id,
                    sequence,
                    readiness_id,
                    batch_id,
                    profile_id,
                    company_id,
                    period_start,
                    period_end,
                    previous_period_end,
                    import_kind,
                    currency_id,
                    metric_group,
                    metric_code,
                    metric_label,
                    value_type,
                    amount_value,
                    previous_amount_value,
                    CASE
                        WHEN value_type = 'amount' AND previous_amount_value IS NOT NULL THEN amount_value - previous_amount_value
                        ELSE NULL::numeric
                    END AS delta_amount,
                    ratio_value,
                    previous_ratio_value,
                    CASE
                        WHEN value_type = 'ratio' AND previous_ratio_value IS NOT NULL THEN ratio_value - previous_ratio_value
                        ELSE NULL::numeric
                    END AS delta_ratio,
                    CASE
                        WHEN value_type = 'amount' AND previous_amount_value IS NOT NULL AND previous_amount_value != 0
                        THEN (amount_value - previous_amount_value) / abs(previous_amount_value)
                        WHEN value_type = 'ratio' AND previous_ratio_value IS NOT NULL AND previous_ratio_value != 0
                        THEN (ratio_value - previous_ratio_value) / abs(previous_ratio_value)
                        ELSE NULL::numeric
                    END AS percent_change,
                    metric_status,
                    CASE
                        WHEN previous_period_end IS NULL THEN 'baseline'
                        WHEN metric_status = 'missing_denominator' THEN 'not_available'
                        WHEN value_type = 'amount' AND amount_value - previous_amount_value > 0 THEN 'up'
                        WHEN value_type = 'amount' AND amount_value - previous_amount_value < 0 THEN 'down'
                        WHEN value_type = 'ratio' AND ratio_value - previous_ratio_value > 0 THEN 'up'
                        WHEN value_type = 'ratio' AND ratio_value - previous_ratio_value < 0 THEN 'down'
                        ELSE 'flat'
                    END AS trend_status,
                    CASE
                        WHEN previous_period_end IS NULL THEN 'Baseline period for this metric.'
                        WHEN metric_status = 'missing_denominator' THEN 'Metric value is unavailable because the denominator is missing.'
                        ELSE 'Compared with the previous confirmed period for the same source profile and import kind.'
                    END AS trend_message,
                    reporting_readiness_status,
                    reporting_ready
                FROM windowed
            )
        """)


class ArmeniaExternalBalanceSheetPresentationLine(models.Model):
    _name = "l10n_am.external.balance.sheet.presentation.line"
    _description = "Armenia External Balance Sheet Presentation Line"
    _auto = False
    _order = "period_end desc, sequence, id"

    sequence = fields.Integer(readonly=True)
    readiness_id = fields.Many2one("l10n_am.external.reporting.readiness.line", readonly=True)
    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        readonly=True,
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    line_group = fields.Selection(
        [
            ("asset", "Assets"),
            ("liability", "Liabilities"),
            ("equity", "Equity"),
            ("reconciliation", "Reconciliation"),
        ],
        readonly=True,
    )
    line_type = fields.Selection(
        [
            ("source_section", "Source section"),
            ("subtotal", "Subtotal"),
            ("current_period_result", "Current-period result"),
            ("balance_check", "Balance check"),
        ],
        readonly=True,
    )
    line_code = fields.Char(readonly=True)
    line_label = fields.Char(readonly=True)
    statement_section = fields.Selection(
        [
            ("asset_current", "Current assets"),
            ("asset_non_current", "Non-current assets"),
            ("liability_current", "Current liabilities"),
            ("liability_non_current", "Non-current liabilities"),
            ("equity", "Equity"),
        ],
        readonly=True,
    )
    statement_subsection = fields.Char(readonly=True)
    amount_value = fields.Monetary(currency_field="currency_id", readonly=True)
    comparison_amount = fields.Monetary(currency_field="currency_id", readonly=True)
    line_status = fields.Selection(
        [
            ("ok", "OK"),
            ("out_of_balance", "Out of balance"),
        ],
        readonly=True,
    )
    line_message = fields.Char(readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_balance_sheet_presentation_line AS (
                WITH ready_summary AS (
                    SELECT
                        summary.id AS source_id,
                        readiness.id AS readiness_id,
                        summary.batch_id,
                        summary.profile_id,
                        summary.company_id,
                        summary.period_start,
                        summary.period_end,
                        summary.import_kind,
                        summary.currency_id,
                        summary.statement_section,
                        summary.statement_subsection,
                        summary.natural_closing_balance,
                        summary.natural_period_balance,
                        readiness.reporting_readiness_status,
                        readiness.reporting_ready
                    FROM l10n_am_external_financial_statement_summary_line summary
                    JOIN l10n_am_external_reporting_readiness_line readiness
                        ON readiness.profile_id = summary.profile_id
                        AND readiness.latest_published_batch_id = summary.batch_id
                        AND readiness.reporting_ready
                ),
                balance_sheet_source AS (
                    SELECT
                        source_id,
                        CASE
                            WHEN statement_section = 'asset_current' THEN 1100
                            WHEN statement_section = 'asset_non_current' THEN 1200
                            WHEN statement_section = 'liability_current' THEN 2100
                            WHEN statement_section = 'liability_non_current' THEN 2200
                            ELSE 3100
                        END AS sequence,
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        CASE
                            WHEN statement_section IN ('asset_current', 'asset_non_current') THEN 'asset'
                            WHEN statement_section IN ('liability_current', 'liability_non_current') THEN 'liability'
                            ELSE 'equity'
                        END AS line_group,
                        'source_section' AS line_type,
                        statement_section || ':' || coalesce(statement_subsection, '') AS line_code,
                        CASE statement_section
                            WHEN 'asset_current' THEN 'Current assets'
                            WHEN 'asset_non_current' THEN 'Non-current assets'
                            WHEN 'liability_current' THEN 'Current liabilities'
                            WHEN 'liability_non_current' THEN 'Non-current liabilities'
                            ELSE 'Equity'
                        END || CASE
                            WHEN statement_subsection IS NULL OR statement_subsection = '' THEN ''
                            ELSE ' - ' || statement_subsection
                        END AS line_label,
                        statement_section,
                        statement_subsection,
                        natural_closing_balance AS amount_value,
                        NULL::numeric AS comparison_amount,
                        'ok' AS line_status,
                        'Report-ready source statement row.' AS line_message,
                        reporting_readiness_status,
                        reporting_ready
                    FROM ready_summary
                    WHERE statement_section IN (
                        'asset_current',
                        'asset_non_current',
                        'liability_current',
                        'liability_non_current',
                        'equity'
                    )
                ),
                aggregates AS (
                    SELECT
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready,
                        sum(CASE WHEN statement_section IN ('asset_current', 'asset_non_current') THEN natural_closing_balance ELSE 0 END) AS total_assets,
                        sum(CASE WHEN statement_section IN ('liability_current', 'liability_non_current') THEN natural_closing_balance ELSE 0 END) AS total_liabilities,
                        sum(CASE WHEN statement_section = 'equity' THEN natural_closing_balance ELSE 0 END) AS total_equity,
                        sum(CASE WHEN statement_section = 'income' THEN natural_period_balance ELSE 0 END)
                            - sum(CASE WHEN statement_section = 'cost_of_sales' THEN natural_period_balance ELSE 0 END)
                            - sum(CASE WHEN statement_section = 'expense' THEN natural_period_balance ELSE 0 END)
                            - sum(CASE WHEN statement_section = 'tax_vat' THEN natural_period_balance ELSE 0 END) AS current_period_result
                    FROM ready_summary
                    GROUP BY
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        reporting_readiness_status,
                        reporting_ready
                ),
                prepared AS (
                    SELECT
                        *,
                        total_equity + current_period_result AS equity_with_current_result,
                        total_liabilities + total_equity + current_period_result AS liabilities_equity_with_current_result,
                        total_assets - (total_liabilities + total_equity + current_period_result) AS balance_gap_after_current_result
                    FROM aggregates
                ),
                synthetic_lines AS (
                    SELECT
                        NULL::integer AS source_id,
                        sequence,
                        readiness_id,
                        batch_id,
                        profile_id,
                        company_id,
                        period_start,
                        period_end,
                        import_kind,
                        currency_id,
                        line_group,
                        line_type,
                        line_code,
                        line_label,
                        NULL::varchar AS statement_section,
                        NULL::varchar AS statement_subsection,
                        amount_value,
                        comparison_amount,
                        line_status,
                        line_message,
                        reporting_readiness_status,
                        reporting_ready
                    FROM (
                        SELECT
                            1990 AS sequence,
                            readiness_id,
                            batch_id,
                            profile_id,
                            company_id,
                            period_start,
                            period_end,
                            import_kind,
                            currency_id,
                            'asset' AS line_group,
                            'subtotal' AS line_type,
                            'total_assets' AS line_code,
                            'Total assets' AS line_label,
                            total_assets AS amount_value,
                            NULL::numeric AS comparison_amount,
                            'ok' AS line_status,
                            'Subtotal of current and non-current assets.' AS line_message,
                            reporting_readiness_status,
                            reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            2990, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'liability', 'subtotal', 'total_liabilities', 'Total liabilities',
                            total_liabilities, NULL::numeric, 'ok',
                            'Subtotal of current and non-current liabilities.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            3190, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'equity', 'subtotal', 'equity_before_current_result', 'Equity before current result',
                            total_equity, NULL::numeric, 'ok',
                            'Equity source sections before adding current-period result.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            3200, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'equity', 'current_period_result', 'current_period_result', 'Current-period result',
                            current_period_result, NULL::numeric, 'ok',
                            'Income less cost of sales, expenses, and VAT/tax sections; shown until retained-earnings mapping is approved.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            3290, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'equity', 'subtotal', 'equity_including_current_result', 'Equity including current result',
                            equity_with_current_result, NULL::numeric, 'ok',
                            'Equity plus current-period result.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            3990, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'reconciliation', 'subtotal', 'liabilities_equity_including_current_result', 'Liabilities and equity including current result',
                            liabilities_equity_with_current_result, NULL::numeric, 'ok',
                            'Liabilities plus equity including current-period result.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                        UNION ALL
                        SELECT
                            9000, readiness_id, batch_id, profile_id, company_id, period_start, period_end, import_kind, currency_id,
                            'reconciliation', 'balance_check', 'balance_gap_after_current_result', 'Balance gap after current result',
                            balance_gap_after_current_result, liabilities_equity_with_current_result,
                            CASE WHEN abs(balance_gap_after_current_result) < 0.00001 THEN 'ok' ELSE 'out_of_balance' END,
                            'Assets less liabilities, equity, and current-period result.',
                            reporting_readiness_status, reporting_ready
                        FROM prepared
                    ) lines
                ),
                presentation_lines AS (
                    SELECT * FROM balance_sheet_source
                    UNION ALL
                    SELECT * FROM synthetic_lines
                )
                SELECT
                    row_number() OVER (
                        ORDER BY readiness_id, batch_id, sequence, source_id NULLS LAST, line_code
                    )::integer AS id,
                    sequence,
                    readiness_id,
                    batch_id,
                    profile_id,
                    company_id,
                    period_start,
                    period_end,
                    import_kind,
                    currency_id,
                    line_group,
                    line_type,
                    line_code,
                    line_label,
                    statement_section,
                    statement_subsection,
                    amount_value,
                    comparison_amount,
                    line_status,
                    line_message,
                    reporting_readiness_status,
                    reporting_ready
                FROM presentation_lines
            )
        """)


class ArmeniaExternalGeneralLedgerDocumentDiagnostic(models.Model):
    _name = "l10n_am.external.general.ledger.document.diagnostic"
    _description = "Armenia External General Ledger Document Diagnostic"
    _auto = False
    _order = "posting_date desc, document_ref"

    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    posting_date = fields.Date(readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    entry_ref = fields.Char(readonly=True)
    document_ref = fields.Char(readonly=True)
    partner_ref = fields.Char(readonly=True)
    line_count = fields.Integer(readonly=True)
    debit = fields.Monetary(currency_field="currency_id", readonly=True)
    credit = fields.Monetary(currency_field="currency_id", readonly=True)
    balance = fields.Monetary(currency_field="currency_id", readonly=True)
    document_balance_status = fields.Selection(
        [
            ("balanced", "Balanced"),
            ("unbalanced", "Unbalanced"),
        ],
        readonly=True,
    )

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_general_ledger_document_diagnostic AS (
                SELECT
                    min(line.id) AS id,
                    line.batch_id AS batch_id,
                    batch.profile_id AS profile_id,
                    batch.company_id AS company_id,
                    batch.period_start AS period_start,
                    batch.period_end AS period_end,
                    line.posting_date AS posting_date,
                    batch.currency_id AS currency_id,
                    COALESCE(NULLIF(line.entry_ref, ''), NULLIF(line.document_ref, '')) AS entry_ref,
                    line.document_ref AS document_ref,
                    line.partner_ref AS partner_ref,
                    count(line.id)::integer AS line_count,
                    sum(COALESCE(line.period_debit, 0)) AS debit,
                    sum(COALESCE(line.period_credit, 0)) AS credit,
                    sum(COALESCE(line.period_debit, 0) - COALESCE(line.period_credit, 0)) AS balance,
                    CASE
                        WHEN sum(COALESCE(line.period_debit, 0) - COALESCE(line.period_credit, 0)) = 0 THEN 'balanced'
                        ELSE 'unbalanced'
                    END AS document_balance_status
                FROM l10n_am_external_import_line line
                JOIN l10n_am_external_import_batch batch ON batch.id = line.batch_id
                WHERE batch.import_kind = 'general_ledger'
                GROUP BY
                    line.batch_id,
                    batch.profile_id,
                    batch.company_id,
                    batch.period_start,
                    batch.period_end,
                    line.posting_date,
                    batch.currency_id,
                    COALESCE(NULLIF(line.entry_ref, ''), NULLIF(line.document_ref, '')),
                    line.document_ref,
                    line.partner_ref
            )
        """)


class ArmeniaExternalFinancialRatio(models.Model):
    _name = "l10n_am.external.financial.ratio"
    _description = "Armenia External Finance Financial Ratio (Dashboard Snapshot)"
    _auto = False
    _order = "batch_id, ratio_code"

    batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    period_start = fields.Date(readonly=True)
    period_end = fields.Date(readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    ratio_group = fields.Selection(
        [
            ("liquidity", "Liquidity"),
            ("leverage", "Leverage"),
            ("profitability", "Profitability"),
            ("efficiency", "Efficiency"),
            ("structure", "Capital structure"),
        ],
        readonly=True,
    )
    ratio_code = fields.Char(readonly=True)
    ratio_label = fields.Char(readonly=True)
    ratio_value = fields.Float(readonly=True)
    numerator = fields.Monetary(currency_field="currency_id", readonly=True)
    denominator = fields.Monetary(currency_field="currency_id", readonly=True)
    metric_status = fields.Selection(
        [
            ("ok", "OK"),
            ("missing_denominator", "Missing denominator"),
        ],
        readonly=True,
    )
    metric_message = fields.Char(readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_financial_ratio AS (
                SELECT
                    row_number() OVER (
                        ORDER BY batch_id, metric_code, id
                    )::integer AS id,
                    metric_code AS ratio_code,
                    metric_label AS ratio_label,
                    CASE metric_code
                        WHEN 'current_ratio' THEN 'liquidity'
                        WHEN 'working_capital_ratio' THEN 'liquidity'
                        WHEN 'debt_to_equity' THEN 'leverage'
                        WHEN 'equity_to_assets' THEN 'structure'
                        WHEN 'net_profit_margin' THEN 'profitability'
                        WHEN 'return_on_assets' THEN 'profitability'
                        ELSE 'efficiency'
                    END AS ratio_group,
                    ratio_value,
                    numerator,
                    denominator,
                    metric_status,
                    metric_message,
                    reporting_readiness_status,
                    reporting_ready,
                    batch_id,
                    profile_id,
                    company_id,
                    period_start,
                    period_end,
                    currency_id
                FROM l10n_am_external_financial_analysis_metric
                WHERE value_type = 'ratio'
                    AND reporting_ready = true
            )
        """)


class ArmeniaExternalFinanceDashboard(models.Model):
    _name = "l10n_am.external.finance.dashboard"
    _description = "Armenia External Finance Dashboard Snapshot"
    _auto = False
    _order = "profile_id"

    profile_id = fields.Many2one("l10n_am.external.source.profile", readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    source_family = fields.Selection(
        [
            ("armenian_software", "Armenian accounting software"),
            ("one_c", "1C"),
            ("uae", "UAE accounting software"),
            ("generic", "Generic CSV/Excel"),
        ],
        readonly=True,
    )
    import_mode = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
            ("both", "Trial balance and general ledger"),
        ],
        readonly=True,
    )
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        readonly=True,
    )
    freshness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing", "Missing"),
            ("current", "Current"),
            ("stale", "Stale"),
        ],
        readonly=True,
    )
    freshness_tolerance_days = fields.Integer(readonly=True)
    next_expected_import_date = fields.Date(readonly=True)
    source_of_record_ready = fields.Boolean(readonly=True)
    latest_published_period_end = fields.Date(readonly=True)
    latest_published_at = fields.Datetime(readonly=True)
    latest_published_batch_id = fields.Many2one("l10n_am.external.import.batch", readonly=True)
    statement_summary_line_count = fields.Integer(readonly=True)
    statement_summary_balance = fields.Monetary(currency_field="currency_id", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    reporting_readiness_status = fields.Selection(
        [
            ("not_required", "Not required"),
            ("missing_source_data", "Missing source data"),
            ("stale_source_data", "Stale source data"),
            ("missing_statement_summary", "Missing statement summary"),
            ("ready", "Ready"),
        ],
        readonly=True,
    )
    reporting_ready = fields.Boolean(readonly=True)
    current_ratio = fields.Float(readonly=True)
    debt_to_equity = fields.Float(readonly=True)
    net_profit_margin = fields.Float(readonly=True)
    working_capital = fields.Monetary(currency_field="currency_id", readonly=True)
    total_assets = fields.Monetary(currency_field="currency_id", readonly=True)
    total_liabilities = fields.Monetary(currency_field="currency_id", readonly=True)
    total_equity = fields.Monetary(currency_field="currency_id", readonly=True)
    net_profit = fields.Monetary(currency_field="currency_id", readonly=True)
    allow_odoo_journal_posting = fields.Boolean(readonly=True)
    readiness_message = fields.Char(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_finance_dashboard AS (
                WITH
                primary_profiles AS (
                    SELECT profile.*
                    FROM l10n_am_external_source_profile profile
                    WHERE profile.source_of_record_role = 'primary_external'
                      AND profile.active = true
                ),
                latest_ratios AS (
                    SELECT
                        am.batch_id,
                        am.profile_id,
                        am.company_id,
                        am.period_end,
                        am.currency_id,
                        max(CASE WHEN am.metric_code = 'current_ratio' THEN am.ratio_value END) AS current_ratio,
                        max(CASE WHEN am.metric_code = 'debt_to_equity' THEN am.ratio_value END) AS debt_to_equity,
                        max(CASE WHEN am.metric_code = 'net_profit_margin' THEN am.ratio_value END) AS net_profit_margin,
                        max(CASE WHEN am.metric_code = 'total_assets' THEN am.amount_value END) AS total_assets,
                        max(CASE WHEN am.metric_code = 'total_liabilities' THEN am.amount_value END) AS total_liabilities,
                        max(CASE WHEN am.metric_code = 'equity_with_current_result' THEN am.amount_value END) AS total_equity,
                        max(CASE WHEN am.metric_code = 'working_capital' THEN am.amount_value END) AS working_capital,
                        max(CASE WHEN am.metric_code = 'current_period_result' THEN am.amount_value END) AS net_profit
                    FROM l10n_am_external_financial_analysis_metric am
                    WHERE am.reporting_ready = true
                    GROUP BY
                        am.batch_id, am.profile_id, am.company_id,
                        am.period_end, am.currency_id
                )
                SELECT
                    profile.id AS id,
                    profile.id AS profile_id,
                    profile.company_id,
                    profile.source_family,
                    profile.import_mode,
                    profile.expected_import_frequency,
                    profile.freshness_tolerance_days,
                    profile.allow_odoo_journal_posting,
                    -- Freshness fields come from the readiness view; profile.* counterparts
                    -- are non-stored computed fields and cannot be selected directly in SQL.
                    readiness.freshness_status,
                    readiness.source_of_record_ready,
                    readiness.latest_published_period_end,
                    readiness.latest_published_at,
                    readiness.next_expected_import_date,
                    readiness.reporting_readiness_status,
                    readiness.reporting_ready,
                    readiness.readiness_message,
                    readiness.latest_published_batch_id,
                    readiness.statement_summary_line_count,
                    readiness.statement_summary_balance,
                    readiness.currency_id,
                    ratios.current_ratio,
                    ratios.debt_to_equity,
                    ratios.net_profit_margin,
                    ratios.total_assets,
                    ratios.total_liabilities,
                    ratios.total_equity,
                    ratios.working_capital,
                    ratios.net_profit
                FROM primary_profiles profile
                LEFT JOIN l10n_am_external_reporting_readiness_line readiness
                    ON readiness.profile_id = profile.id
                LEFT JOIN latest_ratios ratios
                    ON ratios.profile_id = profile.id
                    AND ratios.batch_id = readiness.latest_published_batch_id
            )
        """)


class ArmeniaExternalReportingActivationLine(models.Model):
    _name = "l10n_am.external.reporting.activation.line"
    _description = "Armenia External Reporting Activation Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    gate_name = fields.Char(readonly=True)
    consumer_key = fields.Char(readonly=True)
    consumer_label = fields.Char(readonly=True)
    activation_status = fields.Selection(
        [
            ("waiting_for_current_tb_gl", "Waiting for current TB/GL"),
            ("waiting_for_reporting_readiness", "Waiting for reporting readiness"),
            ("waiting_for_reporting_consumer", "Waiting for reporting consumer"),
            ("ready_for_reporting_activation", "Ready for reporting activation"),
        ],
        readonly=True,
    )
    private_evidence_bundle_id = fields.Char(readonly=True)
    private_evidence_location_template = fields.Char(readonly=True)
    required_private_evidence_text = fields.Text(readonly=True)
    required_private_evidence_count = fields.Integer(readonly=True)
    private_data_required = fields.Boolean(readonly=True)
    regulated_approval_required = fields.Boolean(readonly=True)
    owner_review_required = fields.Boolean(readonly=True)
    source_profile_count = fields.Integer(readonly=True)
    source_of_record_profile_count = fields.Integer(readonly=True)
    current_source_profile_count = fields.Integer(readonly=True)
    missing_source_profile_count = fields.Integer(readonly=True)
    stale_source_profile_count = fields.Integer(readonly=True)
    reporting_readiness_row_count = fields.Integer(readonly=True)
    reporting_ready_count = fields.Integer(readonly=True)
    statement_summary_line_count = fields.Integer(readonly=True)
    trial_balance_report_row_count = fields.Integer(readonly=True)
    general_ledger_report_row_count = fields.Integer(readonly=True)
    balance_sheet_row_count = fields.Integer(readonly=True)
    profit_loss_row_count = fields.Integer(readonly=True)
    balance_sheet_presentation_row_count = fields.Integer(readonly=True)
    financial_analysis_metric_count = fields.Integer(readonly=True)
    financial_ratio_count = fields.Integer(readonly=True)
    financial_trend_count = fields.Integer(readonly=True)
    dashboard_row_count = fields.Integer(readonly=True)
    dashboard_ready_count = fields.Integer(readonly=True)
    required_consumer_row_count = fields.Integer(readonly=True)
    current_consumer_row_count = fields.Integer(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    can_activate_reporting = fields.Boolean(readonly=True)
    can_clear_gate_from_queue = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    odoo_surface_text = fields.Text(readonly=True)
    public_refresh_artifact_text = fields.Text(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_reporting_activation_line AS (
                WITH activation_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                            (
                                10,
                                'external_finance_freshness_gate',
                                'freshness',
                                'External source freshness',
                                1,
                                'Daily TB/GL Pair Readiness
Reporting Readiness
Finance Dashboard',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-armosphera-private-export-preflight-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Place the current closed-period Armosphera trial balance and general ledger exports in the private drop directory, run private preflight, import the aggregate receipt, run Odoo pair preflight, then continue guarded import review.'
                            ),
                            (
                                20,
                                'external_finance_reporting_readiness_gate',
                                'reporting_readiness',
                                'Reporting readiness',
                                1,
                                'Reporting Readiness
Financial Statement Summary
Finance Dashboard',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-armosphera-private-export-preflight-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'After the current private TB/GL pair passes review, confirm the guarded review batches so statement-summary rows can become reporting-ready.'
                            ),
                            (
                                30,
                                'external_finance_statement_consumer_gate',
                                'statement_consumers',
                                'Balance Sheet and Profit and Loss consumers',
                                2,
                                'Balance Sheet
Profit and Loss
Financial Statement Summary',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Use the reporting-ready statement summary rows to populate the external Balance Sheet and Profit and Loss SQL views.'
                            ),
                            (
                                40,
                                'external_finance_balance_sheet_presentation_gate',
                                'balance_sheet_presentation',
                                'Balance Sheet presentation',
                                1,
                                'Balance Sheet Presentation
Balance Sheet
Financial Statement Summary',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Review the reporting-ready balance sheet presentation, including current-period result and balance-check rows.'
                            ),
                            (
                                50,
                                'external_finance_analysis_metric_gate',
                                'financial_analysis',
                                'Financial analysis metrics',
                                1,
                                'Financial Analysis
Finance Dashboard
Financial Statement Summary',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Review the external financial analysis metrics once reporting-ready TB/GL summary rows exist.'
                            ),
                            (
                                60,
                                'external_finance_ratio_gate',
                                'financial_ratios',
                                'Financial ratios',
                                1,
                                'Financial Ratios
Financial Analysis
Finance Dashboard',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Review the financial-ratio SQL view after financial analysis metrics exist for a reporting-ready period.'
                            ),
                            (
                                70,
                                'external_finance_trend_gate',
                                'financial_trends',
                                'Financial trends',
                                1,
                                'Financial Trends
Financial Analysis
Finance Dashboard',
                                'docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-external-finance-reporting-blueprint-latest.json',
                                'Review financial trend rows once one or more reporting-ready periods are available for the external source.'
                            )
                    ) AS row(
                        sequence,
                        gate_name,
                        consumer_key,
                        consumer_label,
                        required_consumer_row_count,
                        odoo_surface_text,
                        public_refresh_artifact_text,
                        next_action
                    )
                ),
                source_counts AS (
                    SELECT
                        count(*)::integer AS source_profile_count,
                        count(*) FILTER (
                            WHERE source_of_record_role = 'primary_external'
                              AND active
                        )::integer AS source_of_record_profile_count
                    FROM l10n_am_external_source_profile
                ),
                readiness_counts AS (
                    SELECT
                        count(*)::integer AS reporting_readiness_row_count,
                        count(*) FILTER (WHERE reporting_ready)::integer AS reporting_ready_count,
                        count(*) FILTER (WHERE source_of_record_ready)::integer AS current_source_profile_count,
                        count(*) FILTER (WHERE freshness_status = 'missing')::integer AS missing_source_profile_count,
                        count(*) FILTER (WHERE freshness_status = 'stale')::integer AS stale_source_profile_count,
                        coalesce(sum(statement_summary_line_count), 0)::integer AS statement_summary_line_count,
                        coalesce(sum(trial_balance_report_row_count), 0)::integer AS trial_balance_report_row_count,
                        coalesce(sum(general_ledger_report_row_count), 0)::integer AS general_ledger_report_row_count
                    FROM l10n_am_external_reporting_readiness_line
                ),
                consumer_counts AS (
                    SELECT
                        (SELECT count(*)::integer FROM l10n_am_external_balance_sheet_line) AS balance_sheet_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_profit_loss_line) AS profit_loss_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_balance_sheet_presentation_line) AS balance_sheet_presentation_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_analysis_metric) AS financial_analysis_metric_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_ratio) AS financial_ratio_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_trend_line) AS financial_trend_count,
                        (SELECT count(*)::integer FROM l10n_am_external_finance_dashboard) AS dashboard_row_count,
                        (
                            SELECT count(*)::integer
                            FROM l10n_am_external_finance_dashboard
                            WHERE reporting_ready
                        ) AS dashboard_ready_count
                ),
                prepared AS (
                    SELECT
                        row.*,
                        source_counts.source_profile_count,
                        source_counts.source_of_record_profile_count,
                        readiness_counts.current_source_profile_count,
                        readiness_counts.missing_source_profile_count,
                        readiness_counts.stale_source_profile_count,
                        readiness_counts.reporting_readiness_row_count,
                        readiness_counts.reporting_ready_count,
                        readiness_counts.statement_summary_line_count,
                        readiness_counts.trial_balance_report_row_count,
                        readiness_counts.general_ledger_report_row_count,
                        consumer_counts.balance_sheet_row_count,
                        consumer_counts.profit_loss_row_count,
                        consumer_counts.balance_sheet_presentation_row_count,
                        consumer_counts.financial_analysis_metric_count,
                        consumer_counts.financial_ratio_count,
                        consumer_counts.financial_trend_count,
                        consumer_counts.dashboard_row_count,
                        consumer_counts.dashboard_ready_count,
                        CASE row.consumer_key
                            WHEN 'freshness' THEN readiness_counts.current_source_profile_count
                            WHEN 'reporting_readiness' THEN readiness_counts.reporting_ready_count
                            WHEN 'statement_consumers' THEN consumer_counts.balance_sheet_row_count + consumer_counts.profit_loss_row_count
                            WHEN 'balance_sheet_presentation' THEN consumer_counts.balance_sheet_presentation_row_count
                            WHEN 'financial_analysis' THEN consumer_counts.financial_analysis_metric_count
                            WHEN 'financial_ratios' THEN consumer_counts.financial_ratio_count
                            WHEN 'financial_trends' THEN consumer_counts.financial_trend_count
                            ELSE 0
                        END AS current_consumer_row_count
                    FROM activation_rows row
                    CROSS JOIN source_counts
                    CROSS JOIN readiness_counts
                    CROSS JOIN consumer_counts
                )
                SELECT
                    sequence AS id,
                    sequence,
                    gate_name,
                    consumer_key,
                    consumer_label,
                    CASE
                        WHEN current_source_profile_count = 0 THEN 'waiting_for_current_tb_gl'
                        WHEN reporting_ready_count = 0 THEN 'waiting_for_reporting_readiness'
                        WHEN current_consumer_row_count < required_consumer_row_count THEN 'waiting_for_reporting_consumer'
                        ELSE 'ready_for_reporting_activation'
                    END AS activation_status,
                    'armosphera_current_tb_gl_bundle' AS private_evidence_bundle_id,
                    'private/armosphera-llc-tb-gl/' AS private_evidence_location_template,
                    'current closed-period canonical trial balance CSV
current closed-period canonical general ledger CSV
private preflight aggregate JSON
Odoo pair preflight receipt
guarded import-review batches and reviewer approval' AS required_private_evidence_text,
                    5::integer AS required_private_evidence_count,
                    true AS private_data_required,
                    true AS regulated_approval_required,
                    true AS owner_review_required,
                    source_profile_count,
                    source_of_record_profile_count,
                    current_source_profile_count,
                    missing_source_profile_count,
                    stale_source_profile_count,
                    reporting_readiness_row_count,
                    reporting_ready_count,
                    statement_summary_line_count,
                    trial_balance_report_row_count,
                    general_ledger_report_row_count,
                    balance_sheet_row_count,
                    profit_loss_row_count,
                    balance_sheet_presentation_row_count,
                    financial_analysis_metric_count,
                    financial_ratio_count,
                    financial_trend_count,
                    dashboard_row_count,
                    dashboard_ready_count,
                    required_consumer_row_count,
                    current_consumer_row_count,
                    CASE
                        WHEN current_source_profile_count > 0
                         AND reporting_ready_count > 0
                         AND current_consumer_row_count >= required_consumer_row_count
                        THEN 0
                        ELSE 1
                    END::integer AS blocked_gate_count,
                    (
                        current_source_profile_count > 0
                        AND reporting_ready_count > 0
                        AND current_consumer_row_count >= required_consumer_row_count
                    ) AS can_activate_reporting,
                    false AS can_clear_gate_from_queue,
                    next_action,
                    odoo_surface_text,
                    public_refresh_artifact_text,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS confirms_batches,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS creates_odoo_accounting_records,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    false AS clears_owner_gates,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM prepared
            )
        """)


class ArmeniaExternalReportingConsumerProofLine(models.Model):
    _name = "l10n_am.external.reporting.consumer.proof.line"
    _description = "Armenia External Reporting Consumer Proof Checklist"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    activation_line_id = fields.Many2one("l10n_am.external.reporting.activation.line", readonly=True)
    proof_key = fields.Char(readonly=True)
    proof_label = fields.Char(readonly=True)
    gate_name = fields.Char(readonly=True)
    consumer_key = fields.Char(readonly=True)
    proof_status = fields.Selection(
        [
            ("waiting_for_current_tb_gl", "Waiting for current TB/GL"),
            ("waiting_for_reporting_readiness", "Waiting for reporting readiness"),
            ("waiting_for_consumer_rows", "Waiting for consumer rows"),
            ("proof_available", "Proof available"),
        ],
        readonly=True,
    )
    private_evidence_bundle_id = fields.Char(readonly=True)
    private_evidence_location_template = fields.Char(readonly=True)
    proof_surface_text = fields.Text(readonly=True)
    next_action = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    source_of_record_profile_count = fields.Integer(readonly=True)
    current_source_profile_count = fields.Integer(readonly=True)
    reporting_ready_count = fields.Integer(readonly=True)
    statement_summary_line_count = fields.Integer(readonly=True)
    balance_sheet_row_count = fields.Integer(readonly=True)
    profit_loss_row_count = fields.Integer(readonly=True)
    balance_sheet_presentation_row_count = fields.Integer(readonly=True)
    financial_analysis_metric_count = fields.Integer(readonly=True)
    financial_ratio_count = fields.Integer(readonly=True)
    financial_trend_count = fields.Integer(readonly=True)
    dashboard_ready_count = fields.Integer(readonly=True)
    expected_row_count = fields.Integer(readonly=True)
    current_row_count = fields.Integer(readonly=True)
    missing_row_count = fields.Integer(readonly=True)
    sample_pipeline_proof_id = fields.Many2one("l10n_am.external.pipeline.proof", readonly=True)
    sample_pipeline_state = fields.Char(readonly=True)
    sample_pipeline_run_at = fields.Datetime(readonly=True)
    development_engine_proof_available = fields.Boolean(readonly=True)
    development_engine_proof_message = fields.Text(readonly=True)
    private_data_required = fields.Boolean(readonly=True)
    owner_review_required = fields.Boolean(readonly=True)
    proof_available = fields.Boolean(readonly=True)
    can_clear_gate_from_proof = fields.Boolean(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_reporting_consumer_proof_line AS (
                WITH proof_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                            (
                                10,
                                10,
                                'current_source_profiles',
                                'Current source-of-record profiles',
                                'external_finance_freshness_gate',
                                'freshness',
                                'source_profiles',
                                1,
                                'Daily TB/GL Pair Readiness
Reporting Readiness
Finance Dashboard',
                                'Place the current closed-period Armosphera trial balance and general ledger exports in the private drop directory, then complete private preflight and Odoo pair review.'
                            ),
                            (
                                20,
                                20,
                                'reporting_ready_profiles',
                                'Reporting-ready source profiles',
                                'external_finance_reporting_readiness_gate',
                                'reporting_readiness',
                                'reporting_ready_profiles',
                                1,
                                'Reporting Readiness
Financial Statement Summary
Finance Dashboard',
                                'Confirm reviewed external TB/GL batches only after private evidence review so source profiles become reporting-ready.'
                            ),
                            (
                                30,
                                20,
                                'statement_summary_rows',
                                'Financial statement summary rows',
                                'external_finance_reporting_readiness_gate',
                                'statement_summary',
                                'statement_summary',
                                1,
                                'Financial Statement Summary
Reporting Readiness',
                                'Verify the reviewed TB/GL import produced statement summary rows without using Odoo journal posting as source data.'
                            ),
                            (
                                40,
                                30,
                                'balance_sheet_rows',
                                'External Balance Sheet rows',
                                'external_finance_statement_consumer_gate',
                                'balance_sheet',
                                'balance_sheet',
                                1,
                                'Balance Sheet
Financial Statement Summary',
                                'Review the external Balance Sheet SQL view after statement summary rows exist.'
                            ),
                            (
                                50,
                                30,
                                'profit_loss_rows',
                                'External Profit and Loss rows',
                                'external_finance_statement_consumer_gate',
                                'profit_loss',
                                'profit_loss',
                                1,
                                'Profit and Loss
Financial Statement Summary',
                                'Review the external Profit and Loss SQL view after statement summary rows exist.'
                            ),
                            (
                                60,
                                40,
                                'balance_sheet_presentation_rows',
                                'Balance Sheet presentation rows',
                                'external_finance_balance_sheet_presentation_gate',
                                'balance_sheet_presentation',
                                'balance_sheet_presentation',
                                1,
                                'Balance Sheet Presentation
Balance Sheet
Financial Statement Summary',
                                'Review presentation rows, current-period result, and balance-check rows after external statements are populated.'
                            ),
                            (
                                70,
                                50,
                                'financial_analysis_metrics',
                                'Financial analysis metrics',
                                'external_finance_analysis_metric_gate',
                                'financial_analysis',
                                'financial_analysis',
                                1,
                                'Financial Analysis
Finance Dashboard
Financial Statement Summary',
                                'Review external financial analysis metrics after statement summary rows are reporting-ready.'
                            ),
                            (
                                80,
                                60,
                                'financial_ratio_rows',
                                'Financial ratio rows',
                                'external_finance_ratio_gate',
                                'financial_ratios',
                                'financial_ratios',
                                1,
                                'Financial Ratios
Financial Analysis
Finance Dashboard',
                                'Review ratio rows after financial analysis metrics exist for the reporting-ready period.'
                            ),
                            (
                                90,
                                70,
                                'financial_trend_rows',
                                'Financial trend rows',
                                'external_finance_trend_gate',
                                'financial_trends',
                                'financial_trends',
                                1,
                                'Financial Trends
Financial Analysis
Finance Dashboard',
                                'Review trend rows after one or more reporting-ready external periods are available.'
                            ),
                            (
                                100,
                                20,
                                'dashboard_ready_rows',
                                'Finance dashboard ready rows',
                                'external_finance_reporting_readiness_gate',
                                'dashboard',
                                'dashboard_ready',
                                1,
                                'Finance Dashboard
Reporting Readiness
Financial Analysis',
                                'Review dashboard readiness after each primary external source profile has current reviewed reporting data.'
                            )
                    ) AS row(
                        sequence,
                        activation_sequence,
                        proof_key,
                        proof_label,
                        gate_name,
                        consumer_key,
                        count_kind,
                        minimum_expected_row_count,
                        proof_surface_text,
                        next_action
                    )
                ),
                source_counts AS (
                    SELECT
                        count(*) FILTER (
                            WHERE source_of_record_role = 'primary_external'
                              AND active
                        )::integer AS source_of_record_profile_count
                    FROM l10n_am_external_source_profile
                ),
                readiness_counts AS (
                    SELECT
                        count(*) FILTER (WHERE source_of_record_ready)::integer AS current_source_profile_count,
                        count(*) FILTER (WHERE reporting_ready)::integer AS reporting_ready_count,
                        coalesce(sum(statement_summary_line_count), 0)::integer AS statement_summary_line_count
                    FROM l10n_am_external_reporting_readiness_line
                ),
                consumer_counts AS (
                    SELECT
                        (SELECT count(*)::integer FROM l10n_am_external_balance_sheet_line) AS balance_sheet_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_profit_loss_line) AS profit_loss_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_balance_sheet_presentation_line) AS balance_sheet_presentation_row_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_analysis_metric) AS financial_analysis_metric_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_ratio) AS financial_ratio_count,
                        (SELECT count(*)::integer FROM l10n_am_external_financial_trend_line) AS financial_trend_count,
                        (
                            SELECT count(*)::integer
                            FROM l10n_am_external_finance_dashboard
                            WHERE reporting_ready
                        ) AS dashboard_ready_count
                ),
                latest_pipeline_proof AS (
                    SELECT
                        id,
                        state,
                        run_at,
                        external_source_only_confirmed,
                        statement_consumer_confirmed,
                        balance_sheet_presentation_confirmed,
                        analysis_consumer_confirmed,
                        ratio_consumer_confirmed,
                        trend_consumer_confirmed,
                        dashboard_consumer_confirmed,
                        reporting_ready_rows,
                        statement_summary_rows,
                        balance_sheet_rows,
                        profit_loss_rows,
                        balance_sheet_presentation_rows,
                        financial_analysis_metric_rows,
                        financial_ratio_rows,
                        financial_trend_rows,
                        finance_dashboard_ready_rows
                    FROM l10n_am_external_pipeline_proof
                    ORDER BY run_at DESC, id DESC
                    LIMIT 1
                ),
                counted AS (
                    SELECT
                        row.*,
                        latest_pipeline_proof.id AS sample_pipeline_proof_id,
                        coalesce(latest_pipeline_proof.state, 'not_run') AS sample_pipeline_state,
                        latest_pipeline_proof.run_at AS sample_pipeline_run_at,
                        source_counts.source_of_record_profile_count,
                        readiness_counts.current_source_profile_count,
                        readiness_counts.reporting_ready_count,
                        readiness_counts.statement_summary_line_count,
                        consumer_counts.balance_sheet_row_count,
                        consumer_counts.profit_loss_row_count,
                        consumer_counts.balance_sheet_presentation_row_count,
                        consumer_counts.financial_analysis_metric_count,
                        consumer_counts.financial_ratio_count,
                        consumer_counts.financial_trend_count,
                        consumer_counts.dashboard_ready_count,
                        CASE row.count_kind
                            WHEN 'source_profiles' THEN greatest(source_counts.source_of_record_profile_count, 1)
                            WHEN 'reporting_ready_profiles' THEN greatest(source_counts.source_of_record_profile_count, 1)
                            WHEN 'statement_summary' THEN greatest(source_counts.source_of_record_profile_count, 1)
                            WHEN 'dashboard_ready' THEN greatest(source_counts.source_of_record_profile_count, 1)
                            ELSE row.minimum_expected_row_count
                        END::integer AS expected_row_count,
                        CASE row.count_kind
                            WHEN 'source_profiles' THEN readiness_counts.current_source_profile_count
                            WHEN 'reporting_ready_profiles' THEN readiness_counts.reporting_ready_count
                            WHEN 'statement_summary' THEN readiness_counts.statement_summary_line_count
                            WHEN 'balance_sheet' THEN consumer_counts.balance_sheet_row_count
                            WHEN 'profit_loss' THEN consumer_counts.profit_loss_row_count
                            WHEN 'balance_sheet_presentation' THEN consumer_counts.balance_sheet_presentation_row_count
                            WHEN 'financial_analysis' THEN consumer_counts.financial_analysis_metric_count
                            WHEN 'financial_ratios' THEN consumer_counts.financial_ratio_count
                            WHEN 'financial_trends' THEN consumer_counts.financial_trend_count
                            WHEN 'dashboard_ready' THEN consumer_counts.dashboard_ready_count
                            ELSE 0
                        END::integer AS current_row_count,
                        CASE row.count_kind
                            WHEN 'source_profiles' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.external_source_only_confirmed
                                AND latest_pipeline_proof.reporting_ready_rows > 0,
                                false
                            )
                            WHEN 'reporting_ready_profiles' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.external_source_only_confirmed
                                AND latest_pipeline_proof.reporting_ready_rows > 0,
                                false
                            )
                            WHEN 'statement_summary' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.statement_summary_rows > 0,
                                false
                            )
                            WHEN 'balance_sheet' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.statement_consumer_confirmed
                                AND latest_pipeline_proof.balance_sheet_rows > 0,
                                false
                            )
                            WHEN 'profit_loss' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.statement_consumer_confirmed
                                AND latest_pipeline_proof.profit_loss_rows > 0,
                                false
                            )
                            WHEN 'balance_sheet_presentation' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.balance_sheet_presentation_confirmed
                                AND latest_pipeline_proof.balance_sheet_presentation_rows > 0,
                                false
                            )
                            WHEN 'financial_analysis' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.analysis_consumer_confirmed
                                AND latest_pipeline_proof.financial_analysis_metric_rows > 0,
                                false
                            )
                            WHEN 'financial_ratios' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.ratio_consumer_confirmed
                                AND latest_pipeline_proof.financial_ratio_rows > 0,
                                false
                            )
                            WHEN 'financial_trends' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.trend_consumer_confirmed
                                AND latest_pipeline_proof.financial_trend_rows > 0,
                                false
                            )
                            WHEN 'dashboard_ready' THEN coalesce(
                                latest_pipeline_proof.state = 'passed'
                                AND latest_pipeline_proof.dashboard_consumer_confirmed
                                AND latest_pipeline_proof.finance_dashboard_ready_rows > 0,
                                false
                            )
                            ELSE false
                        END AS development_engine_proof_available
                    FROM proof_rows row
                    CROSS JOIN source_counts
                    CROSS JOIN readiness_counts
                    CROSS JOIN consumer_counts
                    LEFT JOIN latest_pipeline_proof ON true
                )
                SELECT
                    sequence AS id,
                    sequence,
                    activation_sequence AS activation_line_id,
                    proof_key,
                    proof_label,
                    gate_name,
                    consumer_key,
                    CASE
                        WHEN count_kind != 'source_profiles'
                         AND current_source_profile_count = 0
                        THEN 'waiting_for_current_tb_gl'
                        WHEN count_kind NOT IN ('source_profiles', 'reporting_ready_profiles')
                         AND reporting_ready_count = 0
                        THEN 'waiting_for_reporting_readiness'
                        WHEN current_row_count < expected_row_count
                        THEN CASE
                            WHEN count_kind = 'source_profiles' THEN 'waiting_for_current_tb_gl'
                            WHEN count_kind = 'reporting_ready_profiles' THEN 'waiting_for_reporting_readiness'
                            ELSE 'waiting_for_consumer_rows'
                        END
                        ELSE 'proof_available'
                    END AS proof_status,
                    'armosphera_current_tb_gl_bundle' AS private_evidence_bundle_id,
                    'private/armosphera-llc-tb-gl/' AS private_evidence_location_template,
                    proof_surface_text,
                    next_action,
                    'Read-only checklist: does not import files, store private values, publish reports, clear gates, create Odoo accounting records, or post journals.' AS safety_message,
                    source_of_record_profile_count,
                    current_source_profile_count,
                    reporting_ready_count,
                    statement_summary_line_count,
                    balance_sheet_row_count,
                    profit_loss_row_count,
                    balance_sheet_presentation_row_count,
                    financial_analysis_metric_count,
                    financial_ratio_count,
                    financial_trend_count,
                    dashboard_ready_count,
                    expected_row_count,
                    current_row_count,
                    greatest(expected_row_count - current_row_count, 0)::integer AS missing_row_count,
                    sample_pipeline_proof_id,
                    sample_pipeline_state,
                    sample_pipeline_run_at,
                    development_engine_proof_available,
                    CASE
                        WHEN development_engine_proof_available THEN
                            'Development sample pipeline proof covers this consumer using temporary external TB/GL records and deletes them afterward; current Armosphera private TB/GL evidence is still required for production proof.'
                        WHEN sample_pipeline_proof_id IS NULL THEN
                            'No sample pipeline proof record is available yet; run External Finance Pipeline Proof to prove the development engine without private data.'
                        ELSE
                            'Latest sample pipeline proof does not prove this consumer; rerun the sample pipeline proof and review its counters.'
                    END AS development_engine_proof_message,
                    true AS private_data_required,
                    true AS owner_review_required,
                    (current_row_count >= expected_row_count) AS proof_available,
                    false AS can_clear_gate_from_proof,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS confirms_batches,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS creates_odoo_accounting_records,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    false AS clears_owner_gates,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM counted
            )
        """)


class ArmeniaExternalReportingCurrentDataActionLine(models.Model):
    _name = "l10n_am.external.reporting.current.data.action.line"
    _description = "Armenia External Reporting Current Data Action Plan"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    proof_line_id = fields.Many2one("l10n_am.external.reporting.consumer.proof.line", readonly=True)
    proof_key = fields.Char(readonly=True)
    proof_label = fields.Char(readonly=True)
    gate_name = fields.Char(readonly=True)
    consumer_key = fields.Char(readonly=True)
    proof_status = fields.Char(readonly=True)
    action_status = fields.Selection(
        [
            ("create_private_export_receipt", "Create private export receipt"),
            ("waiting_for_private_exports", "Waiting for private exports"),
            ("waiting_for_public_receipt_validation", "Waiting for public receipt validation"),
            ("waiting_for_odoo_pair_preflight", "Waiting for Odoo pair preflight"),
            ("waiting_for_guarded_import_review", "Waiting for guarded import review"),
            ("waiting_for_reporting_publication", "Waiting for reporting publication"),
            ("waiting_for_private_owner_review", "Waiting for private owner review"),
        ],
        readonly=True,
    )
    action_message = fields.Text(readonly=True)
    development_engine_proof_available = fields.Boolean(readonly=True)
    current_private_data_available = fields.Boolean(readonly=True)
    development_to_current_gap_message = fields.Text(readonly=True)
    private_evidence_bundle_id = fields.Char(readonly=True)
    private_evidence_location_template = fields.Char(readonly=True)
    recommended_period_label = fields.Char(readonly=True)
    recommended_period_start = fields.Date(readonly=True)
    recommended_period_end = fields.Date(readonly=True)
    private_export_receipt_count = fields.Integer(readonly=True)
    waiting_private_export_receipt_count = fields.Integer(readonly=True)
    private_export_pair_ready_count = fields.Integer(readonly=True)
    public_validation_ready_bundle_count = fields.Integer(readonly=True)
    public_validation_missing_value_count = fields.Integer(readonly=True)
    public_validation_unsafe_key_count = fields.Integer(readonly=True)
    odoo_pair_preflight_ready_count = fields.Integer(readonly=True)
    guarded_review_batch_count = fields.Integer(readonly=True)
    expected_row_count = fields.Integer(readonly=True)
    current_row_count = fields.Integer(readonly=True)
    missing_row_count = fields.Integer(readonly=True)
    private_preflight_command_template = fields.Text(readonly=True)
    public_receipt_validation_command_template = fields.Text(readonly=True)
    public_receipt_bridge_path = fields.Char(readonly=True)
    public_receipt_validation_path = fields.Char(readonly=True)
    required_private_evidence_text = fields.Text(readonly=True)
    required_public_receipt_text = fields.Text(readonly=True)
    safe_odoo_surface_text = fields.Text(readonly=True)
    requires_private_exports = fields.Boolean(readonly=True)
    requires_private_preflight = fields.Boolean(readonly=True)
    requires_public_receipt_validation = fields.Boolean(readonly=True)
    requires_odoo_pair_preflight = fields.Boolean(readonly=True)
    requires_guarded_import_review = fields.Boolean(readonly=True)
    requires_reporting_publication_review = fields.Boolean(readonly=True)
    can_clear_gate_from_action_plan = fields.Boolean(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    confirms_batches = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    creates_odoo_accounting_records = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    action_plan_safe = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_external_reporting_current_data_action_line AS (
                WITH receipt_counts AS (
                    SELECT
                        count(*) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        )::integer AS private_export_receipt_count,
                        count(*) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                              AND receipt.receipt_status IN (
                                  'waiting_for_private_exports',
                                  'waiting_for_complete_private_export_pair'
                              )
                        )::integer AS waiting_private_export_receipt_count,
                        count(*) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                              AND receipt.can_proceed_to_guarded_import_review
                        )::integer AS private_export_pair_ready_count,
                        count(*) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                              AND receipt.public_validation_ready_bundle_count > 0
                        )::integer AS public_validation_ready_bundle_count,
                        coalesce(sum(receipt.public_validation_missing_value_count) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ), 0)::integer AS public_validation_missing_value_count,
                        coalesce(sum(receipt.public_validation_unsafe_key_count) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ), 0)::integer AS public_validation_unsafe_key_count,
                        count(*) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                              AND receipt.odoo_pair_preflight_ready
                        )::integer AS odoo_pair_preflight_ready_count,
                        coalesce(sum(batch_counts.review_batch_count) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ), 0)::integer AS guarded_review_batch_count,
                        min(receipt.recommended_period_start) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS recommended_period_start,
                        max(receipt.recommended_period_end) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS recommended_period_end,
                        max(receipt.recommended_period_label) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS recommended_period_label,
                        max(receipt.period_prefilled_private_preflight_command) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS private_preflight_command_template,
                        max(receipt.public_receipt_validation_command_template) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS public_receipt_validation_command_template,
                        max(receipt.public_receipt_bridge_path) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS public_receipt_bridge_path,
                        max(receipt.public_receipt_validation_path) FILTER (
                            WHERE receipt.active
                              AND receipt.dataset_owner = 'Armosphera LLC'
                              AND receipt.source_family = 'armenian_software'
                        ) AS public_receipt_validation_path
                    FROM l10n_am_external_private_export_receipt receipt
                    LEFT JOIN LATERAL (
                        SELECT count(*)::integer AS review_batch_count
                        FROM l10n_am_external_import_batch batch
                        WHERE batch.private_export_receipt_id = receipt.id
                    ) batch_counts ON true
                ),
                planned AS (
                    SELECT
                        proof.*,
                        receipt_counts.*,
                        CASE
                            WHEN proof.proof_available THEN 'waiting_for_private_owner_review'
                            WHEN receipt_counts.private_export_receipt_count = 0 THEN 'create_private_export_receipt'
                            WHEN receipt_counts.private_export_pair_ready_count = 0 THEN 'waiting_for_private_exports'
                            WHEN receipt_counts.public_validation_ready_bundle_count = 0
                              OR receipt_counts.public_validation_missing_value_count > 0
                              OR receipt_counts.public_validation_unsafe_key_count > 0
                            THEN 'waiting_for_public_receipt_validation'
                            WHEN receipt_counts.odoo_pair_preflight_ready_count = 0 THEN 'waiting_for_odoo_pair_preflight'
                            WHEN receipt_counts.guarded_review_batch_count = 0 THEN 'waiting_for_guarded_import_review'
                            ELSE 'waiting_for_reporting_publication'
                        END AS action_status
                    FROM l10n_am_external_reporting_consumer_proof_line proof
                    CROSS JOIN receipt_counts
                )
                SELECT
                    proof_line.id,
                    proof_line.sequence,
                    proof_line.id AS proof_line_id,
                    proof_line.proof_key,
                    proof_line.proof_label,
                    proof_line.gate_name,
                    proof_line.consumer_key,
                    proof_line.proof_status::varchar,
                    proof_line.action_status,
                    CASE proof_line.action_status
                        WHEN 'create_private_export_receipt' THEN
                            'Create or refresh the Armosphera private export receipt metadata, without attaching files or storing private values.'
                        WHEN 'waiting_for_private_exports' THEN
                            'Export the current closed-period canonical trial balance and general ledger from the source accounting system into the private drop zone, then run private preflight.'
                        WHEN 'waiting_for_public_receipt_validation' THEN
                            'After private preflight, publish only the aggregate public receipt bridge and import its public validation metadata.'
                        WHEN 'waiting_for_odoo_pair_preflight' THEN
                            'Run the Odoo pair preflight against the reviewed public receipt route before any guarded import review.'
                        WHEN 'waiting_for_guarded_import_review' THEN
                            'Run guarded TB/GL pair import for review batches only; keep reports unpublished and journals unposted.'
                        WHEN 'waiting_for_reporting_publication' THEN
                            'Review external statement, analysis, ratio, trend, and dashboard rows produced from the private review batches.'
                        ELSE
                            'Private owner/accountant review is still required; this action plan never clears production gates by itself.'
                    END AS action_message,
                    proof_line.development_engine_proof_available,
                    proof_line.proof_available AS current_private_data_available,
                    CASE
                        WHEN proof_line.development_engine_proof_available AND NOT proof_line.proof_available THEN
                            'Development engine proof exists from temporary sample TB/GL data; current Armosphera private TB/GL data is still missing for this consumer.'
                        WHEN proof_line.proof_available THEN
                            'Current private-data proof rows exist, but private owner review and regulated approvals still control gate clearing.'
                        ELSE
                            'Neither the sample development proof nor current private-data proof is available for this consumer.'
                    END AS development_to_current_gap_message,
                    proof_line.private_evidence_bundle_id,
                    proof_line.private_evidence_location_template,
                    proof_line.recommended_period_label,
                    proof_line.recommended_period_start,
                    proof_line.recommended_period_end,
                    proof_line.private_export_receipt_count,
                    proof_line.waiting_private_export_receipt_count,
                    proof_line.private_export_pair_ready_count,
                    proof_line.public_validation_ready_bundle_count,
                    proof_line.public_validation_missing_value_count,
                    proof_line.public_validation_unsafe_key_count,
                    proof_line.odoo_pair_preflight_ready_count,
                    proof_line.guarded_review_batch_count,
                    proof_line.expected_row_count,
                    proof_line.current_row_count,
                    proof_line.missing_row_count,
                    coalesce(
                        proof_line.private_preflight_command_template,
                        'python3 tools/odoo_armosphera_private_export_preflight.py --auto-detect-private-pair --period-start "$PERIOD_START" --period-end "$PERIOD_END" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md'
                    ) AS private_preflight_command_template,
                    coalesce(
                        proof_line.public_receipt_validation_command_template,
                        'python3 tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md'
                    ) AS public_receipt_validation_command_template,
                    coalesce(
                        proof_line.public_receipt_bridge_path,
                        'docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json'
                    ) AS public_receipt_bridge_path,
                    coalesce(
                        proof_line.public_receipt_validation_path,
                        'docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json'
                    ) AS public_receipt_validation_path,
                    'canonical trial balance CSV; canonical general ledger CSV; private preflight aggregate result; Odoo pair preflight receipt; guarded import-review batch receipt' AS required_private_evidence_text,
                    'public aggregate bridge JSON; public validation JSON; no private filenames, hashes, rows, values, totals, partners, credentials, certificates, or keys' AS required_public_receipt_text,
                    'Private Export Receipts; Private Export Handoff Queue; Daily TB/GL Pair Readiness; Preflight TB/GL Pair; Import TB/GL Pair for Review; Reporting Consumer Proof Checklist' AS safe_odoo_surface_text,
                    true AS requires_private_exports,
                    true AS requires_private_preflight,
                    true AS requires_public_receipt_validation,
                    true AS requires_odoo_pair_preflight,
                    true AS requires_guarded_import_review,
                    true AS requires_reporting_publication_review,
                    false AS can_clear_gate_from_action_plan,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS confirms_batches,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS creates_odoo_accounting_records,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    false AS clears_owner_gates,
                    false AS production_ready,
                    true AS action_plan_safe,
                    now()::timestamp AS snapshot_at
                FROM planned proof_line
            )
        """)

    def action_open_proof_line(self):
        self.ensure_one()
        if not self.proof_line_id:
            raise UserError(_("No reporting consumer proof row is linked to this action-plan line."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Reporting Consumer Proof"),
            "res_model": "l10n_am.external.reporting.consumer.proof.line",
            "res_id": self.proof_line_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_private_export_receipts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armosphera Private Export Receipts"),
            "res_model": "l10n_am.external.private.export.receipt",
            "view_mode": "list,form",
            "target": "current",
            "domain": [
                ("active", "=", True),
                ("dataset_owner", "=", "Armosphera LLC"),
                ("source_family", "=", "armenian_software"),
            ],
        }

    def action_open_private_export_handoff_queue(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armosphera Private Export Handoff Queue"),
            "res_model": "l10n_am.external.private.export.handoff.line",
            "view_mode": "list,form",
            "target": "current",
            "domain": [
                ("dataset_owner", "=", "Armosphera LLC"),
                ("source_family", "=", "armenian_software"),
            ],
        }

    def action_open_daily_pair_readiness(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armosphera Daily TB/GL Pair Readiness"),
            "res_model": "l10n_am.external.daily.import.pair.line",
            "view_mode": "list,form",
            "target": "current",
            "domain": [
                ("source_family", "=", "armenian_software"),
                ("latest_private_export_receipt_id", "!=", False),
            ],
        }
