#!/bin/sh
set -eu
umask 077

python3 /opt/a1/preflight-runtime-mounts.py
python3 /opt/a1/render-odoo-config.py
export ODOO_RC=/run/a1/odoo.conf

case "${A1_ODOO_MODE:-serve}" in
    initialize)
        export A1_ODOO_CONFIG=/run/a1/odoo.conf
        exec /bin/sh /opt/a1/install-full-suite.sh
        ;;
    serve)
        exec /entrypoint.sh odoo -c /run/a1/odoo.conf -d "${A1_DATABASE:?Set A1_DATABASE}"
        ;;
    *)
        echo "[a1-onprem] unsupported runtime mode" >&2
        exit 2
        ;;
esac
