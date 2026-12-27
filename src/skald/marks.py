"""Markering i texten. Note, kommentar, eller ett svar från den kopplade modellen."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from skald.ai import prose
from skald.errors import SkaldError
from skald.i18n import t
from skald.glance import _book, _position
from skald.store import connect

_KINDS = {"note", "highlight", "rewrite", "search", "table"}


def _title(kind: str) -> str:
    """Rubriken på markeringen, på språket som visas när den görs."""
    return t(f"mark.title.{kind}")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _quote(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) < 2:
        raise SkaldError(t("mark.select_first"))
    return text[:800]


def list_marks(book_id: str, position: int) -> dict:
    book_id = _book(book_id)
    position = _position(position)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT mark_id, kind, quote, comment, body, created_at, page_number, anchor_y
            FROM page_mark
            WHERE book_id = ? AND chapter_position = ?
            ORDER BY created_at
            """,
            (book_id, position),
        ).fetchall()
    return {"ok": True, "marks": [dict(row) for row in rows]}


def list_notes(book_id: str) -> dict:
    book_id = _book(book_id)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT mark_id, chapter_position, page_number, anchor_y, quote, comment, created_at
            FROM page_mark
            WHERE book_id = ? AND kind = 'note'
            ORDER BY chapter_position, page_number, created_at
            """,
            (book_id,),
        ).fetchall()
    return {"ok": True, "notes": [dict(row) for row in rows]}


def delete_mark(book_id: str, mark_id: str) -> dict:
    book_id = _book(book_id)
    mark_id = re.sub(r"[^0-9a-f]", "", str(mark_id or "").lower())
    if len(mark_id) < 8:
        raise SkaldError(t("mark.note_missing"))
    with connect() as conn:
        gone = conn.execute(
            "DELETE FROM page_mark WHERE book_id = ? AND mark_id = ?",
            (book_id, mark_id),
        ).rowcount
    if not gone:
        raise SkaldError(t("mark.note_missing"))
    return {"ok": True, "mark_id": mark_id}


def add_mark(
    book_id: str,
    position: int,
    kind: str,
    quote: str,
    comment: str = "",
    body: str = "",
    page: int = 0,
    anchor_y: float = 0,
) -> dict:
    book_id = _book(book_id)
    position = _position(position)
    kind = str(kind or "")
    if kind not in _KINDS:
        raise SkaldError(t("mark.kinds"))
    quote = _quote(quote)
    comment = re.sub(r"\s+", " ", str(comment or "")).strip()[:500]
    body = str(body or "").strip()[:6000]
    try:
        page_number = max(0, int(page or 0))
    except (TypeError, ValueError):
        page_number = 0
    try:
        place_y = float(anchor_y or 0)
    except (TypeError, ValueError):
        place_y = 0
    place_y = max(0, min(0.92, place_y))
    mark_id = uuid.uuid4().hex
    created_at = _now()
    with connect() as conn:
        if conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone() is None:
            raise SkaldError(t("book.missing"))
        conn.execute(
            """
            INSERT INTO page_mark(
                mark_id, book_id, chapter_position, kind, quote, comment, body, created_at, page_number, anchor_y
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (mark_id, book_id, position, kind, quote, comment, body, created_at, page_number, place_y),
        )
    return {
        "ok": True,
        "mark": {
            "mark_id": mark_id,
            "kind": kind,
            "quote": quote,
            "comment": comment,
            "body": body,
            "title": _title(kind),
            "created_at": created_at,
            "page_number": page_number,
            "anchor_y": place_y,
            "chapter_position": position,
        },
    }


def web_notes(query: str) -> str:
    """Korta träffar från nätet. Ingen nyckel, och inget mer än frågan skickas."""
    question = re.sub(r"\s+", " ", str(query or "")).strip()[:180]
    if len(question) < 2:
        return ""
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode({
        "q": question,
        "format": "json",
        "no_html": "1",
        "no_redirect": "1",
        "skip_disambig": "1",
    })
    request = urllib.request.Request(url, headers={"User-Agent": "Hoglasaren/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read(80_000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return ""
    if not isinstance(payload, dict):
        return ""
    lines = []
    abstract = str(payload.get("AbstractText") or "").strip()
    if abstract:
        lines.append(abstract[:500])
    for topic in (payload.get("RelatedTopics") or [])[:4]:
        if isinstance(topic, dict):
            text = str(topic.get("Text") or "").strip()
            if text:
                lines.append(text[:240])
    return "\n".join(lines)[:1600]


def _answer(task: str, quote: str, prompt: str, page_text: str = "") -> str:
    asked = re.sub(r"\s+", " ", str(prompt or "")).strip()[:500]
    page = re.sub(r"\s+", " ", str(page_text or "")).strip()[:6000]
    seen = f"\n\nSidan du ser:\n{page}" if page else ""
    if task == "search":
        notes = web_notes(asked or quote)
        extra = f"\n\nTräffar från nätet:\n{notes}" if notes else "\n\nSökningen gav inga träffar. Säg det."
        task_line = "Sökfrågan gäller sidan. Svara kort utifrån träffarna och sidan. Hitta inte på en källa."
    elif task == "question":
        extra = ""
        task_line = asked or "Svara på frågan utifrån sidan du ser."
    elif task == "table":
        extra = ""
        task_line = "Gör en markdown-tabell av innehållet. Bara tabellen, med en rubrikrad."
    else:
        extra = ""
        task_line = "Skriv om den markerade texten så den blir enklare att läsa. Behåll det som sägs. Använd bara den markerade texten, inte hela sidan."
    spoken = prose(
        "Du är copilot i en högläsare. Svara kort, och håll dig till sidan du fick. " + t("ai.answer_in"),
        f"{task_line}\n\nMarkerad text:\n{quote}{seen}{extra}",
        timeout=50,
    )
    if spoken:
        return spoken[:6000]
    if task == "table":
        return "| Text |\n| --- |\n| " + quote.replace("|", "/") + " |"
    return quote


def selection_ai(book_id: str, position: int, quote: str, task: str, prompt: str = "", page_text: str = "") -> dict:
    task = str(task or "question")
    if task not in {"rewrite", "search", "table", "question"}:
        raise SkaldError(t("mark.tasks"))
    kept = "rewrite" if task == "question" else task
    return add_mark(book_id, position, kept, quote, prompt, _answer(task, _quote(quote), prompt, page_text))
