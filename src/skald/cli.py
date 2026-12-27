"""JSON på stdout. Electron och terminalen använder samma dörr."""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

from skald.errors import SkaldError
from skald.i18n import t, use as use_lang
from skald.clone import clone_voice
from skald.glance import ask_section, explain_image, list_artifacts
from skald.hearing import hear_phrase
from skald.marks import add_mark, delete_mark, list_marks, list_notes, selection_ai
from skald.library import (
    analyze,
    delete_book,
    get_book,
    ensure_pages,
    get_original,
    import_file,
    import_sample,
    import_text,
    list_books,
    media_view,
    read_page_words,
    prepare_chapter,
    set_voice,
)
from skald.paths import home
from skald.progress import finish_loop, set_goal
from skald.piper import download as download_voices
from skald.piper import piper_installed
from skald.settings import load, save
from skald.mind import save_key as save_mind_key
from skald.soniox import fetch_voices, key_is_set, save_key
from skald.tts import list_voices


def _status() -> dict:
    settings = load()
    books = list_books()["books"]
    ollama_up = False
    if settings.get("use_ai"):
        from skald.ai import probe

        ollama_up = probe()
    return {
        "ok": True,
        "name": "Skald",
        "home": str(home()),
        "books": len(books),
        "engine": "piper+sapi",
        "piper_installed": piper_installed(),
        "soniox": key_is_set(),
        "piper_ready": sum(1 for voice in list_voices() if voice.get("engine") == "piper" and voice.get("downloaded")),
        "use_ai": settings["use_ai"],
        "ollama_base": settings["ollama_base"],
        "ollama_model": settings["ollama_model"],
        "ollama_up": ollama_up,
    }


def dispatch(argv: list[str], stdin: str) -> dict:
    command = argv[0] if argv else "status"
    if command == "status":
        return _status()
    if command == "voices":
        return {"ok": True, "voices": list_voices()}
    if command == "books":
        return list_books()
    if command == "set-goal":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.goal_json"))
        return set_goal(str(payload.get("book_id") or ""), payload.get("goal"))
    if command == "finish-loop":
        return finish_loop(argv[1] if len(argv) > 1 else "")
    if command == "delete-book":
        return delete_book(argv[1] if len(argv) > 1 else "")
    if command == "book":
        return get_book(argv[1] if len(argv) > 1 else "")
    if command == "import-text":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.text_json"))
        return import_text(str(payload.get("title") or ""), str(payload.get("text") or ""))
    if command == "import-file":
        return import_file(argv[1] if len(argv) > 1 else "")
    if command == "sample":
        return import_sample()
    if command == "analyze":
        return analyze(argv[1] if len(argv) > 1 else "")
    if command == "set-voice":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.voice_choice_json"))
        return set_voice(
            str(payload.get("book_id") or ""),
            str(payload.get("name") or ""),
            str(payload.get("voice_name") or ""),
        )
    if command == "media":
        return media_view(argv[1] if len(argv) > 1 else "")
    if command == "ensure-pages":
        return ensure_pages(
            argv[1] if len(argv) > 1 else "",
            argv[2] if len(argv) > 2 else 1,
            argv[3] if len(argv) > 3 else 6,
        )
    if command == "page-words":
        return read_page_words(
            argv[1] if len(argv) > 1 else "",
            argv[2] if len(argv) > 2 else 1,
            argv[3] if len(argv) > 3 else 6,
        )
    if command == "original":
        return get_original(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else 1)
    if command == "prepare":
        return prepare_chapter(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else 1)
    if command == "download-voices":
        return download_voices(argv[1:] or None)
    if command == "soniox-voices":
        return {"ok": True, "voices": fetch_voices()}
    if command == "soniox-key":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.key_json"))
        save_key(str(payload.get("key") or ""))
        return {"ok": True, "soniox": True}
    if command == "marks":
        return list_marks(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else 1)
    if command == "notes":
        return list_notes(argv[1] if len(argv) > 1 else "")
    if command == "delete-mark":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.note_json"))
        return delete_mark(str(payload.get("book_id") or ""), str(payload.get("mark_id") or ""))
    if command == "add-mark":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.mark_json"))
        return add_mark(
            str(payload.get("book_id") or ""),
            payload.get("chapter") or 1,
            str(payload.get("kind") or ""),
            str(payload.get("quote") or ""),
            str(payload.get("comment") or ""),
            str(payload.get("body") or ""),
            payload.get("page") or 0,
            payload.get("anchor_y") or 0,
        )
    if command == "selection-ai":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.question_json"))
        return selection_ai(
            str(payload.get("book_id") or ""),
            payload.get("chapter") or 1,
            str(payload.get("quote") or ""),
            str(payload.get("task") or "question"),
            str(payload.get("prompt") or ""),
            str(payload.get("page_text") or ""),
        )
    if command == "artifacts":
        return list_artifacts(argv[1] if len(argv) > 1 else "", argv[2] if len(argv) > 2 else 1)
    if command == "explain-image":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.image_json"))
        return explain_image(
            str(payload.get("book_id") or ""),
            payload.get("chapter") or 1,
            str(payload.get("path") or ""),
        )
    if command == "ask-section":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.question_json"))
        return ask_section(
            str(payload.get("book_id") or ""),
            payload.get("chapter") or 1,
            str(payload.get("text") or ""),
            str(payload.get("kind") or "question"),
            str(payload.get("question") or ""),
        )
    if command == "clone-voice":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.voice_json"))
        return clone_voice(
            str(payload.get("path") or ""),
            str(payload.get("name") or ""),
            payload.get("rights") is True,
        )
    if command == "mind-key":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.key_json"))
        save_mind_key(str(payload.get("kind") or ""), str(payload.get("key") or ""))
        return {"ok": True, "mind_key": True}
    if command == "hear":
        return hear_phrase(Path(argv[1] if len(argv) > 1 else ""))
    if command == "settings-get":
        return {"ok": True, "settings": load()}
    if command == "settings-set":
        payload = json.loads(stdin or "{}")
        if not isinstance(payload, dict):
            raise SkaldError(t("cli.settings_json"))
        return {"ok": True, "settings": save(payload)}
    raise SkaldError(t("cli.unknown_command", command=command))


def serve() -> int:
    """En process tar alla frågor. Filen öppnas inte på nytt för varje klick."""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            job = json.loads(text)
        except json.JSONDecodeError:
            print(json.dumps({"ok": False, "error": t("cli.bad_line")}, ensure_ascii=False), flush=True)
            continue
        if not isinstance(job, dict):
            continue
        if str(job.get("cmd") or "") == "quit":
            print(json.dumps({"ok": True, "id": job.get("id")}, ensure_ascii=False), flush=True)
            return 0
        args = job.get("args") if isinstance(job.get("args"), list) else []
        raw = job.get("stdin") if isinstance(job.get("stdin"), str) else ""
        # Fönstret skickar med språket det visar, så felen kommer på samma språk.
        with use_lang(job.get("lang")):
            try:
                result = dispatch([str(item) for item in args], raw)
            except SkaldError as exc:
                result = {"ok": False, "error": str(exc)}
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                result = {"ok": False, "error": str(exc)}
        if isinstance(result, dict):
            result["id"] = job.get("id")
        print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "status"
    if command == "serve":
        return serve()
    raw = ""
    if argv is None and command in {"import-text", "settings-set", "set-voice", "soniox-key", "mind-key", "clone-voice", "explain-image", "ask-section", "add-mark", "selection-ai"}:
        raw = sys.stdin.read()
    try:
        result = dispatch(args, raw)
    except SkaldError as exc:
        result = {"ok": False, "error": str(exc)}
        print(json.dumps(result, ensure_ascii=False))
        return 1
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
