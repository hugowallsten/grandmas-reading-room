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
from skald.glance import _book, _position
from skald.store import connect

_KINDS = {"note", "highlight", "rewrite", "search", "table"}
_TITLES = {
    "note": "Note",
    "highlight": "Markering",
    "rewrite": "Omskrivning",
    "search": "Från nätet",
    "table": "Tabell",
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _quote(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) < 2:
        raise SkaldError("Markera en bit text först.")
    return text[:800]


def list_marks(book_id: str, position: int) -> dict:
    book_id = _book(book_id)
    position = _position(position)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT mark_id, kind, quote, comment, body, created_at
            FROM page_mark
            WHERE book_id = ? AND chapter_position = ?
            ORDER BY created_at
            """,
            (book_id, position),
        ).fetchall()
    return {"ok": True, "marks": [dict(row) for row in rows]}


def add_mark(book_id: str, position: int, kind: str, quote: str, comment: str = "", body: str = "") -> dict:
    book_id = _book(book_id)
    position = _position(position)
    kind = str(kind or "")
    if kind not in _KINDS:
        raise SkaldError("Välj note, markering eller AI.")
    quote = _quote(quote)
    comment = re.sub(r"\s+", " ", str(comment or "")).strip()[:500]
    body = str(body or "").strip()[:6000]
    mark_id = uuid.uuid4().hex
    created_at = _now()
    with connect() as conn:
        if conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone() is None:
            raise SkaldError("Boken finns inte.")
        conn.execute(
            """
            INSERT INTO page_mark(mark_id, book_id, chapter_position, kind, quote, comment, body, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (mark_id, book_id, position, kind, quote, comment, body, created_at),
        )
    return {
        "ok": True,
        "mark": {
            "mark_id": mark_id,
            "kind": kind,
            "quote": quote,
            "comment": comment,
            "body": body,
            "title": _TITLES[kind],
            "created_at": created_at,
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


def _answer(task: str, quote: str, prompt: str) -> str:
    asked = re.sub(r"\s+", " ", str(prompt or "")).strip()[:500]
    if task == "search":
        notes = web_notes(asked or quote)
        extra = f"\n\nTräffar från nätet:\n{notes}" if notes else "\n\nSökningen gav inga träffar. Säg det."
        task_line = "Svara på frågan med hjälp av avsnittet och träffarna. Hitta inte på en källa."
    elif task == "table":
        extra = ""
        task_line = "Gör en markdown-tabell av innehållet. Bara tabellen, med en rubrikrad."
    else:
        extra = ""
        task_line = asked or "Skriv om avsnittet så det blir enklare att läsa. Behåll det som sägs."
    spoken = prose(
        "Du är copilot i en högläsare. Svara på svenska, kort, och håll dig till texten du fick.",
        f"{task_line}\n\nMarkerad text:\n{quote}{extra}",
        timeout=50,
    )
    if spoken:
        return spoken[:6000]
    if task == "table":
        return "| Text |\n| --- |\n| " + quote.replace("|", "/") + " |"
    return quote


def selection_ai(book_id: str, position: int, quote: str, task: str, prompt: str = "") -> dict:
    task = str(task or "rewrite")
    if task not in {"rewrite", "search", "table"}:
        raise SkaldError("Välj omskrivning, sök eller tabell.")
    return add_mark(book_id, position, task, quote, prompt, _answer(task, _quote(quote), prompt))
