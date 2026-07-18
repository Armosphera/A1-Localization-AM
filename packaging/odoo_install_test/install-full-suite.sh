#!/bin/sh
set -eu

ODOO_CONFIG="${A1_ODOO_CONFIG:-/etc/odoo/odoo.conf}"
DATABASE="${A1_DATABASE:-a1_install_test}"

case "$DATABASE" in
    [a-z][a-z0-9_]*) ;;
    *)
        echo "[a1-install] invalid database name" >&2
        exit 2
        ;;
esac
if [ "${#DATABASE}" -gt 63 ]; then
    echo "[a1-install] database name is too long" >&2
    exit 2
fi

echo "[a1-install] phase=external_finance_foundation"
odoo \
    -c "$ODOO_CONFIG" \
    -d "$DATABASE" \
    -i a1_l10n_am,a1_base_branding,a1_hy_translation_pack,a1_l10n_am_coa_reference,a1_armsoft_import,a1_finance_reporting_readonly,a1_suite_budgeting,a1_suite_dynamic_cashflow,a1_legacy_bridge,a1_security_lockdown,a1_suite_accounting_lockdown \
    --without-demo=true \
    --test-enable \
    --test-tags=a1_install \
    --stop-after-init \
    --no-http \
    --log-level=test

echo "[a1-install] phase=guarded_operations"
odoo \
    -c "$ODOO_CONFIG" \
    -d "$DATABASE" \
    -i a1_suite_stock_account_lockdown,a1_suite_armsoft_trace,a1_suite_approvals,a1_suite_pack_core_operations,a1_suite_pack_sales_procurement_warehouse \
    --without-demo=true \
    --stop-after-init \
    --no-http \
    --log-level=test

echo "[a1-install] phase=manufacturing"
odoo \
    -c "$ODOO_CONFIG" \
    -d "$DATABASE" \
    -i a1_suite_pack_manufacturing \
    --without-demo=true \
    --stop-after-init \
    --no-http \
    --log-level=test

echo "[a1-install] phase=project_service"
odoo \
    -c "$ODOO_CONFIG" \
    -d "$DATABASE" \
    -i a1_suite_pack_project_service \
    --without-demo=true \
    --stop-after-init \
    --no-http \
    --log-level=test

echo "[a1-install] phase=documents_sign_and_configuration"
exec odoo \
    -c "$ODOO_CONFIG" \
    -d "$DATABASE" \
    -i a1_suite_documents_sign,a1_suite_configuration \
    --without-demo=true \
    --test-enable \
    --test-tags=a1_install \
    --stop-after-init \
    --no-http \
    --log-level=test
