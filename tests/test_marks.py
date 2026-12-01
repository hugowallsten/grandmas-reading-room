from skald.library import import_sample
from skald.marks import add_mark, list_marks, selection_ai


def test_a_mark_keeps_the_quote_and_the_comment():
    book_id = import_sample()["book"]["book_id"]
    quote = "Hon gick ut på bryggan."
    noted = add_mark(book_id, 1, "note", quote, "Läs om det här")
    marked = add_mark(book_id, 1, "highlight", quote, "Viktigt")
    rows = list_marks(book_id, 1)["marks"]
    assert [row["kind"] for row in rows] == ["note", "highlight"]
    assert noted["mark"]["comment"] == "Läs om det här"
    assert marked["mark"]["quote"] == quote


def test_a_table_is_made_from_the_selection_without_a_model():
    book_id = import_sample()["book"]["book_id"]
    made = selection_ai(book_id, 1, "Elsa och Aron på bryggan.", "table", "gör en tabell")
    assert made["mark"]["kind"] == "table"
    assert "| Text |" in made["mark"]["body"]
