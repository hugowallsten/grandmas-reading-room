"""Ett test för varje fel som hittades vid genomgången."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from skald import library
from skald.phone import phone_key, serve
from skald.settings import load
from skald.store import connect

TEXT = "Det var en gång en liten båt. Den låg vid bryggan och väntade på våren."


def _server():
    httpd = serve(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _status(url, headers=None, data=None):
    request = urllib.request.Request(url, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def test_strangers_on_the_network_get_no_books(tmp_path, monkeypatch):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    httpd, base = _server()
    try:
        assert _status(base + "/api/books")[0] == 403
        assert _status(base + "/api/link")[0] == 403
        assert _status(base + "/media/covers/a.svg")[0] == 403
        assert _status(base + "/api/sample", data=b"{}")[0] == 403
        assert _status(base + "/api/books", {"Cookie": "skald_key=fel"})[0] == 403
        assert _status(base + "/api/books", {"X-Skald-Key": phone_key()})[0] == 200
    finally:
        httpd.shutdown()


def test_the_qr_link_lets_the_phone_in(tmp_path, monkeypatch):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    httpd, base = _server()
    try:
        status, headers, page = _status(f"{base}/?k={phone_key()}")
        assert status == 200
        cookie = headers["Set-Cookie"].split(";")[0]
        assert _status(base + "/api/books", {"Cookie": cookie})[0] == 200
        assert f"&k={phone_key()}".encode() in page
        _, _, manifest = _status(f"{base}/manifest.webmanifest?lang=sv&k={phone_key()}")
        assert json.loads(manifest)["start_url"] == f"/?k={phone_key()}"
        assert _status(base + "/?k=fel")[1]["Set-Cookie"] is None
    finally:
        httpd.shutdown()


def test_a_failed_import_leaves_no_empty_book(tmp_path, monkeypatch):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))

    def boom(_book_id):
        raise RuntimeError("trasig")

    monkeypatch.setattr(library, "analyze", boom)
    with pytest.raises(RuntimeError):
        library.import_text("Båten", TEXT)
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM book").fetchone()[0] == 0
    assert not list((tmp_path / "texts").glob("*.txt"))


def test_the_library_is_free_while_the_model_thinks(tmp_path, monkeypatch):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    (tmp_path / "settings.json").write_text('{"use_ai": false}', encoding="utf-8")
    book_id = library.import_text("Båten", TEXT)["book"]["book_id"]
    seen = []

    def slow_model(_lines):
        with connect() as conn:  # en annan skrivning under tiden
            conn.execute("UPDATE book SET tone = 'lugn' WHERE book_id = ?", (book_id,))
        seen.append(True)
        return None

    monkeypatch.setattr("skald.ai.inhabit", slow_model)
    library.prepare_chapter(book_id, 1, voices=[])
    assert seen == [True]


@pytest.mark.parametrize("raw", [b'\xef\xbb\xbf{"talk": true}', b'{"talk": true}'])
def test_settings_saved_by_notepad_are_read(tmp_path, monkeypatch, raw):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    (tmp_path / "settings.json").write_bytes(raw)
    assert load()["talk"] is True


def test_a_saved_pdf_without_page_images_is_drawn_again(tmp_path, monkeypatch):
    import pymupdf

    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    (tmp_path / "settings.json").write_text('{"use_ai": false}', encoding="utf-8")
    source = tmp_path / "bok.pdf"
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), TEXT)
    pdf.save(source)
    book_id = library.import_file(str(source))["book"]["book_id"]
    with connect() as conn:  # som en bok sparad innan sidbilderna fanns
        conn.execute("DELETE FROM book_image WHERE book_id = ?", (book_id,))
        conn.execute("UPDATE book SET original_kind = 'text' WHERE book_id = ?", (book_id,))
    assert library.get_original(book_id, 1)["kind"] == "pages"


def test_the_web_server_never_opens_to_the_network():
    httpd = serve(0)
    try:
        assert httpd.server_address[0] == "127.0.0.1"
    finally:
        httpd.server_close()
