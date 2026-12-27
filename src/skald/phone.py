"""Läsesalen som webbsida, bara på den egna datorn. Servern öppnas aldrig mot nätverket."""

from __future__ import annotations

import html
import json
import mimetypes
import re
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from skald.errors import SkaldError
from skald import i18n
from skald.i18n import t
from skald.library import get_book, get_original, import_sample, import_text, list_books, prepare_chapter
from skald.paths import home
from skald.settings import load

RENDERER = Path(__file__).resolve().parents[2] / "desktop" / "renderer"
# Fast värde med flit. Ingen inställning och inget argument kan öppna servern mot nätet.
HOST = "127.0.0.1"
PORT_FIRST = 8734
PORT_LAST = 8744

_STATIC = {
    "/": "index.html",
    "/index.html": "index.html",
    "/i18n.js": "i18n.js",
    "/mormor.js": "mormor.js",
    "/app.js": "app.js",
    "/styles.css": "styles.css",
    "/manifest.webmanifest": "manifest.webmanifest",
    "/sw.js": "sw.js",
    "/icon.png": "icon.png",
    "/room.svg": "room.svg",
}


def phone_key() -> str:
    """Koden som står i QR-länken. Utan den lämnas inga böcker ut till nätet."""
    path = home() / "phone.key"
    try:
        saved = path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        saved = ""
    if re.fullmatch(r"[A-Za-z0-9_\-]{20,64}", saved):
        return saved
    made = secrets.token_urlsafe(18)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(made + "\n", encoding="ascii")
    return made


def _same(a: str, b: str) -> bool:
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def qr_svg(text: str) -> str:
    try:
        import segno
    except ImportError:
        return ""
    # omitsize ger en viewBox i stället för fasta mått, så koden fyller sin ruta på kortet.
    return segno.make(text, error="m").svg_inline(scale=4, border=2, svgclass="qr", omitsize=True)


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


def localized_page(page: str, lang: str) -> str:
    """Sidans språk, titel och manifest redan från servern, innan skripten har hunnit köra."""
    name = html.escape(t("app.name", lang), quote=True)
    page = re.sub(r'<html lang="[a-z-]+"', f'<html lang="{lang}"', page, count=1)
    page = re.sub(r"<title>[^<]*</title>", f"<title>{name}</title>", page, count=1)
    page = re.sub(
        r'(<meta name="apple-mobile-web-app-title" content=")[^"]*(")',
        lambda found: f"{found.group(1)}{name}{found.group(2)}",
        page,
        count=1,
    )
    return page.replace('href="manifest.webmanifest"', f'href="manifest.webmanifest?lang={lang}"', 1)


def localized_manifest(raw: str, lang: str, key: str = "") -> str:
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError:
        return raw
    manifest["name"] = t("app.name", lang)
    manifest["short_name"] = t("app.short_name", lang)
    manifest["lang"] = lang
    if key:
        manifest["start_url"] = f"/?k={key}"
    return json.dumps(manifest, ensure_ascii=False, indent=2)


class PhoneHandler(BaseHTTPRequestHandler):
    server_version = "Hoglasaren"

    def log_message(self, fmt: str, *args) -> None:
        return

    def _lang(self, query: dict | None = None) -> str:
        """Språket för det här anropet: det sidan bad om, annars telefonens webbläsare, annars datorns val."""
        asked = i18n.normalize(_one(query or {}, "lang")) or i18n.normalize(self.headers.get("X-Skald-Lang"))
        if asked:
            return asked
        return i18n.from_header(self.headers.get("Accept-Language")) or i18n.current()

    def _allowed(self) -> bool:
        key = phone_key()
        if _same(self.headers.get("X-Skald-Key") or "", key):
            return True
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "skald_key" and _same(value, key):
                return True
        return False

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        i18n.set_request(self._lang(parse_qs(parsed.query)))
        path = parsed.path
        if path.startswith(("/media/", "/api/")) and not self._allowed():
            self._json({"ok": False, "error": t("phone.need_code")}, 403)
            return
        if path.startswith("/media/"):
            self._media(path[len("/media/"):])
            return
        if path.startswith("/api/"):
            self._api_get(path[len("/api/"):], parse_qs(parsed.query))
            return
        name = _STATIC.get(path)
        if not name:
            self._json({"ok": False, "error": t("phone.no_page")}, 404)
            return
        file = RENDERER / name
        if not file.is_file():
            self._json({"ok": False, "error": t("phone.file_missing")}, 404)
            return
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if name.endswith(".webmanifest"):
            mime = "application/manifest+json"
        if name.endswith(".js"):
            mime = "text/javascript; charset=utf-8"
        if name.endswith(".css"):
            mime = "text/css; charset=utf-8"
        data = file.read_bytes()
        asked_key = _one(parse_qs(parsed.query), "k")
        if not (asked_key and _same(asked_key, phone_key())):
            asked_key = ""
        if name == "index.html":
            text = localized_page(data.decode("utf-8"), i18n.current())
            if asked_key:
                text = text.replace(f"manifest.webmanifest?lang={i18n.current()}", f"manifest.webmanifest?lang={i18n.current()}&k={asked_key}", 1)
            data = text.encode("utf-8")
        elif name == "manifest.webmanifest":
            data = localized_manifest(data.decode("utf-8"), i18n.current(), asked_key).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Language", i18n.current())
        self.send_header("Vary", "Accept-Language")
        self.send_header("Cache-Control", "no-cache")
        if asked_key:
            self.send_header("Set-Cookie", f"skald_key={asked_key}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        i18n.set_request(self._lang(parse_qs(parsed.query)))
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._json({"ok": False, "error": t("phone.no_length")}, 400)
            return
        if length < 0 or length > 2_000_000:
            self._json({"ok": False, "error": t("phone.too_big")}, 413)
            return
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        if not self._allowed():
            self._json({"ok": False, "error": t("phone.need_code")}, 403)
            return
        try:
            payload = json.loads(raw or "{}")
        except json.JSONDecodeError:
            self._json({"ok": False, "error": t("phone.text_json")}, 400)
            return
        if not isinstance(payload, dict):
            self._json({"ok": False, "error": t("phone.text_json")}, 400)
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
                    "",
                    payload.get("page") or 0,
                    payload.get("anchor_y") or 0,
                )
            elif path == "/api/delete-mark":
                from skald.marks import delete_mark

                result = delete_mark(str(payload.get("book_id") or ""), str(payload.get("mark_id") or ""))
            elif path == "/api/set-goal":
                from skald.progress import set_goal

                result = set_goal(str(payload.get("book_id") or ""), payload.get("goal"))
            elif path == "/api/finish-loop":
                from skald.progress import finish_loop

                result = finish_loop(str(payload.get("book_id") or ""))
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
                    "use_ai", "narrator_voice", "voice_pool", "improvise", "rewrite", "talk", "lang",
                }
                result = {"ok": True, "settings": save({key: payload[key] for key in payload if key in allowed})}
            else:
                self._json({"ok": False, "error": t("phone.on_computer")}, 404)
                return
        except SkaldError as exc:
            self._json({"ok": False, "error": str(exc)}, 400)
            return
        except Exception as exc:  # telefonen ska få ett svar, inte en bruten anslutning
            self._json({"ok": False, "error": t("phone.failed", detail=exc)}, 500)
            return
        self._json(result)

    def _api_get(self, name: str, query: dict) -> None:
        try:
            if name == "status":
                result = {"ok": True, "name": t("app.name"), "phone": True, "lang": i18n.current()}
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
            elif name == "notes":
                from skald.marks import list_notes

                result = list_notes(_one(query, "id"))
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
                        "rewrite": settings.get("rewrite"),
                        "talk": settings.get("talk"),
                        "lang": settings.get("lang"),
                    },
                }
            elif name == "link":
                host = f"{HOST}:{self.server.server_address[1]}"
                url = f"http://{host}/?k={phone_key()}"
                result = {"ok": True, "url": url, "svg": qr_svg(url)}
            else:
                self._json({"ok": False, "error": t("phone.no_page")}, 404)
                return
        except SkaldError as exc:
            self._json({"ok": False, "error": str(exc)}, 400)
            return
        except Exception as exc:
            self._json({"ok": False, "error": t("phone.failed", detail=exc)}, 500)
            return
        self._json(result)

    def _media(self, rel: str) -> None:
        file = media_file(rel)
        if file is None:
            self._json({"ok": False, "error": t("image.missing")}, 404)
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


class PhoneServer(ThreadingHTTPServer):
    # På Windows låter SO_REUSEADDR två servrar ta samma port, och då svarar fel program.
    allow_reuse_address = sys.platform != "win32"


def serve(port: int | None = None) -> ThreadingHTTPServer:
    last = None
    ports = [port] if port is not None else range(PORT_FIRST, PORT_LAST + 1)
    for candidate in ports:
        try:
            httpd = PhoneServer((HOST, int(candidate)), PhoneHandler)
        except OSError as exc:
            last = exc
            continue
        httpd.daemon_threads = True
        return httpd
    raise SkaldError(t("phone.port_busy", detail=last))


def announce(httpd: ThreadingHTTPServer) -> dict:
    port = int(httpd.server_address[1])
    url = f"http://{HOST}:{port}/?k={phone_key()}"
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
