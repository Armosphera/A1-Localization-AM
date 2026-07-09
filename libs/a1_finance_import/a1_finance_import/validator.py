from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from .models import ImportBatch, ValidationErrorItem, ValidationReport

_ALLOWED_CURRENCY_CODES = {"AMD", "USD", "EUR", "RUB", "GEL"}


def load_account_mapping(path: str | Path) -> set[str]:
    """Load approved source account codes from CSV.

    Expected columns: source_account_code,official_coa_account_code,active
    The tool validates against source_account_code because this is the code present
    in the incoming Armenian Software/Armsoft daily export.
    """
    result: set[str] = set()
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "source_account_code" not in {f.strip() for f in reader.fieldnames}:
            raise ValueError("Mapping CSV must contain source_account_code")
        for row in reader:
            active = (row.get("active") or "1").strip().lower() not in {"0", "false", "no", "n"}
            if active:
                code = "".join((row.get("source_account_code") or "").split())
                if code:
                    result.add(code)
    return result


def _money_equal(left: Decimal, right: Decimal) -> bool:
    return left.quantize(Decimal("0.01")) == right.quantize(Decimal("0.01"))


def validate_batch(
    batch: ImportBatch,
    *,
    account_mapping: set[str],
    known_file_hashes: set[str] | None = None,
    allowed_currencies: set[str] | None = None,
) -> ValidationReport:
    known_file_hashes = known_file_hashes or set()
    allowed_currencies = allowed_currencies or _ALLOWED_CURRENCY_CODES
    errors: list[ValidationErrorItem] = []
    warnings: list[ValidationErrorItem] = []

    if batch.file_hash in known_file_hashes:
        errors.append(ValidationErrorItem("duplicate_file", "The file hash has already been imported."))

    if not batch.lines:
        errors.append(ValidationErrorItem("empty_batch", "Journal import contains no lines."))

    if not _money_equal(batch.total_debit(), batch.total_credit()):
        errors.append(
            ValidationErrorItem(
                "unbalanced_batch",
                f"Debit total {batch.total_debit()} does not equal credit total {batch.total_credit()}.",
            )
        )

    for line in batch.lines:
        if line.currency not in allowed_currencies:
            errors.append(ValidationErrorItem("invalid_currency", f"Currency {line.currency} is not allowed.", line.source_row_no))
        if line.fx_rate <= 0:
            errors.append(ValidationErrorItem("invalid_fx_rate", "FX rate must be positive.", line.source_row_no))
        if line.debit_amount < 0 or line.credit_amount < 0:
            errors.append(ValidationErrorItem("negative_amount", "Debit/credit amounts must not be negative.", line.source_row_no))
        if line.debit_amount == 0 and line.credit_amount == 0:
            errors.append(ValidationErrorItem("zero_line", "Both debit and credit are zero.", line.source_row_no))
        if line.account_debit not in account_mapping:
            errors.append(ValidationErrorItem("unmapped_debit_account", f"Debit account {line.account_debit} is not mapped.", line.source_row_no))
        if line.account_credit not in account_mapping:
            errors.append(ValidationErrorItem("unmapped_credit_account", f"Credit account {line.account_credit} is not mapped.", line.source_row_no))
        if line.account_debit == line.account_credit:
            warnings.append(ValidationErrorItem("same_debit_credit", "Debit and credit accounts are identical.", line.source_row_no, severity="warning"))

    status = "validated" if not errors else "quarantined"
    return ValidationReport(status=status, batch=batch, errors=errors, warnings=warnings, duplicate_known=batch.file_hash in known_file_hashes)
