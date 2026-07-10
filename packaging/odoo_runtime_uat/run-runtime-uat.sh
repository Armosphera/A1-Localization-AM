#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
COMPOSE="${ROOT}/packaging/odoo_runtime_uat/docker-compose.runtime-uat.yml"
EVIDENCE_DIR="${ROOT}/data/evidence/runtime/$(date +%Y%m%d_%H%M%S)"
mkdir -p "${EVIDENCE_DIR}"
echo "[A1] Runtime UAT evidence: ${EVIDENCE_DIR}"

docker compose -f "${COMPOSE}" up --abort-on-container-exit --exit-code-from odoo-runtime-uat odoo-runtime-uat \
  >"${EVIDENCE_DIR}/docker-compose.stdout.log" 2>"${EVIDENCE_DIR}/docker-compose.stderr.log"
status=$?

docker compose -f "${COMPOSE}" logs --no-color >"${EVIDENCE_DIR}/docker-compose.full.log" || true
python3 "${ROOT}/scripts/parse_odoo_runtime_logs.py" "${EVIDENCE_DIR}/docker-compose.full.log" --json-out "${EVIDENCE_DIR}/runtime_log_parse.json" || true
python3 "${ROOT}/scripts/write_runtime_evidence_manifest.py" --root "${ROOT}" --evidence-dir "${EVIDENCE_DIR}" --exit-code "${status}"
python3 "${ROOT}/scripts/validate_runtime_evidence.py" "${EVIDENCE_DIR}/runtime_evidence_manifest.json"

docker compose -f "${COMPOSE}" down -v >/dev/null 2>&1 || true
exit "${status}"
