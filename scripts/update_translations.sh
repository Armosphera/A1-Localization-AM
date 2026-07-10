#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
BASE_COMPOSE="${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
EXPORT_COMPOSE="${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.translation-export.yml"
PROJECT_NAME="${A1_TRANSLATION_EXPORT_PROJECT:-a1-suite-translation-export}"
DATABASE="a1_translation_export"

compose=(docker compose -p "${PROJECT_NAME}" -f "${BASE_COMPOSE}" -f "${EXPORT_COMPOSE}")

cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

modules=()
while IFS= read -r module; do
  modules+=("${module}")
done < <(
  python3 - "${ROOT_DIR}/data/governance/odoo_install_matrix_v0.8.json" <<'PY'
import json
import sys
from pathlib import Path

matrix = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for module in matrix["install_order"]:
    print(module)
PY
)

if [[ "${#modules[@]}" -eq 0 ]]; then
  echo "No A1 modules found in the install matrix." >&2
  exit 2
fi

module_csv="$(IFS=,; echo "${modules[*]}")"

echo "[A1] Starting disposable Odoo 19 translation database"
"${compose[@]}" up -d --wait db

echo "[A1] Installing A1 module graph"
"${compose[@]}" run --rm odoo-runtime-uat \
  odoo -c /etc/odoo/odoo.conf -d "${DATABASE}" -i "${module_csv}" \
  --without-demo --stop-after-init --no-http

echo "[A1] Exporting per-module POT catalogs"
"${compose[@]}" run --rm odoo-runtime-uat \
  odoo i18n export "${modules[@]}" -l pot -c /etc/odoo/odoo.conf -d "${DATABASE}"

echo "[A1] Synchronizing module-owned Armenian catalogs"
python3 "${ROOT_DIR}/scripts/sync_a1_hy_catalogs.py" --write
python3 "${ROOT_DIR}/scripts/validate_translations.py" "${ROOT_DIR}/addons_a1" --strict-empty

echo "[A1] Exported ${#modules[@]} templates and synchronized Armenian catalogs under addons_a1/*/i18n/"
