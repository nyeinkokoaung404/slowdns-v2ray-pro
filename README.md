# SlowDNS + V2Ray Pro Manager

> **Plain-source version of [foridul422/slowdns-v2ray-pro](https://github.com/foridul422/slowdns-v2ray-pro)** — the original project ships obfuscated/encrypted sources; this repo contains the same method with readable, plain-text sources. All credit for the original work goes to Foridul. The original repo carries no license file.
>
> **✦ Script by Foridul ✦** — All-in-One SlowDNS (`dnstt`) + V2Ray (`Xray-core`) Terminal Manager & Universal Ubuntu / Debian Installer.
>
> **Telegram Channel:** [https://t.me/internetfor_al](https://t.me/internetfor_al)

## One-Line Install

Run as `root` on any fresh **Ubuntu (20.04 / 22.04 / 24.04 / 25.x+)** or **Debian (10 / 11 / 12 / 13+)** VPS (`amd64` & `arm64`):

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/nyeinkokoaung404/slowdns-v2ray-pro/main/install-slowdns-v2ray.sh)
```

Open the interactive dashboard anytime:

```bash
menu
```

## Key Features

- **User Management & Quotas:** Create, list, renew, enable/disable, edit protocol (`VLESS` / `VMess` / `Both`), set GB quotas, reset traffic, regenerate UUID, QR codes, and auto-disable expired or over-quota users.
- **Live Traffic & Online Users:** Real-time per-user traffic & online session tracking via Xray `StatsService` API (`127.0.0.1:10085`), persisted every 5 minutes with cross-process `fcntl` file locking.
- **Port Manager:** View and change SlowDNS UDP port, V2Ray main TCP port, internal fallback ports (`10001–10003`), and Stats API port (`10085`) with live conflict guards, SSH port protection, auto-rollback, UDP 53 `iptables` NAT redirect toggle, SlowDNS-only (`127.0.0.1`) bind toggle, and automatic UFW rule sync.
- **SlowDNS Performance Boost (3 Profiles):** One-click switch between **Normal** (`MTU 1100`, 16MB buffers), **Fast** (`MTU 1200`, 25MB buffers, `Nice -5`), and **Super Fast** (`MTU 1232`, 32MB buffers, `Nice -10`), plus live UDP kernel drop counters and RAM cache flush.
- **Auto Reboot System:** Daily, even-interval (`1/2/3/4/6/8/12/24h`), or weekly schedule; Full VPS reboot or Soft Service restart; server timezone switcher; flushes Xray stats safely before rebooting.
- **Security & Cross-OS Hardening:**
  - SHA2-256 verified Xray-core download (`.dgst`) & official upstream `dnstt-server` built with SHA256-verified official Go.
  - Least-privilege `xray` and `dnstt` system users (`CAP_NET_BIND_SERVICE` only).
  - Xray routing blocks BitTorrent and private/cloud-metadata IPs (`169.254.0.0/16`, RFC1918, loopback).
  - Auto-frees Ubuntu `systemd-resolved` UDP 53 stub, configures UFW (detecting real SSH ports including Ubuntu `ssh.socket`), Fail2Ban (`ssh.service` + `sshd.service`), and 1GB Swap.
- **Backup & Restore:** Validated `.tar.gz` archives (`chmod 600`) with JSON + `xray -test` pre-checks and automatic rollback.

## CLI Shortcuts

```bash
menu --info
menu --ports
menu --traffic
menu --tweak normal|fast|superfast [--keep-mtu]
menu --set-port v2ray=8080
menu --v2ray-bind 127.0.0.1
menu --auto-reboot daily:04:00 [--soft-reboot]
menu --create user1 --protocol both --days 30 --quota-gb 50
menu --backup
menu --restore /root/backups/<file>.tar.gz
```

## DNS Prerequisites

Configure two DNS records at your domain provider (DNS-only / grey cloud on Cloudflare):

1. **A Record:** `slowdns.yourdomain.com` → `<Your VPS IP>`
2. **NS Record:** `ns.yourdomain.com` → `slowdns.yourdomain.com`

## Uninstall / Reset VPS

Remove everything cleanly (services, binaries, users, configs, cron jobs, sysctl tweaks, and firewall rules — while preserving SSH access):

- From interactive dashboard: run `menu` → select **`15` (Uninstall)** and type `UNINSTALL`.
- Via CLI:
```bash
menu --uninstall
# Or non-interactive full purge:
menu --uninstall --yes --purge-backups --remove-swap
```
- Or standalone one-liner:
```bash
bash <(curl -fsSL https://raw.githubusercontent.com/nyeinkokoaung404/slowdns-v2ray-pro/main/uninstall-slowdns-v2ray.sh)
```
