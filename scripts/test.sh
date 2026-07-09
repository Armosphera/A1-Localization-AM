#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/a1_finance_import:${PYTHONPATH:-}"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

echo "[A1] Running v0.5 supervised discovery and staging validation tests"
python3 -m py_compile \
  scripts/extract_arlis_coa.py \
  scripts/review_arlis_coa.py \
  scripts/validate_armsoft_journal.py \
  scripts/validate_armsoft_file.py \
  scripts/project_journal_to_ledger.py \
  scripts/project_journal_file_to_ledger.py \
  scripts/validate_translations.py \
  scripts/check_no_secrets.py \
  clients/odoo_json2/odoo_json2_client.py \
  rag/engine/legal_rag_engine.py \
  libs/a1_finance_import/a1_finance_import/*.py \
  libs/a1_legacy_discovery/a1_legacy_discovery/*.py >/dev/null
echo "[A1] Python syntax OK"

python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.csv \
  --format csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_valid.json >/tmp/a1_import_valid.log

python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --format xml \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_valid_xml.json >/tmp/a1_import_valid_xml.log

if python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_unbalanced_journal.csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_invalid.json >/tmp/a1_import_invalid.log; then
  echo "Expected unbalanced journal to fail" >&2
  exit 1
fi
echo "[A1] Multi-format finance import validator OK"

python3 scripts/project_journal_file_to_ledger.py \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --output /tmp/a1_ledger_from_xml.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 >/tmp/a1_project_xml.log
if [[ "$(($(wc -l < /tmp/a1_ledger_from_xml.csv)-1))" -ne 2 ]]; then
  echo "Expected two ledger-side rows from one paired source row" >&2
  exit 1
fi
echo "[A1] Ledger projection OK"

python3 scripts/run_legacy_discovery_probe.py \
  --fixture-html tests/fixtures/legacy_html/main_aspx_record_fixture.html \
  --fragment '#5781982' \
  --out /tmp/a1_legacy_discovery.json >/tmp/a1_legacy_discovery.log
python3 scripts/generate_legacy_field_map.py \
  --discovery /tmp/a1_legacy_discovery.json \
  --out /tmp/a1_legacy_field_map.csv >/tmp/a1_legacy_field_map.log
python3 scripts/validate_legacy_field_map.py /tmp/a1_legacy_field_map.csv >/tmp/a1_legacy_field_map_validate.log
python3 scripts/build_odoo_staging_payload.py \
  --records-json tests/fixtures/legacy_records/partner_records.json \
  --field-map tests/fixtures/legacy_mapping/field_map_partner_approved.csv \
  --entity partner \
  --out /tmp/a1_partner_staging_payload.json >/tmp/a1_staging_payload.log
python3 scripts/validate_odoo_staging_payload.py /tmp/a1_partner_staging_payload.json --entity partner >/tmp/a1_staging_payload_validate.log
echo "[A1] Legacy discovery and non-accounting staging payload checks OK"

python3 rag/engine/legal_rag_engine.py index --fixture rag/fixtures/initial_legal_fixture.json --db /tmp/a1_legal.sqlite >/tmp/a1_legal_index.log
python3 rag/engine/legal_rag_engine.py answer --db /tmp/a1_legal.sqlite --question "export customs certificate" >/tmp/a1_legal_answer.json
python3 - <<'PYCODE'
import json
from pathlib import Path
payload = json.loads(Path('/tmp/a1_legal_answer.json').read_text(encoding='utf-8'))
assert payload['citations'], 'legal answer must include citations'
print('[A1] Legal RAG fixture engine OK')
PYCODE

if command -v pytest >/dev/null 2>&1; then
  pytest -q \
    tests/test_extract_arlis_coa.py \
    tests/test_coa_review.py \
    tests/test_finance_import_validator.py \
    tests/test_finance_import_multiformat.py \
    tests/test_legal_rag_engine.py \
    tests/test_odoo_json2_client.py \
    tests/test_validate_armsoft_journal.py \
    tests/test_validate_translations.py \
    tests/test_legacy_discovery_probe.py \
    tests/test_legacy_field_mapping_and_staging.py \
    tests/test_mcp_security.py
elif python3 -m pytest --version >/dev/null 2>&1; then
  python3 -m pytest -q \
    tests/test_extract_arlis_coa.py \
    tests/test_coa_review.py \
    tests/test_finance_import_validator.py \
    tests/test_finance_import_multiformat.py \
    tests/test_legal_rag_engine.py \
    tests/test_odoo_json2_client.py \
    tests/test_validate_armsoft_journal.py \
    tests/test_validate_translations.py \
    tests/test_legacy_discovery_probe.py \
    tests/test_legacy_field_mapping_and_staging.py \
    tests/test_mcp_security.py
else
  echo "pytest not available; CLI smoke tests passed"
fi

python3 scripts/check_no_secrets.py .

echo "[A1] MCP TypeScript tests require npm install inside each MCP package. Dependency install is skipped in offline skeleton mode."
echo "[A1] v0.5 supervised discovery and staging validation tests OK"
