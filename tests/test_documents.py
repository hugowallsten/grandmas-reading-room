import zipfile

import pytest

from skald.documents import docx_text, epub_text, tidy
from skald.errors import SkaldError
from skald.library import import_file


def test_contents_and_title_page_leave_the_reading_menu(tmp_path):
    from skald.textsplit import apply_index, split_chapters

    text = "\n\n".join([
        "# Innehåll",
        "Kapitel 1 .... 3",
        "Kapitel 2 .... 9",
        "Register .... 40",
        "Om boken .... 44",
        "# Titelsida",
        "En bok av någon.",
        "# Kapitel 1",
        "Elsa stannade på bryggan och lyssnade på vågorna i natt.",
        "# Kapitel 2",
        "De gick hem under samma tystnad när grinden slog igen.",
    ])
    drafts = split_chapters(text)
    kept = apply_index(drafts, None)
    assert [draft.title for draft in kept] == ["Kapitel 1", "Kapitel 2"]
    chosen = apply_index(drafts, {4})
    assert [draft.title for draft in chosen] == ["Kapitel 2"]
    path = tmp_path / "bok.txt"
    path.write_text(text, encoding="utf-8")
    book = import_file(str(path))
    assert [chapter["title"] for chapter in book["chapters"]] == ["Kapitel 1", "Kapitel 2"]
    assert book["book"]["cover_path"].endswith(".svg")


def test_tidy_joins_a_hyphen_and_drops_a_page_number():
    assert tidy("bry-\nggan\n12\nElsa stannade.") == "bryggan\nElsa stannade."


def test_docx_heading_becomes_a_chapter(tmp_path):
    paragraph = (
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr>'
        "<w:r><w:t>Kapitel 1</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Elsa stannade på bryggan och lyssnade på vågorna.</w:t></w:r></w:p>"
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{paragraph}</w:body></w:document>"
    )
    path = tmp_path / "bryggan.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
    assert docx_text(path).startswith("# Kapitel 1")
    book = import_file(str(path))
    assert book["chapters"][0]["title"] == "Kapitel 1"


def test_epub_html_becomes_a_book(tmp_path):
    container = """<?xml version="1.0"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
  <rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>"""
    opf = """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf">
  <manifest><item id="c1" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest>
  <spine><itemref idref="c1"/></spine>
</package>"""
    chapter = "<html><body><h1>Kapitel 1</h1><p>Elsa stannade på bryggan och lyssnade på vågorna.</p></body></html>"
    path = tmp_path / "bryggan.epub"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("META-INF/container.xml", container)
        archive.writestr("book.opf", opf)
        archive.writestr("chapter.xhtml", chapter)
    assert "vågorna" in epub_text(path)
    book = import_file(str(path))
    assert book["chapters"][0]["title"] == "Kapitel 1"


def test_unknown_suffix_is_refused(tmp_path):
    path = tmp_path / "bild.png"
    path.write_bytes(b"not a book, just bytes for the refusal")
    with pytest.raises(SkaldError):
        import_file(str(path))


def test_pdf_text_layer_becomes_a_book(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    path = tmp_path / "bryggan.pdf"
    writer = pypdf.PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    resources = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)}),
    })
    page[NameObject("/Resources")] = resources
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 18 Tf 72 720 Td (Kapitel 1) Tj 0 -28 Td (Elsa stannade pa bryggan i natt.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)
    book = import_file(str(path))
    assert book["chapters"][0]["title"] == "Kapitel 1"
    assert book["book"]["word_count"] >= 8
