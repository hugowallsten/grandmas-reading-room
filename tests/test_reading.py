import json
import os
import subprocess
import sys

import pytest

from skald.ai import extract_json
from skald.errors import SkaldError
from skald.library import import_sample, import_text, prepare_chapter, set_voice
from skald.perform import accept_performance, perform
from skald.sample import SAMPLE_TEXT
from skald.settings import save
from skald.textsplit import from_html, split_chapters
from skald.tts import parse_voices
from skald.voices import assign_voices

VOICES = [
    {"name": "Microsoft Hedvig Desktop", "gender": "Female", "culture": "sv-SE"},
    {"name": "Microsoft Bengt Desktop", "gender": "Male", "culture": "sv-SE"},
]


def test_chapters_follow_headings_and_skip_a_short_title():
    chapters = split_chapters(SAMPLE_TEXT)
    assert [chapter.title for chapter in chapters] == ["Kapitel 1", "Kapitel 2"]
    assert "vågorna" in chapters[0].body
    assert "Bryggan" not in chapters[0].body


def test_long_text_without_headings_becomes_parts(lang):
    paragraph = "Hon gick längs ån och räknade stenar tills kvällen kom."
    text = "\n\n".join([paragraph] * 12)
    chapters = split_chapters(text, bare_chunk=180)
    assert len(chapters) > 1
    assert chapters[0].title == {"sv": "Del 1", "en": "Part 1"}[lang]


def test_markdown_and_html_become_chapters():
    text = from_html("<h1>Boken</h1><p>Ett förord som är långt nog att få vara ett eget stycke i boken.</p><h2>Kapitel 1</h2><p>Själva berättelsen börjar här vid bron.</p>")
    chapters = split_chapters(text)
    assert chapters[0].title == "Boken"
    assert any(chapter.title == "Kapitel 1" for chapter in chapters)


def test_dialogue_gets_its_own_voice_and_feeling():
    body = split_chapters(SAMPLE_TEXT)[0].body
    segments = perform(body)
    elsa = next(segment for segment in segments if "vågorna" in segment["text"])
    aron = next(segment for segment in segments if "väntar" in segment["text"])
    assert elsa["speaker"] == "Elsa"
    assert elsa["emotion"] == "whisper"
    assert aron["speaker"] == "Aron"
    assert aron["emotion"] == "calm"
    home = perform(split_chapters(SAMPLE_TEXT)[1].body)
    stayed = next(segment for segment in home if segment["text"].startswith("De gick"))
    laughed = next(segment for segment in home if "skrattade" in segment["text"])
    assert stayed["speaker"] == "Berättare"
    assert stayed["emotion"] == "calm"
    assert laughed["emotion"] == "joy"


def test_model_lines_must_stay_inside_the_text():
    source = "Elsa stannade på bryggan."
    assert accept_performance(source, {"segments": [{"speaker": "Berättare", "emotion": "calm", "text": source}]})
    assert accept_performance(source, {"segments": [{"speaker": "Berättare", "emotion": "calm", "text": "En helt annan historia."}]}) is None


def test_extract_json_from_a_fence():
    raw = '```json\n{"about":"En natt på bryggan"}\n```'
    assert extract_json(raw)["about"] == "En natt på bryggan"


def test_piper_names_and_swedish_cast():
    from skald.piper import delivery, voice_id, voice_name
    from skald.voices import safe_voice_name

    assert safe_voice_name(voice_name("sv_SE-nst-medium")) == "piper:sv_SE-nst-medium"
    with pytest.raises(SkaldError):
        voice_id("piper:sv_SE-okand-medium")
    cast = [
        {"name": "Berättare", "role": "narrator", "voice_hint": ""},
        {"name": "Elsa", "role": "speaker", "voice_hint": "warm"},
        {"name": "Aron", "role": "speaker", "voice_hint": ""},
    ]
    installed = [
        {"name": "Microsoft Zira Desktop", "gender": "Female", "culture": "en-US"},
        {"name": voice_name("sv_SE-alma-medium"), "gender": "", "culture": "sv-SE"},
        {"name": voice_name("sv_SE-lisa-medium"), "gender": "Female", "culture": "sv-SE"},
        {"name": voice_name("sv_SE-nst-medium"), "gender": "Male", "culture": "sv-SE"},
    ]
    swedish = assign_voices(cast, installed, {}, language="sv")
    assert swedish["Berättare"]["voice_name"].endswith("nst-medium")
    assert swedish["Elsa"]["voice_name"].endswith("lisa-medium")
    assert swedish["Aron"]["voice_name"].endswith("alma-medium")
    english = assign_voices(cast, installed, {}, language="en")
    assert english["Berättare"]["voice_name"] == "Microsoft Zira Desktop"
    with_backup = installed + [
        {"name": voice_name("en_US-lessac-medium"), "gender": "Female", "culture": "en-US"},
        {"name": voice_name("en_US-ryan-medium"), "gender": "Male", "culture": "en-US"},
        {"name": voice_name("en_GB-alba-medium"), "gender": "Female", "culture": "en-GB"},
    ]
    still_swedish = assign_voices(cast, with_backup, {}, language="sv")
    assert still_swedish["Berättare"]["voice_name"].endswith("nst-medium")
    backup = assign_voices(cast, with_backup, {}, language="en")
    assert backup["Berättare"]["voice_name"].endswith("lessac-medium")
    assert backup["Aron"]["voice_name"].endswith("ryan-medium")
    assert delivery(-2, "whisper")["length_scale"] > delivery(2, "anger")["length_scale"]


def test_soniox_narration_goes_before_piper():
    from skald.soniox import delivery, save_key, voice_id, voices_from_payload

    cast = [
        {"name": "Berättare", "role": "narrator", "voice_hint": ""},
        {"name": "Elsa", "role": "speaker", "voice_hint": "warm"},
    ]
    installed = [
        {"name": "piper:sv_SE-nst-medium", "gender": "Male", "culture": "sv-SE", "engine": "piper"},
        {
            "name": "soniox:Daniel",
            "gender": "male",
            "culture": "sv-SE",
            "engine": "soniox",
            "use_case": ["narration"],
        },
        {
            "name": "soniox:Maya",
            "gender": "female",
            "culture": "sv-SE",
            "engine": "soniox",
            "use_case": ["conversational"],
        },
    ]
    assigned = assign_voices(cast, installed, {}, language="sv")
    assert assigned["Berättare"]["voice_name"] == "soniox:Daniel"
    assert assigned["Elsa"]["voice_name"] == "soniox:Maya"
    shaped = delivery(-2, "whisper")
    assert shaped["tag"] == "[whispering]"
    assert shaped["speed"] < 1
    assert voice_id("soniox:Daniel") == "Daniel"
    rows = voices_from_payload([
        {"id": "Victoria", "gender": "female", "use_case": ["narration"]},
        {"id": "Victoria", "gender": "female"},
    ])
    assert len(rows) == 1
    save_key("test-key-123456")
    from skald.soniox import api_key

    assert api_key() == "test-key-123456"


def test_voices_are_distinct_and_swedish_narrator_goes_first():
    cast = [
        {"name": "Berättare", "role": "narrator", "voice_hint": ""},
        {"name": "Elsa", "role": "speaker", "voice_hint": "warm"},
        {"name": "Aron", "role": "speaker", "voice_hint": ""},
    ]
    assigned = assign_voices(cast, VOICES, {})
    pairs = {(item["voice_name"], item["rate_offset"]) for item in assigned.values()}
    assert len(pairs) == 3
    assert assigned["Berättare"]["voice_name"] == "Microsoft Hedvig Desktop"
    assert assigned["Elsa"]["voice_name"] != assigned["Berättare"]["voice_name"]


def test_saved_voice_survives_a_new_analysis():
    book = import_sample()
    book_id = book["book"]["book_id"]
    set_voice(book_id, "Elsa", "Microsoft Hedvig Desktop")
    again = import_text("Bryggan", SAMPLE_TEXT, source_name="kopia")
    kept = set_voice(book_id, "Elsa", "Microsoft Hedvig Desktop")
    # Re-analyze the original book, not the copy.
    from skald.library import analyze

    analyzed = analyze(book_id)
    elsa = next(person for person in analyzed["cast"] if person["name"] == "Elsa")
    assert elsa["voice_name"] == "Microsoft Hedvig Desktop"
    assert again["book"]["book_id"] != book_id
    assert kept["ok"]


def test_prepare_reads_chapter_with_feeling_and_two_voices(lang):
    save({"rewrite": True})
    book = import_sample()
    book_id = book["book"]["book_id"]
    prepared = prepare_chapter(book_id, book["book"]["suggested_position"], voices=VOICES)
    assert book["book"]["title"] == {"sv": "Bryggan", "en": "The Jetty"}[lang]
    assert prepared["segments"][0]["text"] == {"sv": "Kapitel 1", "en": "Chapter 1"}[lang]
    elsa = next(segment for segment in prepared["segments"] if {"sv": "vågorna", "en": "waves"}[lang] in segment["text"])
    aron = next(segment for segment in prepared["segments"] if segment["speaker"] == "Aron")
    assert elsa["speaker"] == "Elsa"
    assert elsa["emotion_label"] == {"sv": "viskning", "en": "whisper"}[lang]
    assert prepared["segments"][0]["speaker"] == "Berättare"
    assert elsa["voice_name"] != prepared["segments"][0]["voice_name"]
    assert elsa["rate"] == -2
    assert aron["voice_name"]
    assert "Ollama" in book["book"]["about"] or book["book"]["analysis"] == "heuristic"


def test_remote_ollama_is_refused():
    with pytest.raises(SkaldError):
        save({"ollama_base": "https://example.com"})


def test_voice_list_parses_one_object_or_many():
    one = parse_voices('{"Name":"Microsoft Hedvig Desktop","Gender":"Female","Culture":"sv-SE","Age":"Adult"}')
    many = parse_voices('[{"Name":"Microsoft Bengt Desktop","Gender":"Male","Culture":"sv-SE","Age":"Adult"}]')
    assert one[0]["culture"] == "sv-SE"
    assert many[0]["name"].startswith("Microsoft Bengt")


@pytest.mark.parametrize("code, chapter", [("sv", "Kapitel 1"), ("en", "Chapter 1")])
def test_cli_sample_is_json(code, chapter):
    env = os.environ.copy()
    env["SKALD_LANG"] = code
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
    env["PYTHONPATH"] = root
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.run(
        [sys.executable, "-m", "skald.cli", "sample"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )
    payload = json.loads(proc.stdout)
    assert proc.returncode == 0
    assert payload["ok"]
    assert payload["chapters"][0]["title"] == chapter


def test_catalog_card_has_three_sentences_and_a_level():
    from skald.library import catalog_blurb, catalog_level

    blurb = catalog_blurb("Första meningen. Andra meningen. Tredje meningen. Fjärde.")
    assert blurb.count(".") == 3
    assert "Fjärde" not in blurb
    assert catalog_level(400) == "Lätt"
    assert catalog_level(20000) == "Svår"


def test_slower_tempo_lengthens_speech_without_changing_pitch_path():
    from skald.piper import delivery as piper_delivery
    from skald.tts import paced_rate

    slow = piper_delivery(0, "calm", 0.5)
    normal = piper_delivery(0, "calm", 1)
    assert slow["length_scale"] == 2.0
    assert slow["length_scale"] > normal["length_scale"]
    assert paced_rate(0, 1) == 0
    assert paced_rate(0, 0.5) < 0
    assert paced_rate(0, 2) > paced_rate(0, 1)


def test_a_heading_waits_half_a_second_and_punctuation_breathes():
    from skald.prosody import clauses, pause_for

    assert pause_for("Kapitel", heading=True) == 220
    assert pause_for("Han gick hem.") > pause_for("Han gick,")
    assert pause_for("Han gick,") <= 80
    assert clauses("Han stannade, såg sig om och gick.") == ["Han stannade,", "såg sig om och gick."]


def test_the_narrator_hears_the_line_without_changing_it():
    from skald.perform import NARRATOR, as_written
    from skald.prosody import narrate

    assert narrate("Vad hände egentligen?") == "wonder"
    assert narrate("Han skrek rakt ut!") == "anger"
    assert narrate("Hon viskade det bara för honom…") == "whisper"
    kept = as_written("Vad hände egentligen? Hon sa hej till alla i rummet.")
    assert kept[0]["text"] == "Vad hände egentligen?"
    assert kept[0]["emotion"] == "wonder"
    assert kept[1]["text"] == "Hon sa hej till alla i rummet."
    assert kept[1]["emotion"] == "calm"
    assert all(part["speaker"] == NARRATOR for part in kept)


def test_the_key_only_colors_the_narrator(monkeypatch):
    from skald.ai import inhabit

    monkeypatch.setattr("skald.ai.understanding_ready", lambda: True)
    monkeypatch.setattr(
        "skald.ai._feel",
        lambda prompt, timeout: {"emotions": ["grief", "joy"]},
    )
    assert inhabit(["Hon grät.", "Sen skrattade hon."]) == ["grief", "joy"]
    monkeypatch.setattr("skald.ai._feel", lambda prompt, timeout: {"emotions": ["grief"]})
    assert inhabit(["Hon grät.", "Sen skrattade hon."]) is None


def test_a_pdf_is_read_as_written_until_rewrite_is_on():
    from skald.perform import NARRATOR, as_written
    from skald.settings import save

    text = "Hon sa hej till alla i rummet. Sedan läste hon vidare i boken utan att ändra orden."
    kept = as_written(text)
    assert kept[0]["text"] == "Hon sa hej till alla i rummet."
    assert kept[0]["speaker"] == NARRATOR
    save({"rewrite": False})
    book = import_text("Som den är", text)
    prepared = prepare_chapter(book["book"]["book_id"], book["book"]["suggested_position"], voices=VOICES)
    said = [segment["text"] for segment in prepared["segments"]]
    assert "Hon sa hej till alla i rummet." in said
    assert all(segment["speaker"] == NARRATOR for segment in prepared["segments"])
    save({"rewrite": True})


def test_recording_import_stores_the_film_and_the_lines(monkeypatch, tmp_path):
    from skald.library import import_file, media_view

    clip = tmp_path / "samtal.mp4"
    clip.write_bytes(b"not-a-real-movie")

    def fake_listen(_path):
        return [
            {"start": 0.0, "end": 1.4, "text": "Hej och välkomna till den här inspelningen idag."},
            {"start": 8.0, "end": 10.2, "text": "Sen läser vi hela texten i boken om vi vill."},
        ]

    monkeypatch.setattr("skald.hearing.transcribe", fake_listen)
    book = import_file(str(clip))
    assert book["book"]["media_kind"] == "video"
    assert book["book"]["source_path"].endswith(".mp4")
    view = media_view(book["book"]["book_id"])
    assert view["cues"][0]["text"].startswith("Hej")
    assert view["cues"][0]["start_ms"] == 0
    assert view["cues"][1]["start_ms"] == 8000
    assert book["chapters"][0]["title"] == "0:00"
    assert book["chapters"][1]["summary"].startswith("Sen läser")


def test_delete_book_removes_the_book_and_its_chapters():
    from skald.errors import SkaldError
    from skald.library import delete_book, get_book, list_books

    book = import_sample()
    book_id = book["book"]["book_id"]
    delete_book(book_id)
    assert all(item["book_id"] != book_id for item in list_books()["books"])
    with pytest.raises(SkaldError):
        get_book(book_id)


def test_a_thrown_book_leaves_no_text_or_cover_behind(skald_home):
    from skald.library import delete_book, import_sample, list_books

    book_id = import_sample()["book"]["book_id"]
    assert (skald_home / "texts" / f"{book_id}.txt").is_file()
    assert list((skald_home / "covers").glob(f"{book_id}.*"))
    delete_book(book_id)
    assert list_books()["books"] == []
    assert not (skald_home / "texts" / f"{book_id}.txt").exists()
    assert not list((skald_home / "covers").glob(f"{book_id}.*"))
    assert not (skald_home / "images" / book_id).exists()
