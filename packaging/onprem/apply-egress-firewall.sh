#!/bin/sh
set -eu

bridge="${A1_FRONTEND_BRIDGE:-a1s-front0}"

case "$bridge" in
    [a-zA-Z0-9][a-zA-Z0-9_.-]*) ;;
    *)
        echo "[a1-onprem-firewall] invalid bridge name" >&2
        exit 2
        ;;
esac
if [ "${#bridge}" -gt 15 ]; then
    echo "[a1-onprem-firewall] bridge name exceeds the Linux interface limit" >&2
    exit 2
fi
if [ "$(id -u)" -ne 0 ]; then
    echo "[a1-onprem-firewall] root is required" >&2
    exit 2
fi
command -v iptables >/dev/null 2>&1 || {
    echo "[a1-onprem-firewall] iptables is required" >&2
    exit 2
}
ip link show "$bridge" >/dev/null 2>&1 || {
    echo "[a1-onprem-firewall] frontend bridge does not exist" >&2
    exit 2
}
iptables -w -n -L DOCKER-USER >/dev/null 2>&1 || {
    echo "[a1-onprem-firewall] DOCKER-USER chain is unavailable" >&2
    exit 2
}

if ! iptables -w -C DOCKER-USER -i "$bridge" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT 2>/dev/null; then
    iptables -w -I DOCKER-USER 1 -i "$bridge" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
fi
if ! iptables -w -C DOCKER-USER -i "$bridge" -j REJECT 2>/dev/null; then
    iptables -w -I DOCKER-USER 2 -i "$bridge" -j REJECT
fi

iptables -w -C DOCKER-USER -i "$bridge" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -w -C DOCKER-USER -i "$bridge" -j REJECT
echo "[a1-onprem-firewall] PASS outbound connections from $bridge are denied"
