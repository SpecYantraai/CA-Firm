#!/usr/bin/env python3
"""Local-only dummy server for editor callback safety tests."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import time

MAX = 1024 * 1024 * 2

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/valid/document':
            body = b'SYNTHETIC-DOC-CONTENT\n'
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path == '/redirect-foreign':
            self.send_response(302); self.send_header('Location', 'http://127.0.0.1:18081/foreign/document'); self.end_headers(); return
        if self.path == '/oversized':
            body = b'X' * (MAX + 1)
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
        if self.path == '/slow':
            self.send_response(200); self.send_header('Content-Type', 'application/octet-stream'); self.end_headers();
            for _ in range(5):
                self.wfile.write(b'chunk\n'); self.wfile.flush(); time.sleep(15)
            return
        if self.path == '/private-ip-simulated':
            body = b'LOCALHOST-SIMULATION-ONLY\n'
            self.send_response(200); self.send_header('Content-Type', 'text/plain'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
        self.send_response(404); self.end_headers()

if __name__ == '__main__':
    HTTPServer(('127.0.0.1', 18080), H).serve_forever()
