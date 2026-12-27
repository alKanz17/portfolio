#!/usr/bin/env python3
"""CLI laptop-bridge: kirim perintah PowerShell ke laptop Windows lewat hub tailnet.
  python3 lc.py status
  python3 lc.py run 'Get-PSDrive C' [--wait 60]
  python3 lc.py shot [--wait 60]
  python3 lc.py get 'C:\\Users\\wahid\\file.txt'
  python3 lc.py push /root/lokal.txt 'C:\\Users\\wahid\\tujuan.txt'
"""
import base64, json, os, sys, time, urllib.request, urllib.parse

TOK = open(os.path.expanduser('~/.hermes/secrets/laptop_token.txt')).read().strip()
HUB = os.environ.get('HUB_URL', 'http://YOUR_TAILNET_IP:8780')
OUT = os.path.expanduser('~/laptop-bridge/out/files')
os.makedirs(OUT, exist_ok=True)

def req(path, data=None, method='POST', raw=False, timeout=90):
    url = f'{HUB}{path}{"&" if "?" in path else "?"}t={urllib.parse.quote(TOK)}'
    body = data if raw else (json.dumps(data).encode() if data is not None else b'')
    r = urllib.request.Request(url, data=body if method == 'POST' else None, method=method)
    if data is not None and not raw:
        r.add_header('Content-Type', 'application/json')
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        b = resp.read()
        return b if raw else json.loads(b or b'{}')

def kirim(cmd, wait=60):
    d = req('/cmd', {'cmd': cmd, 'wait': wait}, timeout=wait + 20)
    return d.get('out', '') if d.get('ok') else f'GAGAL: {d.get("out")}'

def main():
    a = sys.argv[1:]
    if not a: print(__doc__); return
    perintah = a[0]
    wait = 60
    if '--wait' in a:
        i = a.index('--wait'); wait = int(a[i + 1]); a = a[:i] + a[i + 2:]
    if perintah == 'status':
        print(json.dumps(req('/status', method='GET'), indent=1))
    elif perintah == 'run':
        print(kirim(a[1], wait))
    elif perintah == 'shot':
        ps = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
              "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds;"
              "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
              "$g=[System.Drawing.Graphics]::FromImage($bmp);"
              "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size);"
              "$ms=New-Object System.IO.MemoryStream;"
              "$bmp.Save($ms,[System.Drawing.Imaging.ImageFormat]::Jpeg);"
              "[Convert]::ToBase64String($ms.ToArray())")
        out = kirim(ps, wait).strip()
        if out.startswith('data:') or len(out) < 100:
            print('gagal ambil screenshot:', out[:200]); return
        p = os.path.join(OUT, time.strftime('shot_%Y%m%d_%H%M%S.jpg'))
        open(p, 'wb').write(base64.b64decode(out))
        print(p)
    elif perintah == 'get':
        src = a[1]
        ps = f"[Convert]::ToBase64String([IO.File]::ReadAllBytes('{src}'))"
        out = kirim(ps, wait).strip()
        try:
            data = base64.b64decode(out)
        except Exception:
            print('gagal baca file:', out[:200]); return
        p = os.path.join(OUT, os.path.basename(src.replace('\\', '/')))
        open(p, 'wb').write(data)
        print(p)
    elif perintah == 'push':
        lokal, tujuan = a[1], a[2]
        name = os.path.basename(tujuan.replace('\\', '/'))
        data = open(lokal, 'rb').read()
        req(f'/file?name={urllib.parse.quote(name)}', data, raw=True, timeout=120)
        url = f'{HUB}/file?name={urllib.parse.quote(name)}&t={urllib.parse.quote(TOK)}'
        print(kirim(f"Invoke-WebRequest -Uri '{url}' -OutFile '{tujuan}' -UseBasicParsing; 'OK ' + (Get-Item '{tujuan}').Length", wait))
    else:
        print(__doc__)

if __name__ == '__main__':
    main()
