#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${A1_PYTHON:-python3}"

: "${A1_RESTORE_BACKUP_DIR:?Set A1_RESTORE_BACKUP_DIR}"
: "${A1_RESTORE_TARGET_DATABASE:?Set A1_RESTORE_TARGET_DATABASE}"
: "${A1_RESTORE_TARGET_FILESTORE_ROOT:?Set A1_RESTORE_TARGET_FILESTORE_ROOT}"
: "${A1_RESTORE_TARGET_COMPONENT_ROOT:?Set A1_RESTORE_TARGET_COMPONENT_ROOT}"
: "${A1_RESTORE_RECEIPT:?Set A1_RESTORE_RECEIPT}"

if [[ "${A1_RESTORE_ISOLATED_TARGET:-false}" != "true" ]]; then
    echo "A1_RESTORE_ISOLATED_TARGET=true is required; restoring over the source is forbidden" >&2
    exit 2
fi

exec "${PYTHON}" "${ROOT}/scripts/backup_restore.py" restore \
    --backup-dir "${A1_RESTORE_BACKUP_DIR}" \
    --target-database "${A1_RESTORE_TARGET_DATABASE}" \
    --target-filestore-root "${A1_RESTORE_TARGET_FILESTORE_ROOT}" \
    --target-component-root "${A1_RESTORE_TARGET_COMPONENT_ROOT}" \
    --receipt "${A1_RESTORE_RECEIPT}" \
    --pg-host "${A1_DB_HOST:-localhost}" \
    --pg-port "${A1_DB_PORT:-5432}" \
    --pg-user "${A1_DB_USER:-odoo}" \
    --acknowledge-isolated-target
