from skald.library import import_sample
from skald.progress import finish_loop, read_progress, set_goal


def test_ten_loops_reads_the_book_and_each_loop_raises_the_level():
    book_id = import_sample()["book"]["book_id"]
    assert read_progress(book_id)["level"] == 0
    assert read_progress(book_id)["goal_loops"] == 10
    set_goal(book_id, 2)
    first = finish_loop(book_id)
    assert first["level"] == 1
    assert first["read"] is False
    second = finish_loop(book_id)
    assert second["level"] == 2
    assert second["read"] is True
    assert second["just_read"] is True
    third = finish_loop(book_id)
    assert third["level"] == 3
    assert third["just_read"] is False


def test_each_loop_stamps_the_loan_card_and_keeps_the_latest():
    from datetime import date, timedelta

    from skald.library import get_book, list_books
    from skald.progress import STAMPS_KEPT

    book_id = import_sample()["book"]["book_id"]
    assert read_progress(book_id)["stamps"] == []
    assert read_progress(book_id)["last_read"] == ""
    start = date(2026, 3, 1)
    for day in range(STAMPS_KEPT + 2):
        done = finish_loop(book_id, today=start + timedelta(days=day))
    assert len(done["stamps"]) == STAMPS_KEPT
    assert done["stamps"][0] == "2026-03-03"
    assert done["last_read"] == "2026-03-08"
    assert done["level"] == STAMPS_KEPT + 2
    row = next(book for book in list_books()["books"] if book["book_id"] == book_id)
    assert row["stamps"] == done["stamps"]
    assert row["last_read"] == "2026-03-08"
    assert "read_stamps" not in row
    assert get_book(book_id)["book"]["last_read"] == "2026-03-08"
    assert set_goal(book_id, 4)["stamps"] == done["stamps"]


def test_an_older_library_gets_the_stamp_column_and_junk_is_ignored():
    import sqlite3

    from skald.paths import db_path
    from skald.progress import parse_stamps
    from skald.store import connect

    book_id = import_sample()["book"]["book_id"]
    finish_loop(book_id)
    conn = sqlite3.connect(db_path())
    conn.execute("ALTER TABLE book_goal DROP COLUMN read_stamps")
    conn.commit()
    conn.close()
    with connect() as conn:
        assert "read_stamps" in {row[1] for row in conn.execute("PRAGMA table_info(book_goal)")}
    progress = read_progress(book_id)
    assert progress["level"] == 1
    assert progress["stamps"] == []
    assert parse_stamps("2026-01-02,skräp,,2026-13-99x,2026-02-03") == ["2026-01-02", "2026-02-03"]
