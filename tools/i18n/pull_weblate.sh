#!/usr/bin/env bash
# tools/i18n/pull_weblate.sh
#
# Pulls Armenian (.po) translation files from Odoo or OCA Weblate into
# vendor/translations/. Implements step 1 of the Weblate-first pipeline
# described in docs/armenian-translation-audit.md §4.
#
# Usage:
#   tools/i18n/pull_weblate.sh odoo 19.0
#   tools/i18n/pull_weblate.sh oca  19.0
#
# Behavior:
#   - Module list comes from `find custom-addons -name __manifest__.py`
#     (so we never go to Weblate for a module we don't actually ship).
#   - For each module, curl the corresponding hy.po URL. On success: save
#     to vendor/translations/<kind>/<version>/<module>/hy.po and chmod -w.
#   - On curl failure: log "[skip] <module>: no Weblate hy.po" to stderr
#     and continue. The script is *idempotent and fault-tolerant*: missing
#     modules are OK (operator didn't pull them) but the script itself
#     exits 0 unless something truly cataclysmic happens.
#
# Exit codes:
#   0   pull completed (zero or more modules retrieved, none fatal-failed)
#   1   wrong arguments / missing tool

set -uo pipefail

KIND="${1:-}"
VERSION="${2:-}"

if [[ -z "${KIND}" || -z "${VERSION}" ]]; then
  cat <<EOF >&2
Usage: tools/i18n/pull_weblate.sh <odoo|oca> <version>
EOF
  exit 1
fi

case "${KIND}" in
  odoo)
    BASE="https://www.translations.odoo.com/odoo/${VERSION}"
    ;;
  oca)
    BASE="https://translation.odoo-community.org/modules/${VERSION}"
    ;;
  *)
    echo "[fail] unknown kind '${KIND}' (expected 'odoo' or 'oca')" >&2
    exit 1
    ;;
esac

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${PROJECT_ROOT}"

command -v curl >/dev/null 2>&1 || { echo "[fail] curl not on PATH"; exit 1; }

DEST="vendor/translations/${KIND}/${VERSION}"
mkdir -p "${DEST}"

# Module list from addons path (no remote lookup needed). Use the
# manifest's technical "name" field (the folder name) so the curl URL
# matches Odoo/OCA's module convention exactly.
MODULES=$(find custom-addons -mindepth 2 -maxdepth 2 -name "__manifest__.py" \
  -print | xargs -n1 dirname | xargs -n1 basename | sort -u)

if [[ -z "${MODULES}" ]]; then
  echo "[warn] no modules found under custom-addons/" >&2
fi

PULLED=0
SKIPPED=0
for module in ${MODULES}; do
  mkdir -p "${DEST}/${module}"
  URL="${BASE}/${module}/hy.po"
  TMP="${DEST}/${module}/hy.po.tmp"

  # -fsSL = fail silently, follow redirects, see Location. We want quiet
  # failures so missing modules don't bring CI down.
  if curl -fsSL -o "${TMP}" "${URL}" 2>/dev/null; then
    # Basic sanity check: file is non-empty and contains the PO header
    # marker. Weblate returns a 200 with HTML on missing modules on some
    # setups, so we guard against that.
    if head -1 "${TMP}" 2>/dev/null | grep -qE 'msgid|#.*translation'; then
      mv "${TMP}" "${DEST}/${module}/hy.po"
      chmod -w "${DEST}/${module}/hy.po" 2>/dev/null || true
      PULLED=$((PULLED + 1))
    else
      rm -f "${TMP}"
      echo "[skip] ${module}: Weblate returned non-PO content" >&2
      SKIPPED=$((SKIPPED + 1))
    fi
  else
    rm -f "${TMP}"
    echo "[skip] ${module}: no Weblate hy.po" >&2
    SKIPPED=$((SKIPPED + 1))
  fi
done

echo ""
echo "Pull summary:"
echo "  source:   ${BASE}"
echo "  pulled:   ${PULLED}"
echo "  skipped:  ${SKIPPED}"
echo "  dest:     ${DEST}"

# Always exit 0 — pull is informational, not a gate.
exit 0
