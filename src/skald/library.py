"""Biblioteket: lägg in en text, förstå den, förbered ett kapitel."""

from __future__ import annotations

import re
import shutil
import uuid
from datetime import datetime, timezone

from skald.ai import read_book, sift_index, understanding_ready
from skald.cover import paint
from skald.errors import SkaldError
from skald.i18n import difficulty_label, t
from skald.paths import text_path
from skald.perform import NARRATOR, UNKNOWN, as_written, discover_cast, perform
from skald.prosody import EMOTIONS, label, normalize_emotion, pause_for, shape
from skald.sample import SAMPLES
from skald.settings import load
from skald.store import connect
from skald.textsplit import (
    from_html,
    guess_language,
    normalize,
    apply_index,
    paragraph_breaks,
    split_chapters,
    split_paragraphs,
    suggest_position,
    word_count,
)
from skald.tts import list_voices
from skald.voices import assign_voices, safe_voice_name

_HINTS = {"warm", "bright", "low", "light", "child"}
_LANGS = {"sv", "en", "nb", "da", "de", "nl", "es"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _book_id(value: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{12}", value or ""):
        raise SkaldError(t("book.bad_id"))
    return value


def _character_id(book_id: str, name: str) -> str:
    table = str.maketrans({"å": "a", "ä": "a", "ö": "o", "é": "e", "ü": "u"})
    slug = name.casefold().translate(table)
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")[:24] or "roll"
    return f"{book_id}-{slug}"


def _canon(name: str) -> str:
    cleaned = re.sub(r"\s+", " ", name or "").strip()
    key = cleaned.casefold()
    if key in {"berättare", "berattare", "berättaren", "narrator", "the narrator"}:
        return NARRATOR
    if key in {"okänd", "okand"}:
        return UNKNOWN
    return cleaned[:40]


def catalog_blurb(text: str) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    parts = [part.strip() for part in re.findall(r"[^.!?]+[.!?]?", clean) if part.strip()]
    if len(parts) >= 3:
        return " ".join(parts[:3])
    return clean


def catalog_level(words: int) -> str:
    count = max(0, int(words or 0))
    if count < 1200:
        return "Lätt"
    if count < 6000:
        return "Medel"
    if count < 15000:
        return "Krävande"
    return "Svår"


def _present(row: dict) -> dict:
    book = dict(row)
    book["author"] = str(book.get("author") or "").strip() or "Okänd"
    dated = str(book.get("work_date") or book.get("created_at") or "").strip()
    book["work_date"] = dated[:10]
    book["difficulty"] = str(book.get("difficulty") or "").strip() or catalog_level(int(book.get("word_count") or 0))
    book["difficulty_label"] = difficulty_label(book["difficulty"])
    book["blurb"] = catalog_blurb(str(book.get("blurb") or book.get("about") or ""))
    listens = int(book.get("listen_count") or 0)
    goal = int(book.get("goal_loops") or 10)
    book["listen_count"] = listens
    book["goal_loops"] = max(1, min(99, goal))
    book["level"] = listens
    book["read"] = listens >= book["goal_loops"]
    from skald.progress import parse_stamps

    book["stamps"] = parse_stamps(book.pop("read_stamps", ""))
    book["last_read"] = book["stamps"][-1] if book["stamps"] else ""
    return book


def _fallback_about(chapters: int, wanted_ai: bool) -> str:
    if wanted_ai:
        return t("lib.about_no_model", chapters=chapters)
    return t("lib.about_plain", chapters=chapters)


def _clean_line(value: str, limit: int) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:limit]


def _cast_from(text: str, ai: dict | None) -> list[dict]:
    people = [{"name": NARRATOR, "role": "narrator", "trait": "", "voice_hint": ""}]
    seen = {NARRATOR}
    extras: list[dict] = []
    for item in (ai or {}).get("cast") or []:
        if not isinstance(item, dict):
            continue
        name = _canon(str(item.get("name") or ""))
        if not name:
            continue
        trait = _clean_line(str(item.get("trait") or ""), 160)
        hint = str(item.get("voice_hint") or "").strip().lower()
        if hint not in _HINTS:
            hint = ""
        if name == NARRATOR:
            if trait:
                people[0]["trait"] = trait
            if hint:
                people[0]["voice_hint"] = hint
            continue
        extras.append({"name": name, "role": "speaker", "trait": trait, "voice_hint": hint})
    ordered = discover_cast(text)
    for name in ordered:
        if name not in seen:
            seen.add(name)
            people.append({"name": name, "role": "speaker", "trait": "", "voice_hint": ""})
    for item in extras:
        if item["name"] in seen:
            current = next(person for person in people if person["name"] == item["name"])
            if item["trait"]:
                current["trait"] = item["trait"]
            if item["voice_hint"]:
                current["voice_hint"] = item["voice_hint"]
            continue
        if len(people) >= 10:
            continue
        seen.add(item["name"])
        people.append(item)
    return people


def _chapter_notes(ai: dict | None) -> dict[int, tuple[str, str]]:
    notes: dict[int, tuple[str, str]] = {}
    for item in (ai or {}).get("chapters") or []:
        if not isinstance(item, dict):
            continue
        try:
            position = int(item.get("position"))
        except (TypeError, ValueError):
            continue
        mood = str(item.get("mood") or "").strip().lower()
        if mood not in EMOTIONS:
            mood = ""
        notes[position] = (_clean_line(str(item.get("summary") or ""), 280), mood)
    return notes


def list_books() -> dict:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT b.book_id, b.title, b.about, b.author, b.work_date, b.difficulty, b.blurb,
                   b.analysis, b.word_count, b.cover_path, b.created_at,
                   (SELECT COUNT(*) FROM chapter c WHERE c.book_id = b.book_id) AS chapters,
                   COALESCE(g.goal_loops, 10) AS goal_loops,
                   COALESCE(g.listen_count, 0) AS listen_count,
                   COALESCE(g.read_stamps, '') AS read_stamps
            FROM book b
            LEFT JOIN book_goal g ON g.book_id = b.book_id
            ORDER BY b.created_at DESC
            """
        ).fetchall()
        books = [_present(dict(row)) for row in rows]
    return {"ok": True, "books": books}


def get_book(book_id: str) -> dict:
    book_id = _book_id(book_id)
    with connect() as conn:
        book = conn.execute("SELECT * FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if book is None:
            raise SkaldError(t("book.missing"))
        chapters = conn.execute(
            """
            SELECT position, title, summary, mood
            FROM chapter WHERE book_id = ? ORDER BY position
            """,
            (book_id,),
        ).fetchall()
        cast = conn.execute(
            """
            SELECT c.name, c.role, c.trait, c.voice_hint,
                   COALESCE(v.voice_name, '') AS voice_name,
                   COALESCE(v.rate_offset, 0) AS rate_offset
            FROM character c
            LEFT JOIN character_voice v ON v.character_id = c.character_id
            WHERE c.book_id = ?
            ORDER BY CASE c.role WHEN 'narrator' THEN 0 ELSE 1 END, c.name
            """,
            (book_id,),
        ).fetchall()
        payload = {
            "ok": True,
            "book": dict(book),
            "chapters": [dict(row) for row in chapters],
            "cast": [dict(row) for row in cast],
        }
    from skald.progress import read_progress

    payload["book"].update(read_progress(book_id))
    return payload


def analyze(book_id: str) -> dict:
    book_id = _book_id(book_id)
    path = text_path(book_id)
    if not path.exists():
        raise SkaldError(t("lib.text_file_missing"))
    text = normalize(path.read_text(encoding="utf-8"))
    drafts = split_chapters(text)
    if not drafts:
        raise SkaldError(t("lib.split_failed"))
    settings = load()
    wanted = bool(settings.get("use_ai"))
    kept = None
    if wanted and understanding_ready() and len(drafts) > 1:
        kept = sift_index(
            _title_of(book_id),
            [{"position": draft.position, "title": draft.title, "excerpt": draft.body[:180]} for draft in drafts],
        )
    drafts = apply_index(drafts, kept)
    if not drafts:
        raise SkaldError(t("lib.split_failed"))
    ai = None
    if wanted and understanding_ready():
        ai = read_book(
            _title_of(book_id),
            [{"position": draft.position, "title": draft.title, "excerpt": draft.body[:500]} for draft in drafts],
        )
    about = _clean_line(str((ai or {}).get("about") or ""), 700)
    analysis = "ai" if len(about) >= 20 else "heuristic"
    if analysis == "heuristic":
        about = _fallback_about(len(drafts), wanted)
    tone = _clean_line(str((ai or {}).get("tone") or ""), 80) if analysis == "ai" else ""
    author = _clean_line(str((ai or {}).get("author") or ""), 80) if analysis == "ai" else ""
    work_date = _clean_line(str((ai or {}).get("work_date") or ""), 32) if analysis == "ai" else ""
    difficulty = str((ai or {}).get("difficulty") or "").strip() if analysis == "ai" else ""
    if difficulty not in {"Lätt", "Medel", "Krävande", "Svår"}:
        difficulty = ""
    blurb = catalog_blurb(str((ai or {}).get("blurb") or about))
    language = str((ai or {}).get("language") or "").strip().lower()[:8]
    if language not in _LANGS:
        language = guess_language(text)
    notes = _chapter_notes(ai if analysis == "ai" else None)
    people = _cast_from(text, ai if analysis == "ai" else None)
    names = {person["name"] for person in people}

    with connect() as conn:
        if conn.execute("SELECT 1 FROM book WHERE book_id = ?", (book_id,)).fetchone() is None:
            raise SkaldError(t("book.missing"))
        saved_rows = conn.execute(
            """
            SELECT c.name, v.voice_name, v.rate_offset
            FROM character c
            JOIN character_voice v ON v.character_id = c.character_id
            WHERE c.book_id = ?
            """,
            (book_id,),
        ).fetchall()
        saved = {row["name"]: {"voice_name": row["voice_name"], "rate_offset": row["rate_offset"]} for row in saved_rows}
        conn.execute(
            "DELETE FROM character_voice WHERE character_id IN (SELECT character_id FROM character WHERE book_id = ?)",
            (book_id,),
        )
        conn.execute("DELETE FROM character WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM chapter WHERE book_id = ?", (book_id,))
        for draft in drafts:
            summary, mood = notes.get(draft.position, ("", ""))
            if not summary:
                summary = _clean_line(draft.body, 160)
            conn.execute(
                """
                INSERT INTO chapter(chapter_id, book_id, position, title, summary, mood, body)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (f"{book_id}-c{draft.position}", book_id, draft.position, draft.title, summary, mood, draft.body),
            )
        for person in people:
            character_id = _character_id(book_id, person["name"])
            conn.execute(
                """
                INSERT INTO character(character_id, book_id, name, role, trait, voice_hint)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (character_id, book_id, person["name"], person["role"], person["trait"], person["voice_hint"]),
            )
            kept = saved.get(person["name"])
            if kept and person["name"] in names:
                conn.execute(
                    "INSERT INTO character_voice(character_id, voice_name, rate_offset) VALUES (?, ?, ?)",
                    (character_id, kept["voice_name"], int(kept["rate_offset"])),
                )
        conn.execute(
            """
            UPDATE book
            SET about = ?, tone = ?, language = ?, word_count = ?, analysis = ?,
                suggested_position = ?, analyzed_at = ?,
                author = ?, work_date = ?, difficulty = ?, blurb = ?
            WHERE book_id = ?
            """,
            (
                about,
                tone,
                language,
                word_count(text),
                analysis,
                suggest_position(drafts),
                _now(),
                author,
                work_date,
                difficulty or catalog_level(word_count(text)),
                blurb,
                book_id,
            ),
        )
    _store_cover(book_id, _title_of(book_id))
    return get_book(book_id)


def _store_cover(book_id: str, title: str, image: tuple[bytes, str] | None = None) -> None:
    rel = paint(book_id, title, image)
    with connect() as conn:
        conn.execute("UPDATE book SET cover_path = ? WHERE book_id = ?", (rel, book_id))


def _title_of(book_id: str) -> str:
    with connect() as conn:
        row = conn.execute("SELECT title FROM book WHERE book_id = ?", (book_id,)).fetchone()
        return str(row["title"]) if row else "Text"


def import_text(title: str, text: str, source_name: str = "") -> dict:
    cleaned = normalize(from_html(text))
    if word_count(cleaned) < 8:
        raise SkaldError(t("lib.too_short"))
    if len(cleaned) > 1_500_000:
        raise SkaldError(t("lib.too_long"))
    book_id = uuid.uuid4().hex[:12]
    chosen = _clean_line(title, 160) or _first_title(cleaned)
    text_path(book_id).write_text(cleaned, encoding="utf-8")
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO book(book_id, title, source_name, word_count, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (book_id, chosen, _clean_line(source_name, 180), word_count(cleaned), _now()),
        )
    try:
        return analyze(book_id)
    except Exception:
        delete_book(book_id)  # annars ligger en tom bok kvar på hyllan
        raise


def _first_title(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip().lstrip("#").strip()
        if stripped:
            return stripped[:160]
    return t("lib.untitled")


def delete_book(book_id: str) -> dict:
    """Tar bort boken och det som hör till den. Inget lämnas kvar med en hängande nyckel."""
    book_id = _book_id(book_id)
    with connect() as conn:
        row = conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if row is None:
            raise SkaldError(t("book.missing"))
        conn.execute(
            """
            DELETE FROM character_voice
            WHERE character_id IN (SELECT character_id FROM character WHERE book_id = ?)
            """,
            (book_id,),
        )
        for table in ("character", "chapter", "book_image", "section_artifact", "page_mark", "caption", "book_goal"):
            conn.execute(f"DELETE FROM {table} WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM book WHERE book_id = ?", (book_id,))
    from skald.paths import home, images_dir

    folder = images_dir(book_id)
    if folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)
    for name, pattern in (("sources", f"{book_id}*"), ("covers", f"{book_id}.*"), ("texts", f"{book_id}.txt")):
        folder = home() / name
        if not folder.is_dir():
            continue
        for path in folder.glob(pattern):
            if path.is_file():
                path.unlink(missing_ok=True)
    return {"ok": True}


def import_recording(file) -> dict:
    """En film eller en ljudfil blir en bok. Hela avlyssningen ligger i kapitlen."""
    from skald.hearing import chapter_drafts, media_kind, transcribe
    from skald.paths import sources_dir

    if file.stat().st_size > 1_200_000_000:
        raise SkaldError(t("file.too_big"))
    kind = media_kind(file.suffix)
    segments = transcribe(file)
    drafts = chapter_drafts(segments)
    text = "\n\n".join(body for _title, body in drafts)
    book = import_text(file.stem, text, source_name=file.name)
    book_id = book["book"]["book_id"]
    dest = sources_dir() / f"{book_id}{file.suffix.lower()}"
    shutil.copyfile(file, dest)
    with connect() as conn:
        conn.execute("DELETE FROM chapter WHERE book_id = ?", (book_id,))
        for position, (title, body) in enumerate(drafts, start=1):
            conn.execute(
                """
                INSERT INTO chapter(chapter_id, book_id, position, title, summary, mood, body)
                VALUES (?, ?, ?, ?, ?, '', ?)
                """,
                (f"{book_id}-c{position}", book_id, position, title, body[:160], body),
            )
        for position, segment in enumerate(segments, start=1):
            start_ms = int(float(segment["start"]) * 1000)
            end_ms = max(start_ms, int(float(segment["end"]) * 1000))
            conn.execute(
                """
                INSERT INTO caption(caption_id, book_id, position, start_ms, end_ms, body)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (f"{book_id}-k{position}", book_id, position, start_ms, end_ms, str(segment["text"]).strip()),
            )
        conn.execute(
            "UPDATE book SET source_path = ?, media_kind = ?, suggested_position = 1 WHERE book_id = ?",
            (f"sources/{dest.name}", kind, book_id),
        )
    return get_book(book_id)


def media_view(book_id: str) -> dict:
    book_id = _book_id(book_id)
    with connect() as conn:
        book = conn.execute(
            "SELECT media_kind, source_path FROM book WHERE book_id = ?",
            (book_id,),
        ).fetchone()
        if book is None:
            raise SkaldError(t("book.missing"))
        rows = conn.execute(
            """
            SELECT position, start_ms, end_ms, body
            FROM caption WHERE book_id = ? ORDER BY position
            """,
            (book_id,),
        ).fetchall()
    return {
        "ok": True,
        "media_kind": str(book["media_kind"] or ""),
        "source_path": str(book["source_path"] or ""),
        "cues": [
            {
                "position": int(row["position"]),
                "start_ms": int(row["start_ms"]),
                "end_ms": int(row["end_ms"]),
                "text": str(row["body"]),
            }
            for row in rows
        ],
    }


def import_file(path: str) -> dict:
    from pathlib import Path

    from skald.documents import BOOK_SUFFIXES, TEXT_SUFFIXES, read_document
    from skald.hearing import MEDIA_SUFFIXES

    file = Path(path).expanduser()
    if not file.is_file():
        raise SkaldError(t("file.missing"))
    suffix = file.suffix.lower()
    if suffix in MEDIA_SUFFIXES:
        return import_recording(file)
    if suffix not in BOOK_SUFFIXES:
        raise SkaldError(t("lib.formats"))
    limit = 8_000_000 if suffix in TEXT_SUFFIXES else 40_000_000
    if file.stat().st_size > limit:
        raise SkaldError(t("file.too_big"))
    book = import_text(file.stem, read_document(file), source_name=file.name)
    book_id = book["book"]["book_id"]
    _store_original(book_id, file)
    if suffix == ".pdf":
        from skald.documents import pdf_cover

        image = pdf_cover(file)
        if image:
            _store_cover(book_id, book["book"]["title"], image)
    return get_book(book_id)


def _restore_pdf_pages(book_id: str) -> None:
    """En sparad pdf som ännu inte är sidbilder ritas om, sida för sida."""
    from pathlib import Path

    from skald.paths import home

    with connect() as conn:
        book = conn.execute(
            "SELECT source_path, original_kind FROM book WHERE book_id = ?",
            (book_id,),
        ).fetchone()
        if book is None:
            return
        source = str(book["source_path"] or "")
        ready = conn.execute(
            "SELECT COUNT(*) AS n FROM book_image WHERE book_id = ? AND kind = 'page'",
            (book_id,),
        ).fetchone()
    if not source.lower().endswith(".pdf"):
        return
    if str(book["original_kind"]) == "pages" and int(ready["n"] or 0) > 0:
        return
    file = home() / source
    if not file.is_file():
        return
    _store_original(book_id, Path(file))


def _store_original(book_id: str, file) -> None:
    from skald.original import build_original

    try:
        built = build_original(book_id, file)
    except OSError:
        return
    with connect() as conn:
        conn.execute("DELETE FROM book_image WHERE book_id = ?", (book_id,))
        for position, row in enumerate(built["images"], start=1):
            conn.execute(
                """
                INSERT INTO book_image(image_id, book_id, position, kind, image_path, anchor_text, width, height)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"{book_id}-i{position}",
                    book_id,
                    position,
                    row["kind"],
                    row["image_path"],
                    row["anchor_text"],
                    int(row["width"] or 0),
                    int(row["height"] or 0),
                ),
            )
        conn.execute(
            "UPDATE book SET source_path = ?, original_kind = ? WHERE book_id = ?",
            (built["source_path"], built["original_kind"], book_id),
        )


def ensure_pages(book_id: str, start: int = 1, count: int = 6) -> dict:
    """Ritar bara sidan man läser och fem sidor efter den."""
    from pathlib import Path

    from skald.original import ensure_page_files
    from skald.paths import home

    book_id = _book_id(book_id)
    with connect() as conn:
        book = conn.execute(
            "SELECT source_path FROM book WHERE book_id = ?",
            (book_id,),
        ).fetchone()
    if book is None:
        raise SkaldError(t("book.missing"))
    source = str(book["source_path"] or "")
    file = home() / source if source else Path()
    if not source.lower().endswith(".pdf") or not file.is_file():
        return {"ok": True, "pages": []}
    return {"ok": True, "pages": ensure_page_files(file, book_id, start, count)}


def read_page_words(book_id: str, start: int = 1, count: int = 6) -> dict:
    """Ordlagret ovanpå pdf-sidan, så texten går att markera där figuren ligger."""
    from pathlib import Path

    from skald.original import page_words
    from skald.paths import home

    book_id = _book_id(book_id)
    with connect() as conn:
        book = conn.execute(
            "SELECT source_path FROM book WHERE book_id = ?",
            (book_id,),
        ).fetchone()
    if book is None:
        raise SkaldError(t("book.missing"))
    source = str(book["source_path"] or "")
    file = home() / source if source else Path()
    if not source.lower().endswith(".pdf") or not file.is_file():
        return {"ok": True, "pages": []}
    return {"ok": True, "pages": page_words(file, start, count)}


def get_original(book_id: str, position: int) -> dict:
    """Originalvyn för ett kapitel: sidbilder, text med bilder, eller bara texten."""
    from skald.original import chapter_pages, place_figures

    book_id = _book_id(book_id)
    _restore_pdf_pages(book_id)
    try:
        position = int(position)
    except (TypeError, ValueError) as exc:
        raise SkaldError(t("chapter.pick")) from exc
    with connect() as conn:
        book = conn.execute("SELECT original_kind FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if book is None:
            raise SkaldError(t("book.missing"))
        images = conn.execute(
            """
            SELECT position, kind, image_path, anchor_text, width, height
            FROM book_image WHERE book_id = ? ORDER BY position
            """,
            (book_id,),
        ).fetchall()
        chapters = conn.execute(
            "SELECT position, title, body FROM chapter WHERE book_id = ? ORDER BY position",
            (book_id,),
        ).fetchall()
    kind = str(book["original_kind"] or "text")
    at = next((index for index, row in enumerate(chapters) if int(row["position"]) == position), -1)
    if not images or at < 0 or kind not in {"pages", "flow"}:
        return {"ok": True, "kind": "text"}

    def picture(row) -> dict:
        return {
            "position": int(row["position"]),
            "path": str(row["image_path"]),
            "width": int(row["width"]),
            "height": int(row["height"]),
        }

    if kind == "pages":
        starts = chapter_pages([str(row["title"]) for row in chapters], [str(row["anchor_text"]) for row in images])
        return {
            "ok": True,
            "kind": "pages",
            "pages": [picture(row) for row in images],
            "start_page": starts[at],
            "chapter_pages": [
                {"position": int(row["position"]), "page": page}
                for row, page in zip(chapters, starts)
            ],
        }
    paragraphs = [split_paragraphs(str(row["body"])) for row in chapters]
    places = place_figures(paragraphs, [str(row["anchor_text"]) for row in images])
    after: dict[int, list[dict]] = {}
    for row, (chapter, paragraph) in zip(images, places):
        if chapter == at:
            after.setdefault(paragraph, []).append({"kind": "figure", **picture(row)})
    blocks: list[dict] = list(after.get(-1, []))
    for index, text in enumerate(paragraphs[at]):
        blocks.append({"kind": "text", "text": text})
        blocks.extend(after.get(index, []))
    return {"ok": True, "kind": "flow", "blocks": blocks, "figures": sum(len(items) for items in after.values())}


def import_sample() -> dict:
    """Exempelboken på språket som visas: Bryggan på svenska, The Jetty på engelska."""
    from skald.i18n import current

    sample = SAMPLES.get(current(), SAMPLES["sv"])
    with connect() as conn:
        row = conn.execute(
            "SELECT book_id FROM book WHERE source_name = ? ORDER BY created_at DESC LIMIT 1",
            (sample["source"],),
        ).fetchone()
        existing = str(row["book_id"]) if row else ""
    if existing:
        return get_book(existing)
    return import_text(sample["title"], sample["text"], source_name=sample["source"])


def set_voice(book_id: str, name: str, voice_name: str) -> dict:
    book_id = _book_id(book_id)
    person = _canon(name)
    voice = safe_voice_name(voice_name)
    if voice_name.strip() and not voice:
        raise SkaldError(t("voice.bad_name"))
    with connect() as conn:
        row = conn.execute(
            "SELECT character_id FROM character WHERE book_id = ? AND name = ?",
            (book_id, person),
        ).fetchone()
        if row is None:
            raise SkaldError(t("lib.no_role"))
        if not voice:
            conn.execute("DELETE FROM character_voice WHERE character_id = ?", (row["character_id"],))
        else:
            conn.execute(
                """
                INSERT INTO character_voice(character_id, voice_name, rate_offset)
                VALUES (?, ?, 0)
                ON CONFLICT(character_id) DO UPDATE SET voice_name = excluded.voice_name
                """,
                (row["character_id"], voice),
            )
    return get_book(book_id)


def _decorate(segments: list[dict], assignment: dict[str, dict]) -> list[dict]:
    spoken = []
    narrator = assignment.get(NARRATOR) or {"voice_name": "", "rate_offset": 0}
    for segment in segments:
        speaker = segment["speaker"]
        voice = assignment.get(speaker) or narrator
        shaped = shape(segment["emotion"])
        rate = max(-10, min(10, shaped["rate"] + int(voice.get("rate_offset") or 0)))
        heading = bool(segment.get("heading"))
        spoken.append({
            "speaker": speaker,
            "emotion": segment["emotion"],
            "emotion_label": label(segment["emotion"]),
            "text": segment["text"],
            "voice_name": voice.get("voice_name") or "",
            "rate": rate,
            "volume": shaped["volume"],
            "pause_ms": pause_for(segment["text"], heading),
            "heading": heading,
        })
    for index, segment in enumerate(spoken, start=1):
        segment["position"] = index
    return spoken


def prepare_chapter(book_id: str, position: int, voices: list[dict] | None = None) -> dict:
    book_id = _book_id(book_id)
    try:
        position = int(position)
    except (TypeError, ValueError) as exc:
        raise SkaldError(t("chapter.pick")) from exc
    with connect() as conn:
        chapter = conn.execute(
            "SELECT position, title, summary, mood, body FROM chapter WHERE book_id = ? AND position = ?",
            (book_id, position),
        ).fetchone()
    if chapter is None:
        raise SkaldError(t("chapter.missing"))
    body = str(chapter["body"])
    rewrite = bool(load().get("rewrite"))
    chosen = perform(body) if rewrite else as_written(body)
    mode = "rewrite" if rewrite else "original"
    # AI-anropet kan ta en stund och görs därför utan öppen databas, annars blir den låst för resten.
    normalized = []
    for segment in chosen:
        speaker = _canon(str(segment.get("speaker") or "")) or NARRATOR
        normalized.append({
            "speaker": speaker,
            "emotion": normalize_emotion(str(segment.get("emotion") or "")),
            "text": _clean_line(str(segment.get("text") or ""), 2000),
        })
    normalized = [segment for segment in normalized if segment["text"]]
    from skald.ai import inhabit

    narrator_at = [index for index, segment in enumerate(normalized) if segment["speaker"] == NARRATOR]
    feelings = inhabit([normalized[index]["text"] for index in narrator_at])
    if feelings:
        for index, feeling in zip(narrator_at, feelings):
            normalized[index]["emotion"] = feeling
    with connect() as conn:
        cast_rows = conn.execute(
            "SELECT name, role, trait, voice_hint FROM character WHERE book_id = ?",
            (book_id,),
        ).fetchall()
        known = {str(row["name"]) for row in cast_rows}
        for segment in normalized:
            speaker = segment["speaker"]
            if speaker in known:
                continue
            role = "narrator" if speaker == NARRATOR else "speaker"
            conn.execute(
                """
                INSERT INTO character(character_id, book_id, name, role, trait, voice_hint)
                VALUES (?, ?, ?, ?, '', '')
                """,
                (_character_id(book_id, speaker), book_id, speaker, role),
            )
            known.add(speaker)
        cast_rows = conn.execute(
            "SELECT character_id, name, role, trait, voice_hint FROM character WHERE book_id = ?",
            (book_id,),
        ).fetchall()
        saved_rows = conn.execute(
            """
            SELECT c.name, v.voice_name, v.rate_offset
            FROM character c JOIN character_voice v ON v.character_id = c.character_id
            WHERE c.book_id = ?
            """,
            (book_id,),
        ).fetchall()
        cast = [dict(row) for row in cast_rows]
        saved = {
            row["name"]: {"voice_name": row["voice_name"], "rate_offset": row["rate_offset"]}
            for row in saved_rows
        }
        chapter_title = str(chapter["title"]).strip()
        folded = re.sub(r"\s+", " ", chapter_title).casefold()
        marked = False
        if folded:
            for segment in normalized[:4]:
                if re.sub(r"\s+", " ", segment["text"]).casefold() == folded:
                    segment["heading"] = True
                    marked = True
                    break
            if not marked:
                normalized.insert(0, {"speaker": NARRATOR, "emotion": "calm", "text": chapter_title, "heading": True})
        chapter_summary = str(chapter["summary"])
        chapter_mood = str(chapter["mood"])
        language_row = conn.execute("SELECT language FROM book WHERE book_id = ?", (book_id,)).fetchone()
        language = str(language_row["language"] or "") if language_row else ""
    installed = voices if voices is not None else list_voices()
    assignment = assign_voices(cast, installed, saved, language=language)
    segments = _decorate(normalized, assignment)
    for segment, starts in zip(segments, paragraph_breaks(body, [segment["text"] for segment in segments])):
        segment["paragraph"] = starts
    return {
        "ok": True,
        "position": position,
        "title": chapter_title,
        "summary": chapter_summary,
        "mood": chapter_mood,
        "analysis": mode,
        "segments": segments,
    }
