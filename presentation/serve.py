"""Tiny no-cache static server for the presentation. Run: python3 serve.py  ->  http://localhost:8640"""

import http.server
import os
import socketserver

PORT = int(os.environ.get("PORT", "8640"))
os.chdir(os.path.dirname(os.path.abspath(__file__)))


class NoCache(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()


socketserver.TCPServer.allow_reuse_address = True
with socketserver.TCPServer(("127.0.0.1", PORT), NoCache) as httpd:
    print(f"Serving on http://localhost:{PORT}")
    httpd.serve_forever()
