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
ODOO_IMAGE="${A1_TRANSLATION_ODOO_IMAGE:-odoo:19@sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5}"
POSTGRES_IMAGE="${A1_TRANSLATION_POSTGRES_IMAGE:-postgres:16.14@sha256:17e67d7b9890c99b055ba1e0d5c5be4ec27c9d3a72bda32db24a5e5d8a85af0c}"

if [[ -z "${PROJECT_NAME}" ]]; then
  echo "Set A1_TRANSLATION_COMPOSE_PROJECT to the exact local compose project." >&2
  exit 2
fi
if [[ ! "${DATABASE}" =~ ^[a-zA-Z0-9_]+$ ]]; then
  echo "Usage: $0 <safe_database_name>" >&2
  exit 2
fi

python3 "${ROOT_DIR}/scripts/translation_runtime_evidence.py" check-images \
  --root "${ROOT_DIR}" \
  --odoo-image "${ODOO_IMAGE}" \
  --postgres-image "${POSTGRES_IMAGE}"
export A1_TRANSLATION_ODOO_IMAGE="${ODOO_IMAGE}"
export A1_TRANSLATION_POSTGRES_IMAGE="${POSTGRES_IMAGE}"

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

python3 "${ROOT_DIR}/scripts/translation_runtime_evidence.py" build \
  --root "${ROOT_DIR}" \
  --odoo-image "${ODOO_IMAGE}" \
  --postgres-image "${POSTGRES_IMAGE}"
python3 "${ROOT_DIR}/scripts/translation_runtime_evidence.py" validate \
  --root "${ROOT_DIR}" \
  --require-runtime-inputs

echo "[A1] Translation runtime certification passed for ${DATABASE}"
