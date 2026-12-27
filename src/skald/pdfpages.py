"""PDF pages with PDFium (pypdfium2, Apache-2.0/BSD-3-Clause). PDFium is not thread safe, so take LOCK."""

from __future__ import annotations

import ctypes
import threading
from contextlib import contextmanager
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

LOCK = threading.RLock()
_GRID = 100_000  # page coordinates are measured on a grid this size, then turned into fractions


@contextmanager
def opened(path: Path):
    """The open document. PDFium opens files with an empty password by itself; others raise."""
    with LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            yield doc
        finally:
            doc.close()


def size(page, zoom: float) -> tuple[int, int]:
    width, height = page.get_size()
    return max(1, int(round(width * zoom))), max(1, int(round(height * zoom)))


def draw(page, dest: Path, zoom: float) -> tuple[int, int]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    picture = page.render(scale=zoom).to_pil().convert("RGB")
    picture.save(str(dest))
    return picture.width, picture.height


def text(page) -> str:
    textpage = page.get_textpage()
    try:
        return textpage.get_text_range() or ""
    finally:
        textpage.close()


def _place(page, x: float, y: float) -> tuple[float, float]:
    """A point in the PDF as a fraction of the shown page (rotation and crop box included)."""
    dx, dy = ctypes.c_int(), ctypes.c_int()
    raw.FPDF_PageToDevice(page, 0, 0, _GRID, _GRID, 0, x, y, dx, dy)
    return dx.value / _GRID, dy.value / _GRID


def words(page) -> list[tuple[float, float, float, float, str]]:
    """(left, top, right, bottom, word), all as fractions of the page."""
    textpage = page.get_textpage()
    found: list[tuple[float, float, float, float, str]] = []
    letters: list[str] = []
    box: list[float] = []

    def close_word() -> None:
        if letters and box:
            found.append((box[0], box[1], box[2], box[3], "".join(letters)))
        letters.clear()
        box.clear()

    try:
        for index in range(textpage.count_chars()):
            code = raw.FPDFText_GetUnicode(textpage, index)
            letter = chr(code) if 0 < code < 0x110000 and not 0xD800 <= code < 0xE000 else ""
            if not letter or letter.isspace():
                close_word()
                continue
            left, bottom, right, top = textpage.get_charbox(index, loose=True)
            x0, y0 = _place(page, left, top)
            x1, y1 = _place(page, right, bottom)
            here = [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
            if box:
                middle = (here[1] + here[3]) / 2
                if not box[1] <= middle <= box[3]:  # a new line without a space between
                    close_word()
            letters.append(letter)
            if not box:
                box.extend(here)
            else:
                box[:] = [min(box[0], here[0]), min(box[1], here[1]), max(box[2], here[2]), max(box[3], here[3])]
        close_word()
    finally:
        textpage.close()
    return found
