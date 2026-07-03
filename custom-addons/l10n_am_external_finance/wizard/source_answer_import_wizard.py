import json

from odoo import _, fields, models
from odoo.exceptions import UserError


class ArmeniaSourceAnswerImportWizard(models.TransientModel):
    _name = "l10n_am.external.source.answer.import.wizard"
    _description = "Armenia External Source Answer Import Wizard"

    template_id = fields.Many2one(
        "l10n_am.external.source.answer.template",
        required=True,
    )
    answer_template_json = fields.Text(required=True)
    validation_status = fields.Selection(
        [
            ("not_checked", "Not checked"),
            ("valid", "Valid"),
            ("missing_answers", "Missing answers"),
        ],
        default="not_checked",
        readonly=True,
    )
    missing_answer_count = fields.Integer(readonly=True)
    missing_answer_summary = fields.Text(readonly=True)
    safety_message = fields.Text(
        default=lambda self: _(
            "Creates a source-intake packet only. It does not create source profiles, "
            "import files, create mappings, confirm batches, publish reports, post journals, "
            "or approve a source."
        ),
        readonly=True,
    )

    def action_validate_answer_template(self):
        self.ensure_one()
        values, missing = self._prepare_intake_values()
        self.write({
            "validation_status": "valid" if not missing else "missing_answers",
            "missing_answer_count": len(missing),
            "missing_answer_summary": ", ".join(missing),
        })
        if missing:
            raise UserError(_("Filled answer template is missing: %(answers)s", answers=", ".join(missing)))
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Source Answer Template"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_create_source_intake(self):
        self.ensure_one()
        values, missing = self._prepare_intake_values()
        if missing:
            self.write({
                "validation_status": "missing_answers",
                "missing_answer_count": len(missing),
                "missing_answer_summary": ", ".join(missing),
            })
            raise UserError(_("Filled answer template is missing: %(answers)s", answers=", ".join(missing)))

        intake = self.env["l10n_am.external.source.intake"].create(values)
        self.write({
            "validation_status": "valid",
            "missing_answer_count": 0,
            "missing_answer_summary": "",
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("External Source Intake"),
            "res_model": "l10n_am.external.source.intake",
            "res_id": intake.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_intake_values(self):
        self.ensure_one()
        payload = self._load_payload()
        self._validate_payload_header(payload)

        answers = self._answers_by_question_key(payload)
        values = {
            "name": _("Source intake from %(template)s", template=self.template_id.name),
            "company_id": self.env.company.id,
            "source_family": self.template_id.source_family,
            "import_mode": self.template_id.import_mode,
            "expected_import_frequency": "daily",
            "approval_status": "answers_collected",
        }
        notes = [
            _("Created from source answer template: %(template)s", template=self.template_id.display_name),
            self.safety_message or "",
        ]

        for question in self.template_id._get_template_questions():
            answer = answers.get(question.question_key)
            value = self._extract_answer_value(answer)
            if not self._is_answer_present(value):
                continue
            target_field = question.target_field
            if target_field == "notes":
                notes.append("%s: %s" % (question.question_key, value))
            elif target_field == "has_sample_file":
                values.update(self._sample_file_values(value))
            elif target_field == "freshness_tolerance_days":
                values[target_field] = self._integer_value(value, question.question_key)
            elif target_field in self._selection_fields():
                values[target_field] = self._selection_value(target_field, value)
            elif target_field in self._simple_text_fields():
                values[target_field] = str(value).strip()

        values["notes"] = "\n".join(note for note in notes if note)
        missing = self._missing_required_answers(values)
        return values, missing

    def _load_payload(self):
        try:
            payload = json.loads(self.answer_template_json or "")
        except json.JSONDecodeError as exc:
            raise UserError(_("Answer template JSON is invalid: %(error)s", error=str(exc))) from exc
        if not isinstance(payload, dict):
            raise UserError(_("Answer template JSON must be an object."))
        return payload

    def _validate_payload_header(self, payload):
        schema = payload.get("schema")
        if schema != self.template_id.schema_version:
            raise UserError(_("Answer template schema does not match the selected template."))
        if payload.get("source_family") != self.template_id.source_family:
            raise UserError(_("Answer template source family does not match the selected template."))
        if payload.get("import_mode") != self.template_id.import_mode:
            raise UserError(_("Answer template import mode does not match the selected template."))

    def _answers_by_question_key(self, payload):
        rows = payload.get("answers")
        if not isinstance(rows, list):
            raise UserError(_("Answer template JSON must include an answers list."))
        answers = {}
        for row in rows:
            if not isinstance(row, dict) or not row.get("question_key"):
                continue
            answers[row["question_key"]] = row
        return answers

    def _extract_answer_value(self, answer):
        if not isinstance(answer, dict):
            return None
        return answer.get("answer")

    def _is_answer_present(self, value):
        if value is None:
            return False
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, dict):
            return bool(value)
        return True

    def _sample_file_values(self, value):
        if isinstance(value, dict):
            provided = self._boolean_value(
                value.get("provided", value.get("has_sample_file", value.get("answer", False)))
            )
            return {
                "has_sample_file": provided,
                "sample_file_name": str(value.get("file_name") or value.get("name") or "").strip(),
                "sample_file_checksum": str(value.get("checksum") or "").strip(),
            }
        return {"has_sample_file": self._boolean_value(value)}

    def _selection_fields(self):
        return {
            "delivery_method",
            "file_format",
            "language",
            "header_row_status",
            "currency_source",
            "chart_alignment_status",
        }

    def _simple_text_fields(self):
        return {
            "software_name",
            "delimiter",
            "account_code_sample",
            "trial_balance_headers",
            "general_ledger_headers",
        }

    def _selection_value(self, field_name, value):
        value_text = str(value or "").strip()
        if not value_text:
            return False
        selection = self.env["l10n_am.external.source.intake"]._fields[field_name].selection
        by_key = {key: key for key, _label in selection}
        by_label = {self._normalize_selection_text(label): key for key, label in selection}
        normalized = self._normalize_selection_text(value_text)
        if value_text in by_key:
            return value_text
        if normalized in by_label:
            return by_label[normalized]
        if normalized in by_key:
            return normalized
        raise UserError(_("Unsupported value '%(value)s' for %(field)s.", value=value_text, field=field_name))

    def _normalize_selection_text(self, value):
        return str(value or "").strip().casefold().replace(" ", "_").replace("-", "_")

    def _boolean_value(self, value):
        if isinstance(value, bool):
            return value
        normalized = str(value or "").strip().casefold()
        return (
            normalized in ("1", "true", "yes", "y", "provided", "available")
            or normalized.startswith("yes")
        )

    def _integer_value(self, value, key):
        try:
            parsed = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise UserError(_("Answer %(key)s must be a non-negative integer.", key=key)) from exc
        if parsed < 0:
            raise UserError(_("Answer %(key)s must be a non-negative integer.", key=key))
        return parsed

    def _missing_required_answers(self, values):
        missing = []
        if not values.get("software_name"):
            missing.append(_("software name"))
        if values.get("delivery_method", "unknown") == "unknown":
            missing.append(_("delivery method"))
        if values.get("file_format", "unknown") == "unknown":
            missing.append(_("file format"))
        if values.get("file_format") == "csv" and not values.get("delimiter"):
            missing.append(_("CSV delimiter"))
        if values.get("language", "unknown") == "unknown":
            missing.append(_("export language"))
        if not values.get("has_sample_file"):
            missing.append(_("sample export file"))
        if values.get("header_row_status", "unknown") == "unknown":
            missing.append(_("header-row answer"))
        if not values.get("account_code_sample"):
            missing.append(_("sample account code"))
        if values.get("currency_source", "unknown") == "unknown":
            missing.append(_("currency source"))
        if values.get("chart_alignment_status", "unknown") == "unknown":
            missing.append(_("chart alignment answer"))
        if values.get("import_mode") in ("trial_balance", "both") and not values.get("trial_balance_headers"):
            missing.append(_("trial-balance headers"))
        if values.get("import_mode") in ("general_ledger", "both") and not values.get("general_ledger_headers"):
            missing.append(_("general-ledger headers"))
        if values.get("expected_import_frequency") != "on_demand" and values.get("freshness_tolerance_days", 0) < 0:
            missing.append(_("non-negative freshness tolerance"))
        return missing
