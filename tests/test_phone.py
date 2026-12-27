import threading
import urllib.request

from skald.phone import announce, media_file, phone_key, serve


def test_media_stays_inside_covers_and_images(tmp_path, monkeypatch):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    secret = tmp_path / "settings.json"
    secret.write_text("{}", encoding="utf-8")
    cover = tmp_path / "covers" / "bok.svg"
    cover.parent.mkdir()
    cover.write_text("<svg/>", encoding="utf-8")
    assert media_file("covers/bok.svg") == cover.resolve()
    assert media_file("covers/../settings.json") is None
    assert media_file("images/../settings.json") is None
    assert media_file("settings.json") is None


def test_phone_page_opens_on_localhost(lang):
    httpd = serve(0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    name = {"sv": "Mormors Läsesal", "en": "Grandma&#x27;s Reading Room"}[lang]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            page = response.read().decode("utf-8")
        assert response.status == 200
        assert f"<title>{name}</title>" in page
        assert f'<html lang="{lang}"' in page
        assert f"manifest.webmanifest?lang={lang}" in page
        info = announce(httpd)
        assert info["url"].startswith("http://")
        assert info["url"].endswith(f"/?k={phone_key()}")
    finally:
        httpd.shutdown()


def _serve():
    httpd = serve(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _get(url):
    import json

    request = urllib.request.Request(url, headers={"X-Skald-Key": phone_key()})
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def _post(url, payload, headers=None):
    import json
    import urllib.error

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Skald-Key": phone_key(), **(headers or {})},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))


def test_port_zero_asks_the_system_for_a_free_port():
    from skald.phone import PORT_FIRST, PORT_LAST

    first = serve(0)
    second = serve(0)
    try:
        ports = {first.server_address[1], second.server_address[1]}
        assert len(ports) == 2
        assert not ports & set(range(PORT_FIRST, PORT_LAST + 1))
    finally:
        first.server_close()
        second.server_close()


def test_phone_serves_everything_the_page_asks_for():
    """Sidan ska gå att öppna utan nät: inga typsnitt utifrån, och rummet finns hos servern."""
    import re

    from skald.phone import RENDERER

    page = (RENDERER / "index.html").read_text(encoding="utf-8")
    styles = (RENDERER / "styles.css").read_text(encoding="utf-8")
    loaded = re.sub(r"<a [^>]*>", "", page)  # en länk hämtar inget förrän någon trycker på den
    assert not re.search(r"""(?:href|src)=["']https?://""", loaded)
    assert not re.search(r"""url\(["']?https?://""", styles)
    assert "@import" not in styles
    httpd, base = _serve()
    try:
        for name in ("i18n.js", "mormor.js", "app.js", "styles.css", "manifest.webmanifest", "sw.js", "icon.png", "room.svg"):
            with urllib.request.urlopen(f"{base}/{name}", timeout=5) as response:
                assert response.status == 200, name
                assert response.read(), name
    finally:
        httpd.shutdown()


def test_phone_keeps_level_goal_and_notes():
    from skald.library import import_sample

    book_id = import_sample()["book"]["book_id"]
    httpd, base = _serve()
    try:
        status, goal = _post(f"{base}/api/set-goal", {"book_id": book_id, "goal": 2})
        assert status == 200 and goal["goal_loops"] == 2
        status, loop = _post(f"{base}/api/finish-loop", {"book_id": book_id})
        assert status == 200 and loop["level"] == 1 and loop["read"] is False
        status, made = _post(
            f"{base}/api/mark",
            {"book_id": book_id, "chapter": 1, "kind": "note", "quote": "Natten låg tät", "comment": "Fint", "page": 3, "anchor_y": 0.4},
        )
        assert status == 200 and made["ok"]
        status, notes = _get(f"{base}/api/notes?id={book_id}")
        assert [note["comment"] for note in notes["notes"]] == ["Fint"]
        assert notes["notes"][0]["page_number"] == 3
        status, gone = _post(f"{base}/api/delete-mark", {"book_id": book_id, "mark_id": made["mark"]["mark_id"]})
        assert status == 200 and gone["ok"]
        assert _get(f"{base}/api/notes?id={book_id}")[1]["notes"] == []
        status, settings = _get(f"{base}/api/settings")
        assert settings["settings"]["rewrite"] is False
    finally:
        httpd.shutdown()


def test_phone_answers_in_json_when_something_breaks(monkeypatch):
    import skald.phone as phone

    def broken():
        raise RuntimeError("trasig disk")

    monkeypatch.setattr(phone, "import_sample", broken)
    httpd, base = _serve()
    try:
        status, payload = _post(f"{base}/api/sample", {})
        assert status == 500
        assert payload["ok"] is False and "trasig disk" in payload["error"]
        status, payload = _post(f"{base}/api/finish-loop", {"book_id": "saknas"})
        assert status == 400 and payload["ok"] is False
    finally:
        httpd.shutdown()


def test_phone_follows_the_language_the_page_asks_for():
    """Telefonen säger vilket språk den visar. Sidan, manifestet och felen följer det."""
    import json

    httpd, base = _serve()
    try:
        for code, name, missing in (("sv", "Mormors Läsesal", "Boken finns inte."), ("en", "Grandma's Reading Room", "That book does not exist.")):
            request = urllib.request.Request(f"{base}/manifest.webmanifest?lang={code}")
            with urllib.request.urlopen(request, timeout=5) as response:
                manifest = json.loads(response.read().decode("utf-8"))
            assert manifest["name"] == name
            assert manifest["lang"] == code
            status, payload = _post(f"{base}/api/set-goal", {"book_id": "saknas", "goal": 3}, {"X-Skald-Lang": code})
            assert status == 400
            assert payload["error"] == missing
            request = urllib.request.Request(f"{base}/api/status", headers={"Accept-Language": f"{code}-XX,{code};q=0.9", "X-Skald-Key": phone_key()})
            with urllib.request.urlopen(request, timeout=5) as response:
                status_payload = json.loads(response.read().decode("utf-8"))
            assert status_payload["name"] == name
            assert status_payload["lang"] == code
    finally:
        httpd.shutdown()


def test_phone_may_save_the_language_choice():
    from skald.settings import load

    httpd, base = _serve()
    try:
        status, payload = _post(f"{base}/api/settings", {"lang": "sv"})
        assert status == 200
        assert payload["settings"]["lang"] == "sv"
        assert load()["lang"] == "sv"
    finally:
        httpd.shutdown()
