"""Eget MCP för Skald. Inte kopplat till Leif.

Kör: python -m skald.mcp_server
Kräver: pip install -e ".[mcp]"
"""

from __future__ import annotations

import json

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:
    raise SystemExit("Installera Skalds MCP med: pip install -e \".[mcp]\"") from exc

from skald.errors import SkaldError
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
from skald.tts import list_voices, speak

mcp = FastMCP(
    name="skald",
    instructions=(
        "Skald är en lokal högläsare, skild från Leif och JARVD. "
        "Den läser text som redan finns på den här datorn, delar upp kapitel, "
        "avgör vad texten handlar om och ger varje talare en egen röst. "
        "Hela kapitel spelas i Skalds Electron-app. Här förbereder du och kan läsa en kort replik. "
        "Skicka inte texten någon annanstans. Publicera inte."
    ),
)


def _dump(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _guard(func):
    try:
        return _dump(func())
    except SkaldError as exc:
        return _dump({"ok": False, "error": str(exc)})


@mcp.tool()
def skald_status() -> str:
    """Var böckerna ligger, om Ollama svarar, och att appen är Skald."""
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


@mcp.tool()
def skald_list_voices() -> str:
    """Windows-röster som kan läsa upp text på den här datorn."""
    return _dump({"ok": True, "voices": list_voices()})


@mcp.tool()
def skald_list_books() -> str:
    """Böcker som redan lagts in i Skald."""
    return _dump(list_books())


@mcp.tool()
def skald_import_text(title: str, text: str) -> str:
    """Lägg in text, dela kapitel och ta reda på vad den handlar om."""
    return _guard(lambda: import_text(title, text, source_name="mcp"))


@mcp.tool()
def skald_import_file(path: str) -> str:
    """Läs en lokal textfil (txt, md, html, rst) in i Skald."""
    return _guard(lambda: import_file(path))


@mcp.tool()
def skald_analyze(book_id: str) -> str:
    """Analysera boken igen: handling, kapitel, roller och känsla."""
    return _guard(lambda: analyze(book_id))


@mcp.tool()
def skald_get_book(book_id: str) -> str:
    """Hämta handling, kapitel och roller för en bok."""
    return _guard(lambda: get_book(book_id))


@mcp.tool()
def skald_set_voice(book_id: str, character_name: str, voice_name: str) -> str:
    """Välj vilken installerad röst en roll ska ha."""
    return _guard(lambda: set_voice(book_id, character_name, voice_name))


@mcp.tool()
def skald_prepare_chapter(book_id: str, chapter: int) -> str:
    """Gör replikerna för ett kapitel: talare, känsla, röst, tempo. Läser inte upp."""
    return _guard(lambda: prepare_chapter(book_id, chapter))


@mcp.tool()
def skald_download_voices() -> str:
    """Hämta de svenska Piper-rösterna nst, lisa och alma till den här datorn."""
    return _guard(download_voices)


@mcp.tool()
def skald_speak_segment(text: str, voice_name: str = "", emotion: str = "calm") -> str:
    """Läs upp en kort replik. Piper-röst om voice_name börjar med piper:, annars Windows-röst. Högst 500 tecken."""
    spoken = (text or "").strip()
    if not spoken:
        return _dump({"ok": False, "error": "Ingen text att läsa."})
    if len(spoken) > 500:
        return _dump({"ok": False, "error": "Repliken är för lång här. Spela kapitlet i Skald-appen."})
    shaped = shape(emotion)
    code = speak(spoken, voice_name, shaped["rate"], shaped["volume"], emotion, "sv")
    if code != 0:
        return _dump({"ok": False, "error": "Rösten kunde inte läsa repliken."})
    return _dump({"ok": True, "spoken": len(spoken), "emotion": emotion or "calm"})


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
