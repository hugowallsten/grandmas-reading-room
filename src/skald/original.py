"""Originalet. Källfilen sparas, pdf-sidor blir bilder, bilderna i Word och EPUB plockas ut."""

from __future__ import annotations

import html
import io
import posixpath
import re
import shutil
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import pypdfium2 as pdfium
from PIL import Image

from skald import pdfpages
from skald.paths import images_dir, sources_dir

MAX_PAGES = 400
LOOKAHEAD = 6
MAX_FIGURES = 300
MIN_FIGURE_BYTES = 1_500
MAX_FIGURE_BYTES = 15_000_000
PAGE_ZOOM = 1.5
WEB_IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
PICTURE_SUFFIXES = {".pdf", ".docx", ".epub"}

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
_IMAGEDATA = "{urn:schemas-microsoft-com:vml}imagedata"
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
_IMG = re.compile(
    r"""<(?:img|image|svg:image)\b[^>]*?\s(?:src|xlink:href|href)\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
_TAIL = 400


def original_kind(suffix: str, pictures: int) -> str:
    """text: bara text. pages: pdf-sidor som bilder. flow: text med bilder där de hör hemma."""
    suffix = (suffix or "").lower()
    if pictures <= 0 or suffix not in PICTURE_SUFFIXES:
        return "text"
    return "pages" if suffix == ".pdf" else "flow"


def fold(text: str) -> str:
    return re.sub(r"[^\w]+", " ", (text or "").casefold()).strip()


def anchor(text: str, size: int = 48) -> str:
    """Slutet av texten före en bild, i en form som går att hitta i kapitlet igen."""
    folded = fold(text)
    if len(folded) <= size:
        return folded
    tail = folded[-size:]
    cut = tail.find(" ")
    return tail[cut + 1:] if 0 <= cut < len(tail) - 1 else tail


def place_figures(chapters: list[list[str]], anchors: list[str]) -> list[tuple[int, int]]:
    """(kapitelindex, efter stycke) för varje bild. -1 betyder före första stycket.

    En bild vars text inte hittas följer med den förra bilden, så ordningen håller.
    """
    folded: list[tuple[str, list[int]]] = []
    for paragraphs in chapters:
        parts: list[str] = []
        ends: list[int] = []
        length = 0
        for paragraph in paragraphs:
            part = fold(paragraph)
            if parts:
                length += 1
            length += len(part)
            parts.append(part)
            ends.append(length)
        folded.append((" ".join(parts), ends))

    def locate(key: str, start_chapter: int, start_at: int) -> tuple[int, int, int] | None:
        for chapter in range(start_chapter, len(folded)):
            text, ends = folded[chapter]
            at = text.find(key, start_at if chapter == start_chapter else 0)
            if at < 0:
                continue
            end = at + len(key)
            paragraph = next((index for index, stop in enumerate(ends) if stop >= end), len(ends) - 1)
            return chapter, paragraph, end
        return None

    places: list[tuple[int, int]] = []
    last = (0, -1, 0)
    for key in anchors:
        found = None
        if key and folded:
            found = locate(key, last[0], last[2]) or locate(key, 0, 0)
        if found:
            last = found
        places.append((last[0], last[1]))
    return places


def chapter_pages(titles: list[str], page_texts: list[str]) -> list[int]:
    """Sidan (1-baserad) där varje kapitel börjar. Innehållsförteckningar hoppas över."""
    keys = [fold(title) for title in titles]
    pages = [fold(text)[:240] for text in page_texts]
    listed = [sum(1 for key in keys if key and key in page) for page in pages]
    starts: list[int] = []
    start = 0
    for key in keys:
        found = None
        if key:
            for index in range(start, len(pages)):
                if listed[index] >= 3:
                    continue
                if key in pages[index]:
                    found = index
                    break
        if found is not None:
            start = found
        starts.append(start + 1)
    return starts


def docx_figures(document_xml: bytes, rels_xml: bytes | None) -> list[tuple[str, str]]:
    """(ankare, sökväg i zip) för varje bild i Word-dokumentet, i läsordning."""
    targets: dict[str, str] = {}
    if rels_xml:
        for node in ElementTree.fromstring(rels_xml).iter(_REL):
            if (node.get("TargetMode") or "").lower() == "external":
                continue
            target = node.get("Target") or ""
            if not target:
                continue
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("word", target))
            targets[node.get("Id") or ""] = path
    found: list[tuple[str, str]] = []
    tail = ""
    for node in ElementTree.fromstring(document_xml).iter():
        rid = ""
        if node.tag == _W + "p":
            tail = (tail + "\n")[-_TAIL:]
        elif node.tag == _W + "t":
            tail = (tail + (node.text or ""))[-_TAIL:]
        elif node.tag == _BLIP:
            rid = node.get(_R + "embed") or ""
        elif node.tag == _IMAGEDATA:
            rid = node.get(_R + "id") or ""
        if rid and rid in targets:
            found.append((anchor(tail), targets[rid]))
    return found


def _plain(raw: str) -> str:
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))


def html_figures(raw: str) -> list[tuple[str, str]]:
    """(text före bilden, src) för varje bild i ett html-dokument."""
    body = re.sub(r"(?is)<head\b.*?</head>|<(script|style)\b.*?</\1>|<!--.*?-->", " ", raw or "")
    found: list[tuple[str, str]] = []
    tail = ""
    cursor = 0
    for match in _IMG.finditer(body):
        tail = (tail + _plain(body[cursor:match.start()]))[-_TAIL:]
        cursor = match.end()
        found.append((tail, html.unescape(match.group(1)).strip()))
    return found


def _web_ext(name: str, data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return ".png"
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    ext = Path(name).suffix.lower()
    return ".jpg" if ext == ".jpeg" else ext


def save_figure(data: bytes, name: str, folder: Path, position: int) -> tuple[str, int, int] | None:
    """Sparar en bild som webbläsaren kan visa. Returnerar sökväg relativ till Skalds hem."""
    if not (MIN_FIGURE_BYTES <= len(data) <= MAX_FIGURE_BYTES):
        return None
    ext = _web_ext(name, data)
    width = height = 0
    if ext not in WEB_IMAGES:
        try:
            with Image.open(io.BytesIO(data)) as picture:
                out = io.BytesIO()
                picture.convert("RGBA" if "A" in picture.mode else "RGB").save(out, "PNG")
                width, height = picture.size
        except Exception:
            return None
        data, ext = out.getvalue(), ".png"
    elif ext != ".gif":
        try:
            with Image.open(io.BytesIO(data)) as picture:
                width, height = picture.size
        except Exception:
            pass
    if width and height and (width < 24 or height < 24):
        return None
    dest = folder / f"f{position:04d}{ext}"
    dest.write_bytes(data)
    return f"images/{folder.name}/{dest.name}", width, height


def _page_file(book_id: str, number: int) -> Path:
    return images_dir(book_id) / f"p{number:04d}.png"


def pdf_pages(path: Path, book_id: str) -> list[dict]:
    """Sparar måtten för varje sida, men ritar bara de första sidorna."""
    try:
        with pdfpages.opened(path) as doc:
            rows = []
            for index in range(min(len(doc), MAX_PAGES)):
                page = doc[index]
                dest = _page_file(book_id, index + 1)
                if index < LOOKAHEAD:
                    width, height = pdfpages.draw(page, dest, PAGE_ZOOM)
                else:
                    width, height = pdfpages.size(page, PAGE_ZOOM)
                try:
                    text = pdfpages.text(page)
                except Exception:
                    text = ""
                rows.append({
                    "kind": "page",
                    "image_path": f"images/{book_id}/{dest.name}",
                    "anchor_text": re.sub(r"\s+", " ", text).strip()[:600],
                    "width": width,
                    "height": height,
                })
            return rows
    except pdfium.PdfiumError:
        return []


def ensure_page_files(path: Path, book_id: str, start: int = 1, count: int = LOOKAHEAD) -> list[int]:
    """Ritar sidan man står på och fem sidor framåt. Inte resten av filen."""
    if not path.is_file():
        return []
    first = max(1, int(start or 1))
    span = max(1, min(LOOKAHEAD, int(count or LOOKAHEAD)))
    ready: list[int] = []
    try:
        with pdfpages.opened(path) as doc:
            for number in range(first, min(len(doc), first + span - 1, MAX_PAGES) + 1):
                dest = _page_file(book_id, number)
                if not (dest.is_file() and dest.stat().st_size > 32):
                    pdfpages.draw(doc[number - 1], dest, PAGE_ZOOM)
                ready.append(number)
    except pdfium.PdfiumError:
        return ready
    return ready


def page_words(path: Path, start: int = 1, count: int = 6) -> list[dict]:
    """Ordens platser på några sidor, som andelar av sidan. Inte hela filen."""
    if not path.is_file():
        return []
    first = max(1, int(start or 1))
    last = first + max(1, min(LOOKAHEAD, int(count or LOOKAHEAD))) - 1
    pages: list[dict] = []
    try:
        with pdfpages.opened(path) as doc:
            for number in range(first, min(last, len(doc), MAX_PAGES) + 1):
                try:
                    found = pdfpages.words(doc[number - 1])
                except Exception:
                    found = []
                pages.append({"position": number, "words": [{
                    "t": word,
                    "x": round(max(0, x0), 4),
                    "y": round(max(0, y0), 4),
                    "w": round(max(0.001, x1 - x0), 4),
                    "h": round(max(0.001, y1 - y0), 4),
                } for x0, y0, x1, y1, word in found]})
    except pdfium.PdfiumError:
        return pages
    return pages


def _zip_figures(archive: zipfile.ZipFile, figures: list[tuple[str, str]], book_id: str) -> list[dict]:
    names = set(archive.namelist())
    folder = images_dir(book_id)
    rows: list[dict] = []
    saved: dict[str, tuple[str, int, int] | None] = {}
    for key, target in figures:
        if len(rows) >= MAX_FIGURES:
            break
        if target not in names:
            continue
        if target not in saved:
            try:
                data = archive.read(target)
            except (KeyError, OSError, zipfile.BadZipFile):
                data = b""
            saved[target] = save_figure(data, target, folder, len(saved) + 1) if data else None
        stored = saved[target]
        if stored is None:
            continue
        rows.append({
            "kind": "figure",
            "image_path": stored[0],
            "anchor_text": key,
            "width": stored[1],
            "height": stored[2],
        })
    return rows


def docx_images(path: Path, book_id: str) -> list[dict]:
    with zipfile.ZipFile(path) as archive:
        document = archive.read("word/document.xml")
        try:
            rels = archive.read("word/_rels/document.xml.rels")
        except KeyError:
            rels = None
        return _zip_figures(archive, docx_figures(document, rels), book_id)


def epub_images(path: Path, book_id: str) -> list[dict]:
    from skald.documents import epub_spine

    with zipfile.ZipFile(path) as archive:
        figures: list[tuple[str, str]] = []
        carried = ""
        for target in epub_spine(archive):
            raw = archive.read(target).decode("utf-8", errors="replace")
            base = posixpath.dirname(target)
            for before, src in html_figures(raw):
                if src.startswith(("data:", "http:", "https:", "//")):
                    continue
                clean = src.split("#", 1)[0].split("?", 1)[0]
                if not clean:
                    continue
                figures.append((anchor(carried + " " + before), posixpath.normpath(posixpath.join(base, clean))))
            carried = (carried + " " + _plain(raw))[-_TAIL:]
        return _zip_figures(archive, figures, book_id)


def build_original(book_id: str, file: Path) -> dict:
    """Kopierar källan till Skalds hem och plockar ut sidor eller bilder."""
    suffix = file.suffix.lower()
    dest = sources_dir() / f"{book_id}{suffix}"
    if not (dest.exists() and dest.samefile(file)):
        shutil.copyfile(file, dest)
    source_path = f"sources/{dest.name}"
    rows: list[dict] = []
    try:
        if suffix == ".pdf":
            rows = pdf_pages(dest, book_id)
        elif suffix == ".docx":
            rows = docx_images(dest, book_id)
        elif suffix == ".epub":
            rows = epub_images(dest, book_id)
    except Exception:
        rows = []
    kind = original_kind(suffix, len(rows))
    if kind == "text":
        rows = []
        folder = dest.parent.parent / "images" / book_id
        if folder.is_dir():
            shutil.rmtree(folder, ignore_errors=True)
    return {"source_path": source_path, "original_kind": kind, "images": rows}
