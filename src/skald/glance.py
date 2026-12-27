"""Förklaring av en bild eller ett avsnitt. Svaret blir en anteckning på sidan."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from skald.ai import prose
from skald.errors import SkaldError
from skald.i18n import t
from skald.paths import home
from skald.settings import load
from skald.store import connect

_KINDS = ("explain", "simpler", "metaphor", "research", "question")


def _title(kind: str) -> str:
    """Rubriken på anteckningen, på språket som visas när den skrivs."""
    return t(f"glance.title.{kind}")
_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
_VOICE = (
    "Du är berättarrösten i en bok. Läsaren ska förstå utan att anstränga sig. "
    "Börja med en mening som säger vad det är. "
    "Fortsätt med högst tre korta meningar. "
    "Säg det konkreta före det abstrakta. "
    "Ett exempel slår en definition. "
    "Använd ord en läsare redan kan. "
    "Om du inte vet, säg det i en mening och hitta inte på en källa."
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _book(book_id: str) -> str:
    found = str(book_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{4,80}", found):
        raise SkaldError(t("book.missing"))
    return found


def _position(value) -> int:
    try:
        position = int(value)
    except (TypeError, ValueError) as exc:
        raise SkaldError(t("section.pick")) from exc
    if position < 1:
        raise SkaldError(t("section.pick"))
    return position


def image_file(rel: str) -> Path:
    cleaned = str(rel or "").replace("\\", "/").lstrip("/")
    if not cleaned.startswith("images/"):
        raise SkaldError(t("image.missing"))
    target = (home() / cleaned).resolve()
    root = (home() / "images").resolve()
    if root != target and root not in target.parents:
        raise SkaldError(t("image.missing"))
    if not target.is_file() or target.suffix.lower() not in _MIME:
        raise SkaldError(t("image.missing"))
    if target.stat().st_size > 8_000_000:
        raise SkaldError(t("image.too_big"))
    return target


def _clip(text: str, limit: int = 280) -> str:
    words = re.sub(r"\s+", " ", str(text or "")).strip().split()
    return " ".join(words[:40])[:limit]


def _fallback(kind: str, text: str, question: str) -> str:
    bit = _clip(text) or t("glance.this_section")
    if kind == "explain":
        return t("glance.fallback.explain")
    if kind == "simpler":
        return bit
    if kind == "metaphor":
        return t("glance.fallback.metaphor", bit=bit)
    if kind == "research":
        return t("glance.fallback.research", bit=bit)
    asked = _clip(question, 120)
    return t("glance.fallback.asked", asked=asked, bit=bit) if asked else t("glance.fallback.plain", bit=bit)


def _shape(kind: str, text: str, question: str) -> str:
    settings = load()
    improvise = bool(settings.get("improvise", True))
    limit = "Håll dig till det som står. Lägg inte till något." if not improvise else (
        "Du får lägga till en förklaring som passar, men märk det som en tanke, inte som ett faktum i boken."
    )
    if kind == "explain":
        task = "Beskriv bilden så en läsare förstår den utan att se varje detalj."
    elif kind == "simpler":
        task = "Skriv om avsnittet på ett enklare sätt. Behåll det som sägs."
    elif kind == "metaphor":
        task = "Ge en metafor för avsnittet, och säg sedan i en mening vad metaforen betyder."
    elif kind == "research":
        task = "Säg vad avsnittet handlar om och vad en läsare kan ta med sig. Hitta inte på källor."
    else:
        task = f"Läsaren frågar: {question.strip()[:500]}"
    prompt = f"{task}\n{limit}\n{t('ai.answer_in')}\n\nAvsnitt:\n{str(text or '')[:4000]}"
    spoken = prose(_VOICE, prompt, timeout=50)
    body = re.sub(r"\s+", " ", spoken or "").strip()
    return body[:4000] or _fallback(kind, text, question)


def _save(book_id: str, position: int, kind: str, title: str, body: str) -> dict:
    artifact_id = uuid.uuid4().hex
    created_at = _now()
    with connect() as conn:
        row = conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if row is None:
            raise SkaldError(t("book.missing"))
        conn.execute(
            """
            INSERT INTO section_artifact(artifact_id, book_id, chapter_position, kind, title, body, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (artifact_id, book_id, position, kind, title, body, created_at),
        )
    return {
        "artifact_id": artifact_id,
        "book_id": book_id,
        "chapter_position": position,
        "kind": kind,
        "title": title,
        "body": body,
        "created_at": created_at,
    }


def list_artifacts(book_id: str, position: int) -> dict:
    book_id = _book(book_id)
    position = _position(position)
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT artifact_id, kind, title, body, created_at
            FROM section_artifact
            WHERE book_id = ? AND chapter_position = ?
            ORDER BY created_at
            """,
            (book_id, position),
        ).fetchall()
    return {"ok": True, "artifacts": [dict(row) for row in rows]}


def explain_image(book_id: str, position: int, rel: str) -> dict:
    book_id = _book(book_id)
    position = _position(position)
    path = image_file(rel)
    settings = load()
    body = ""
    if settings.get("use_ai"):
        from skald.mind import look

        seen = look(
            settings,
            _VOICE,
            "Beskriv bilden. Börja med vad den föreställer. Nämn text som syns i den. " + t("ai.answer_in"),
            path.read_bytes(),
            _MIME[path.suffix.lower()],
        )
        body = re.sub(r"\s+", " ", seen or "").strip()[:4000]
    if not body:
        body = _fallback("explain", "", "")
    artifact = _save(book_id, position, "explain", _title("explain"), body)
    return {"ok": True, "artifact": artifact}


def ask_section(book_id: str, position: int, text: str, kind: str, question: str = "") -> dict:
    book_id = _book(book_id)
    position = _position(position)
    kind = str(kind or "question")
    if kind not in _KINDS:
        raise SkaldError(t("glance.kinds"))
    if kind == "question" and not str(question or "").strip():
        raise SkaldError(t("glance.ask_what"))
    title = _title(kind)
    if kind == "question":
        title = _clip(question, 80) or title
    artifact = _save(book_id, position, kind, title, _shape(kind, text, question))
    return {"ok": True, "artifact": artifact}
