"""Core system, Xray, SlowDNS, Port Manager, Boost, Auto-Reboot & Backup engine — Script by Foridul."""

import base64
import contextlib
import datetime
import fcntl
import grp
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import uuid

BASE_DIR = "/etc/slowdns-v2ray"
LOCK_FILE = os.path.join(BASE_DIR, ".state.lock")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
USERS_FILE = os.path.join(BASE_DIR, "users.json")
PRIVKEY_FILE = os.path.join(BASE_DIR, "server.key")
PUBKEY_FILE = os.path.join(BASE_DIR, "server.pub")
BACKUP_DIR = "/root/backups"
XRAY_BIN = "/usr/local/bin/xray"
XRAY_CONFIG = "/usr/local/etc/xray/config.json"
DNSTT_BIN = "/usr/local/bin/dnstt-server"
DNSTT_SERVICE = "/etc/systemd/system/dnstt-server.service"
XRAY_DROPIN_DIR = "/etc/systemd/system/xray.service.d"
XRAY_BOOST_DROPIN = os.path.join(XRAY_DROPIN_DIR, "boost.conf")
SYSCTL_BOOST_FILE = "/etc/sysctl.d/99-slowdns-v2ray.conf"
AUTOREBOOT_CRON = "/etc/cron.d/slowdns-v2ray-autoreboot"
AUTOREBOOT_LOG = "/var/log/slowdns-autoreboot.log"

WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
VALID_INTERVAL_HOURS = (1, 2, 3, 4, 6, 8, 12, 24)

DEFAULT_CONFIG = {
    "server_ip": "",
    "ns_domain": "",
    "a_domain": "",
    "slowdns_port": 53,
    "udp53_redirect": False,
    "v2ray_bind": "0.0.0.0",
    "v2ray_port": 80,
    "vless_ws_port": 10001,
    "vmess_ws_port": 10002,
    "vmess_tcp_port": 10003,
    "api_port": 10085,
    "vless_ws_path": "/vless",
    "vmess_ws_path": "/vmess",
    "dns_mtu": 1232,
    "auto_disable_expired": True,
    "tweak_profile": "normal",
    "auto_reboot": {
        "enabled": False,
        "mode": "daily",
        "hour": 4,
        "minute": 0,
        "interval_hours": 12,
        "weekday": 0,
        "soft_only": False,
    },
}

TWEAK_PROFILES = {
    "normal": {
        "label": "Normal",
        "desc": "Balanced & stable for all ISPs (MTU 1100, 16MB buffers, BBR + FQ)",
        "dns_mtu": 1100,
        "dnstt_nice": 0,
        "dnstt_nofile": 65535,
        "xray_nice": 0,
        "sysctl": {
            "net.core.default_qdisc": "fq",
            "net.ipv4.tcp_congestion_control": "bbr",
            "net.core.rmem_max": "16777216",
            "net.core.wmem_max": "16777216",
            "net.core.rmem_default": "2097152",
            "net.core.wmem_default": "2097152",
            "net.core.netdev_max_backlog": "4096",
            "net.core.somaxconn": "4096",
            "net.core.optmem_max": "32768",
            "net.ipv4.udp_rmem_min": "8192",
            "net.ipv4.udp_wmem_min": "8192",
            "net.ipv4.tcp_rmem": "4096 131072 16777216",
            "net.ipv4.tcp_wmem": "4096 65536 16777216",
            "net.ipv4.tcp_fastopen": "3",
            "net.ipv4.tcp_slow_start_after_idle": "1",
            "net.ipv4.tcp_mtu_probing": "1",
            "net.ipv4.tcp_tw_reuse": "1",
            "net.ipv4.tcp_fin_timeout": "30",
            "net.ipv4.tcp_keepalive_time": "300",
            "net.ipv4.tcp_keepalive_intvl": "30",
            "net.ipv4.tcp_keepalive_probes": "5",
            "net.ipv4.tcp_sack": "1",
            "net.ipv4.ip_local_port_range": "10240 65535",
        },
    },
    "fast": {
        "label": "Fast",
        "desc": "High speed & low latency (MTU 1200, 25MB buffers, Nice -5)",
        "dns_mtu": 1200,
        "dnstt_nice": -5,
        "dnstt_nofile": 131072,
        "xray_nice": -3,
        "sysctl": {
            "net.core.default_qdisc": "fq",
            "net.ipv4.tcp_congestion_control": "bbr",
            "net.core.rmem_max": "26214400",
            "net.core.wmem_max": "26214400",
            "net.core.rmem_default": "4194304",
            "net.core.wmem_default": "4194304",
            "net.core.netdev_max_backlog": "16384",
            "net.core.somaxconn": "8192",
            "net.core.optmem_max": "65536",
            "net.ipv4.udp_rmem_min": "16384",
            "net.ipv4.udp_wmem_min": "16384",
            "net.ipv4.udp_mem": "65536 131072 262144",
            "net.ipv4.tcp_rmem": "4096 131072 26214400",
            "net.ipv4.tcp_wmem": "4096 65536 26214400",
            "net.ipv4.tcp_fastopen": "3",
            "net.ipv4.tcp_slow_start_after_idle": "0",
            "net.ipv4.tcp_mtu_probing": "1",
            "net.ipv4.tcp_notsent_lowat": "16384",
            "net.ipv4.tcp_tw_reuse": "1",
            "net.ipv4.tcp_fin_timeout": "20",
            "net.ipv4.tcp_keepalive_time": "120",
            "net.ipv4.tcp_keepalive_intvl": "15",
            "net.ipv4.tcp_keepalive_probes": "4",
            "net.ipv4.tcp_sack": "1",
            "net.ipv4.tcp_retries2": "10",
            "net.ipv4.ip_local_port_range": "10240 65535",
        },
    },
    "superfast": {
        "label": "Super Fast",
        "desc": "Maximum throughput & burst speed (MTU 1232, 32MB buffers, Nice -10)",
        "dns_mtu": 1232,
        "dnstt_nice": -10,
        "dnstt_nofile": 262144,
        "xray_nice": -5,
        "sysctl": {
            "net.core.default_qdisc": "fq",
            "net.ipv4.tcp_congestion_control": "bbr",
            "net.core.rmem_max": "33554432",
            "net.core.wmem_max": "33554432",
            "net.core.rmem_default": "8388608",
            "net.core.wmem_default": "8388608",
            "net.core.netdev_max_backlog": "32768",
            "net.core.somaxconn": "16384",
            "net.core.optmem_max": "131072",
            "net.ipv4.udp_rmem_min": "32768",
            "net.ipv4.udp_wmem_min": "32768",
            "net.ipv4.udp_mem": "131072 262144 524288",
            "net.ipv4.tcp_rmem": "4096 262144 33554432",
            "net.ipv4.tcp_wmem": "4096 131072 33554432",
            "net.ipv4.tcp_fastopen": "3",
            "net.ipv4.tcp_slow_start_after_idle": "0",
            "net.ipv4.tcp_mtu_probing": "1",
            "net.ipv4.tcp_notsent_lowat": "16384",
            "net.ipv4.tcp_tw_reuse": "1",
            "net.ipv4.tcp_fin_timeout": "15",
            "net.ipv4.tcp_keepalive_time": "60",
            "net.ipv4.tcp_keepalive_intvl": "10",
            "net.ipv4.tcp_keepalive_probes": "4",
            "net.ipv4.tcp_sack": "1",
            "net.ipv4.tcp_retries2": "8",
            "net.ipv4.ip_local_port_range": "10240 65535",
        },
    },
}

PORT_FIELDS = [
    ("slowdns_port", "SlowDNS (dnstt)", "udp", "*", "Public DNS tunnel listener"),
    ("v2ray_port", "V2Ray Main Entry", "tcp", "*", "Public VLESS/VMess entry & SlowDNS target"),
    ("vless_ws_port", "VLESS WS Fallback", "tcp", "127.0.0.1", "Internal fallback (VLESS WS)"),
    ("vmess_ws_port", "VMess WS Fallback", "tcp", "127.0.0.1", "Internal fallback (VMess WS)"),
    ("vmess_tcp_port", "VMess TCP Fallback", "tcp", "127.0.0.1", "Internal default fallback"),
    ("api_port", "Xray Stats API", "tcp", "127.0.0.1", "Internal Xray gRPC stats API"),
]

PORT_ALIASES = {
    "slowdns": "slowdns_port", "slowdns_port": "slowdns_port", "dns": "slowdns_port",
    "v2ray": "v2ray_port", "v2ray_port": "v2ray_port", "xray": "v2ray_port", "main": "v2ray_port",
    "vless_ws": "vless_ws_port", "vless_ws_port": "vless_ws_port",
    "vmess_ws": "vmess_ws_port", "vmess_ws_port": "vmess_ws_port",
    "vmess_tcp": "vmess_tcp_port", "vmess_tcp_port": "vmess_tcp_port",
    "api": "api_port", "api_port": "api_port",
}

_LOCK_DEPTH = 0


def ensure_root():
    if os.geteuid() != 0:
        print("Error: Please run as root (sudo menu).", file=sys.stderr)
        sys.exit(1)


@contextlib.contextmanager
def state_lock():
    """Re-entrant cross-process exclusive lock for /etc/slowdns-v2ray mutations."""
    global _LOCK_DEPTH
    if _LOCK_DEPTH > 0:
        _LOCK_DEPTH += 1
        try:
            yield
        finally:
            _LOCK_DEPTH -= 1
        return
    os.makedirs(BASE_DIR, exist_ok=True)
    fh = open(LOCK_FILE, "a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        _LOCK_DEPTH = 1
        yield
    finally:
        _LOCK_DEPTH = 0
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        finally:
            fh.close()


def find_bin(name, fallbacks=()):
    p = shutil.which(name)
    if p:
        return p
    for fb in fallbacks:
        if os.path.exists(fb):
            return fb
    return name


def get_os_pretty():
    try:
        with open("/etc/os-release", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except Exception:
        pass
    return "Linux"


def is_bbr_available():
    try:
        subprocess.run(["modprobe", "tcp_bbr"], capture_output=True)
        with open("/proc/sys/net/ipv4/tcp_available_congestion_control", "r", encoding="utf-8") as f:
            return "bbr" in f.read().split()
    except Exception:
        return False


def get_mem_info():
    info = {}
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    info[parts[0].rstrip(":")] = int(parts[1]) * 1024
    except Exception:
        pass
    mt = info.get("MemTotal", 0)
    ma = info.get("MemAvailable", 0)
    st = info.get("SwapTotal", 0)
    sf = info.get("SwapFree", 0)
    return max(0, mt - ma), mt, max(0, st - sf), st


def get_mem_summary():
    mu, mt, su, st = get_mem_info()
    return f"RAM {format_bytes(mu)}/{format_bytes(mt)} | Swap {format_bytes(su)}/{format_bytes(st)}"


def format_bytes(num_bytes):
    num = float(max(0, num_bytes or 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024.0 or unit == "TB":
            return f"{int(num)}B" if unit == "B" else f"{num:.2f}{unit}"
        num /= 1024.0
    return f"{num:.2f}TB"


def format_quota(quota_gb):
    try:
        q = float(quota_gb or 0)
    except (TypeError, ValueError):
        return "Unlimited"
    if q <= 0:
        return "Unlimited"
    return f"{int(q)}GB" if q.is_integer() else f"{q:.2f}GB"


def validate_username(username):
    if not username or not re.match(r"^[A-Za-z0-9_-]{2,32}$", username):
        raise ValueError("Invalid username. Use 2-32 letters, numbers, '-' or '_'.")
    return username


def validate_port_number(port_val):
    try:
        p = int(port_val)
    except (TypeError, ValueError):
        raise ValueError("Port must be an integer between 1 and 65535.")
    if not (1 <= p <= 65535):
        raise ValueError("Port must be between 1 and 65535.")
    return p


def parse_hhmm(raw):
    m = re.match(r"^(\d{1,2}):(\d{2})$", raw.strip())
    if not m:
        raise ValueError("Use 24-hour HH:MM format (e.g. 04:00).")
    hh, mm = int(m.group(1)), int(m.group(2))
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError("Hour must be 0-23 and minute 0-59.")
    return hh, mm


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json_atomic(path, data, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg["auto_reboot"] = dict(DEFAULT_CONFIG["auto_reboot"])
    loaded = load_json(CONFIG_FILE, {})
    if isinstance(loaded, dict):
        ar = loaded.get("auto_reboot")
        cfg.update(loaded)
        merged_ar = dict(DEFAULT_CONFIG["auto_reboot"])
        if isinstance(ar, dict):
            merged_ar.update(ar)
        cfg["auto_reboot"] = merged_ar
    return cfg


def normalize_user(u):
    u.setdefault("protocol", "both")
    u.setdefault("created", datetime.date.today().isoformat())
    u.setdefault("expires", "unlimited")
    u.setdefault("enabled", True)
    u.setdefault("quota_gb", 0)
    u.setdefault("used_bytes", 0)
    u.setdefault("disable_reason", "")
    return u


def load_users():
    return [normalize_user(dict(u)) for u in load_json(USERS_FILE, [])]


def get_pubkey():
    if os.path.exists(PUBKEY_FILE):
        with open(PUBKEY_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    return "(not generated)"


def is_user_expired(user, today=None):
    exp = user.get("expires", "unlimited")
    if not exp or exp == "unlimited":
        return False
    today = today or datetime.date.today()
    try:
        return today > datetime.date.fromisoformat(exp)
    except ValueError:
        return False


def is_user_over_quota(user, extra_bytes=0):
    try:
        q = float(user.get("quota_gb", 0) or 0)
    except (TypeError, ValueError):
        return False
    if q <= 0:
        return False
    return (int(user.get("used_bytes", 0) or 0) + int(extra_bytes or 0)) >= int(q * (1024 ** 3))


def days_remaining(user):
    exp = user.get("expires", "unlimited")
    if not exp or exp == "unlimited":
        return "Unlimited"
    try:
        delta = (datetime.date.fromisoformat(exp) - datetime.date.today()).days
        return f"Expired ({abs(delta)}d)" if delta < 0 else ("Today" if delta == 0 else f"{delta}d")
    except ValueError:
        return exp


def is_service_active(name):
    sc = shutil.which("systemctl")
    if not sc:
        return False
    res = subprocess.run([sc, "is-active", name], capture_output=True, text=True)
    return res.stdout.strip() == "active"


def is_ufw_active():
    if not shutil.which("ufw"):
        return False
    res = subprocess.run(["ufw", "status"], capture_output=True, text=True)
    return "Status: active" in res.stdout


def get_listening_sockets():
    sockets = []
    if not shutil.which("ss"):
        return sockets
    res = subprocess.run(["ss", "-tulnpH"], capture_output=True, text=True)
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) < 5:
            continue
        proto = parts[0].lower()
        if proto not in ("tcp", "udp") or ":" not in parts[4]:
            continue
        addr, port_str = parts[4].rsplit(":", 1)
        if not port_str.isdigit():
            continue
        m = re.search(r'\(\("([^"]+)"', line)
        sockets.append({"proto": proto, "local_addr": addr, "port": int(port_str), "proc": m.group(1) if m else "unknown"})
    return sockets


def find_port_conflict(proto, port, ignore_procs=()):
    for s in get_listening_sockets():
        if s["proto"] == proto and s["port"] == port and s["proc"] not in ignore_procs:
            return s["proc"]
    return None


def get_ssh_ports():
    """Detect active/configured SSH ports across Ubuntu (ssh.socket) and Debian (sshd)."""
    ports = set()
    sshd_bin = find_bin("sshd", ("/usr/sbin/sshd", "/sbin/sshd"))
    try:
        res = subprocess.run([sshd_bin, "-T"], capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                p = line.strip().split()
                if len(p) == 2 and p[0].lower() == "port" and p[1].isdigit():
                    ports.add(int(p[1]))
    except Exception:
        pass
    if not ports:
        files = ["/etc/ssh/sshd_config"]
        d_dir = "/etc/ssh/sshd_config.d"
        if os.path.isdir(d_dir):
            files.extend(os.path.join(d_dir, fn) for fn in sorted(os.listdir(d_dir)) if fn.endswith(".conf"))
        for cf in files:
            if os.path.exists(cf):
                try:
                    with open(cf, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            m = re.match(r"^\s*Port\s+(\d+)\b", line, re.IGNORECASE)
                            if m:
                                ports.add(int(m.group(1)))
                except Exception:
                    pass
    if not ports:
        for s in get_listening_sockets():
            if s["proto"] == "tcp" and s["proc"] == "sshd":
                ports.add(s["port"])
    return ports or {22}


def free_udp53_systemd_resolved():
    if find_port_conflict("udp", 53, ignore_procs=("dnstt-server",)) != "systemd-resolve":
        return False
    drop_dir = "/etc/systemd/resolved.conf.d"
    os.makedirs(drop_dir, exist_ok=True)
    with open(os.path.join(drop_dir, "99-slowdns-nostub.conf"), "w", encoding="utf-8") as f:
        f.write("[Resolve]\nDNS=1.1.1.1 8.8.8.8\nDNSStubListener=no\n")
    try:
        if "stub-resolv.conf" in os.path.realpath("/etc/resolv.conf"):
            os.unlink("/etc/resolv.conf")
            if os.path.exists("/run/systemd/resolve/resolv.conf"):
                os.symlink("/run/systemd/resolve/resolv.conf", "/etc/resolv.conf")
            else:
                with open("/etc/resolv.conf", "w", encoding="utf-8") as rf:
                    rf.write("nameserver 1.1.1.1\nnameserver 8.8.8.8\n")
    except Exception:
        pass
    subprocess.run([find_bin("systemctl"), "restart", "systemd-resolved"], capture_output=True)
    time.sleep(0.5)
    return True


def ensure_dnstt_user_and_perms():
    try:
        pwd.getpwnam("dnstt")
    except KeyError:
        subprocess.run(
            [find_bin("useradd", ("/usr/sbin/useradd", "/sbin/useradd")), "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", "dnstt"],
            capture_output=True,
        )
    try:
        gid = grp.getgrnam("dnstt").gr_gid
    except KeyError:
        return False
    if os.path.isdir(BASE_DIR):
        os.chown(BASE_DIR, 0, gid)
        os.chmod(BASE_DIR, 0o750)
    if os.path.exists(PRIVKEY_FILE):
        os.chown(PRIVKEY_FILE, 0, gid)
        os.chmod(PRIVKEY_FILE, 0o640)
    if os.path.exists(USERS_FILE):
        os.chown(USERS_FILE, 0, 0)
        os.chmod(USERS_FILE, 0o600)
    return True


def query_xray_user_stats(cfg=None, reset=False):
    cfg = cfg or load_config()
    api_port = int(cfg.get("api_port", 10085))
    cmd = [XRAY_BIN, "api", "statsquery", f"--server=127.0.0.1:{api_port}", "-pattern", "user>>>"]
    if reset:
        cmd.append("-reset")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
        if res.returncode != 0 or not res.stdout.strip():
            return {}
        data = json.loads(res.stdout)
    except Exception:
        return {}
    out = {}
    for entry in data.get("stat", []) or []:
        m = re.match(r"^user>>>([^>@]+)@[^>]+>>>traffic>>>(uplink|downlink)$", entry.get("name", ""))
        if not m:
            continue
        val = int(entry.get("value", 0) or 0)
        b = out.setdefault(m.group(1), {"up": 0, "down": 0, "total": 0})
        b["up" if m.group(2) == "uplink" else "down"] += val
        b["total"] = b["up"] + b["down"]
    return out


def query_xray_online_users(cfg=None):
    cfg = cfg or load_config()
    api_port = int(cfg.get("api_port", 10085))
    online = {}
    try:
        res = subprocess.run([XRAY_BIN, "api", "statsonlineiplist", f"--server=127.0.0.1:{api_port}", "-all"], capture_output=True, text=True, timeout=4)
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout)
            umap = data.get("users") or data.get("ips") or {}
            if isinstance(umap, dict):
                for email, info in umap.items():
                    uname = email.split("@", 1)[0]
                    b = online.setdefault(uname, {"count": 0, "ips": []})
                    if isinstance(info, dict):
                        ips_d = info.get("ips") if isinstance(info.get("ips"), dict) else info
                        for k in ips_d.keys():
                            if k not in ("ips", "traffic") and k not in b["ips"]:
                                b["ips"].append(k)
                        b["count"] = len(b["ips"])
            if online:
                return online
    except Exception:
        pass
    try:
        for u in load_users():
            if not u.get("enabled", True):
                continue
            uname = u["username"]
            for proto in ("vless", "vmess"):
                r = subprocess.run([XRAY_BIN, "api", "statsonline", f"--server=127.0.0.1:{api_port}", "-email", f"{uname}@{proto}"], capture_output=True, text=True, timeout=2)
                if r.returncode == 0 and r.stdout.strip():
                    val = int(json.loads(r.stdout).get("stat", {}).get("value", 0) or 0)
                    if val > 0:
                        online.setdefault(uname, {"count": 0, "ips": []})["count"] += val
    except Exception:
        pass
    return online


def flush_stats_into_users(cfg, users):
    live = query_xray_user_stats(cfg, reset=True)
    if not live:
        return False
    changed = False
    for u in users:
        st = live.get(u["username"])
        if st and st["total"] > 0:
            u["used_bytes"] = int(u.get("used_bytes", 0) or 0) + st["total"]
            changed = True
    return changed


def build_xray_config(cfg, users):
    today = datetime.date.today()
    vless_c, vmess_c = [], []
    for u in users:
        if not u.get("enabled", True) or is_user_expired(u, today) or is_user_over_quota(u):
            continue
        p = u.get("protocol", "both")
        if p in ("vless", "both"):
            vless_c.append({"id": u["uuid"], "level": 0, "email": f"{u['username']}@vless"})
        if p in ("vmess", "both"):
            vmess_c.append({"id": u["uuid"], "alterId": 0, "level": 0, "email": f"{u['username']}@vmess"})
    v2_bind = cfg.get("v2ray_bind", "0.0.0.0")
    if v2_bind not in ("0.0.0.0", "127.0.0.1"):
        v2_bind = "0.0.0.0"
    port = int(cfg.get("v2ray_port", 80))
    vl_p = int(cfg.get("vless_ws_port", 10001))
    vm_wp = int(cfg.get("vmess_ws_port", 10002))
    vm_tp = int(cfg.get("vmess_tcp_port", 10003))
    api_p = int(cfg.get("api_port", 10085))
    vl_path = cfg.get("vless_ws_path", "/vless")
    vm_path = cfg.get("vmess_ws_path", "/vmess")
    sniff = {"enabled": True, "destOverride": ["http", "tls", "quic"]}
    return {
        "log": {"loglevel": "warning"},
        "stats": {},
        "api": {"tag": "api", "services": ["StatsService"]},
        "policy": {
            "levels": {"0": {"statsUserUplink": True, "statsUserDownlink": True, "statsUserOnline": True}},
            "system": {"statsInboundUplink": True, "statsInboundDownlink": True},
        },
        "inbounds": [
            {"tag": "api", "listen": "127.0.0.1", "port": api_p, "protocol": "dokodemo-door", "settings": {"address": "127.0.0.1"}},
            {
                "tag": "vless-entry", "listen": v2_bind, "port": port, "protocol": "vless", "sniffing": sniff,
                "settings": {"clients": vless_c, "decryption": "none", "fallbacks": [{"path": vl_path, "dest": vl_p}, {"path": vm_path, "dest": vm_wp}, {"dest": vm_tp}]},
                "streamSettings": {"network": "tcp"},
            },
            {"tag": "vless-ws", "listen": "127.0.0.1", "port": vl_p, "protocol": "vless", "sniffing": sniff, "settings": {"clients": vless_c, "decryption": "none"}, "streamSettings": {"network": "ws", "wsSettings": {"path": vl_path}}},
            {"tag": "vmess-ws", "listen": "127.0.0.1", "port": vm_wp, "protocol": "vmess", "sniffing": sniff, "settings": {"clients": vmess_c}, "streamSettings": {"network": "ws", "wsSettings": {"path": vm_path}}},
            {"tag": "vmess-tcp", "listen": "127.0.0.1", "port": vm_tp, "protocol": "vmess", "sniffing": sniff, "settings": {"clients": vmess_c}, "streamSettings": {"network": "tcp"}},
        ],
        "outbounds": [{"tag": "direct", "protocol": "freedom"}, {"tag": "blocked", "protocol": "blackhole"}],
        "routing": {
            "domainStrategy": "AsIs",
            "rules": [
                {"type": "field", "inboundTag": ["api"], "outboundTag": "api"},
                {"type": "field", "protocol": ["bittorrent"], "outboundTag": "blocked"},
                {
                    "type": "field",
                    "ip": ["0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7", "fe80::/10"],
                    "outboundTag": "blocked",
                },
            ],
        },
    }


def sync_xray(cfg=None, users=None, restart=True, flush_stats=True):
    cfg = cfg or load_config()
    users = load_users() if users is None else users
    xray_cfg = build_xray_config(cfg, users)
    os.makedirs(os.path.dirname(XRAY_CONFIG), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(XRAY_CONFIG), prefix=".xray_tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(xray_cfg, f, indent=2)
            f.write("\n")
        os.chmod(tmp_path, 0o644)
        test = subprocess.run([XRAY_BIN, "run", "-test", "-c", tmp_path], capture_output=True, text=True)
        if test.returncode != 0:
            raise RuntimeError(f"Xray config validation failed:\n{test.stderr or test.stdout}")
        if restart and flush_stats and is_service_active("xray"):
            try:
                flush_stats_into_users(cfg, users)
            except Exception:
                pass
        os.replace(tmp_path, XRAY_CONFIG)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
    if restart:
        res = subprocess.run([find_bin("systemctl"), "restart", "xray"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Failed to restart xray: {res.stderr or res.stdout}")


def clear_udp53_redirects():
    ipt = shutil.which("iptables")
    if not ipt:
        return
    res = subprocess.run([ipt, "-t", "nat", "-S", "PREROUTING"], capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if "--dport 53" in line and "-j REDIRECT" in line and "-p udp" in line:
            subprocess.run([ipt, "-t", "nat"] + line.replace("-A ", "-D ", 1).split(), capture_output=True)


def update_dnstt_service(cfg, restart=True):
    ns_domain = cfg["ns_domain"]
    mtu = int(cfg.get("dns_mtu", 1232))
    slowdns_port = int(cfg.get("slowdns_port", 53))
    port = int(cfg.get("v2ray_port", 80))
    use_redir = bool(cfg.get("udp53_redirect", False)) and slowdns_port != 53
    prof = TWEAK_PROFILES.get(cfg.get("tweak_profile", "normal"), TWEAK_PROFILES["normal"])
    clear_udp53_redirects()

    has_user = ensure_dnstt_user_and_perms()
    user_blk = (
        "User=dnstt\nGroup=dnstt\nCapabilityBoundingSet=CAP_NET_BIND_SERVICE\nAmbientCapabilities=CAP_NET_BIND_SERVICE\nNoNewPrivileges=yes\n"
        if has_user else "User=root\n"
    )
    ipt = find_bin("iptables", ("/usr/sbin/iptables", "/sbin/iptables"))
    redir_lines = (
        f"ExecStartPre=-+{ipt} -t nat -D PREROUTING -p udp --dport 53 -j REDIRECT --to-ports {slowdns_port}\n"
        f"ExecStartPre=+{ipt} -t nat -A PREROUTING -p udp --dport 53 -j REDIRECT --to-ports {slowdns_port}\n"
        f"ExecStopPost=-+{ipt} -t nat -D PREROUTING -p udp --dport 53 -j REDIRECT --to-ports {slowdns_port}\n"
    ) if use_redir else ""

    unit = f"""[Unit]
Description=SlowDNS (dnstt-server) Tunnel to V2Ray/Xray
After=network-online.target xray.service
Wants=network-online.target

[Service]
Type=simple
{user_blk}Nice={int(prof.get("dnstt_nice", 0))}
{redir_lines}ExecStart={DNSTT_BIN} -udp :{slowdns_port} -mtu {mtu} -privkey-file {PRIVKEY_FILE} {ns_domain} 127.0.0.1:{port}
Restart=always
RestartSec=3
LimitNOFILE={int(prof.get("dnstt_nofile", 65535))}

[Install]
WantedBy=multi-user.target
"""
    with open(DNSTT_SERVICE, "w", encoding="utf-8") as f:
        f.write(unit)
    sc = find_bin("systemctl")
    subprocess.run([sc, "daemon-reload"], check=True)
    subprocess.run([sc, "enable", "dnstt-server"], capture_output=True)
    if restart:
        res = subprocess.run([sc, "restart", "dnstt-server"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"Failed to restart dnstt-server: {res.stderr or res.stdout}")


def sync_ufw_ports(old_cfg, new_cfg):
    if not is_ufw_active():
        return
    ssh_ports = get_ssh_ports()
    nd, nv = int(new_cfg.get("slowdns_port", 53)), int(new_cfg.get("v2ray_port", 80))
    nv_pub = new_cfg.get("v2ray_bind", "0.0.0.0") == "0.0.0.0"
    nred = bool(new_cfg.get("udp53_redirect", False)) and nd != 53
    od, ov = int(old_cfg.get("slowdns_port", 53)), int(old_cfg.get("v2ray_port", 80))
    ov_pub = old_cfg.get("v2ray_bind", "0.0.0.0") == "0.0.0.0"
    ored = bool(old_cfg.get("udp53_redirect", False)) and od != 53

    subprocess.run(["ufw", "allow", f"{nd}/udp", "comment", "SlowDNS"], capture_output=True)
    if nv_pub:
        subprocess.run(["ufw", "allow", f"{nv}/tcp", "comment", "V2Ray"], capture_output=True)
    if nred:
        subprocess.run(["ufw", "allow", "53/udp", "comment", "SlowDNS-Redirect"], capture_output=True)
    if od != nd and not (od == 53 and nred):
        subprocess.run(["ufw", "delete", "allow", f"{od}/udp"], capture_output=True)
    if ored and not nred and nd != 53:
        subprocess.run(["ufw", "delete", "allow", "53/udp"], capture_output=True)
    if ov_pub and (not nv_pub or ov != nv) and ov not in ssh_ports:
        subprocess.run(["ufw", "delete", "allow", f"{ov}/tcp"], capture_output=True)


def apply_port_changes(updates, udp53_redirect=None, v2ray_bind=None):
    with state_lock():
        old_cfg = load_config()
        new_cfg = dict(old_cfg)
        valid_keys = {f[0] for f in PORT_FIELDS}
        for key, val in updates.items():
            if key not in valid_keys:
                raise ValueError(f"Unknown port key: {key}")
            new_cfg[key] = validate_port_number(val)
        if udp53_redirect is not None:
            new_cfg["udp53_redirect"] = bool(udp53_redirect)
        if int(new_cfg["slowdns_port"]) == 53:
            new_cfg["udp53_redirect"] = False
        if v2ray_bind is not None:
            if v2ray_bind not in ("0.0.0.0", "127.0.0.1"):
                raise ValueError("v2ray_bind must be '0.0.0.0' or '127.0.0.1'.")
            new_cfg["v2ray_bind"] = v2ray_bind

        ssh_ports = get_ssh_ports()
        tcp_keys = ["v2ray_port", "vless_ws_port", "vmess_ws_port", "vmess_tcp_port", "api_port"]
        seen = {}
        for k in tcp_keys:
            p = int(new_cfg[k])
            if p in ssh_ports:
                raise ValueError(f"TCP port {p} is reserved for SSH.")
            if p in seen:
                raise ValueError(f"Port conflict: '{k}' and '{seen[p]}' cannot both use TCP {p}.")
            seen[p] = k

        udp_p = int(new_cfg["slowdns_port"])
        if udp_p != int(old_cfg["slowdns_port"]):
            c = find_port_conflict("udp", udp_p, ignore_procs=("dnstt-server",))
            if c == "systemd-resolve" and udp_p == 53:
                free_udp53_systemd_resolved()
                c = find_port_conflict("udp", udp_p, ignore_procs=("dnstt-server",))
            if c:
                raise ValueError(f"UDP port {udp_p} is already in use by '{c}'.")
        for k in tcp_keys:
            p = int(new_cfg[k])
            if p != int(old_cfg[k]):
                c = find_port_conflict("tcp", p, ignore_procs=("xray",))
                if c:
                    raise ValueError(f"TCP port {p} is already in use by '{c}'.")

        x_chg = any(int(new_cfg[k]) != int(old_cfg[k]) for k in tcp_keys) or new_cfg.get("v2ray_bind") != old_cfg.get("v2ray_bind")
        d_chg = int(new_cfg["slowdns_port"]) != int(old_cfg["slowdns_port"]) or int(new_cfg["v2ray_port"]) != int(old_cfg["v2ray_port"]) or bool(new_cfg["udp53_redirect"]) != bool(old_cfg["udp53_redirect"])
        if not x_chg and not d_chg:
            return old_cfg, new_cfg, False

        users = load_users()
        try:
            if x_chg:
                sync_xray(new_cfg, users, restart=True)
                save_json_atomic(USERS_FILE, users)
            if d_chg:
                update_dnstt_service(new_cfg, restart=True)
            time.sleep(0.6)
            if x_chg and not is_service_active("xray"):
                raise RuntimeError("xray failed to stay active after port change.")
            if d_chg and not is_service_active("dnstt-server"):
                raise RuntimeError("dnstt-server failed to stay active after port change.")
            save_json_atomic(CONFIG_FILE, new_cfg, mode=0o644)
            sync_ufw_ports(old_cfg, new_cfg)
            return old_cfg, new_cfg, True
        except Exception as e:
            try:
                save_json_atomic(CONFIG_FILE, old_cfg, mode=0o644)
                if x_chg:
                    sync_xray(old_cfg, users, restart=True, flush_stats=False)
                if d_chg:
                    update_dnstt_service(old_cfg, restart=True)
            except Exception:
                pass
            raise RuntimeError(f"{e} (rolled back to previous ports)") from e


def apply_tweak_profile(profile_key, keep_mtu=False):
    key = profile_key.lower().replace(" ", "").replace("-", "").replace("_", "")
    if key not in TWEAK_PROFILES:
        raise ValueError(f"Unknown profile '{profile_key}'. Choose: normal, fast, superfast.")
    prof = TWEAK_PROFILES[key]
    with state_lock():
        cfg = load_config()
        cfg["tweak_profile"] = key
        if not keep_mtu:
            cfg["dns_mtu"] = int(prof["dns_mtu"])
        lines = [f"# SlowDNS + V2Ray Performance Boost: {prof['label']} ({key})"]
        cnt = 0
        bbr_ok = is_bbr_available()
        for k, v in prof["sysctl"].items():
            if k == "net.ipv4.tcp_congestion_control" and v == "bbr" and not bbr_ok:
                continue
            if os.path.exists("/proc/sys/" + k.replace(".", "/")):
                if subprocess.run(["sysctl", "-w", f"{k}={v}"], capture_output=True).returncode == 0:
                    lines.append(f"{k} = {v}")
                    cnt += 1
        with open(SYSCTL_BOOST_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.chmod(SYSCTL_BOOST_FILE, 0o644)
        os.makedirs(XRAY_DROPIN_DIR, exist_ok=True)
        with open(XRAY_BOOST_DROPIN, "w", encoding="utf-8") as f:
            f.write(f"[Service]\nNice={int(prof.get('xray_nice', 0))}\n")
        os.chmod(XRAY_BOOST_DROPIN, 0o644)
        save_json_atomic(CONFIG_FILE, cfg, mode=0o644)
        users = load_users()
        sync_xray(cfg, users, restart=True)
        save_json_atomic(USERS_FILE, users)
        update_dnstt_service(cfg, restart=True)
        return prof, cnt


def get_udp_snmp_stats():
    try:
        with open("/proc/net/snmp", "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.startswith("Udp:")]
        if len(lines) >= 2:
            return dict(zip(lines[0].split()[1:], lines[1].split()[1:]))
    except Exception:
        pass
    return {}


def get_sysctl_val(key):
    res = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True)
    return res.stdout.strip() if res.returncode == 0 else "N/A"


def get_server_timezone():
    if shutil.which("timedatectl"):
        res = subprocess.run(["timedatectl", "show", "-p", "Timezone", "--value"], capture_output=True, text=True)
        if res.stdout.strip():
            return res.stdout.strip()
    if os.path.exists("/etc/timezone"):
        try:
            tz = open("/etc/timezone", encoding="utf-8").read().strip()
            if tz:
                return tz
        except Exception:
            pass
    return time.tzname[0]


def write_autoreboot_cron(cfg):
    ar = cfg.get("auto_reboot", DEFAULT_CONFIG["auto_reboot"])
    if not ar.get("enabled"):
        if os.path.exists(AUTOREBOOT_CRON):
            os.unlink(AUTOREBOOT_CRON)
        return None
    mode, hh, mm = ar.get("mode", "daily"), int(ar.get("hour", 4)), int(ar.get("minute", 0))
    if mode == "daily":
        expr = f"{mm} {hh} * * *"
    elif mode == "interval":
        ih = int(ar.get("interval_hours", 12))
        if ih not in VALID_INTERVAL_HOURS:
            raise ValueError(f"interval_hours must be one of {VALID_INTERVAL_HOURS}")
        expr = f"0 */{ih} * * *" if ih < 24 else f"{mm} {hh} * * *"
    elif mode == "weekly":
        expr = f"{mm} {hh} * * {int(ar.get('weekday', 0)) % 7}"
    else:
        raise ValueError(f"Unknown mode: {mode}")

    sc = find_bin("systemctl", ("/usr/bin/systemctl", "/bin/systemctl"))
    rb = find_bin("reboot", ("/usr/sbin/reboot", "/sbin/reboot"))
    cmd = (
        f'/usr/local/bin/menu --enforce >/dev/null 2>&1; echo "$(date -Is) [auto-soft-restart]" >> {AUTOREBOOT_LOG}; {sc} restart xray dnstt-server'
        if ar.get("soft_only")
        else f'/usr/local/bin/menu --enforce >/dev/null 2>&1; echo "$(date -Is) [auto-reboot]" >> {AUTOREBOOT_LOG}; {rb}'
    )
    with open(AUTOREBOOT_CRON, "w", encoding="utf-8") as f:
        f.write(f"SHELL=/bin/bash\nPATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin\n{expr} root {cmd}\n")
    os.chmod(AUTOREBOOT_CRON, 0o644)
    return expr


def make_links(cfg, user):
    host = cfg.get("a_domain") or cfg.get("server_ip")
    port = int(cfg.get("v2ray_port", 80))
    vl_path, vm_path = cfg.get("vless_ws_path", "/vless"), cfg.get("vmess_ws_path", "/vmess")
    uid, name, proto = user["uuid"], user["username"], user.get("protocol", "both")
    links = {}
    if proto in ("vless", "both"):
        links["VLESS WS"] = f"vless://{uid}@{host}:{port}?encryption=none&security=none&type=ws&host={urllib.parse.quote(host)}&path={urllib.parse.quote(vl_path)}#{urllib.parse.quote(name + '-VLESS-WS')}"
        links["VLESS TCP"] = f"vless://{uid}@{host}:{port}?encryption=none&security=none&type=tcp#{urllib.parse.quote(name + '-VLESS-TCP')}"
    if proto in ("vmess", "both"):
        for lbl, net, h, pth, ps in [("VMess WS", "ws", host, vm_path, f"{name}-VMESS-WS"), ("VMess TCP", "tcp", "", "", f"{name}-VMESS-TCP")]:
            obj = {"v": "2", "ps": ps, "add": host, "port": str(port), "id": uid, "aid": "0", "scy": "auto", "net": net, "type": "none", "host": h, "path": pth, "tls": ""}
            links[lbl] = "vmess://" + base64.b64encode(json.dumps(obj, separators=(",", ":")).encode()).decode()
    return links



def verify_slowdns_dns(ns_domain, server_ip):
    """Verify NS delegation and target A record via parent authoritative nameserver. Returns (ok, target_or_err)."""
    if not shutil.which("dig"):
        return True, ""
    ns_domain = ns_domain.strip().rstrip(".")
    parts = ns_domain.split(".")
    parent_ns = []
    for i in range(1, len(parts) - 1):
        zone = ".".join(parts[i:])
        try:
            r = subprocess.run(["dig", "@1.1.1.1", "+short", "NS", zone], capture_output=True, text=True, timeout=6)
            lines = [l.strip().rstrip(".") for l in r.stdout.splitlines() if l.strip()]
            if lines:
                parent_ns = lines
                break
        except Exception:
            pass
    if not parent_ns:
        return False, f"DNS Record Error: Could not find authoritative nameservers for '{ns_domain}'."
    ns_targets = []
    for pns in parent_ns[:2]:
        try:
            r = subprocess.run(["dig", f"@{pns}", "+noall", "+authority", "+answer", "NS", ns_domain], capture_output=True, text=True, timeout=6)
            for line in r.stdout.splitlines():
                cols = line.split()
                if len(cols) >= 5 and cols[3] == "NS" and cols[0].rstrip(".").lower() == ns_domain.lower():
                    ns_targets.append(cols[4].rstrip("."))
            if ns_targets:
                break
        except Exception:
            pass
    if not ns_targets:
        return False, f"DNS Record Error: No NS record found for '{ns_domain}'. Create an A record -> {server_ip} and point NS '{ns_domain}' to it."
    target = ns_targets[0]
    try:
        r_a = subprocess.run(["dig", "@1.1.1.1", "+short", "A", target], capture_output=True, text=True, timeout=6)
        ips = [l.strip() for l in r_a.stdout.splitlines() if l.strip() and not l.strip().endswith(".")]
    except Exception:
        return False, f"DNS Record Error: Failed to resolve A record for '{target}'."
    if not ips:
        return False, f"DNS Record Error: NS '{ns_domain}' points to '{target}', but no A record was found."
    if server_ip and server_ip not in ips:
        return False, f"DNS Record Error: '{target}' resolves to {', '.join(ips)}, expected {server_ip} (turn Cloudflare Proxy OFF)."
    return True, target


def detect_public_ip():
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=5) as r:
            return r.read().decode().strip()
    except Exception:
        return None


def create_backup():
    with state_lock():
        os.makedirs(BACKUP_DIR, exist_ok=True)
        os.chmod(BACKUP_DIR, 0o700)
        cfg, users = load_config(), load_users()
        if is_service_active("xray") and flush_stats_into_users(cfg, users):
            save_json_atomic(USERS_FILE, users)
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        archive = os.path.join(BACKUP_DIR, f"slowdns-v2ray-{ts}.tar.gz")
        with tarfile.open(archive, "w:gz") as tar:
            for fn in ("config.json", "users.json", "server.key", "server.pub"):
                fp = os.path.join(BASE_DIR, fn)
                if os.path.exists(fp):
                    tar.add(fp, arcname=fn)
        os.chmod(archive, 0o600)
        return archive


def restore_backup(archive_path):
    if not os.path.exists(archive_path):
        raise FileNotFoundError(f"Backup not found: {archive_path}")
    allowed = {"config.json", "users.json", "server.key", "server.pub"}
    with state_lock():
        old_cfg = load_config()
        with tempfile.TemporaryDirectory() as tmp:
            with tarfile.open(archive_path, "r:gz") as tar:
                members = [m for m in tar.getmembers() if m.isfile()]
                names = {m.name.lstrip("./") for m in members}
                if "config.json" not in names or "users.json" not in names:
                    raise ValueError("Invalid backup archive (missing config.json or users.json).")
                for m in members:
                    clean = m.name.lstrip("./")
                    if clean in allowed:
                        sf = tar.extractfile(m)
                        if sf:
                            open(os.path.join(tmp, clean), "wb").write(sf.read())
            try:
                cand_raw = json.load(open(os.path.join(tmp, "config.json"), encoding="utf-8"))
                cand_u_raw = json.load(open(os.path.join(tmp, "users.json"), encoding="utf-8"))
            except Exception as e:
                raise ValueError(f"Corrupt JSON in backup: {e}") from e
            if not isinstance(cand_raw, dict) or not isinstance(cand_u_raw, list):
                raise ValueError("Backup JSON has invalid schema.")
            cand_cfg = dict(DEFAULT_CONFIG)
            cand_cfg.update(cand_raw)
            for key, *_ in PORT_FIELDS:
                validate_port_number(cand_cfg[key])
            cand_users = [normalize_user(dict(u)) for u in cand_u_raw if isinstance(u, dict) and "username" in u and "uuid" in u]
            t_path = os.path.join(tmp, "xray_test.json")
            json.dump(build_xray_config(cand_cfg, cand_users), open(t_path, "w", encoding="utf-8"))
            tr = subprocess.run([XRAY_BIN, "run", "-test", "-c", t_path], capture_output=True, text=True)
            if tr.returncode != 0:
                raise ValueError(f"Backup produces invalid Xray config: {tr.stderr or tr.stdout}")

            rb = os.path.join(tmp, "rb")
            os.makedirs(rb, exist_ok=True)
            for fn in allowed:
                if os.path.exists(os.path.join(BASE_DIR, fn)):
                    shutil.copy2(os.path.join(BASE_DIR, fn), os.path.join(rb, fn))
            try:
                os.makedirs(BASE_DIR, exist_ok=True)
                for fn in allowed:
                    sp = os.path.join(tmp, fn)
                    if os.path.exists(sp):
                        dp = os.path.join(BASE_DIR, fn)
                        shutil.copy2(sp, dp)
                        os.chmod(dp, 0o644 if fn in ("config.json", "server.pub") else 0o600)
                ensure_dnstt_user_and_perms()
                nc = load_config()
                sync_xray(nc, load_users(), restart=True, flush_stats=False)
                update_dnstt_service(nc, restart=True)
                sync_ufw_ports(old_cfg, nc)
            except Exception as e:
                for fn in allowed:
                    rp = os.path.join(rb, fn)
                    if os.path.exists(rp):
                        shutil.copy2(rp, os.path.join(BASE_DIR, fn))
                ensure_dnstt_user_and_perms()
                try:
                    sync_xray(old_cfg, load_users(), restart=True, flush_stats=False)
                    update_dnstt_service(old_cfg, restart=True)
                except Exception:
                    pass
                raise RuntimeError(f"Restore failed ({e}); rolled back.") from e


def enforce_users(quiet=False):
    with state_lock():
        cfg, users = load_config(), load_users()
        today = datetime.date.today()
        stats_chg = flush_stats_into_users(cfg, users) if is_service_active("xray") else False
        auto_dis = bool(cfg.get("auto_disable_expired", True))
        acc_chg, dis, dels, new_u = False, [], [], []
        for u in users:
            exp, oq = is_user_expired(u, today), is_user_over_quota(u)
            if exp or oq:
                reason = "expired" if exp else "quota"
                if not auto_dis and exp:
                    dels.append(u["username"])
                    acc_chg = True
                    continue
                if u.get("enabled", True):
                    u["enabled"] = False
                    u["disable_reason"] = reason
                    dis.append(f"{u['username']}({reason})")
                    acc_chg = True
            new_u.append(u)
        if acc_chg:
            sync_xray(cfg, new_u, restart=True, flush_stats=False)
            save_json_atomic(USERS_FILE, new_u)
        elif stats_chg:
            save_json_atomic(USERS_FILE, new_u)
        return dis, dels


def prune_expired():
    with state_lock():
        cfg, users = load_config(), load_users()
        today = datetime.date.today()
        exp = [u["username"] for u in users if is_user_expired(u, today)]
        if not exp:
            return []
        rem = [u for u in users if not is_user_expired(u, today)]
        sync_xray(cfg, rem, restart=True)
        save_json_atomic(USERS_FILE, rem)
        return exp


def _strip_bashrc_banner():
    p = "/root/.bashrc"
    if not os.path.exists(p):
        return
    try:
        lines = open(p, "r", encoding="utf-8").readlines()
        out = []
        skip = False
        for line in lines:
            if "# SlowDNS + V2Ray Manager login hint" in line:
                skip = True
                continue
            if skip:
                if line.strip() == "fi":
                    skip = False
                continue
            out.append(line)
        open(p, "w", encoding="utf-8").writelines(out)
    except Exception:
        pass


def uninstall_all(purge_backups=False, remove_swap=False, disable_ufw=False):
    """
    Completely remove SlowDNS (dnstt), Xray-core, menu, cron jobs, sysctl tweaks,
    and revert firewall/DNS/bashrc changes safely without touching SSH access.
    Returns list of completed cleanup steps.
    """
    steps = []
    cfg = load_config()
    ssh_ports = get_ssh_ports()
    sc = shutil.which("systemctl")

    # 1. Stop & disable services
    if sc:
        for svc in ("dnstt-server", "xray"):
            subprocess.run([sc, "stop", svc], capture_output=True)
            subprocess.run([sc, "disable", svc], capture_output=True)
        steps.append("Stopped & disabled dnstt-server and xray services")

    # 2. Clear iptables UDP 53 NAT redirects
    clear_udp53_redirects()
    steps.append("Cleared iptables UDP 53 NAT redirect rules")

    # 3. Clean UFW rules added by script (NEVER remove SSH ports)
    if is_ufw_active():
        dns_p = int(cfg.get("slowdns_port", 53))
        v2_p = int(cfg.get("v2ray_port", 80))
        subprocess.run(["ufw", "delete", "allow", f"{dns_p}/udp"], capture_output=True)
        subprocess.run(["ufw", "delete", "allow", "53/udp"], capture_output=True)
        if v2_p not in ssh_ports:
            subprocess.run(["ufw", "delete", "allow", f"{v2_p}/tcp"], capture_output=True)
        if disable_ufw:
            subprocess.run(["ufw", "--force", "disable"], capture_output=True)
            steps.append("Removed SlowDNS/V2Ray UFW rules & disabled UFW")
        else:
            steps.append("Removed SlowDNS/V2Ray UFW rules (SSH preserved)")

    # 4. Remove Fail2Ban custom jail drop-in
    f2b_jail = "/etc/fail2ban/jail.d/sshd.local"
    if os.path.exists(f2b_jail):
        os.unlink(f2b_jail)
        if sc and is_service_active("fail2ban"):
            subprocess.run([sc, "restart", "fail2ban"], capture_output=True)
        steps.append("Removed Fail2Ban custom sshd.local drop-in")

    # 5. Remove systemd unit files & drop-ins
    for p in (
        DNSTT_SERVICE,
        "/etc/systemd/system/xray.service",
        "/etc/systemd/system/xray@.service",
    ):
        if os.path.exists(p) or os.path.islink(p):
            os.unlink(p)
    if os.path.isdir(XRAY_DROPIN_DIR):
        shutil.rmtree(XRAY_DROPIN_DIR, ignore_errors=True)
    if sc:
        subprocess.run([sc, "daemon-reload"], capture_output=True)
        subprocess.run([sc, "reset-failed"], capture_output=True)
    steps.append("Removed systemd units & drop-ins")

    # 6. Restore Ubuntu systemd-resolved if we disabled stub listener
    nostub = "/etc/systemd/resolved.conf.d/99-slowdns-nostub.conf"
    if os.path.exists(nostub):
        os.unlink(nostub)
        if sc:
            subprocess.run([sc, "restart", "systemd-resolved"], capture_output=True)
        steps.append("Restored systemd-resolved configuration")

    # 7. Remove sysctl boost tweaks & reload defaults
    if os.path.exists(SYSCTL_BOOST_FILE):
        os.unlink(SYSCTL_BOOST_FILE)
        if shutil.which("sysctl"):
            subprocess.run(["sysctl", "--system"], capture_output=True)
        steps.append("Removed kernel sysctl boost tweaks")

    # 8. Remove cron jobs & logs
    for p in ("/etc/cron.d/slowdns-v2ray-expiry", AUTOREBOOT_CRON, AUTOREBOOT_LOG):
        if os.path.exists(p):
            os.unlink(p)
    steps.append("Removed cron jobs & auto-reboot log")

    # 9. Remove binaries, configs, data dirs, and menu library
    for p in (
        XRAY_BIN,
        DNSTT_BIN,
        "/usr/local/bin/dnstt-client",
        "/usr/local/bin/slowdns-menu",
        "/usr/local/bin/menu",
        "/root/install-slowdns-v2ray.sh",
    ):
        if os.path.exists(p) or os.path.islink(p):
            os.unlink(p)
    for d in ("/usr/local/etc/xray", "/usr/local/share/xray", BASE_DIR, "/usr/local/lib/slowdns-v2ray"):
        if os.path.isdir(d):
            shutil.rmtree(d, ignore_errors=True)
    steps.append("Removed Xray, dnstt-server, menu, and config directories")

    # 10. Remove dedicated system users (xray, dnstt)
    userdel = find_bin("userdel", ("/usr/sbin/userdel", "/sbin/userdel"))
    for uname in ("dnstt", "xray"):
        try:
            pwd.getpwnam(uname)
            subprocess.run([userdel, uname], capture_output=True)
        except KeyError:
            pass
    steps.append("Removed system users (xray, dnstt)")

    # 11. Remove .bashrc login banner
    _strip_bashrc_banner()
    steps.append("Cleaned /root/.bashrc login banner")

    # 12. Optional: remove backups
    if purge_backups and os.path.isdir(BACKUP_DIR):
        shutil.rmtree(BACKUP_DIR, ignore_errors=True)
        steps.append(f"Removed backups directory ({BACKUP_DIR})")

    # 13. Optional: remove 1GB swapfile
    if remove_swap and os.path.exists("/swapfile"):
        subprocess.run([find_bin("swapoff", ("/usr/sbin/swapoff", "/sbin/swapoff")), "/swapfile"], capture_output=True)
        try:
            os.unlink("/swapfile")
        except OSError:
            pass
        if os.path.exists("/etc/fstab"):
            try:
                lines = [l for l in open("/etc/fstab", encoding="utf-8") if not l.startswith("/swapfile ")]
                open("/etc/fstab", "w", encoding="utf-8").writelines(lines)
            except Exception:
                pass
        steps.append("Disabled & removed /swapfile")

    return steps
