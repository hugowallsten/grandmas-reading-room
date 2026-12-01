"""Högläsaren på telefonen. Samma böcker, öppnas i Chrome via en QR-kod."""

from __future__ import annotations

import json
import mimetypes
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from skald.errors import SkaldError
from skald.library import get_book, get_original, import_sample, import_text, list_books, prepare_chapter
from skald.paths import home
from skald.settings import load

RENDERER = Path(__file__).resolve().parents[2] / "desktop" / "renderer"
PORT_FIRST = 8734
PORT_LAST = 8744

_STATIC = {
    "/": "index.html",
    "/index.html": "index.html",
    "/app.js": "app.js",
    "/styles.css": "styles.css",
    "/manifest.webmanifest": "manifest.webmanifest",
    "/sw.js": "sw.js",
    "/icon.png": "icon.png",
}


def lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 9))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def qr_svg(text: str) -> str:
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(text, error="m").svg_inline(scale=4, border=2, svgclass="qr")


def media_file(rel: str) -> Path | None:
    """Bara omslag och bilder under Skalds hem. Inget annat lämnar datorn."""
    cleaned = unquote(rel or "").replace("\\", "/").lstrip("/")
    if cleaned.startswith("covers/"):
        root = home() / "covers"
    elif cleaned.startswith("images/"):
        root = home() / "images"
    else:
        return None
    target = (home() / cleaned).resolve()
    base = root.resolve()
    if base != target and base not in target.parents:
        return None
    if not target.is_file():
        return None
    return target


class PhoneHandler(BaseHTTPRequestHandler):
    server_version = "Hoglasaren"

    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/media/"):
            self._media(path[len("/media/"):])
            return
        if path.startswith("/api/"):
            self._api_get(path[len("/api/"):], parse_qs(parsed.query))
            return
        name = _STATIC.get(path)
        if not name:
            self._json({"ok": False, "error": "Sidan finns inte."}, 404)
            return
        file = RENDERER / name
        if not file.is_file():
            self._json({"ok": False, "error": "Filen saknas i appen."}, 404)
            return
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if name.endswith(".webmanifest"):
            mime = "application/manifest+json"
        if name.endswith(".js"):
            mime = "text/javascript; charset=utf-8"
        if name.endswith(".css"):
            mime = "text/css; charset=utf-8"
        data = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        if length < 0 or length > 2_000_000:
            self._json({"ok": False, "error": "Texten är för stor."}, 413)
            return
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        try:
            payload = json.loads(raw or "{}")
        except json.JSONDecodeError:
            self._json({"ok": False, "error": "Texten måste vara JSON."}, 400)
            return
        if not isinstance(payload, dict):
            self._json({"ok": False, "error": "Texten måste vara JSON."}, 400)
            return
        path = parsed.path
        try:
            if path == "/api/import-text":
                result = import_text(str(payload.get("title") or ""), str(payload.get("text") or ""))
            elif path == "/api/sample":
                result = import_sample()
            elif path == "/api/explain":
                from skald.glance import explain_image

                result = explain_image(
                    str(payload.get("book_id") or ""),
                    payload.get("chapter") or 1,
                    str(payload.get("path") or ""),
                )
            elif path == "/api/mark":
                from skald.marks import add_mark

                result = add_mark(
                    str(payload.get("book_id") or ""),
                    payload.get("chapter") or 1,
                    str(payload.get("kind") or ""),
                    str(payload.get("quote") or ""),
                    str(payload.get("comment") or ""),
                )
            elif path == "/api/selection":
                from skald.marks import selection_ai

                result = selection_ai(
                    str(payload.get("book_id") or ""),
                    payload.get("chapter") or 1,
                    str(payload.get("quote") or ""),
                    str(payload.get("task") or "rewrite"),
                    str(payload.get("prompt") or ""),
                )
            elif path == "/api/ask":
                from skald.glance import ask_section

                result = ask_section(
                    str(payload.get("book_id") or ""),
                    payload.get("chapter") or 1,
                    str(payload.get("text") or ""),
                    str(payload.get("kind") or "question"),
                    str(payload.get("question") or ""),
                )
            elif path == "/api/settings":
                from skald.settings import save

                allowed = {
                    "use_ai", "ollama_base", "ollama_model", "mind", "mind_model",
                    "mind_base", "narrator_voice", "voice_pool", "improvise", "rewrite",
                }
                result = {"ok": True, "settings": save({key: payload[key] for key in payload if key in allowed})}
            else:
                self._json({"ok": False, "error": "Det görs på datorn."}, 404)
                return
        except SkaldError as exc:
            self._json({"ok": False, "error": str(exc)}, 400)
            return
        self._json(result)

    def _api_get(self, name: str, query: dict) -> None:
        try:
            if name == "status":
                result = {"ok": True, "name": "Högläsaren", "phone": True}
            elif name == "books":
                result = list_books()
            elif name == "book":
                result = get_book(_one(query, "id"))
            elif name == "prepare":
                result = prepare_chapter(_one(query, "id"), _one(query, "chapter"))
            elif name == "original":
                result = get_original(_one(query, "id"), _one(query, "chapter"))
            elif name == "marks":
                from skald.marks import list_marks

                result = list_marks(_one(query, "id"), _one(query, "chapter"))
            elif name == "artifacts":
                from skald.glance import list_artifacts

                result = list_artifacts(_one(query, "id"), _one(query, "chapter"))
            elif name == "settings":
                settings = load()
                result = {
                    "ok": True,
                    "settings": {
                        "use_ai": settings.get("use_ai"),
                        "ollama_base": settings.get("ollama_base"),
                        "ollama_model": settings.get("ollama_model"),
                        "mind": settings.get("mind"),
                        "mind_model": settings.get("mind_model"),
                        "mind_base": settings.get("mind_base"),
                        "mind_key": settings.get("mind_key"),
                        "narrator_voice": settings.get("narrator_voice"),
                        "voice_pool": settings.get("voice_pool"),
                        "improvise": settings.get("improvise"),
                    },
                }
            elif name == "link":
                host = self.headers.get("Host") or f"{lan_ip()}:{self.server.server_address[1]}"
                url = f"http://{host}/"
                result = {"ok": True, "url": url, "svg": qr_svg(url)}
            else:
                self._json({"ok": False, "error": "Sidan finns inte."}, 404)
                return
        except SkaldError as exc:
            self._json({"ok": False, "error": str(exc)}, 400)
            return
        self._json(result)

    def _media(self, rel: str) -> None:
        file = media_file(rel)
        if file is None:
            self._json({"ok": False, "error": "Bilden finns inte."}, 404)
            return
        mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        data = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)


def _one(query: dict, key: str) -> str:
    values = query.get(key) or [""]
    return str(values[0] if values else "")


def serve(port: int | None = None) -> ThreadingHTTPServer:
    last = None
    ports = [port] if port else range(PORT_FIRST, PORT_LAST + 1)
    for candidate in ports:
        try:
            httpd = ThreadingHTTPServer(("0.0.0.0", int(candidate)), PhoneHandler)
        except OSError as exc:
            last = exc
            continue
        httpd.daemon_threads = True
        return httpd
    raise SkaldError(f"Telefonporten är upptagen. {last}")


def announce(httpd: ThreadingHTTPServer) -> dict:
    port = int(httpd.server_address[1])
    url = f"http://{lan_ip()}:{port}/"
    return {"ok": True, "url": url, "port": port, "svg": qr_svg(url)}


def main() -> int:
    httpd = serve()
    print(json.dumps(announce(httpd), ensure_ascii=False), flush=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        thread.join()
    except KeyboardInterrupt:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
