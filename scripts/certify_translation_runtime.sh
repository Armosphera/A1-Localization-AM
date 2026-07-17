#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${A1_TRANSLATION_COMPOSE_FILE:-${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml}"
RUNTIME_COMPOSE_FILE="${A1_TRANSLATION_RUNTIME_COMPOSE_FILE:-${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.translation-runtime.yml}"
PROJECT_NAME="${A1_TRANSLATION_COMPOSE_PROJECT:-}"
DATABASE="${1:-}"
RUNTIME_CONFIG="${ROOT_DIR}/packaging/odoo_runtime_uat/odoo-runtime-translation.conf"
RUNTIME_DIR="${ROOT_DIR}/i18n/.runtime"

if [[ -z "${PROJECT_NAME}" ]]; then
  echo "Set A1_TRANSLATION_COMPOSE_PROJECT to the exact local compose project." >&2
  exit 2
fi
if [[ ! "${DATABASE}" =~ ^[a-zA-Z0-9_]+$ ]]; then
  echo "Usage: $0 <safe_database_name>" >&2
  exit 2
fi

mkdir -p "${RUNTIME_DIR}"
bash "${ROOT_DIR}/scripts/import_translation_overlays.sh" "${DATABASE}"

compose=(docker compose -p "${PROJECT_NAME}" -f "${COMPOSE_FILE}" -f "${RUNTIME_COMPOSE_FILE}")
"${compose[@]}" exec -T db \
  psql -U odoo -d "${DATABASE}" -Atc \
  "SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name" \
  > "${RUNTIME_DIR}/installed_modules.txt"

echo "[A1] Exporting the post-install Armenian runtime graph"
"${compose[@]}" run --rm \
  -v "${ROOT_DIR}/i18n:/a1/i18n:rw" \
  -v "${RUNTIME_CONFIG}:/etc/odoo/odoo-translation.conf:ro" \
  --entrypoint /bin/bash \
  odoo-runtime-uat -lc \
  'set -euo pipefail; mapfile -t modules < /a1/i18n/.runtime/installed_modules.txt; odoo i18n export "${modules[@]}" -l hy -o /a1/i18n/.runtime/roundtrip.tgz -c /etc/odoo/odoo-translation.conf -d "$1"' \
  -- "${DATABASE}"

python3 "${ROOT_DIR}/scripts/validate_translation_roundtrip.py" \
  "${RUNTIME_DIR}/roundtrip.tgz" \
  --root "${ROOT_DIR}" \
  --json-out "${RUNTIME_DIR}/roundtrip.json"

echo "[A1] Translation runtime certification passed for ${DATABASE}"
