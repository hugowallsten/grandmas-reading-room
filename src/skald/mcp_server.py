"""MCP-server för Skald, om en annan app ska fråga Mormors Läsesal (Grandma's Reading Room).

Beskrivningarna av verktygen följer språket i inställningarna (lang: auto, en eller sv).

Kör: python -m skald.mcp_server
Kräver: pip install -e ".[mcp]"
"""

from __future__ import annotations

import json

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:
    from skald.i18n import t as _t

    raise SystemExit(_t("mcp.install")) from exc

from skald.errors import SkaldError
from skald.i18n import t
from skald.library import (
    analyze,
    get_book,
    import_file,
    import_text,
    list_books,
    prepare_chapter,
    set_voice,
)
from skald.paths import home
from skald.piper import download as download_voices
from skald.piper import piper_installed
from skald.soniox import key_is_set
from skald.prosody import shape
from skald.settings import load
from skald.textsplit import guess_language
from skald.tts import list_voices, speak

mcp = FastMCP(name="skald", instructions=t("mcp.instructions"))


def _dump(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _guard(func):
    try:
        return _dump(func())
    except SkaldError as exc:
        return _dump({"ok": False, "error": str(exc)})


@mcp.tool(description=t("mcp.tool.status"))
def skald_status() -> str:
    settings = load()
    ollama_up = False
    if settings.get("use_ai"):
        from skald.ai import probe

        ollama_up = probe()
    return _dump({
        "ok": True,
        "name": "Skald",
        "home": str(home()),
        "books": len(list_books()["books"]),
        "engine": "piper+sapi",
        "piper_installed": piper_installed(),
        "soniox": key_is_set(),
        "use_ai": settings["use_ai"],
        "ollama_up": ollama_up,
    })


@mcp.tool(description=t("mcp.tool.list_voices"))
def skald_list_voices() -> str:
    return _dump({"ok": True, "voices": list_voices()})


@mcp.tool(description=t("mcp.tool.list_books"))
def skald_list_books() -> str:
    return _dump(list_books())


@mcp.tool(description=t("mcp.tool.import_text"))
def skald_import_text(title: str, text: str) -> str:
    return _guard(lambda: import_text(title, text, source_name="mcp"))


@mcp.tool(description=t("mcp.tool.import_file"))
def skald_import_file(path: str) -> str:
    return _guard(lambda: import_file(path))


@mcp.tool(description=t("mcp.tool.analyze"))
def skald_analyze(book_id: str) -> str:
    return _guard(lambda: analyze(book_id))


@mcp.tool(description=t("mcp.tool.get_book"))
def skald_get_book(book_id: str) -> str:
    return _guard(lambda: get_book(book_id))


@mcp.tool(description=t("mcp.tool.set_voice"))
def skald_set_voice(book_id: str, character_name: str, voice_name: str) -> str:
    return _guard(lambda: set_voice(book_id, character_name, voice_name))


@mcp.tool(description=t("mcp.tool.prepare"))
def skald_prepare_chapter(book_id: str, chapter: int) -> str:
    return _guard(lambda: prepare_chapter(book_id, chapter))


@mcp.tool(description=t("mcp.tool.download"))
def skald_download_voices() -> str:
    return _guard(download_voices)


@mcp.tool(description=t("mcp.tool.speak"))
def skald_speak_segment(text: str, voice_name: str = "", emotion: str = "calm") -> str:
    spoken = (text or "").strip()
    if not spoken:
        return _dump({"ok": False, "error": t("mcp.no_text")})
    if len(spoken) > 500:
        return _dump({"ok": False, "error": t("mcp.too_long")})
    shaped = shape(emotion)
    code = speak(spoken, voice_name, shaped["rate"], shaped["volume"], emotion, guess_language(spoken) or "sv")
    if code != 0:
        return _dump({"ok": False, "error": t("mcp.voice_failed")})
    return _dump({"ok": True, "spoken": len(spoken), "emotion": emotion or "calm"})


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
