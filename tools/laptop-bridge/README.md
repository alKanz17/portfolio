# laptop-bridge

Control a Windows laptop from a Linux server over a private **Tailscale** network — no public ports, no third-party service.

How it works:

1. `hub.py` runs on the Linux server (systemd service), binds **only** to the server's Tailscale IP, and authenticates every call with a token read from `~/.hermes/secrets/laptop_token.txt`.
2. A PowerShell agent on the laptop polls the hub, runs the command, and posts the output back (long-poll, so it works without opening any inbound port on Windows).
3. `lc.py` is the CLI: `python3 lc.py status | run "<powershell>" | shot | get <file> | push <file>`.

Endpoints: `GET /status`, `GET /laptop.ps1`, `GET /i.ps1` (agent installer), `POST /cmd`, `POST /agent/poll`, `POST /agent/result`, `GET|POST /file`.

Only Python standard library is required on the server. See the header comment in each file for usage.

## Why I built it

I wanted to run maintenance tasks (disk/RAM checks, installs, screenshots) on my low-spec laptop from a phone or terminal without leaving RDP open to the internet. Tailscale gives a private encrypted path; the hub + agent give a tiny, auditable control channel.
