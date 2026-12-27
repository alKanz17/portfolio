#!/usr/bin/env python3
"""Hub laptop-bridge: perantara VPS <-> laptop Windows lewat tailnet.
Bind hanya ke IP tailscale. Token dari ~/.hermes/secrets/laptop_token.txt.
Endpoint (semua butuh ?t=TOKEN):
  GET  /laptop.ps1         -> script agent (placeholder dirender)
  GET  /status             -> {agent_online, queue, last_seen}
  POST /cmd  {cmd, wait}   -> antri perintah, tunggu hasil
  POST /agent/poll         -> agent ambil perintah (long-poll 25s)
  POST /agent/result {id, out} -> agent kirim hasil
  POST /file?name=X        -> upload file ke out/files/
  GET  /file?name=X        -> download file dari out/files/
"""
import json, os, queue, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = open(os.path.expanduser('~/.hermes/secrets/laptop_token.txt')).read().strip()
HOST = os.environ.get('HUB_HOST', 'YOUR_TAILNET_IP')
PORT = int(os.environ.get('HUB_PORT', '8780'))
BASE = os.path.expanduser('~/laptop-bridge')
OUT = os.path.join(BASE, 'out', 'files')
os.makedirs(OUT, exist_ok=True)

lock = threading.Lock()
pending = queue.Queue()          # perintah menunggu agent
results = {}                     # id -> (event, out)
last_seen = [0.0]
cmd_id = [0]

AGENT_PS1 = r'''$ErrorActionPreference = 'Continue'
$U = '__URL__'; $T = '__TOKEN__'
while ($true) {
  try {
    $r = Invoke-RestMethod -Uri "$U/agent/poll?t=$T" -Method Post -TimeoutSec 40 -Body '' -ContentType 'application/json'
  } catch { Start-Sleep -Seconds 3; continue }
  if (-not $r -or -not $r.id) { continue }
  $out = ''
  try {
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($r.cmd))
    $p = New-Object System.Diagnostics.Process
    $p.StartInfo.FileName = 'powershell.exe'
    $p.StartInfo.Arguments = "-NoProfile -NonInteractive -EncodedCommand $enc"
    $p.StartInfo.RedirectStandardOutput = $true
    $p.StartInfo.RedirectStandardError = $true
    $p.StartInfo.UseShellExecute = $false
    $p.StartInfo.CreateNoWindow = $true
    [void]$p.Start()
    $out = $p.StandardOutput.ReadToEnd() + $p.StandardError.ReadToEnd()
    $p.WaitForExit(55000) | Out-Null
  } catch { $out = "ERR: $($_.Exception.Message)" }
  $body = @{ id = $r.id; out = $out } | ConvertTo-Json -Depth 4 -Compress
  try { Invoke-RestMethod -Uri "$U/agent/result?t=$T" -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 30 | Out-Null } catch { }
}
'''

def render_agent():
    return AGENT_PS1.replace('__URL__', f'http://{HOST}:{PORT}').replace('__TOKEN__', TOKEN)

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *a): pass

    def _auth(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if (q.get('t') or [''])[0] != TOKEN:
            self.send_error(403, 'bad token'); return None
        return q

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == '/i.ps1':                      # installer agent (tanpa token; hub bind tailnet saja)
            b = render_agent().encode()
            self.send_response(200); self.send_header('Content-Type', 'text/plain'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            return
        q = self._auth()
        if q is None: return
        if p == '/laptop.ps1':
            b = render_agent().encode()
            self.send_response(200); self.send_header('Content-Type', 'text/plain'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        elif p == '/status':
            with lock:
                online = (time.time() - last_seen[0]) < 40
                self._json({'agent_online': online, 'queue': pending.qsize(), 'last_seen': round(time.time() - last_seen[0], 1)})
        elif p == '/file':
            name = os.path.basename((q.get('name') or [''])[0])
            fp = os.path.join(OUT, name)
            if name and os.path.exists(fp):
                b = open(fp, 'rb').read()
                self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        q = self._auth()
        if q is None: return
        p = urllib.parse.urlparse(self.path).path
        raw = self._body()
        if p == '/agent/poll':
            with lock: last_seen[0] = time.time()
            try:
                item = pending.get(timeout=25)
            except queue.Empty:
                return self._json({'id': None})
            with lock: last_seen[0] = time.time()
            return self._json({'id': item['id'], 'cmd': item['cmd']})
        if p == '/agent/result':
            try:
                d = json.loads(raw or b'{}')
            except Exception:
                return self._json({'ok': False})
            with lock: last_seen[0] = time.time()
            ev = results.get(d.get('id'))
            if ev:
                ev[1]['out'] = d.get('out', '')
                ev[0].set()
            return self._json({'ok': True})
        if p == '/cmd':
            try:
                d = json.loads(raw or b'{}')
            except Exception:
                return self._json({'ok': False, 'out': 'bad json'}, 400)
            wait = float(d.get('wait', 60))
            with lock:
                cmd_id[0] += 1
                i = f'c{int(time.time())}-{cmd_id[0]}'
                ev = [threading.Event(), {'out': ''}]
                results[i] = ev
            pending.put({'id': i, 'cmd': d.get('cmd', '')})
            got = ev[0].wait(wait)
            with lock: results.pop(i, None)
            return self._json({'ok': got, 'out': ev[1]['out'] if got else 'TIMEOUT (agent tidak ambil perintah)'})
        if p == '/file':
            name = os.path.basename((q.get('name') or [''])[0])
            if not name:
                return self._json({'ok': False}, 400)
            open(os.path.join(OUT, name), 'wb').write(raw)
            return self._json({'ok': True, 'path': os.path.join(OUT, name)})
        self.send_error(404)

if __name__ == '__main__':
    print(f'hub jalan di http://{HOST}:{PORT}')
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()
