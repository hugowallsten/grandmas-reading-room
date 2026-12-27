"""Skalds egen katalog. Böcker, röster och inställningar ligger här, utanför klonen."""

from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    raw = os.environ.get("SKALD_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    base = os.environ.get("USERPROFILE") or os.environ.get("HOME") or "."
    return Path(base) / ".skald"


def ensure_home() -> Path:
    root = home()
    root.mkdir(parents=True, exist_ok=True)
    (root / "texts").mkdir(exist_ok=True)
    return root


def text_path(book_id: str) -> Path:
    return ensure_home() / "texts" / f"{book_id}.txt"


def sources_dir() -> Path:
    folder = ensure_home() / "sources"
    folder.mkdir(exist_ok=True)
    return folder


def images_dir(book_id: str) -> Path:
    folder = ensure_home() / "images" / book_id
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def db_path() -> Path:
    return ensure_home() / "skald.db"


def settings_path() -> Path:
    return home() / "settings.json"


def clip_path() -> Path:
    import uuid

    folder = ensure_home() / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{uuid.uuid4().hex}.wav"
