import json

import pytest


@pytest.fixture(autouse=True)
def skald_home(tmp_path, monkeypatch):
    home = tmp_path / "skald"
    home.mkdir()
    monkeypatch.setenv("SKALD_HOME", str(home))
    (home / "settings.json").write_text(json.dumps({"use_ai": False}), encoding="utf-8")
    return home
