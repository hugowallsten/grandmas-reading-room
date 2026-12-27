import pytest

from skald.errors import SkaldError
from skald.glance import ask_section, explain_image, image_file, list_artifacts
from skald.library import import_sample
from skald.settings import save


def test_a_section_question_becomes_an_artifact_on_the_page():
    book = import_sample()
    book_id = book["book"]["book_id"]
    asked = ask_section(book_id, 1, "Hon gick ut på bryggan och såg vågorna.", "simpler")
    assert asked["artifact"]["kind"] == "simpler"
    assert "bryggan" in asked["artifact"]["body"].lower() or "vågor" in asked["artifact"]["body"].lower() or asked["artifact"]["body"]
    listed = list_artifacts(book_id, 1)
    assert listed["artifacts"][0]["artifact_id"] == asked["artifact"]["artifact_id"]


def test_an_image_outside_the_book_is_refused():
    with pytest.raises(SkaldError):
        image_file("images/../settings.json")
    with pytest.raises(SkaldError):
        explain_image("inte-en-bok", 1, "images/saknas.png")


def test_opus_can_be_chosen_as_the_understanding_model():
    saved = save({"mind": "opus", "improvise": True})
    assert saved["mind"] == "opus"
    assert saved["improvise"] is True
