"""Böcker, kapitel, roller och röstval. En sak per tabell."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from skald.paths import db_path, ensure_home

_SCHEMA = """
CREATE TABLE IF NOT EXISTS book (
  book_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  about TEXT NOT NULL DEFAULT '',
  tone TEXT NOT NULL DEFAULT '',
  language TEXT NOT NULL DEFAULT '',
  source_name TEXT NOT NULL DEFAULT '',
  word_count INTEGER NOT NULL DEFAULT 0 CHECK (word_count >= 0),
  analysis TEXT NOT NULL DEFAULT 'heuristic' CHECK (analysis IN ('heuristic', 'ai')),
  suggested_position INTEGER NOT NULL DEFAULT 1 CHECK (suggested_position >= 1),
  cover_path TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  analyzed_at TEXT
);

CREATE TABLE IF NOT EXISTS chapter (
  chapter_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  position INTEGER NOT NULL CHECK (position >= 1),
  title TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '',
  mood TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL,
  UNIQUE (book_id, position),
  CONSTRAINT fk_chapter_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE TABLE IF NOT EXISTS character (
  character_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('narrator', 'speaker')),
  trait TEXT NOT NULL DEFAULT '',
  voice_hint TEXT NOT NULL DEFAULT '',
  UNIQUE (book_id, name),
  CONSTRAINT fk_character_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE TABLE IF NOT EXISTS character_voice (
  character_id TEXT PRIMARY KEY,
  voice_name TEXT NOT NULL,
  rate_offset INTEGER NOT NULL DEFAULT 0,
  CONSTRAINT fk_voice_character FOREIGN KEY (character_id) REFERENCES character(character_id)
);

CREATE TABLE IF NOT EXISTS book_image (
  image_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  position INTEGER NOT NULL CHECK (position >= 1),
  kind TEXT NOT NULL CHECK (kind IN ('page', 'figure')),
  image_path TEXT NOT NULL,
  anchor_text TEXT NOT NULL DEFAULT '',
  width INTEGER NOT NULL DEFAULT 0 CHECK (width >= 0),
  height INTEGER NOT NULL DEFAULT 0 CHECK (height >= 0),
  UNIQUE (book_id, position),
  CONSTRAINT fk_book_image_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE INDEX IF NOT EXISTS idx_chapter_book ON chapter(book_id, position);
CREATE INDEX IF NOT EXISTS idx_character_book ON character(book_id);
CREATE INDEX IF NOT EXISTS idx_book_image_book ON book_image(book_id, position);

CREATE TABLE IF NOT EXISTS section_artifact (
  artifact_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  chapter_position INTEGER NOT NULL CHECK (chapter_position >= 1),
  kind TEXT NOT NULL CHECK (kind IN ('explain', 'simpler', 'metaphor', 'research', 'question')),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT fk_artifact_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE INDEX IF NOT EXISTS idx_artifact_chapter ON section_artifact(book_id, chapter_position, created_at);

CREATE TABLE IF NOT EXISTS page_mark (
  mark_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  chapter_position INTEGER NOT NULL CHECK (chapter_position >= 1),
  kind TEXT NOT NULL CHECK (kind IN ('note', 'highlight', 'rewrite', 'search', 'table')),
  quote TEXT NOT NULL,
  comment TEXT NOT NULL DEFAULT '',
  body TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  CONSTRAINT fk_page_mark_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE INDEX IF NOT EXISTS idx_page_mark_chapter ON page_mark(book_id, chapter_position, created_at);

CREATE TABLE IF NOT EXISTS caption (
  caption_id TEXT PRIMARY KEY,
  book_id TEXT NOT NULL,
  position INTEGER NOT NULL CHECK (position >= 1),
  start_ms INTEGER NOT NULL CHECK (start_ms >= 0),
  end_ms INTEGER NOT NULL CHECK (end_ms >= start_ms),
  body TEXT NOT NULL,
  UNIQUE (book_id, position),
  CONSTRAINT fk_caption_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);

CREATE INDEX IF NOT EXISTS idx_caption_book ON caption(book_id, position);

CREATE TABLE IF NOT EXISTS book_goal (
  book_id TEXT PRIMARY KEY,
  goal_loops INTEGER NOT NULL DEFAULT 10 CHECK (goal_loops BETWEEN 1 AND 99),
  listen_count INTEGER NOT NULL DEFAULT 0 CHECK (listen_count >= 0),
  read_stamps TEXT NOT NULL DEFAULT '',
  CONSTRAINT fk_book_goal_book FOREIGN KEY (book_id) REFERENCES book(book_id)
);
"""


def _migrate(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(book)")}
    if "cover_path" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN cover_path TEXT NOT NULL DEFAULT ''")
    if "source_path" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN source_path TEXT NOT NULL DEFAULT ''")
    if "original_kind" not in columns:
        conn.execute(
            "ALTER TABLE book ADD COLUMN original_kind TEXT NOT NULL DEFAULT 'text' "
            "CHECK (original_kind IN ('text', 'pages', 'flow'))"
        )
    if "author" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN author TEXT NOT NULL DEFAULT ''")
    if "work_date" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN work_date TEXT NOT NULL DEFAULT ''")
    if "difficulty" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN difficulty TEXT NOT NULL DEFAULT ''")
    if "blurb" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN blurb TEXT NOT NULL DEFAULT ''")
    if "media_kind" not in columns:
        conn.execute("ALTER TABLE book ADD COLUMN media_kind TEXT NOT NULL DEFAULT ''")
    goal_columns = {row[1] for row in conn.execute("PRAGMA table_info(book_goal)")}
    if "read_stamps" not in goal_columns:
        conn.execute("ALTER TABLE book_goal ADD COLUMN read_stamps TEXT NOT NULL DEFAULT ''")
    mark_columns = {row[1] for row in conn.execute("PRAGMA table_info(page_mark)")}
    if "page_number" not in mark_columns:
        conn.execute("ALTER TABLE page_mark ADD COLUMN page_number INTEGER NOT NULL DEFAULT 0")
    if "anchor_y" not in mark_columns:
        conn.execute("ALTER TABLE page_mark ADD COLUMN anchor_y REAL NOT NULL DEFAULT 0")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    ensure_home()
    conn = sqlite3.connect(db_path(), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    _migrate(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("BEGIN")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
