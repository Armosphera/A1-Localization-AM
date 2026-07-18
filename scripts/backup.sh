#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${A1_PYTHON:-python3}"

: "${A1_BACKUP_DIR:?Set A1_BACKUP_DIR to an owner-only encrypted-at-rest backup location}"
: "${A1_DATABASE:?Set A1_DATABASE}"
: "${A1_FILESTORE_ROOT:?Set A1_FILESTORE_ROOT}"
: "${A1_RELEASE_ARTIFACT:?Set A1_RELEASE_ARTIFACT to the exact release archive}"
: "${A1_CONFIGURATION_SNAPSHOT:?Set A1_CONFIGURATION_SNAPSHOT to a secret-free deployed configuration archive}"
: "${A1_SITE:?Set A1_SITE}"
: "${A1_OPERATOR:?Set A1_OPERATOR}"

if [[ "${A1_BACKUP_QUIESCED:-false}" != "true" ]]; then
    echo "A1_BACKUP_QUIESCED=true is required for a consistent database/filestore backup" >&2
    exit 2
fi
if [[ "${A1_BACKUP_STORAGE_ENCRYPTED:-false}" != "true" ]]; then
    echo "A1_BACKUP_STORAGE_ENCRYPTED=true is required; configure encrypted storage before backup" >&2
    exit 2
fi

timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="${A1_BACKUP_DIR%/}/a1-backup-${timestamp}"

components=(--component "site_configuration=${A1_CONFIGURATION_SNAPSHOT}")
if [[ "${A1_BACKUP_INCLUDE_LEGAL_RAG:-false}" == "true" ]]; then
    : "${A1_LEGAL_RAG_EXPORT:?Set A1_LEGAL_RAG_EXPORT when Legal RAG backup is enabled}"
    components+=(--component "legal_rag_export=${A1_LEGAL_RAG_EXPORT}")
fi
if [[ "${A1_BACKUP_INCLUDE_MCP_AUDIT_LOGS:-false}" == "true" ]]; then
    : "${A1_MCP_AUDIT_EXPORT:?Set A1_MCP_AUDIT_EXPORT when MCP audit backup is enabled}"
    components+=(--component "mcp_audit_export=${A1_MCP_AUDIT_EXPORT}")
fi

exec "${PYTHON}" "${ROOT}/scripts/backup_restore.py" backup \
    --database "${A1_DATABASE}" \
    --filestore-root "${A1_FILESTORE_ROOT}" \
    --release-artifact "${A1_RELEASE_ARTIFACT}" \
    --output-dir "${output}" \
    --site "${A1_SITE}" \
    --operator "${A1_OPERATOR}" \
    --pg-host "${A1_DB_HOST:-localhost}" \
    --pg-port "${A1_DB_PORT:-5432}" \
    --pg-user "${A1_DB_USER:-odoo}" \
    "${components[@]}" \
    --acknowledge-quiesced
