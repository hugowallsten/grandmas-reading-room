"""Dela rå text i kapitel utan att gissa handlingen."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from skald.i18n import t

_HEADING = re.compile(
    r"^(?:#{1,3}[ \t]+\S.*|(?:kapitel|chapter|kap\.)[ \t]+(?:\d+|[IVXLCDM]+)\b.*|del[ \t]+\d+\b.*)$",
    re.IGNORECASE,
)


@dataclass
class ChapterDraft:
    position: int
    title: str
    body: str


def normalize(text: str) -> str:
    cleaned = (text or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def from_html(text: str) -> str:
    if "<" not in text or not re.search(r"<(p|div|html|br|h1|h2|body)\b", text, re.IGNORECASE):
        return text
    stripped = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    stripped = re.sub(r"(?i)<br\s*/?>", "\n", stripped)
    stripped = re.sub(r"(?i)</p>", "\n\n", stripped)

    def heading(match: re.Match[str]) -> str:
        return "\n\n" + ("#" * int(match.group(1))) + " "

    stripped = re.sub(r"(?i)<h([1-3])[^>]*>", heading, stripped)
    stripped = re.sub(r"(?i)</h[1-3]>", "\n\n", stripped)
    stripped = re.sub(r"(?s)<[^>]+>", "", stripped)
    return html.unescape(stripped)


def is_heading(line: str) -> bool:
    return bool(_HEADING.match((line or "").strip()))


def clean_heading(line: str) -> str:
    title = re.sub(r"^#{1,3}[ \t]+", "", (line or "").strip()).strip()
    return title[:120] or t("split.chapter")


def guess_language(text: str) -> str:
    if re.search(r"[åäöÅÄÖ]", text or ""):
        return "sv"
    if len(re.findall(r"[A-Za-z]", text or "")) >= 20:
        return "en"
    return ""


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text or ""))


def split_paragraphs(body: str) -> list[str]:
    """Stycken. Tomrad skiljer om texten har tomrader, annars är varje rad ett stycke."""
    text = (body or "").strip()
    if not text:
        return []
    if re.search(r"\n[ \t]*\n", text):
        blocks = re.split(r"\n[ \t]*\n", text)
        joined = (" ".join(line.strip() for line in block.splitlines() if line.strip()) for block in blocks)
        return [block for block in joined if block]
    return [line.strip() for line in text.splitlines() if line.strip()]


def paragraph_breaks(body: str, texts: list[str]) -> list[bool]:
    """Vilka meningar som börjar ett nytt stycke i kapitlet."""
    joined = "\n".join(re.sub(r"\s+", " ", part) for part in split_paragraphs(body))
    cursor = 0
    marks: list[bool] = []
    for text in texts:
        full = re.sub(r"\s+", " ", text or "").strip()
        key = full[:24]
        at = joined.find(key, cursor) if key else -1
        if at < 0:
            marks.append(False)
            continue
        marks.append(cursor > 0 and "\n" in joined[cursor:at])
        cursor = max(at + len(key), at + len(full) - 24)
    return marks


def _chunk(text: str, size: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text.strip()) if part.strip()]
    if not paragraphs:
        return []
    chunks: list[str] = []
    buf: list[str] = []
    length = 0
    for paragraph in paragraphs:
        if buf and length + len(paragraph) > size:
            chunks.append("\n\n".join(buf))
            buf = [paragraph]
            length = len(paragraph)
        else:
            buf.append(paragraph)
            length += len(paragraph)
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks


def _numbered(blocks: list[tuple[str, str]]) -> list[ChapterDraft]:
    drafts: list[ChapterDraft] = []
    for title, body in blocks:
        cleaned = body.strip()
        if not cleaned:
            continue
        drafts.append(ChapterDraft(position=len(drafts) + 1, title=title[:120], body=cleaned))
    return drafts


def split_chapters(text: str, *, bare_chunk: int = 4500) -> list[ChapterDraft]:
    full = normalize(text)
    if not full:
        return []
    lines = full.split("\n")
    seen = False
    preface: list[str] = []
    current_title = ""
    current: list[str] = []
    blocks: list[tuple[str, str]] = []

    def flush() -> None:
        body = "\n".join(current).strip()
        if current_title and body:
            blocks.append((current_title, body))

    for line in lines:
        if is_heading(line):
            if seen:
                flush()
            seen = True
            current_title = clean_heading(line)
            current = []
        elif seen:
            current.append(line)
        else:
            preface.append(line)
    if seen:
        flush()
        preface_text = "\n".join(preface).strip()
        if len(preface_text) > 80:
            blocks.insert(0, (t("split.intro"), preface_text))
        return _numbered(blocks)

    pieces = _chunk(full, bare_chunk)
    if len(pieces) <= 1:
        return _numbered([(t("split.whole"), full)])
    return _numbered([(t("split.part", index=index), piece) for index, piece in enumerate(pieces, start=1)])


_CONTENTS = re.compile(
    r"^(innehåll|innehållsförteckning|contents|table of contents|copyright|impressum|kolofon|register|index)\b",
    re.IGNORECASE,
)
_COVER = re.compile(r"^(omslag|titelsida|cover|title page)\b", re.IGNORECASE)


def _toc_line(line: str) -> bool:
    text = (line or "").strip()
    if re.search(r"\.{2,}\s*\d{1,4}$", text):
        return True
    if re.fullmatch(r"(?:kapitel|chapter|del|part|kap\.)\s+\d+[a-z]?", text, flags=re.IGNORECASE):
        return False
    return bool(re.search(r"\b\d+\b.+\s\d{1,4}$", text)) and len(text) < 90


def is_contents(title: str, body: str) -> bool:
    heading = (title or "").strip()
    if _CONTENTS.match(heading) or _toc_line(heading):
        return True
    lines = [line.strip() for line in (body or "").splitlines() if line.strip()]
    if len(lines) < 4:
        return False
    hits = sum(1 for line in lines if _toc_line(line))
    return hits >= max(3, int(len(lines) * 0.6))


def is_cover_page(title: str) -> bool:
    return bool(_COVER.match((title or "").strip()))


def apply_index(drafts: list[ChapterDraft], keep: set[int] | None = None) -> list[ChapterDraft]:
    """Tar bort innehållsförteckning och titelsida. keep är Ollamas urval av positioner."""
    reading = [draft for draft in drafts if not is_contents(draft.title, draft.body) and not is_cover_page(draft.title)]
    if not reading:
        reading = [draft for draft in drafts if not is_contents(draft.title, draft.body)] or list(drafts)
    if keep:
        shown = {draft.position for draft in drafts[:40]}
        chosen = [draft for draft in reading if draft.position not in shown or draft.position in keep]
        if chosen:
            reading = chosen
    return _numbered([(draft.title, draft.body) for draft in reading])


def suggest_position(chapters: list[ChapterDraft]) -> int:
    skip = re.compile(r"^(förord|preface|inledning|innehåll|prolog)\b", re.IGNORECASE)
    for chapter in chapters:
        if not skip.match(chapter.title.strip()):
            return chapter.position
    return chapters[0].position if chapters else 1
