from pathlib import Path
import hashlib
import sqlite3
import struct
import zipfile
import zlib

import pytest

from pdfmake import make_pdf
from skald.library import get_original, import_file, prepare_chapter
from skald.original import (
    anchor,
    chapter_pages,
    docx_figures,
    html_figures,
    original_kind,
    place_figures,
)
from skald.textsplit import paragraph_breaks, split_paragraphs


def _png(size: int = 64) -> bytes:
    noise = b""
    seed = b"skald"
    while len(noise) < size * size * 3:
        seed = hashlib.sha256(seed).digest()
        noise += seed
    rows = b"".join(b"\x00" + noise[row * size * 3:(row + 1) * size * 3] for row in range(size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


_DOC_NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)
_RELS = (
    '<?xml version="1.0"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId5" Type="image" Target="media/image1.png"/>'
    '<Relationship Id="rId9" Type="hyperlink" Target="https://example.org" TargetMode="External"/>'
    "</Relationships>"
)


def _docx(path, with_picture: bool = True) -> None:
    picture = '<w:p><w:r><w:drawing><a:blip r:embed="rId5"/></w:drawing></w:r></w:p>' if with_picture else ""
    body = (
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Kapitel 1</w:t></w:r></w:p>'
        "<w:p><w:r><w:t>Elsa stannade på bryggan och lyssnade på vågorna i natten.</w:t></w:r></w:p>"
        f"{picture}"
        "<w:p><w:r><w:t>Sedan gick hon hem längs stigen genom skogen.</w:t></w:r></w:p>"
    )
    document = f'<?xml version="1.0" encoding="UTF-8"?><w:document {_DOC_NS}><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
        archive.writestr("word/_rels/document.xml.rels", _RELS)
        if with_picture:
            archive.writestr("word/media/image1.png", _png())


def test_original_kind_only_promises_pictures_when_there_are_some():
    assert original_kind(".txt", 3) == "text"
    assert original_kind(".md", 0) == "text"
    assert original_kind(".pdf", 0) == "text"
    assert original_kind(".PDF", 4) == "pages"
    assert original_kind(".docx", 1) == "flow"
    assert original_kind(".epub", 2) == "flow"


def test_split_paragraphs_uses_blank_lines_or_single_lines():
    assert split_paragraphs("Ett\nstycke.\n\nAndra stycket.") == ["Ett stycke.", "Andra stycket."]
    assert split_paragraphs("Rad ett.\nRad två.\n") == ["Rad ett.", "Rad två."]
    assert split_paragraphs("  ") == []


def test_paragraph_breaks_mark_new_paragraphs():
    body = "Elsa gick ner till vattnet. Hon satte sig.\n\nVinden kom tillbaka över sjön."
    texts = ["Kapitel 1", "Elsa gick ner till vattnet.", "Hon satte sig.", "Vinden kom tillbaka över sjön."]
    assert paragraph_breaks(body, texts) == [False, False, False, True]


def test_anchor_keeps_whole_words():
    assert anchor("Elsa stannade på bryggan och lyssnade på vågorna i natten.", size=20) == "på vågorna i natten"
    assert anchor("Elsa stannade på bryggan.", size=12) == "på bryggan"
    assert anchor("") == ""


def test_place_figures_puts_pictures_after_their_paragraph_and_keeps_order():
    chapters = [
        ["Elsa stannade på bryggan.", "Hon lyssnade på vågorna."],
        ["Morgonen kom grå.", "Grinden slog igen."],
    ]
    anchors = [
        "",
        anchor("hon lyssnade på vågorna"),
        anchor("morgonen kom grå"),
        "finns inte i texten alls",
    ]
    assert place_figures(chapters, anchors) == [(0, -1), (0, 1), (1, 0), (1, 0)]


def test_chapter_pages_skip_the_contents_page():
    titles = ["Kapitel 1", "Kapitel 2", "Kapitel 3"]
    pages = [
        "Innehåll Kapitel 1 3 Kapitel 2 5 Kapitel 3 7",
        "Kapitel 1 Elsa stannade på bryggan.",
        "Hon gick hem.",
        "Kapitel 2 Morgonen kom.",
        "Kapitel 3 Grinden slog igen.",
    ]
    assert chapter_pages(titles, pages) == [2, 4, 5]
    assert chapter_pages(["Okänt"], ["Bara text."]) == [1]


def test_docx_figures_follow_relationships():
    document = (
        f'<w:document {_DOC_NS}><w:body>'
        "<w:p><w:r><w:t>Före bilden står en mening.</w:t></w:r></w:p>"
        '<w:p><w:r><w:drawing><a:blip r:embed="rId5"/></w:drawing></w:r></w:p>'
        '<w:p><w:r><w:drawing><a:blip r:embed="rId9"/></w:drawing></w:r></w:p>'
        "</w:body></w:document>"
    ).encode()
    found = docx_figures(document, _RELS.encode())
    assert found == [(anchor("Före bilden står en mening."), "word/media/image1.png")]


def test_html_figures_give_text_before_each_picture():
    raw = (
        "<html><head><title>Titel som inte räknas</title></head><body>"
        "<p>Första stycket.</p><img src='../bilder/karta.png' alt=''/>"
        "<p>Andra.</p><svg><image xlink:href=\"ritning.jpg\"/></svg></body></html>"
    )
    found = html_figures(raw)
    assert [src for _, src in found] == ["../bilder/karta.png", "ritning.jpg"]
    assert "Första stycket." in found[0][0]
    assert "Titel" not in found[0][0]
    assert "Andra." in found[1][0]


def test_docx_picture_is_kept_where_it_belongs(tmp_path, skald_home):
    path = tmp_path / "bryggan.docx"
    _docx(path)
    book = import_file(str(path))["book"]
    assert book["original_kind"] == "flow"
    assert book["source_path"] == f"sources/{book['book_id']}.docx"
    assert (skald_home / book["source_path"]).is_file()
    original = get_original(book["book_id"], 1)
    assert original["kind"] == "flow"
    kinds = [block["kind"] for block in original["blocks"]]
    assert kinds == ["text", "figure", "text"]
    figure = original["blocks"][1]
    assert figure["path"].startswith(f"images/{book['book_id']}/")
    assert (skald_home / figure["path"]).is_file()


def test_docx_without_pictures_is_just_text(tmp_path):
    path = tmp_path / "bara-text.docx"
    _docx(path, with_picture=False)
    book = import_file(str(path))["book"]
    assert book["original_kind"] == "text"
    assert get_original(book["book_id"], 1) == {"ok": True, "kind": "text"}


def test_text_file_keeps_its_source_but_no_pictures(tmp_path, skald_home):
    path = tmp_path / "bok.md"
    path.write_text("# Kapitel 1\n\nElsa stannade på bryggan och lyssnade på vågorna i natt.\n", encoding="utf-8")
    book = import_file(str(path))["book"]
    assert book["original_kind"] == "text"
    assert (skald_home / book["source_path"]).read_text(encoding="utf-8").startswith("# Kapitel 1")
    assert not (skald_home / "images" / book["book_id"]).exists()
    assert get_original(book["book_id"], 1)["kind"] == "text"


def test_segments_carry_paragraph_marks(tmp_path):
    path = tmp_path / "bok.txt"
    path.write_text(
        "# Kapitel 1\n\nElsa gick ner till vattnet i kvällen.\n\nVinden kom tillbaka över den mörka sjön.\n",
        encoding="utf-8",
    )
    book = import_file(str(path))["book"]
    segments = prepare_chapter(book["book_id"], 1, voices=[])["segments"]
    assert all("paragraph" in segment for segment in segments)
    assert segments[0]["paragraph"] is False


def test_pdf_without_pictures_is_still_shown_page_by_page(tmp_path, skald_home):
    path = tmp_path / "text.pdf"
    make_pdf(path, [[(48, 72, f"Kapitel {number}", 18), (48, 110, "Elsa stannade på bryggan och lyssnade på vågorna i natt.", 11)] for number in (1, 2)])
    book = import_file(str(path))["book"]
    assert book["original_kind"] == "pages"
    assert (skald_home / book["source_path"]).is_file()
    original = get_original(book["book_id"], 1)
    assert original["kind"] == "pages"
    assert len(original["pages"]) == 2
    assert (skald_home / original["pages"][0]["path"]).read_bytes().startswith(b"\x89PNG")


def test_a_long_pdf_draws_five_pages_ahead(tmp_path, skald_home):
    from skald.library import ensure_pages

    path = tmp_path / "lang.pdf"
    make_pdf(path, [[(48, 72, f"Sida {number}", 18)] for number in range(1, 9)])
    book = import_file(str(path))["book"]
    folder = skald_home / "images" / book["book_id"]
    drawn = sorted(item.name for item in folder.glob("p*.png"))
    assert drawn == [f"p{number:04d}.png" for number in range(1, 7)]
    ready = ensure_pages(book["book_id"], 7, 6)["pages"]
    assert ready == [7, 8]
    assert (folder / "p0008.png").read_bytes().startswith(b"\x89PNG")
    assert not (folder / "p0009.png").exists()


def test_pdf_with_a_picture_becomes_page_images(tmp_path, skald_home):
    path = tmp_path / "bilder.pdf"
    make_pdf(path, [[(48, 72, f"Kapitel {number}", 18), (48, 110, "Elsa stannade på bryggan och lyssnade på vågorna i natt.", 11)] for number in (1, 2)], picture=(48, 140, 200, 200, _png()))
    book = import_file(str(path))["book"]
    assert book["original_kind"] == "pages"
    original = get_original(book["book_id"], 1)
    assert original["kind"] == "pages"
    assert [page["position"] for page in original["pages"]] == [1, 2]
    for page in original["pages"]:
        assert page["path"].endswith(".png")
        assert page["width"] > 0 and page["height"] > 0
        assert (skald_home / page["path"]).read_bytes().startswith(b"\x89PNG")


def test_old_database_gets_the_new_columns(skald_home):
    from skald.store import connect

    conn = sqlite3.connect(skald_home / "skald.db")
    conn.execute(
        "CREATE TABLE book (book_id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    conn.execute("INSERT INTO book(book_id, title, created_at) VALUES ('abcdefabcdef', 'Gammal', 'nu')")
    conn.commit()
    conn.close()
    with connect() as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(book)")}
        row = db.execute("SELECT source_path, original_kind FROM book").fetchone()
    assert {"source_path", "original_kind", "cover_path"} <= columns
    assert (row["source_path"], row["original_kind"]) == ("", "text")


def test_word_boxes_follow_the_text(tmp_path):
    from skald.original import page_words

    path = tmp_path / "ord.pdf"
    make_pdf(path, [[(48, 72, "Första raden här", 12), (48, 300, "Andra", 12)]])
    words = page_words(path)[0]["words"]
    assert [word["t"] for word in words] == ["Första", "raden", "här", "Andra"]
    assert abs(words[0]["x"] - 48 / 420) < 0.01
    assert words[0]["y"] < 72 / 595 < words[0]["y"] + words[0]["h"] * 1.5
    assert words[0]["x"] + words[0]["w"] < words[1]["x"]
    assert abs(words[3]["y"] - words[0]["y"] - 228 / 595) < 0.01


def test_piper_is_a_separate_program_and_two_voices_come_along():
    from skald import piper

    source = Path(piper.__file__).read_text(encoding="utf-8")
    assert "import piper" not in source and "from piper" not in source
    for name in ("sv_SE-nst-medium", "en_GB-alba-medium"):
        onnx, config = piper._paths(piper._BY_ID[name])
        assert onnx.parent == piper.BUNDLED and onnx.stat().st_size > 1_000_000 and config.is_file()


def test_removed_voices_move_to_a_voice_that_comes_along():
    from skald.piper import CATALOG
    from skald.voices import RETIRED, safe_voice_name

    ids = {f"piper:{item['id']}" for item in CATALOG}
    for old, new in RETIRED.items():
        assert old not in ids and new in ids
        assert safe_voice_name(old) == new
