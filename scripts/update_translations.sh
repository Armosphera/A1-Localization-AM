#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
BASE_COMPOSE="${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
EXPORT_COMPOSE="${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.translation-export.yml"
RUNTIME_COMPOSE="${ROOT_DIR}/packaging/odoo_runtime_uat/docker-compose.translation-runtime.yml"
PROJECT_NAME="${A1_TRANSLATION_EXPORT_PROJECT:-a1-suite-translation-export}"
DATABASE="a1_translation_export"
WORK_DIR="${ROOT_DIR}/i18n/.export"
REFERENCE_ROOT="${A1_TRANSLATION_REFERENCE_ROOT:-}"
DEFAULT_ADDONS_DIR="${WORK_DIR}/default-addons"
ODOO_IMAGE="${A1_TRANSLATION_ODOO_IMAGE:-odoo:19@sha256:f54272f31d5f77e4146b887efb3761c98480317daf687e4b4b5e76ed8bcc08c5}"
POSTGRES_IMAGE="${A1_TRANSLATION_POSTGRES_IMAGE:-postgres:16.14@sha256:17e67d7b9890c99b055ba1e0d5c5be4ec27c9d3a72bda32db24a5e5d8a85af0c}"

python3 "${ROOT_DIR}/scripts/translation_runtime_evidence.py" check-images \
  --root "${ROOT_DIR}" \
  --odoo-image "${ODOO_IMAGE}" \
  --postgres-image "${POSTGRES_IMAGE}"
export A1_TRANSLATION_ODOO_IMAGE="${ODOO_IMAGE}"
export A1_TRANSLATION_POSTGRES_IMAGE="${POSTGRES_IMAGE}"

export A1_TRANSLATION_A1_ADDONS="${DEFAULT_ADDONS_DIR}/a1"
export A1_TRANSLATION_OCA_ADDONS="${DEFAULT_ADDONS_DIR}/oca"

compose=(docker compose -p "${PROJECT_NAME}" -f "${BASE_COMPOSE}" -f "${EXPORT_COMPOSE}")

cleanup() {
  "${compose[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

phase_ids=()
phase_modules=()
while IFS=$'\t' read -r phase_id module_csv; do
  phase_ids+=("${phase_id}")
  phase_modules+=("${module_csv}")
done < <(
  python3 "${ROOT_DIR}/scripts/exact_translation_graph.py" install-phases \
    --root "${ROOT_DIR}"
)

if [[ "${#phase_ids[@]}" -eq 0 ]]; then
  echo "No install phases found in the install matrix." >&2
  exit 2
fi

mkdir -p "${WORK_DIR}"

echo "[A1] Assembling the exact default addon allowlist"
python3 "${ROOT_DIR}/scripts/assemble_default_addons.py" \
  --root "${ROOT_DIR}" \
  --output "${DEFAULT_ADDONS_DIR}"

echo "[A1] Synchronizing and validating current A1-owned Armenian catalogs"
python3 "${ROOT_DIR}/scripts/sync_a1_hy_catalogs.py" --write
python3 "${ROOT_DIR}/scripts/validate_translations.py" "${ROOT_DIR}/addons_a1" --strict-empty

echo "[A1] Starting disposable Odoo 19 translation database"
"${compose[@]}" up -d --wait db

for index in "${!phase_ids[@]}"; do
  echo "[A1] Installing phase=${phase_ids[${index}]} modules=${phase_modules[${index}]}"
  "${compose[@]}" run --rm odoo-runtime-uat \
    odoo -c /etc/odoo/odoo.conf -d "${DATABASE}" \
    -i "${phase_modules[${index}]}" \
    --without-demo --stop-after-init --no-http
done

echo "[A1] Resolving the exact installed module graph"
"${compose[@]}" exec -T db \
  psql -U odoo -d "${DATABASE}" -Atc \
  "SELECT name FROM ir_module_module WHERE state = 'installed' ORDER BY name" \
  > "${WORK_DIR}/installed_modules.txt"

installed_modules=()
while IFS= read -r module; do
  installed_modules+=("${module}")
done < "${WORK_DIR}/installed_modules.txt"

if [[ "${#installed_modules[@]}" -eq 0 ]]; then
  echo "The disposable Odoo database resolved an empty installed graph." >&2
  exit 2
fi

echo "[A1] Validating the resolved default product profile"
python3 "${ROOT_DIR}/scripts/exact_translation_graph.py" validate-profile \
  --root "${ROOT_DIR}" \
  --modules "${WORK_DIR}/installed_modules.txt" \
  --json-out "${WORK_DIR}/installed_profile_validation.json"

echo "[A1] Exporting exact source and native-Armenian archives"
"${compose[@]}" run --rm odoo-runtime-uat \
  odoo i18n export "${installed_modules[@]}" -l pot \
  -o /a1/i18n/.export/exact-pot.tgz \
  -c /etc/odoo/odoo.conf -d "${DATABASE}"
"${compose[@]}" run --rm odoo-runtime-uat \
  odoo i18n export "${installed_modules[@]}" -l hy \
  -o /a1/i18n/.export/native-hy.tgz \
  -c /etc/odoo/odoo.conf -d "${DATABASE}"

image_id="$(docker image inspect "${ODOO_IMAGE}" --format '{{.Id}}')"
graph_args=(
  build
  --root "${ROOT_DIR}"
  --modules "${WORK_DIR}/installed_modules.txt"
  --pot-archive "${WORK_DIR}/exact-pot.tgz"
  --native-archive "${WORK_DIR}/native-hy.tgz"
  --odoo-image-id "${image_id}"
)
if [[ -n "${REFERENCE_ROOT}" ]]; then
  graph_args+=(--reference-root "${REFERENCE_ROOT}")
fi
if [[ -f "${ROOT_DIR}/i18n/overlays/inventory.json" ]]; then
  graph_args+=(--reference-root "${ROOT_DIR}")
fi
if [[ "${A1_TRANSLATION_ALLOW_INCOMPLETE:-false}" == "true" ]]; then
  graph_args+=(--allow-incomplete)
fi

echo "[A1] Building and validating exact-graph Armenian overlays"
python3 "${ROOT_DIR}/scripts/exact_translation_graph.py" "${graph_args[@]}"

if [[ "${A1_TRANSLATION_RUNTIME_CERTIFY:-false}" == "true" ]]; then
  if [[ "${A1_TRANSLATION_IMPORT_APPROVED:-false}" != "true" ]]; then
    echo "Runtime certification requires A1_TRANSLATION_IMPORT_APPROVED=true." >&2
    exit 2
  fi
  if [[ "${A1_TRANSLATION_REVIEW_PENDING_APPROVED:-false}" != "true" ]]; then
    echo "Review-pending dev/UAT certification requires explicit approval." >&2
    exit 2
  fi
  echo "[A1] Certifying the exact graph in the disposable runtime database"
  A1_TRANSLATION_COMPOSE_PROJECT="${PROJECT_NAME}" \
  A1_TRANSLATION_COMPOSE_FILE="${BASE_COMPOSE}" \
  A1_TRANSLATION_RUNTIME_COMPOSE_FILE="${RUNTIME_COMPOSE}" \
  A1_TRANSLATION_ODOO_IMAGE="${ODOO_IMAGE}" \
  A1_TRANSLATION_POSTGRES_IMAGE="${POSTGRES_IMAGE}" \
    bash "${ROOT_DIR}/scripts/certify_translation_runtime.sh" "${DATABASE}"
fi

echo "[A1] Refreshing the exact-graph translation report"
python3 "${ROOT_DIR}/scripts/generate_translation_coverage_report.py" \
  --exact-graph \
  --root "${ROOT_DIR}" \
  --output "${ROOT_DIR}/docs/translation_coverage_exact_graph_generated.md"

echo "[A1] Exact graph contains ${#installed_modules[@]} modules; artifacts are under i18n/"
