"""Gör en bok av en fil. Text, PDF, Word och EPUB blir samma slags text."""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from skald.errors import SkaldError
from skald.i18n import t
from skald.textsplit import from_html, normalize, word_count

TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text", ".html", ".htm", ".rst"}
BOOK_SUFFIXES = TEXT_SUFFIXES | {".pdf", ".docx", ".epub"}


def tidy(text: str) -> str:
    cleaned = (text or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"(\w)-\n(\w)", r"\1\2", cleaned)
    kept = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if re.fullmatch(r"\d{1,4}", stripped):
            continue
        kept.append(stripped)
    return normalize("\n".join(kept))


def decode_text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def pdf_cover(path: Path) -> tuple[bytes, str] | None:
    """Största bilden på första sidan, om den är stor nog att vara ett omslag."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        page = reader.pages[0]
        images = list(getattr(page, "images", []) or [])
    except Exception:
        return None
    best: tuple[bytes, str] | None = None
    for image in images:
        data = getattr(image, "data", b"") or b""
        if len(data) < 8_000:
            continue
        name = str(getattr(image, "name", "") or "").lower()
        mime = "image/png" if name.endswith(".png") or data.startswith(b"\x89PNG") else "image/jpeg"
        if best is None or len(data) > len(best[0]):
            best = (data, mime)
    return best


def pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SkaldError(t("doc.pdf_needs_pypdf")) from exc
    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise SkaldError(t("doc.pdf_open")) from exc
    if reader.is_encrypted:
        try:
            opened = reader.decrypt("")
        except Exception as exc:
            raise SkaldError(t("doc.pdf_locked")) from exc
        if not opened:
            raise SkaldError(t("doc.pdf_locked"))
    marks: dict[int, list[str]] = {}

    def walk(items, level: int = 1) -> None:
        for item in items or []:
            if isinstance(item, list):
                walk(item, min(level + 1, 3))
                continue
            title = str(getattr(item, "title", "") or "").strip()
            if not title:
                continue
            try:
                page = int(reader.get_destination_page_number(item))
            except Exception:
                continue
            marks.setdefault(page, []).append(f"{'#' * level} {title}")

    try:
        walk(reader.outline)
    except Exception:
        pass
    pages: list[str] = []
    for index, page in enumerate(reader.pages):
        try:
            raw = page.extract_text() or ""
        except Exception:
            raw = ""
        heading = "\n".join(marks.get(index, []))
        pages.append(f"{heading}\n{raw}".strip())
    text = tidy("\n\n".join(part for part in pages if part))
    if word_count(text) < 8:
        raise SkaldError(t("doc.pdf_no_text"))
    return text


def _heading_prefix(style: str) -> str:
    if not re.search(r"heading|rubrik", style or "", re.IGNORECASE):
        return ""
    match = re.search(r"(\d)", style)
    level = min(3, int(match.group(1))) if match else 1
    return "#" * level + " "


def docx_text(path: Path) -> str:
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(path) as archive:
            raw = archive.read("word/document.xml")
    except (OSError, KeyError, zipfile.BadZipFile) as exc:
        raise SkaldError(t("doc.word_open")) from exc
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise SkaldError(t("doc.word_read")) from exc
    lines = []
    for paragraph in root.iter(word + "p"):
        style = ""
        props = paragraph.find(word + "pPr")
        if props is not None:
            node = props.find(word + "pStyle")
            if node is not None:
                style = node.get(word + "val") or ""
        text = "".join(node.text or "" for node in paragraph.iter(word + "t")).strip()
        if text:
            lines.append(_heading_prefix(style) + text)
    cleaned = tidy("\n".join(lines))
    if word_count(cleaned) < 8:
        raise SkaldError(t("doc.word_no_text"))
    return cleaned


def epub_spine(archive: zipfile.ZipFile) -> list[str]:
    """Html-filerna i läsordning, som sökvägar i zip-arkivet."""
    try:
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
    except (KeyError, ElementTree.ParseError) as exc:
        raise SkaldError(t("doc.epub_no_toc")) from exc
    rootfile = ""
    for node in container.iter():
        if _local(node.tag) == "rootfile":
            rootfile = node.attrib.get("full-path") or ""
            break
    if not rootfile or rootfile not in archive.namelist():
        raise SkaldError(t("doc.epub_no_toc"))
    try:
        opf = ElementTree.fromstring(archive.read(rootfile))
    except ElementTree.ParseError as exc:
        raise SkaldError(t("doc.epub_read")) from exc
    manifest: dict[str, str] = {}
    spine: list[str] = []
    for node in opf.iter():
        name = _local(node.tag)
        if name == "item":
            manifest[node.attrib.get("id", "")] = node.attrib.get("href", "")
        elif name == "itemref":
            spine.append(node.attrib.get("idref", ""))
    base = posixpath.dirname(rootfile)
    names = set(archive.namelist())
    targets = []
    for item_id in spine:
        href = manifest.get(item_id) or ""
        if not href:
            continue
        target = posixpath.normpath(posixpath.join(base, href.split("?", 1)[0]))
        if target not in names:
            continue
        if not target.lower().endswith((".html", ".xhtml", ".htm")):
            continue
        targets.append(target)
    return targets


def epub_text(path: Path) -> str:
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise SkaldError(t("doc.epub_open")) from exc
    with archive:
        parts = [
            from_html(archive.read(target).decode("utf-8", errors="replace"))
            for target in epub_spine(archive)
        ]
    text = tidy("\n\n".join(parts))
    if word_count(text) < 8:
        raise SkaldError(t("doc.epub_no_text"))
    return text


def read_document(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return pdf_text(path)
    if suffix == ".docx":
        return docx_text(path)
    if suffix == ".epub":
        return epub_text(path)
    return decode_text(path.read_bytes())
