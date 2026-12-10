#!/usr/bin/env bash
# ==============================================================================
# SlowDNS (dnstt) + V2Ray (Xray-core) Universal All-in-One Installer
# Script by Foridul — https://github.com/foridul422/slowdns-v2ray-pro
#
# Compatible with:
#   - Ubuntu 20.04 / 22.04 / 24.04 / 24.10 / 25.x+ (amd64 & arm64)
#   - Debian 10 / 11 / 12 / 13+ (amd64 & arm64)
# ==============================================================================
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

REPO_RAW="${REPO_RAW:-https://raw.githubusercontent.com/nyeinkokoaung404/slowdns-v2ray-pro/main}"
CYAN='\033[38;5;45m'; GREEN='\033[38;5;82m'; YELLOW='\033[38;5;221m'
RED='\033[38;5;203m'; BOLD='\033[1m'; RESET='\033[0m'

log()  { echo -e "${CYAN}[INFO]${RESET} $*"; }
ok()   { echo -e "${GREEN}[ OK ]${RESET} $*"; }
warn() { echo -e "${YELLOW}[WARN]${RESET} $*"; }
err()  { echo -e "${RED}[ERR ]${RESET} $*" >&2; exit 1; }

[[ ${EUID:-$(id -u)} -eq 0 ]] || err "Please run as root (sudo bash $0)."
HAS_SYSTEMD=0
[[ -d /run/systemd/system ]] && command -v systemctl >/dev/null 2>&1 && HAS_SYSTEMD=1

OS_ID="unknown"; OS_PRETTY="Linux"
if [[ -f /etc/os-release ]]; then
    # shellcheck disable=SC1091
    source /etc/os-release
    OS_ID="${ID:-unknown}"; OS_PRETTY="${PRETTY_NAME:-Linux}"
fi
case "$OS_ID" in
    ubuntu|debian) ok "Detected supported OS: ${OS_PRETTY}" ;;
    *) command -v apt-get >/dev/null 2>&1 && warn "Debian-based OS (${OS_PRETTY}); proceeding..." || err "Unsupported OS: ${OS_PRETTY}" ;;
esac

ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
    x86_64|amd64)   XRAY_ARCH="64";        GO_ARCH="amd64" ;;
    aarch64|arm64)  XRAY_ARCH="arm64-v8a"; GO_ARCH="arm64" ;;
    *) err "Unsupported CPU architecture: ${ARCH_RAW}" ;;
esac
ok "Architecture: ${ARCH_RAW} (Xray=${XRAY_ARCH}, Go/dnstt=${GO_ARCH})"

detect_ssh_ports() {
    local p=""
    command -v sshd >/dev/null 2>&1 && p="$(sshd -T 2>/dev/null | awk '$1=="port" && $2 ~ /^[0-9]+$/ {print $2}' | sort -u || true)"
    [[ -z "$p" ]] && p="$(grep -hE '^\s*Port\s+[0-9]+' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null | awk '{print $2}' | sort -u || true)"
    [[ -z "$p" ]] && command -v ss >/dev/null 2>&1 && p="$(ss -tlpn 2>/dev/null | awk '/sshd/ {print $4}' | awk -F: '{print $NF}' | grep -E '^[0-9]+$' | sort -u || true)"
    echo "${p:-22}"
}
validate_domain()      { [[ "$1" =~ ^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$ ]]; }
validate_host_or_ip()  { validate_domain "$1" || [[ "$1" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || [[ "$1" =~ ^[0-9a-fA-F:]+$ ]]; }
validate_port()        { [[ "$1" =~ ^[0-9]+$ ]] && (( "$1" >= 1 && "$1" <= 65535 )); }
validate_username()    { [[ "$1" =~ ^[A-Za-z0-9_-]{2,32}$ ]]; }

log "Installing base packages..."
apt-get update -qq
apt-get install -y -qq curl wget git unzip tar python3 dnsutils iproute2 iptables ufw fail2ban cron qrencode ca-certificates openssl gnupg procps
apt-get install -y -qq python3-systemd >/dev/null 2>&1 || true
[[ "$HAS_SYSTEMD" -eq 1 ]] && systemctl enable --now cron >/dev/null 2>&1 || true

DETECTED_IP="${SERVER_IP:-$(curl -4fsS --max-time 6 https://api.ipify.org 2>/dev/null || hostname -I | awk '{print $1}' || echo '127.0.0.1')}"
SSH_PORTS="$(detect_ssh_ports)"

echo -e "\n${CYAN}╭──────────────────────────────────────────────────────────────────╮${RESET}"
echo -e "${CYAN}│${RESET}  ${BOLD}SLOWDNS + V2RAY PRO — UNIVERSAL UBUNTU / DEBIAN INSTALLER${RESET}       ${CYAN}│${RESET}"
echo -e "${CYAN}│${RESET}      ${GREEN}${BOLD}✦ Script by Foridul ✦${RESET}  │  ${CYAN}https://t.me/internetfor_al${RESET}       ${CYAN}│${RESET}"
echo -e "${CYAN}╰──────────────────────────────────────────────────────────────────╯${RESET}\n"

verify_dns_records() {
    python3 - "$1" "$2" << 'PYDNS'
import subprocess, sys
ns_domain = sys.argv[1].strip().rstrip(".")
server_ip = sys.argv[2].strip()
parts = ns_domain.split(".")
parent_ns = []
for i in range(1, len(parts) - 1):
    zone = ".".join(parts[i:])
    r = subprocess.run(["dig", "@1.1.1.1", "+short", "NS", zone], capture_output=True, text=True, timeout=6)
    lines = [l.strip().rstrip(".") for l in r.stdout.splitlines() if l.strip()]
    if lines:
        parent_ns = lines
        break
if not parent_ns:
    print(f"DNS Record Error: Could not find authoritative nameservers for '{ns_domain}'. Check that your domain is active.", file=sys.stderr)
    sys.exit(1)

ns_targets = []
for pns in parent_ns[:2]:
    r = subprocess.run(["dig", f"@{pns}", "+noall", "+authority", "+answer", "NS", ns_domain], capture_output=True, text=True, timeout=6)
    for line in r.stdout.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[3] == "NS" and cols[0].rstrip(".").lower() == ns_domain.lower():
            ns_targets.append(cols[4].rstrip("."))
    if ns_targets:
        break

if not ns_targets:
    print(f"DNS Record Error: No NS record found for '{ns_domain}'. Please create an A record pointing to {server_ip} and an NS record '{ns_domain}' pointing to that A record.", file=sys.stderr)
    sys.exit(1)

target = ns_targets[0]
r_a = subprocess.run(["dig", "@1.1.1.1", "+short", "A", target], capture_output=True, text=True, timeout=6)
ips = [l.strip() for l in r_a.stdout.splitlines() if l.strip() and not l.strip().endswith(".")]
if not ips:
    print(f"DNS Record Error: NS record '{ns_domain}' points to '{target}', but no A record was found for '{target}'.", file=sys.stderr)
    sys.exit(1)
if server_ip and server_ip not in ips:
    print(f"DNS Record Error: NS record '{ns_domain}' -> '{target}' resolves to {', '.join(ips)}, expected this server IP {server_ip}. Ensure the A record points to {server_ip} and Cloudflare Proxy is OFF (DNS-only).", file=sys.stderr)
    sys.exit(1)

print(target)
PYDNS
}

NS_DOMAIN="${NS_DOMAIN:-}"
A_DOMAIN="${A_DOMAIN:-}"
SKIP_DNS_CHECK="${SKIP_DNS_CHECK:-0}"

if [[ -n "$NS_DOMAIN" ]]; then
    validate_domain "$NS_DOMAIN" || err "Invalid NS Domain format: '${NS_DOMAIN}'. Example: ns.yourdomain.com"
    if [[ "$SKIP_DNS_CHECK" != "1" ]]; then
        RESOLVED_A="$(verify_dns_records "$NS_DOMAIN" "$DETECTED_IP")" || err "DNS verification failed for '${NS_DOMAIN}'. Fix your A/NS records or set SKIP_DNS_CHECK=1."
        ok "DNS Verified: ${NS_DOMAIN} -> ${RESOLVED_A} (${DETECTED_IP})"
        [[ -z "$A_DOMAIN" ]] && A_DOMAIN="$RESOLVED_A"
    fi
else
    while true; do
        read -rp "Enter SlowDNS NS Domain (e.g. ns.yourdomain.com): " NS_DOMAIN
        if ! validate_domain "$NS_DOMAIN"; then
            warn "Invalid domain format '${NS_DOMAIN}'. Example: ns.yourdomain.com"
            continue
        fi
        if [[ "$SKIP_DNS_CHECK" == "1" ]]; then
            break
        fi
        log "Checking NS & A records for ${NS_DOMAIN}..."
        if RESOLVED_A="$(verify_dns_records "$NS_DOMAIN" "$DETECTED_IP")"; then
            ok "DNS Verified: ${NS_DOMAIN} -> ${RESOLVED_A} (${DETECTED_IP})"
            [[ -z "$A_DOMAIN" ]] && A_DOMAIN="$RESOLVED_A"
            break
        else
            read -rp "Re-enter NS Domain [Enter], or type 'skip' to continue anyway: " RETRY_ANS
            if [[ "${RETRY_ANS,,}" == "skip" ]]; then
                warn "Skipping DNS check. Make sure NS & A records point to ${DETECTED_IP} before connecting."
                break
            fi
        fi
    done
fi
A_DOMAIN="${A_DOMAIN:-$DETECTED_IP}"
validate_host_or_ip "$A_DOMAIN" || err "Invalid A / Host Domain or IP: ${A_DOMAIN}"

SLOWDNS_PORT="${SLOWDNS_PORT:-}"
[[ -z "$SLOWDNS_PORT" ]] && read -rp "SlowDNS UDP Port [default 53]: " SLOWDNS_PORT
SLOWDNS_PORT="${SLOWDNS_PORT:-53}"
validate_port "$SLOWDNS_PORT" || err "Invalid SlowDNS Port: ${SLOWDNS_PORT}"

UDP53_REDIRECT="${UDP53_REDIRECT:-}"
if [[ "$SLOWDNS_PORT" != "53" ]]; then
    if [[ -z "$UDP53_REDIRECT" ]]; then
        read -rp "Auto-redirect UDP 53 -> ${SLOWDNS_PORT} via iptables? [Y/n]: " RA
        [[ "${RA,,}" == "n" ]] && UDP53_REDIRECT="false" || UDP53_REDIRECT="true"
    fi
else
    UDP53_REDIRECT="false"
fi

V2RAY_PORT="${V2RAY_PORT:-}"
[[ -z "$V2RAY_PORT" ]] && read -rp "V2Ray Main TCP Port [default 80]: " V2RAY_PORT
V2RAY_PORT="${V2RAY_PORT:-80}"
validate_port "$V2RAY_PORT" || err "Invalid V2Ray Port: ${V2RAY_PORT}"
for sp in $SSH_PORTS; do [[ "$V2RAY_PORT" != "$sp" ]] || err "V2Ray Port conflicts with SSH (${sp})."; done
case "$V2RAY_PORT" in 10001|10002|10003|10085) err "V2Ray Port conflicts with internal fallback/API ports." ;; esac

V2RAY_BIND="${V2RAY_BIND:-}"
if [[ -z "$V2RAY_BIND" ]]; then
    echo "V2Ray Bind: 1) Public 0.0.0.0 (Direct + SlowDNS)   2) Local 127.0.0.1 (SlowDNS-Only, safer)"
    read -rp "Choose [1-2, default 1]: " BC
    [[ "${BC:-1}" == "2" ]] && V2RAY_BIND="127.0.0.1" || V2RAY_BIND="0.0.0.0"
fi
[[ "$V2RAY_BIND" == "0.0.0.0" || "$V2RAY_BIND" == "127.0.0.1" ]] || err "Invalid V2RAY_BIND"

TWEAK_PROFILE="${TWEAK_PROFILE:-}"
if [[ -z "$TWEAK_PROFILE" ]]; then
    echo "Performance Boost Profile: 1) Normal  2) Fast  3) Super Fast"
    read -rp "Choose [1-3, default 3]: " TC
    case "${TC:-3}" in 1) TWEAK_PROFILE="normal" ;; 2) TWEAK_PROFILE="fast" ;; *) TWEAK_PROFILE="superfast" ;; esac
fi

INIT_USER="${INIT_USER:-}"
[[ -z "$INIT_USER" ]] && read -rp "Initial Username [default admin]: " INIT_USER
INIT_USER="${INIT_USER:-admin}"
validate_username "$INIT_USER" || err "Invalid username: ${INIT_USER}"

# Free UDP 53 on Ubuntu systemd-resolved if needed
if [[ "$HAS_SYSTEMD" -eq 1 ]] && { [[ "$SLOWDNS_PORT" == "53" ]] || [[ "$UDP53_REDIRECT" == "true" ]]; }; then
    if ss -ulnp 2>/dev/null | grep -q ":53 .*systemd-resolve"; then
        log "Disabling systemd-resolved DNSStubListener to free UDP 53..."
        mkdir -p /etc/systemd/resolved.conf.d
        printf "[Resolve]\nDNS=1.1.1.1 8.8.8.8\nDNSStubListener=no\n" > /etc/systemd/resolved.conf.d/99-slowdns-nostub.conf
        if [[ -L /etc/resolv.conf ]] && readlink -f /etc/resolv.conf | grep -q "stub-resolv.conf"; then
            rm -f /etc/resolv.conf
            [[ -f /run/systemd/resolve/resolv.conf ]] && ln -sf /run/systemd/resolve/resolv.conf /etc/resolv.conf || printf "nameserver 1.1.1.1\nnameserver 8.8.8.8\n" > /etc/resolv.conf
        fi
        systemctl restart systemd-resolved || true; sleep 1
    fi
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 1. Xray-core (SHA2-256 verified)
log "Downloading & verifying Xray-core (${XRAY_ARCH})..."
XURL="https://github.com/XTLS/Xray-core/releases/latest/download/Xray-linux-${XRAY_ARCH}.zip"
curl -fL --retry 3 --max-time 90 -o "${TMP_DIR}/xray.zip" "$XURL"
curl -fL --retry 3 --max-time 30 -o "${TMP_DIR}/xray.zip.dgst" "${XURL}.dgst"
XSHA="$(awk -F'= ' '/^SHA2-256=/{print $2}' "${TMP_DIR}/xray.zip.dgst" | tr -d '\r\n ')"
[[ -n "$XSHA" ]] || err "Could not parse Xray SHA2-256 digest."
echo "${XSHA}  ${TMP_DIR}/xray.zip" | sha256sum -c - >/dev/null || err "Xray SHA2-256 verification FAILED!"
ok "Xray-core SHA2-256 verified."

unzip -qo "${TMP_DIR}/xray.zip" -d "${TMP_DIR}/xray"
install -m 755 "${TMP_DIR}/xray/xray" /usr/local/bin/xray
mkdir -p /usr/local/share/xray /usr/local/etc/xray
[[ -f "${TMP_DIR}/xray/geoip.dat" ]] && install -m 644 "${TMP_DIR}/xray/geoip.dat" /usr/local/share/xray/geoip.dat
[[ -f "${TMP_DIR}/xray/geosite.dat" ]] && install -m 644 "${TMP_DIR}/xray/geosite.dat" /usr/local/share/xray/geosite.dat
id -u xray >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin xray

cat > /etc/systemd/system/xray.service << 'EOF'
[Unit]
Description=Xray Service
After=network.target nss-lookup.target

[Service]
User=xray
Group=xray
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
NoNewPrivileges=yes
UMask=0077
ExecStart=/usr/local/bin/xray run -config /usr/local/etc/xray/config.json
Restart=on-failure
RestartPreventExitStatus=23
LimitNPROC=10000
LimitNOFILE=1000000
RuntimeDirectory=xray
RuntimeDirectoryMode=0755

[Install]
WantedBy=multi-user.target
EOF

# 2. Build official dnstt-server from bamsoftware.com with SHA256-verified official Go
if [[ ! -x /usr/local/bin/dnstt-server ]]; then
    log "Building official dnstt-server from upstream source (${GO_ARCH})..."
    read -r GO_FILE GO_SHA < <(
        curl -fsSL --max-time 30 'https://go.dev/dl/?mode=json' | python3 -c '
import json, sys
for r in json.load(sys.stdin):
    if not r.get("stable"): continue
    for f in r.get("files", []):
        if f.get("os")=="linux" and f.get("arch")==sys.argv[1] and f.get("kind")=="archive":
            print(f["filename"], f["sha256"]); sys.exit(0)
sys.exit(1)' "$GO_ARCH"
    )
    curl -fL --retry 3 --max-time 180 -o "${TMP_DIR}/${GO_FILE}" "https://go.dev/dl/${GO_FILE}"
    echo "${GO_SHA}  ${TMP_DIR}/${GO_FILE}" | sha256sum -c - >/dev/null || err "Go SHA256 verification FAILED!"
    tar -C "${TMP_DIR}" -xzf "${TMP_DIR}/${GO_FILE}"
    git clone https://www.bamsoftware.com/git/dnstt.git "${TMP_DIR}/dnstt-src"
    (cd "${TMP_DIR}/dnstt-src/dnstt-server" && GOTOOLCHAIN=local CGO_ENABLED=0 "${TMP_DIR}/go/bin/go" build -trimpath -ldflags="-s -w" -o "${TMP_DIR}/dnstt-server" .)
    install -m 755 "${TMP_DIR}/dnstt-server" /usr/local/bin/dnstt-server
fi
id -u dnstt >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin dnstt
ok "dnstt-server ready (user: dnstt)"

# 3. Install Pro Menu package from GitHub
log "Installing SlowDNS + V2Ray Pro Manager..."
mkdir -p /usr/local/lib/slowdns-v2ray/slowdns_menu
for f in __init__.py core.py ui.py cli.py; do
    curl -fsSL --retry 3 --max-time 30 -o "/usr/local/lib/slowdns-v2ray/slowdns_menu/${f}" "${REPO_RAW}/slowdns_menu/${f}"
done
curl -fsSL --retry 3 --max-time 30 -o /usr/local/bin/menu "${REPO_RAW}/menu"
chmod 755 /usr/local/bin/menu
ln -sf /usr/local/bin/menu /usr/local/bin/slowdns-menu
python3 -m py_compile /usr/local/bin/menu /usr/local/lib/slowdns-v2ray/slowdns_menu/*.py

# 4. Keys & JSON-safe Config
mkdir -p /etc/slowdns-v2ray
chown root:dnstt /etc/slowdns-v2ray; chmod 750 /etc/slowdns-v2ray
if [[ ! -f /etc/slowdns-v2ray/server.key ]]; then
    /usr/local/bin/dnstt-server -gen-key -privkey-file /etc/slowdns-v2ray/server.key -pubkey-file /etc/slowdns-v2ray/server.pub
fi
chown root:dnstt /etc/slowdns-v2ray/server.key; chmod 640 /etc/slowdns-v2ray/server.key; chmod 644 /etc/slowdns-v2ray/server.pub
[[ -f /etc/slowdns-v2ray/config.json ]] && cp -a /etc/slowdns-v2ray/config.json "/etc/slowdns-v2ray/config.json.bak.$(date +%Y%m%d-%H%M%S)"

python3 - "$DETECTED_IP" "$NS_DOMAIN" "$A_DOMAIN" "$SLOWDNS_PORT" "$UDP53_REDIRECT" "$V2RAY_BIND" "$V2RAY_PORT" "$TWEAK_PROFILE" << 'PYCFG'
import json, os, sys
ip, ns, ad, sp, redir, vb, vp, tw = sys.argv[1:9]
cfg = {
    "server_ip": ip, "ns_domain": ns, "a_domain": ad, "slowdns_port": int(sp),
    "udp53_redirect": redir.lower() == "true", "v2ray_bind": vb, "v2ray_port": int(vp),
    "vless_ws_port": 10001, "vmess_ws_port": 10002, "vmess_tcp_port": 10003, "api_port": 10085,
    "vless_ws_path": "/vless", "vmess_ws_path": "/vmess", "dns_mtu": 1232,
    "auto_disable_expired": True, "tweak_profile": tw,
    "auto_reboot": {"enabled": False, "mode": "daily", "hour": 4, "minute": 0, "interval_hours": 12, "weekday": 0, "soft_only": False},
}
open("/etc/slowdns-v2ray/config.json", "w").write(json.dumps(cfg, indent=2) + "\n")
os.chmod("/etc/slowdns-v2ray/config.json", 0o644)
PYCFG

# 5. Login banner, 1GB Swap, Fail2Ban, UFW, Cron
if [[ -f /root/.bashrc ]] && ! grep -q "SlowDNS + V2Ray Manager login hint" /root/.bashrc; then
    cat >> /root/.bashrc << 'EOF'

# SlowDNS + V2Ray Manager login hint
if [[ $- == *i* ]]; then
    echo -e "\033[38;5;39m╭──────────────────────────────────────────────────────────────────╮\033[0m"
    echo -e "\033[38;5;39m│\033[0m  \033[1;97mSLOWDNS + V2RAY PRO\033[0m  \033[38;5;248m│\033[0m  \033[1;38;5;45mScript by Foridul\033[0m  ▸  Type \033[1;38;5;82mmenu\033[0m    \033[38;5;39m│\033[0m"
    echo -e "\033[38;5;39m│\033[0m  \033[38;5;75mTelegram Channel:\033[0m \033[97mhttps://t.me/internetfor_al\033[0m                   \033[38;5;39m│\033[0m"
    echo -e "\033[38;5;39m╰──────────────────────────────────────────────────────────────────╯\033[0m"
fi
EOF
fi

if ! swapon --show 2>/dev/null | grep -q "/swapfile"; then
    if (fallocate -l 1G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=1024 status=none) \
        && chmod 600 /swapfile && mkswap /swapfile >/dev/null 2>&1 && swapon /swapfile 2>/dev/null; then
        grep -q "^/swapfile " /etc/fstab 2>/dev/null || echo "/swapfile none swap sw 0 0" >> /etc/fstab
        sysctl -w vm.swappiness=10 >/dev/null 2>&1 || true
    else
        rm -f /swapfile; warn "Swap skipped (container kernel)."
    fi
fi

F2B_BACKEND="auto"; F2B_EXTRA=""
if python3 -c "import systemd.journal" 2>/dev/null; then
    F2B_BACKEND="systemd"
    F2B_EXTRA="journalmatch = _SYSTEMD_UNIT=ssh.service + _SYSTEMD_UNIT=sshd.service + _COMM=sshd"
fi
mkdir -p /etc/fail2ban/jail.d
cat > /etc/fail2ban/jail.d/sshd.local << EOF
[sshd]
enabled = true
port = $(echo "$SSH_PORTS" | paste -sd, -)
backend = ${F2B_BACKEND}
${F2B_EXTRA}
maxretry = 5
findtime = 10m
bantime = 1h
EOF

cat > /etc/cron.d/slowdns-v2ray-expiry << 'EOF'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
*/5 * * * * root /usr/local/bin/menu --enforce >/dev/null 2>&1
EOF
chmod 644 /etc/cron.d/slowdns-v2ray-expiry

if [[ "$HAS_SYSTEMD" -eq 1 ]]; then
    systemctl enable --now fail2ban >/dev/null 2>&1 || true
    systemctl restart fail2ban >/dev/null 2>&1 || true
    ufw default deny incoming >/dev/null 2>&1 || true
    ufw default allow outgoing >/dev/null 2>&1 || true
    for sp in $SSH_PORTS; do ufw allow "${sp}/tcp" comment "SSH" >/dev/null 2>&1 || true; done
    ufw allow "${SLOWDNS_PORT}/udp" comment "SlowDNS" >/dev/null 2>&1 || true
    [[ "$UDP53_REDIRECT" == "true" ]] && ufw allow "53/udp" comment "SlowDNS-Redirect" >/dev/null 2>&1 || true
    [[ "$V2RAY_BIND" == "0.0.0.0" ]] && ufw allow "${V2RAY_PORT}/tcp" comment "V2Ray" >/dev/null 2>&1 || true
    ufw --force enable >/dev/null 2>&1 || true
    systemctl daemon-reload
    systemctl enable xray >/dev/null 2>&1 || true
    [[ ! -f /etc/slowdns-v2ray/users.json ]] && /usr/local/bin/menu --create "${INIT_USER}" --protocol both --days 30 --quota-gb 0
    /usr/local/bin/menu --tweak "${TWEAK_PROFILE}"
    /usr/local/bin/menu --backup >/dev/null 2>&1 || true
else
    python3 - "${INIT_USER}" << 'PYOFF'
import datetime, sys, uuid
sys.path.insert(0, "/usr/local/lib/slowdns-v2ray")
from slowdns_menu import core
cfg, users = core.load_config(), core.load_users()
if not users:
    t = datetime.date.today()
    users.append(core.normalize_user({"username": sys.argv[1], "uuid": str(uuid.uuid4()), "protocol": "both", "created": t.isoformat(), "expires": (t + datetime.timedelta(days=30)).isoformat(), "enabled": True, "quota_gb": 0, "used_bytes": 0, "disable_reason": ""}))
    core.save_json_atomic(core.USERS_FILE, users)
core.sync_xray(cfg, users, restart=False, flush_stats=False)
PYOFF
fi

echo ""
ok "Installation complete on ${OS_PRETTY} (${ARCH_RAW})!"
echo -e "Type ${BOLD}${GREEN}menu${RESET} anytime to open the SlowDNS + V2Ray Pro Dashboard (Script by Foridul)."
echo -e "Telegram Channel: ${CYAN}https://t.me/internetfor_al${RESET}"
