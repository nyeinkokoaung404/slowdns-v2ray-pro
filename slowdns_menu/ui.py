"""Terminal UI helpers & dashboard views — Script by Foridul."""

import os
import re
import subprocess
import sys

from . import core

# Modern high-contrast 256-color ANSI palette
CYAN = "\033[38;5;45m"
BLUE = "\033[38;5;75m"
MAGENTA = "\033[38;5;177m"
GREEN = "\033[38;5;82m"
YELLOW = "\033[38;5;221m"
ORANGE = "\033[38;5;214m"
RED = "\033[38;5;203m"
WHITE = "\033[97m"
SLATE = "\033[38;5;248m"
BORDER = "\033[38;5;39m"
BG_TITLE = "\033[48;5;24m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
UI_W = 76


def strip_ansi(text):
    return ANSI_RE.sub("", str(text))


def vis_len(text):
    return len(strip_ansi(text))


def pad_ansi(text, width):
    s = str(text)
    v = vis_len(s)
    if v > width:
        plain = strip_ansi(s)
        return plain[: max(0, width - 1)] + "…" if width > 1 else plain[:width]
    return s + (" " * (width - v))


def box_top(title="", width=UI_W, color=BORDER):
    inner = width - 2
    if title:
        t = f"{BG_TITLE}{BOLD}{WHITE}  {title}  {RESET}{color}"
        t_len = len(title) + 4
        left = max(1, (inner - t_len) // 2)
        right = max(1, inner - t_len - left)
        return f"{color}╭{'─' * left}{t}{'─' * right}╮{RESET}"
    return f"{color}╭{'─' * inner}╮{RESET}"


def box_bottom(width=UI_W, color=BORDER):
    return f"{color}╰{'─' * (width - 2)}╯{RESET}"


def box_sep(title="", width=UI_W, color=BORDER, tee_top=False, tee_bot=False):
    inner = width - 2
    if title:
        t = f" {BOLD}{CYAN}{title}{RESET}{color} "
        t_len = len(title) + 2
        left = 2
        right = max(1, inner - t_len - left)
        return f"{color}├{'─' * left}{t}{'─' * right}┤{RESET}"
    mid = inner // 2
    if tee_top or tee_bot:
        ch = "┼" if (tee_top and tee_bot) else ("┴" if tee_top else "┬")
        return f"{color}├{'─' * mid}{ch}{'─' * (inner - mid - 1)}┤{RESET}"
    return f"{color}├{'─' * inner}┤{RESET}"


def box_split_sep(left_title, right_title, width=UI_W, color=BORDER, tee_top=False):
    inner = width - 2
    half = inner // 2
    r_half = inner - half - 1

    def seg(title, w):
        t = f" {BOLD}{CYAN}{title}{RESET}{color} "
        tl = len(title) + 2
        l = max(1, (w - tl) // 2)
        r = max(1, w - tl - l)
        return f"{'─' * l}{t}{'─' * r}"

    junction = "┼" if tee_top else "┬"
    return f"{color}├{seg(left_title, half)}{junction}{seg(right_title, r_half)}┤{RESET}"


def box_row(content, width=UI_W, color=BORDER):
    return f"{color}│{RESET}{pad_ansi(content, width - 2)}{color}│{RESET}"


def box_cols(left, right, width=UI_W, color=BORDER):
    inner = width - 2
    half = inner // 2
    r_half = inner - half - 1
    return f"{color}│{RESET}{pad_ansi(left, half)}{color}│{RESET}{pad_ansi(right, r_half)}{color}│{RESET}"


def badge(num, color=CYAN):
    return f"{SLATE}[{RESET}{BOLD}{color}{str(num):>2}{RESET}{SLATE}]{RESET}"


def status_dot(active, label):
    return f"{GREEN}●{RESET} {WHITE}{label}{RESET}" if active else f"{RED}○{RESET} {SLATE}{label}{RESET}"


def progress_bar(used, total, width=14):
    if not total or total <= 0:
        return f"{SLATE}[{'░' * width}]  0%{RESET}"
    pct = min(100, max(0, int(round((used / total) * 100))))
    filled = int(round((pct / 100.0) * width))
    c = GREEN if pct < 65 else (YELLOW if pct < 85 else RED)
    return f"{SLATE}[{c}{'█' * filled}{SLATE}{'░' * (width - filled)}]{RESET} {BOLD}{c}{pct:>3}%{RESET}"


def clear_screen():
    if sys.stdout.isatty():
        os.system("clear")


def pause():
    input(f"\n{DIM}Press Enter to continue...{RESET}")


def format_autoreboot_summary(cfg=None):
    if cfg is None:
        cfg = core.load_config()
    ar = cfg.get("auto_reboot", core.DEFAULT_CONFIG["auto_reboot"])
    if not ar.get("enabled"):
        return f"{SLATE}OFF{RESET}"
    kind = "Soft Restart" if ar.get("soft_only") else "Full Reboot"
    mode = ar.get("mode", "daily")
    hh, mm = int(ar.get("hour", 4)), int(ar.get("minute", 0))
    if mode == "daily":
        sched = f"Daily {hh:02d}:{mm:02d}"
    elif mode == "interval":
        sched = f"Every {int(ar.get('interval_hours', 12))}h"
    elif mode == "weekly":
        sched = f"{core.WEEKDAYS[int(ar.get('weekday', 0)) % 7]} {hh:02d}:{mm:02d}"
    else:
        sched = mode
    return f"{GREEN}ON{RESET} ({kind}, {sched} {core.get_server_timezone()})"


def header():
    cfg = core.load_config()
    users = core.load_users()
    active_cnt = sum(
        1 for u in users
        if u.get("enabled", True) and not core.is_user_expired(u) and not core.is_user_over_quota(u)
    )
    tk = cfg.get("tweak_profile", "normal")
    t_lbl = core.TWEAK_PROFILES.get(tk, core.TWEAK_PROFILES["normal"])["label"]
    t_col = GREEN if tk == "normal" else (YELLOW if tk == "fast" else MAGENTA)
    mem_u, mem_t, sw_u, sw_t = core.get_mem_info()
    sw_pct = int(round((sw_u / sw_t) * 100)) if sw_t else 0

    ar = cfg.get("auto_reboot", core.DEFAULT_CONFIG["auto_reboot"])
    if ar.get("enabled"):
        m = ar.get("mode", "daily")
        ar_s = (
            f"{GREEN}Daily {int(ar.get('hour', 4)):02d}:{int(ar.get('minute', 0)):02d}{RESET}" if m == "daily"
            else (f"{GREEN}Every {int(ar.get('interval_hours', 12))}h{RESET}" if m == "interval" else f"{GREEN}Weekly{RESET}")
        )
    else:
        ar_s = f"{SLATE}OFF{RESET}"

    print(box_top("SLOWDNS + V2RAY PRO  │  SCRIPT BY FORIDUL"))
    print(box_cols(
        f"  {CYAN}◆{RESET} {SLATE}IP     {RESET} {BOLD}{WHITE}{cfg['server_ip']}{RESET}",
        f"  {CYAN}◆{RESET} {SLATE}USERS  {RESET} {BOLD}{GREEN}{active_cnt}{RESET}{SLATE}/{len(users)} Active{RESET}",
    ))
    print(box_cols(
        f"  {CYAN}◆{RESET} {SLATE}NS     {RESET} {WHITE}{cfg['ns_domain']}{RESET}",
        f"  {CYAN}◆{RESET} {SLATE}PORTS  {RESET} {YELLOW}UDP:{cfg['slowdns_port']}{RESET} {SLATE}│{RESET} {YELLOW}TCP:{cfg['v2ray_port']}{RESET}",
    ))
    print(box_cols(
        f"  {CYAN}◆{RESET} {SLATE}BOOST  {RESET} {BOLD}{t_col}{t_lbl}{RESET} {SLATE}(MTU {cfg['dns_mtu']}){RESET}",
        f"  {CYAN}◆{RESET} {SLATE}REBOOT {RESET} {ar_s}",
    ))
    print(box_sep(tee_top=True))
    dots = "   ".join([
        status_dot(core.is_service_active("xray"), "Xray"),
        status_dot(core.is_service_active("dnstt-server"), "SlowDNS"),
        status_dot(core.is_ufw_active(), "UFW"),
        status_dot(core.is_service_active("fail2ban"), "Fail2Ban"),
    ])
    print(box_row(f"  {SLATE}STATUS {RESET} {dots}"))
    print(box_row(
        f"  {SLATE}RAM    {RESET} {progress_bar(mem_u, mem_t, 14)} {SLATE}({core.format_bytes(mem_u)}/{core.format_bytes(mem_t)}){RESET}"
        f"  {SLATE}SWAP{RESET} {WHITE}{sw_pct}%{RESET}{SLATE}/{core.format_bytes(sw_t)}{RESET}"
    ))


def print_ports_table(cfg=None):
    if cfg is None:
        cfg = core.load_config()
    sockets = core.get_listening_sockets()
    print()
    print(box_top("PORT MANAGER — LIVE SOCKET STATUS"))
    print(box_row(f"  {BOLD}{SLATE}{'#':<3} {'SERVICE / ROLE':<20} {'PROTO':<6} {'BIND':<11} {'PORT':<7} {'STATUS'}{RESET}"))
    print(box_sep())
    for idx, (key, label, proto, bind, _desc) in enumerate(core.PORT_FIELDS, 1):
        if key == "v2ray_port":
            bind = "*" if cfg.get("v2ray_bind", "0.0.0.0") == "0.0.0.0" else "127.0.0.1"
        port = int(cfg.get(key, core.DEFAULT_CONFIG[key]))
        expected = "dnstt-server" if proto == "udp" else "xray"
        matched = [s for s in sockets if s["proto"] == proto and s["port"] == port]
        if any(s["proc"] == expected for s in matched):
            st = f"{GREEN}● LISTENING{RESET}"
        elif matched:
            st = f"{YELLOW}● {matched[0]['proc']}{RESET}"
        else:
            st = f"{RED}○ OFFLINE{RESET}"
        p_col = f"{CYAN if proto == 'udp' else BLUE}{proto.upper():<6}{RESET}"
        print(box_row(f"  {SLATE}{idx:<3}{RESET} {WHITE}{label:<20}{RESET} {p_col} {SLATE}{bind:<11}{RESET} {BOLD}{YELLOW}{port:<7}{RESET} {st}"))
    redir = (
        f"{GREEN}ON (53 → {cfg['slowdns_port']}){RESET}"
        if cfg.get("udp53_redirect") and int(cfg["slowdns_port"]) != 53
        else f"{SLATE}OFF{RESET}"
    )
    ufw_s = f"{GREEN}● ACTIVE (Auto-Sync){RESET}" if core.is_ufw_active() else f"{RED}○ INACTIVE{RESET}"
    print(box_sep())
    print(box_row(f"  {SLATE}UDP 53 NAT Redirect:{RESET} {redir}   {SLATE}│{RESET}   {SLATE}UFW:{RESET} {ufw_s}"))
    print(box_bottom())


def print_users_table(users, cfg=None):
    if not users:
        print(f"\n{YELLOW}No users created yet.{RESET}")
        return
    if cfg is None:
        cfg = core.load_config()
    live = core.query_xray_user_stats(cfg, reset=False)
    print()
    print(box_top(f"USERS ({len(users)})"))
    print(box_row(f"  {BOLD}{SLATE}{'#':<3} {'USERNAME':<13} {'PROTO':<6} {'USAGE / QUOTA':<20} {'LEFT':<12} {'STATUS'}{RESET}"))
    print(box_sep())
    for idx, u in enumerate(users, 1):
        extra = live.get(u["username"], {}).get("total", 0)
        used = int(u.get("used_bytes", 0) or 0) + extra
        usage_col = f"{core.format_bytes(used)} / {core.format_quota(u.get('quota_gb', 0))}"
        if not u.get("enabled", True):
            r = u.get("disable_reason", "")
            st = f"{RED}○ {r or 'DISABLED'}{RESET}"
        elif core.is_user_expired(u):
            st = f"{RED}○ EXPIRED{RESET}"
        elif core.is_user_over_quota(u, extra_bytes=extra):
            st = f"{RED}○ QUOTA{RESET}"
        else:
            st = f"{GREEN}● ACTIVE{RESET}"
        print(box_row(
            f"  {SLATE}{idx:<3}{RESET} {BOLD}{WHITE}{u['username']:<13}{RESET} "
            f"{CYAN}{u.get('protocol', 'both').upper():<6}{RESET} {usage_col:<20} "
            f"{YELLOW}{core.days_remaining(u):<12}{RESET} {st}"
        ))
    print(box_bottom())


def print_user_config(cfg, user, show_qr=False):
    pubkey = core.get_pubkey()
    links = core.make_links(cfg, user)
    live = core.query_xray_user_stats(cfg, reset=False).get(user["username"], {})
    total_used = int(user.get("used_bytes", 0) or 0) + int(live.get("total", 0) or 0)
    print()
    print(box_top(f"USER CONFIG: {user['username']}"))
    print(box_row(f"  {SLATE}Username   {RESET} {BOLD}{WHITE}{user['username']}{RESET}"))
    print(box_row(f"  {SLATE}UUID       {RESET} {YELLOW}{user['uuid']}{RESET}"))
    print(box_row(f"  {SLATE}Protocol   {RESET} {CYAN}{user.get('protocol', 'both').upper()}{RESET}   {SLATE}│   Expires:{RESET} {user.get('expires', 'unlimited')} ({core.days_remaining(user)})"))
    print(box_row(f"  {SLATE}Data Usage {RESET} {core.format_bytes(total_used)} / {core.format_quota(user.get('quota_gb', 0))}"))
    print(box_sep("SLOWDNS SETTINGS"))
    print(box_row(f"  {SLATE}NS Domain  {RESET} {BOLD}{CYAN}{cfg['ns_domain']}{RESET}"))
    print(box_row(f"  {SLATE}Public Key {RESET} {DIM}(full 64-char hex below){RESET}"))
    print(box_row(f"  {BOLD}{YELLOW}{pubkey}{RESET}"))
    print(box_row(f"  {SLATE}Server/Host{RESET} {cfg['server_ip']}  {SLATE}│{RESET}  {cfg['a_domain']}"))
    print(box_row(f"  {SLATE}Ports      {RESET} SlowDNS UDP:{cfg['slowdns_port']} (MTU {cfg['dns_mtu']})  {SLATE}│{RESET}  V2Ray TCP:{cfg['v2ray_port']}"))
    print(box_bottom())
    print(f"\n  {BOLD}{YELLOW}[ V2Ray Config Links ]{RESET}")
    for label, link in links.items():
        print(f"\n  {BOLD}{GREEN}{label}:{RESET}\n  {link}")
    if show_qr and core.shutil.which("qrencode") and links:
        first_label, first_link = next(iter(links.items()))
        print(f"\n{BOLD}QR Code ({first_label}):{RESET}")
        subprocess.run(["qrencode", "-t", "ANSIUTF8", first_link])


def print_boost_status():
    cfg = core.load_config()
    cur_key = cfg.get("tweak_profile", "normal")
    prof = core.TWEAK_PROFILES.get(cur_key, core.TWEAK_PROFILES["normal"])
    udp = core.get_udp_snmp_stats()
    tcol = GREEN if cur_key == "normal" else (YELLOW if cur_key == "fast" else MAGENTA)
    rmem = core.format_bytes(int(core.get_sysctl_val("net.core.rmem_max") or 0))
    wmem = core.format_bytes(int(core.get_sysctl_val("net.core.wmem_max") or 0))
    print()
    print(box_top("SLOWDNS PERFORMANCE BOOST — ACTIVE TUNING"))
    print(box_cols(
        f"  {SLATE}Profile  {RESET} {BOLD}{tcol}{prof['label']}{RESET}",
        f"  {SLATE}MTU      {RESET} {BOLD}{WHITE}{cfg['dns_mtu']}{RESET} {SLATE}(Nice {prof['dnstt_nice']}/{prof['xray_nice']}){RESET}",
    ))
    print(box_cols(
        f"  {SLATE}TCP/Qdisc{RESET} {GREEN}{core.get_sysctl_val('net.ipv4.tcp_congestion_control')}{RESET} / {CYAN}{core.get_sysctl_val('net.core.default_qdisc')}{RESET}",
        f"  {SLATE}Buffers  {RESET} {YELLOW}{rmem}{RESET} / {YELLOW}{wmem}{RESET}",
    ))
    print(box_sep(tee_top=True))
    print(box_row(
        f"  {SLATE}TFO:{RESET} {WHITE}{core.get_sysctl_val('net.ipv4.tcp_fastopen')}{RESET}   "
        f"{SLATE}IdleSlowStart:{RESET} {WHITE}{core.get_sysctl_val('net.ipv4.tcp_slow_start_after_idle')}{RESET}   "
        f"{SLATE}Backlog:{RESET} {WHITE}{core.get_sysctl_val('net.core.netdev_max_backlog')}{RESET}"
    ))
    if udp:
        ie, re_ = udp.get("InErrors", "0"), udp.get("RcvbufErrors", "0")
        print(box_row(
            f"  {SLATE}UDP Pkts:{RESET} In={WHITE}{udp.get('InDatagrams', '0')}{RESET}  "
            f"Out={WHITE}{udp.get('OutDatagrams', '0')}{RESET}  "
            f"InErr={GREEN if ie == '0' else RED}{ie}{RESET}  "
            f"BufErr={GREEN if re_ == '0' else RED}{re_}{RESET}"
        ))
    print(box_bottom())


def print_server_info():
    cfg = core.load_config()
    pubkey = core.get_pubkey()
    t_lbl = core.TWEAK_PROFILES.get(cfg.get("tweak_profile", "normal"), core.TWEAK_PROFILES["normal"])["label"]
    print()
    print(box_top("SLOWDNS + V2RAY SERVER INFO  │  BY FORIDUL"))
    print(box_row(f"  {SLATE}OS / Kernel     {RESET} {WHITE}{core.get_os_pretty()}{RESET} {SLATE}({os.uname().machine}){RESET}"))
    print(box_row(f"  {SLATE}Server IP       {RESET} {BOLD}{WHITE}{cfg['server_ip']}{RESET}"))
    print(box_row(f"  {SLATE}NS Domain       {RESET} {BOLD}{CYAN}{cfg['ns_domain']}{RESET}"))
    print(box_row(f"  {SLATE}A / Host Domain {RESET} {WHITE}{cfg['a_domain']}{RESET}"))
    print(box_row(f"  {SLATE}SlowDNS PubKey  {RESET} {DIM}(full 64-char hex below){RESET}"))
    print(box_row(f"  {BOLD}{YELLOW}{pubkey}{RESET}"))
    print(box_sep())
    print(box_row(f"  {SLATE}SlowDNS Listen  {RESET} UDP :{BOLD}{cfg['slowdns_port']}{RESET}  {SLATE}(MTU {cfg['dns_mtu']}, Redirect: {'ON' if cfg.get('udp53_redirect') else 'OFF'}){RESET}"))
    print(box_row(f"  {SLATE}V2Ray Entry     {RESET} {cfg.get('v2ray_bind', '0.0.0.0')}:{BOLD}{cfg['v2ray_port']}{RESET}  {SLATE}(VLESS/VMess TCP & WS, No TLS){RESET}"))
    print(box_row(f"  {SLATE}Internal Ports  {RESET} VLESS-WS:{cfg['vless_ws_port']} │ VMess-WS:{cfg['vmess_ws_port']} │ TCP:{cfg['vmess_tcp_port']} │ API:{cfg['api_port']}"))
    print(box_row(f"  {SLATE}WS Paths        {RESET} VLESS={CYAN}{cfg['vless_ws_path']}{RESET}   VMess={CYAN}{cfg['vmess_ws_path']}{RESET}"))
    print(box_row(f"  {SLATE}Boost / Reboot  {RESET} {MAGENTA}{t_lbl}{RESET}   {SLATE}│{RESET}   Auto-Reboot: {format_autoreboot_summary(cfg)}"))
    print(box_sep())
    dots = "   ".join([
        status_dot(core.is_service_active("xray"), "Xray"),
        status_dot(core.is_service_active("dnstt-server"), "SlowDNS"),
        status_dot(core.is_ufw_active(), "UFW"),
        status_dot(core.is_service_active("fail2ban"), "Fail2Ban"),
    ])
    print(box_row(f"  {SLATE}Services        {RESET} {dots}"))
    print(box_row(f"  {SLATE}Resources       {RESET} {core.get_mem_summary()}"))
    print(box_bottom())


def print_live_traffic():
    cfg = core.load_config()
    users = core.load_users()
    live = core.query_xray_user_stats(cfg, reset=False)
    online = core.query_xray_online_users(cfg)
    print()
    print(box_top("LIVE TRAFFIC & ONLINE USERS"))
    print(box_row(f"  {BOLD}{SLATE}{'USER':<12} {'STATUS':<10} {'UP':<10} {'DOWN':<10} {'TOTAL':<11} {'QUOTA':<10} {'IP'}{RESET}"))
    print(box_sep())
    grand = 0
    for u in users:
        uname = u["username"]
        st = live.get(uname, {"up": 0, "down": 0, "total": 0})
        on = online.get(uname, {"count": 0, "ips": []})
        total = int(u.get("used_bytes", 0) or 0) + st["total"]
        grand += total
        on_txt = f"{GREEN}● ON ({on['count']}){RESET}" if on["count"] > 0 else f"{SLATE}○ off{RESET}"
        ip_txt = on["ips"][0] if on["ips"] else "-"
        print(box_row(
            f"  {WHITE}{uname:<12}{RESET} {pad_ansi(on_txt, 10)} "
            f"{CYAN}{core.format_bytes(st['up']):<10}{RESET} {BLUE}{core.format_bytes(st['down']):<10}{RESET} "
            f"{BOLD}{WHITE}{core.format_bytes(total):<11}{RESET} {YELLOW}{core.format_quota(u.get('quota_gb', 0)):<10}{RESET} {SLATE}{ip_txt}{RESET}"
        ))
    print(box_sep())
    print(box_row(f"  {SLATE}Total Combined Traffic:{RESET} {BOLD}{GREEN}{core.format_bytes(grand)}{RESET}"))
    print(box_bottom())
