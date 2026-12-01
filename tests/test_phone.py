import threading
import urllib.request

from skald.phone import announce, media_file, serve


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


def test_phone_page_opens_on_localhost():
    httpd = serve(0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            page = response.read().decode("utf-8")
        assert response.status == 200
        assert "Högläsaren" in page
        info = announce(httpd)
        assert info["url"].startswith("http://")
        assert info["url"].endswith("/")
    finally:
        httpd.shutdown()
