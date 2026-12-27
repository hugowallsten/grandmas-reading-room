import json

import pytest

LANG_ENV = ("SKALD_LANG", "SKALD_LOCALE", "LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG")


@pytest.fixture(autouse=True)
def skald_home(tmp_path, monkeypatch):
    home = tmp_path / "skald"
    home.mkdir()
    monkeypatch.setenv("SKALD_HOME", str(home))
    # Språket ska inte bero på datorn som kör testerna. Utan val är det engelska.
    for name in LANG_ENV:
        monkeypatch.delenv(name, raising=False)
    (home / "settings.json").write_text(json.dumps({"use_ai": False}), encoding="utf-8")
    return home


@pytest.fixture(params=["sv", "en"])
def lang(request, monkeypatch):
    """Kör testet en gång på svenska och en gång på engelska."""
    monkeypatch.setenv("SKALD_LANG", request.param)
    return request.param
