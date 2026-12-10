"""Page on the Mac for the led-camera-bench firmware: buttons for each LED strip and the camera.

Run with a Python that has pyserial (PlatformIO's has it):
    ~/.local/share/uv/tools/platformio/bin/python bench.py [--port /dev/cu.usbmodem1101] [--http 8780]
then open http://127.0.0.1:8780/. Photos are also saved in photos/ next to this file.
"""

import argparse
import glob
import json
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import serial

HERE = Path(__file__).resolve().parent
PAGE = """<!doctype html><meta charset="utf-8"><title>LED + camera bench</title>
<style>
body{font:15px -apple-system,sans-serif;margin:20px;max-width:900px}
.row{display:flex;gap:10px;align-items:center;margin:10px 0;flex-wrap:wrap}
button{font:inherit;padding:8px 16px;border-radius:8px;border:1px solid #999;background:#f4f4f4;cursor:pointer}
button.on{background:#ffe680;border-color:#b8960c}
button:disabled{opacity:.5}
#status{color:#555;font-family:ui-monospace,monospace;font-size:13px}
img{max-width:100%;border:1px solid #ccc;border-radius:6px;margin-top:10px}
</style>
<h2>LED + camera bench</h2>
<div class="row"><b style="width:110px">Left strip</b>
  <button id="L1" onclick="cmd('L1')">On</button><button id="L0" onclick="cmd('L0')">Off</button></div>
<div class="row"><b style="width:110px">Right strip</b>
  <button id="R1" onclick="cmd('R1')">On</button><button id="R0" onclick="cmd('R0')">Off</button></div>
<div class="row"><b style="width:110px">Brightness</b>
  <input id="b" type="range" min="0" max="255" value="128" onchange="cmd('B'+this.value)"><span id="bv">128</span></div>
<div class="row"><button id="shot" onclick="photo()">Take photo</button><span id="pinfo"></span></div>
<div id="status">connecting…</div>
<img id="img" alt="">
<script>
function show(s){
  document.getElementById('status').textContent=s.line||s.error||'';
  if(s.left!==undefined){
    document.getElementById('L1').classList.toggle('on',s.left);
    document.getElementById('R1').classList.toggle('on',s.right);
    document.getElementById('b').value=s.bright;document.getElementById('bv').textContent=s.bright;
  }
}
async function cmd(c){show(await (await fetch('/cmd?c='+c,{method:'POST'})).json())}
async function photo(){
  const b=document.getElementById('shot');b.disabled=true;document.getElementById('pinfo').textContent='taking…';
  const t=Date.now();const r=await fetch('/photo',{method:'POST'});
  if(r.ok){const blob=await r.blob();document.getElementById('img').src=URL.createObjectURL(blob);
    document.getElementById('pinfo').textContent=`${Math.round(blob.size/1000)} kB in ${((Date.now()-t)/1000).toFixed(1)} s, saved as ${r.headers.get('X-Saved')}`}
  else{document.getElementById('pinfo').textContent='failed: '+(await r.text())}
  b.disabled=false;
}
cmd('S');
</script>"""


class Board:
    def __init__(self, port: str):
        self.lock = threading.Lock()
        self.ser = serial.Serial()
        self.ser.port, self.ser.baudrate, self.ser.timeout = port, 115200, 10
        self.ser.dtr = self.ser.rts = False  # don't reset the board on open
        self.ser.open()
        time.sleep(0.3)
        self.ser.reset_input_buffer()

    def _line(self) -> str:
        raw = self.ser.readline()
        if not raw:
            raise TimeoutError("no answer from the board")
        return raw.decode(errors="replace").strip()

    def _until_ok(self) -> str:
        while True:
            line = self._line()
            if line.startswith(("OK", "ERR")):
                return line

    def command(self, c: str) -> dict:
        with self.lock:
            self.ser.reset_input_buffer()
            self.ser.write((c + "\n").encode())
            line = self._until_ok()
        out: dict = {"line": line}
        if line.startswith("OK"):
            kv = dict(p.split("=", 1) for p in line.split()[1:] if "=" in p)
            out.update(left=kv.get("left") == "1", right=kv.get("right") == "1", bright=int(kv.get("bright", 0)))
        return out

    def photo(self) -> bytes:
        with self.lock:
            self.ser.reset_input_buffer()
            self.ser.write(b"P\n")
            while True:
                line = self._line()
                if line.startswith("ERR"):
                    raise RuntimeError(line)
                if line.startswith("JPEG "):
                    break
            n = int(line.split()[1])
            data = self.ser.read(n)
            if len(data) != n:
                raise TimeoutError(f"got {len(data)} of {n} bytes")
            self._until_ok()
        return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", help="serial port (default: the first /dev/cu.usbmodem*)")
    ap.add_argument("--http", type=int, default=8780)
    a = ap.parse_args()
    port = a.port or next(iter(sorted(glob.glob("/dev/cu.usbmodem*"))), None)
    if not port:
        raise SystemExit("no /dev/cu.usbmodem* port: plug the board in by its USB port (not the UART one)")
    board = Board(port)
    photos = HERE / "photos"

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")

        def do_POST(self) -> None:
            try:
                if self.path.startswith("/cmd?c="):
                    c = self.path.split("=", 1)[1][:8]
                    self._send(200, json.dumps(board.command(c)).encode(), "application/json")
                elif self.path == "/photo":
                    jpg = board.photo()
                    photos.mkdir(exist_ok=True)
                    name = datetime.now().strftime("%Y%m%d-%H%M%S") + ".jpg"
                    (photos / name).write_bytes(jpg)
                    self._send(200, jpg, "image/jpeg", {"X-Saved": f"photos/{name}"})
                else:
                    self._send(404, b"not found", "text/plain")
            except Exception as e:  # report the board's error on the page
                if self.path == "/photo":
                    self._send(500, str(e).encode(), "text/plain")
                else:
                    self._send(200, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")

        def log_message(self, fmt, *args) -> None:
            pass

    print(f"board on {port}; open http://127.0.0.1:{a.http}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.http), Handler).serve_forever()


if __name__ == "__main__":
    main()
