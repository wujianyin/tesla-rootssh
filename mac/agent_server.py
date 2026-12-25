# -*- coding: utf-8 -*-
import os, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / 'agent_srv.log'
JOB = ROOT / 'job.txt'
RESD = ROOT / 'remote'
RESD.mkdir(parents=True, exist_ok=True)
if not JOB.exists():
    JOB.write_text('', encoding='utf-8')

def log(msg):
    with LOG.open('a', encoding='utf-8') as f:
        f.write(f"{datetime.now().strftime('%H:%M:%S')} {msg}\n")

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def _send(self, code, body=b'', ctype='text/plain'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path.startswith('/a.sh'):
            b = (ROOT / 'a.sh').read_bytes()
            self._send(200, b)
            log(f'GET /a.sh -> {len(b)}B')
        elif self.path.startswith('/fixip.sh'):
            b = (ROOT / 'fixip.sh').read_bytes()
            self._send(200, b)
            log(f'GET /fixip.sh -> {len(b)}B')
        elif self.path.startswith('/fixip_qemu.sh'):
            target = ROOT / 'fixip_qemu.sh'
            if not target.exists():
                target = ROOT / 'fixip.sh'
            b = target.read_bytes()
            self._send(200, b)
            log(f'GET /fixip_qemu.sh -> {len(b)}B')
        elif self.path.startswith('/callback'):
            log(f'CALLBACK: {self.path}')
            self._send(200, b'ok')
        else:
            self._send(404)
    def do_POST(self):
        n = int(self.headers.get('Content-Length', '0') or 0)
        data = self.rfile.read(n) if n else b''
        if self.path.startswith('/poll'):
            j = ''
            try:
                if JOB.exists():
                    j = JOB.read_text(encoding='utf-8').strip()
                    if j:
                        JOB.write_text('', encoding='utf-8')
                        log('POLL -> JOB: ' + j)
            except Exception as e:
                log('ERR job ' + str(e))
            self._send(200, j.encode('utf-8'))
        elif self.path.startswith('/res'):
            f = RESD / f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}_res.txt"
            f.write_bytes(data)
            log(f'POST /res -> {len(data)}B saved={f}')
            self._send(200, b'ok')
        else:
            self._send(404)
    def log_message(self, fmt, *args):
        pass

if __name__ == '__main__':
    log('READY port=8000')
    ThreadingHTTPServer(('0.0.0.0', 8000), H).serve_forever()