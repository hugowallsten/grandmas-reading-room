"""Ett varv är en hel lyssning. Nivån är antalet varv. Målet gör boken läst.

Varje varv stämplas med dagens datum, som på ett lånekort. De senaste stämplarna sparas.
"""

from __future__ import annotations

import re
from datetime import date

from skald.errors import SkaldError
from skald.i18n import t
from skald.store import connect

STAMPS_KEPT = 6
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_stamps(raw) -> list[str]:
    """Datumen på lånekortet, äldst först. Skräp i kolumnen ger en tom lista."""
    found = [part for part in str(raw or "").split(",") if _DATE.match(part)]
    return found[-STAMPS_KEPT:]


def _pack(goal: int, listens: int, stamps="") -> dict:
    goal = max(1, min(99, int(goal)))
    listens = max(0, int(listens))
    dates = parse_stamps(stamps)
    return {
        "ok": True,
        "goal_loops": goal,
        "listen_count": listens,
        "level": listens,
        "read": listens >= goal,
        "stamps": dates,
        "last_read": dates[-1] if dates else "",
    }


def _row(conn, book_id: str):
    return conn.execute(
        "SELECT goal_loops, listen_count, read_stamps FROM book_goal WHERE book_id = ?",
        (book_id,),
    ).fetchone()


def read_progress(book_id: str) -> dict:
    with connect() as conn:
        row = _row(conn, book_id)
    if row is None:
        return _pack(10, 0)
    return _pack(row["goal_loops"], row["listen_count"], row["read_stamps"])


def set_goal(book_id: str, goal) -> dict:
    try:
        wanted = int(goal)
    except (TypeError, ValueError):
        wanted = 10
    wanted = max(1, min(99, wanted))
    with connect() as conn:
        book = conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if book is None:
            raise SkaldError(t("book.missing"))
        conn.execute(
            """
            INSERT INTO book_goal (book_id, goal_loops, listen_count)
            VALUES (?, ?, 0)
            ON CONFLICT(book_id) DO UPDATE SET goal_loops = excluded.goal_loops
            """,
            (book_id, wanted),
        )
        row = _row(conn, book_id)
    packed = _pack(row["goal_loops"], row["listen_count"], row["read_stamps"])
    packed["book_id"] = book_id
    return packed


def finish_loop(book_id: str, today: date | None = None) -> dict:
    stamp = (today or date.today()).isoformat()
    with connect() as conn:
        book = conn.execute("SELECT book_id FROM book WHERE book_id = ?", (book_id,)).fetchone()
        if book is None:
            raise SkaldError(t("book.missing"))
        before = _row(conn, book_id)
        stamps = ",".join((parse_stamps(before["read_stamps"]) if before else [])[-(STAMPS_KEPT - 1):] + [stamp])
        conn.execute(
            """
            INSERT INTO book_goal (book_id, goal_loops, listen_count, read_stamps)
            VALUES (?, 10, 1, ?)
            ON CONFLICT(book_id) DO UPDATE SET listen_count = listen_count + 1, read_stamps = excluded.read_stamps
            """,
            (book_id, stamps),
        )
        row = _row(conn, book_id)
    packed = _pack(row["goal_loops"], row["listen_count"], row["read_stamps"])
    packed["book_id"] = book_id
    packed["just_read"] = packed["listen_count"] == packed["goal_loops"]
    return packed
