#!/bin/bash
# Pasang n8n di VPS (Node 22 portable + npm -g), lalu systemd service + tailscale serve
set -e
LOG=/root/n8n-install.log
exec > >(tee -a "$LOG") 2>&1
echo "=== mulai $(date -u +%H:%M:%S) ==="

TOOLS=/root/.hermes/tools
cd "$TOOLS"
if [ ! -d node-v22.20.0-linux-x64 ]; then
  V=$(curl -s -m 20 https://nodejs.org/dist/index.json | python3 -c "import json,sys; d=json.load(sys.stdin); print(next(x['version'] for x in d if x['version'].startswith('v22.')))")
  echo "node terbaru 22: $V"
  curl -fsSL -o node22.tar.xz "https://nodejs.org/dist/$V/node-$V-linux-x64.tar.xz"
  tar -xf node22.tar.xz && rm -f node22.tar.xz
  ls -d node-v22*
fi

export PATH="$(ls -d $TOOLS/node-v22*-linux-x64 | head -1)/bin:$PATH"
node -v; npm -v

echo "=== npm i -g n8n ==="
npm i -g n8n --no-fund --no-audit
N8N_BIN="$(ls -d $TOOLS/node-v22*-linux-x64 | head -1)/bin/n8n"
ls -l "$N8N_BIN"
"$N8N_BIN" --version
echo "=== n8n terpasang: $("$N8N_BIN" --version) ==="
echo "=== selesai $(date -u +%H:%M:%S) ==="
