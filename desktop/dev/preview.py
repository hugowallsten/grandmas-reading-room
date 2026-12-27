"""Visa renderern i en vanlig webbläsare, utan Electron och utan Python-motorn.

    python desktop/dev/preview.py            # http://127.0.0.1:8765/
    python desktop/dev/preview.py --port 9000

Sidan är desktop/renderer/index.html med dev/mock-api.js inlagd före app.js.
Lägen: /?scenario=empty, /?scenario=offline, /?scenario=errors.
Språk: /?lang=en eller /?lang=sv. Utan det gäller valet i inställningarna, annars webbläsarens språk.
"""

from __future__ import annotations

import argparse
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DEV = Path(__file__).resolve().parent
RENDERER = DEV.parent / "renderer"
MOCK_TAG = '<script src="/dev/mock-api.js"></script>\n  <script src="app.js"></script>'


def page() -> bytes:
    html = (RENDERER / "index.html").read_text(encoding="utf-8")
    if '<script src="app.js"></script>' not in html:
        raise SystemExit("index.html laddar inte app.js på det väntade sättet.")
    return html.replace('<script src="app.js"></script>', MOCK_TAG).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(page(), "text/html; charset=utf-8")
            return
        if path == "/dev/mock-api.js":
            self._send((DEV / "mock-api.js").read_bytes(), "text/javascript; charset=utf-8")
            return
        target = (RENDERER / path.lstrip("/")).resolve()
        if RENDERER.resolve() not in target.parents or not target.is_file():
            self.send_error(404)
            return
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix == ".js":
            mime = "text/javascript; charset=utf-8"
        self._send(target.read_bytes(), mime)

    def _send(self, data: bytes, mime: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def start(port: int = 0) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    httpd = start(args.port)
    print(f"http://127.0.0.1:{httpd.server_address[1]}/")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
