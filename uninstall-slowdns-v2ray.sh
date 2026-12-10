# ==============================================================================
# SlowDNS (dnstt) + V2Ray (Xray-core) Clean Uninstaller (Reset VPS)
# Script by Foridul — https://github.com/foridul422/slowdns-v2ray-pro
# ==============================================================================
set -euo pipefail

[[ ${EUID:-$(id -u)} -eq 0 ]] || { echo "Please run as root (sudo bash $0)." >&2; exit 1; }

if [[ -x /usr/local/bin/menu ]]; then
    exec /usr/local/bin/menu --uninstall "$@"
fi

# Fallback standalone cleanup if /usr/local/bin/menu is already missing
echo "Running standalone SlowDNS + V2Ray cleanup..."
if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
    for s in dnstt-server xray; do
        systemctl stop "$s" 2>/dev/null || true
        systemctl disable "$s" 2>/dev/null || true
    done
fi

if command -v iptables >/dev/null 2>&1; then
    iptables -t nat -S PREROUTING 2>/dev/null | grep -E -- '--dport 53.*-j REDIRECT' | while read -r rule; do
        # shellcheck disable=SC2086
        iptables -t nat ${rule/-A /-D } 2>/dev/null || true
    done
fi

rm -f /etc/systemd/system/dnstt-server.service \
      /etc/systemd/system/xray.service \
      /etc/systemd/system/xray@.service \
      /etc/sysctl.d/99-slowdns-v2ray.conf \
      /etc/systemd/resolved.conf.d/99-slowdns-nostub.conf \
      /etc/fail2ban/jail.d/sshd.local \
      /etc/cron.d/slowdns-v2ray-expiry \
      /etc/cron.d/slowdns-v2ray-autoreboot \
      /var/log/slowdns-autoreboot.log \
      /usr/local/bin/xray \
      /usr/local/bin/dnstt-server \
      /usr/local/bin/dnstt-client \
      /usr/local/bin/slowdns-menu \
      /usr/local/bin/menu \
      /root/install-slowdns-v2ray.sh

rm -rf /etc/systemd/system/xray.service.d \
       /usr/local/etc/xray \
       /usr/local/share/xray \
       /etc/slowdns-v2ray \
       /usr/local/lib/slowdns-v2ray

userdel dnstt 2>/dev/null || true
userdel xray 2>/dev/null || true

if command -v systemctl >/dev/null 2>&1 && [[ -d /run/systemd/system ]]; then
    systemctl daemon-reload 2>/dev/null || true
    systemctl reset-failed 2>/dev/null || true
    systemctl restart systemd-resolved 2>/dev/null || true
    systemctl restart fail2ban 2>/dev/null || true
fi
command -v sysctl >/dev/null 2>&1 && sysctl --system >/dev/null 2>&1 || true

echo "Uninstall complete. VPS has been reset cleanly (SSH preserved)."
