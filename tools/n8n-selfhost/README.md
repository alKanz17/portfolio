# n8n self-hosted (no Docker)

How I run [n8n](https://n8n.io) on a small 2 vCPU / 4 GB RAM VPS without Docker (Docker's WSL/virtualisation overhead is too heavy for that box).

| File | Purpose |
|---|---|
| `install-n8n.sh` | Downloads the latest **Node 22 LTS** into `~/.hermes/tools`, installs `n8n` globally with npm, prints the installed version |
| `n8n.service` | systemd unit: runs `n8n start` as a service with `Restart=always`, timezone `Asia/Jakarta`, diagnostics off, data in `~/.n8n` |

Typical result on that VPS: install ~4 minutes, service idles at a few hundred MB RAM.

Access from outside is only through a private **Tailscale** network (or `tailscale serve`), never exposed directly to the internet. Replace the placeholder IP in `N8N_HOST` before use, or bind `127.0.0.1` and put a reverse proxy in front.
