#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${A1_TRANSLATION_COMPOSE_FILE:-${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml}"
RUNTIME_COMPOSE_FILE="${A1_TRANSLATION_RUNTIME_COMPOSE_FILE:-${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.translation-runtime.yml}"
PROJECT_NAME="${A1_TRANSLATION_COMPOSE_PROJECT:-}"
DATABASE="${1:-}"
RUNTIME_CONFIG="${ROOT_DIR}/packaging/odoo_runtime_uat/odoo-runtime-translation.conf"

if [[ "${A1_TRANSLATION_IMPORT_APPROVED:-false}" != "true" ]]; then
  echo "Set A1_TRANSLATION_IMPORT_APPROVED=true for this explicit database mutation." >&2
  exit 2
fi
if [[ -z "${PROJECT_NAME}" ]]; then
  echo "Set A1_TRANSLATION_COMPOSE_PROJECT to the exact local compose project." >&2
  exit 2
fi
if [[ ! "${DATABASE}" =~ ^[a-zA-Z0-9_]+$ ]]; then
  echo "Usage: $0 <safe_database_name>" >&2
  exit 2
fi

compose=(docker compose -p "${PROJECT_NAME}" -f "${COMPOSE_FILE}" -f "${RUNTIME_COMPOSE_FILE}")
work_dir="$(mktemp -d "${TMPDIR:-/tmp}/a1-i18n-import.XXXXXX")"
cleanup() {
  rm -rf "${work_dir}"
}
trap cleanup EXIT INT TERM

echo "[A1] Verifying target database graph and overlay state"
"${compose[@]}" exec -T db \
  psql -U odoo -d "${DATABASE}" -Atc \
  "SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name" \
  > "${work_dir}/installed_modules.txt"

language_ready="$("${compose[@]}" exec -T db \
  psql -U odoo -d "${DATABASE}" -Atc \
  "SELECT count(*) FROM res_lang WHERE code = 'hy_AM' AND iso_code = 'hy' AND active")"
if [[ "${language_ready}" != "1" ]]; then
  echo "Target database must have exactly one active hy_AM locale with ISO code hy." >&2
  exit 2
fi

python3 "${ROOT_DIR}/scripts/exact_translation_graph.py" validate \
  --root "${ROOT_DIR}" \
  --modules "${work_dir}/installed_modules.txt" \
  --allow-incomplete \
  --json-out "${work_dir}/status.json"

python3 - "${work_dir}/status.json" <<'PY'
import json
import os
import sys
from pathlib import Path

status = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if not status["structurally_complete"]:
    raise SystemExit("Exact translation graph is structurally incomplete; import blocked.")
if not status["production_ready"] and os.environ.get(
    "A1_TRANSLATION_REVIEW_PENDING_APPROVED", "false"
) != "true":
    raise SystemExit(
        "Translation review is pending; set "
        "A1_TRANSLATION_REVIEW_PENDING_APPROVED=true only for an approved dev/UAT import."
    )
PY

echo "[A1] Building derived Odoo image with hash-bound Armenian catalogs"
"${compose[@]}" build odoo-runtime-uat

echo "[A1] Verifying Odoo Python and JavaScript translations from the image layer"
"${compose[@]}" run --rm \
  -v "${ROOT_DIR}/scripts:/a1/scripts:ro" \
  -v "${ROOT_DIR}/i18n:/a1/i18n:rw" \
  -v "${RUNTIME_CONFIG}:/etc/odoo/odoo-translation.conf:ro" \
  --entrypoint python3 \
  odoo-runtime-uat \
  /a1/scripts/verify_odoo_code_translations.py \
  --config /etc/odoo/odoo-translation.conf \
  --overlays /a1/i18n/overlays \
  --inventory /a1/i18n/overlays/inventory.json \
  --language hy_AM \
  --json-out /a1/i18n/.runtime-code-report.json

echo "[A1] Importing database-backed Armenian model terms into ${DATABASE}"
"${compose[@]}" run --rm \
  -v "${ROOT_DIR}/i18n:/a1/i18n:ro" \
  -v "${RUNTIME_CONFIG}:/etc/odoo/odoo-translation.conf:ro" \
  --entrypoint /bin/bash \
  odoo-runtime-uat -lc \
  'set -euo pipefail; files=(/a1/i18n/overlays/*/hy.po); odoo i18n import "${files[@]}" -w -l hy -c /etc/odoo/odoo-translation.conf -d "$1"' \
  -- "${DATABASE}"

echo "[A1] Installed exact-graph Armenian layer and model terms into ${DATABASE}"
