import json
import re
from pathlib import Path

import pytest

from skald import i18n
from skald.errors import SkaldError
from skald.i18n import t

ROOT = Path(__file__).resolve().parents[1]


def test_both_languages_have_every_key_and_the_same_placeholders():
    assert set(i18n._SV) == set(i18n._EN)
    for key in i18n.keys():
        fields = lambda text: sorted(re.findall(r"\{(\w+)\}", text))  # noqa: E731
        assert fields(i18n._SV[key]) == fields(i18n._EN[key]), key
        assert i18n._SV[key].strip() and i18n._EN[key].strip(), key


def test_english_is_the_default_and_swedish_follows_a_swedish_system(monkeypatch):
    assert i18n.current() == "en"
    assert t("book.missing") == "That book does not exist."
    monkeypatch.setenv("SKALD_LOCALE", "sv-SE")
    assert i18n.current() == "sv"
    assert t("book.missing") == "Boken finns inte."
    monkeypatch.setenv("SKALD_LOCALE", "de-DE")
    assert i18n.current() == "en"
    monkeypatch.delenv("SKALD_LOCALE")
    monkeypatch.setenv("LANG", "sv_SE.UTF-8")
    assert i18n.current() == "sv"


def test_the_saved_choice_wins_over_the_system_and_a_request_wins_over_both(skald_home, monkeypatch):
    from skald.settings import load, save

    monkeypatch.setenv("SKALD_LOCALE", "sv-SE")
    assert load()["lang"] == "auto"
    assert save({"lang": "en"})["lang"] == "en"
    assert json.loads((skald_home / "settings.json").read_text(encoding="utf-8"))["lang"] == "en"
    assert i18n.current() == "en"
    with i18n.use("sv"):
        assert i18n.current() == "sv"
        assert t("app.name") == "Mormors Läsesal"
    assert i18n.current() == "en"
    assert t("app.name") == "Grandma's Reading Room"
    assert save({"lang": "auto"})["lang"] == "auto"
    assert i18n.current() == "sv"
    assert save({"lang": "klingon"})["lang"] == "auto"


def test_swedish_is_the_fallback_for_a_missing_key(monkeypatch):
    monkeypatch.setitem(i18n._SV, "only.swedish", "Bara på svenska {n}")
    assert t("only.swedish", "en", n=2) == "Bara på svenska 2"
    assert t("no.such.key", "en") == "no.such.key"


def test_errors_from_the_engine_follow_the_language(lang):
    from skald.library import get_book, import_text
    from skald.settings import save

    with pytest.raises(SkaldError) as missing:
        get_book("0123456789ab")
    assert str(missing.value) == {"sv": "Boken finns inte.", "en": "That book does not exist."}[lang]
    with pytest.raises(SkaldError) as short:
        import_text("", "För kort.")
    assert str(short.value) == {"sv": "Texten är för kort.", "en": "The text is too short."}[lang]
    with pytest.raises(SkaldError) as remote:
        save({"ollama_base": "https://example.com"})
    assert str(remote.value) == {"sv": "Skald pratar bara med Ollama på den här datorn.", "en": "Skald only talks to Ollama on this computer."}[lang]


def test_worker_answers_in_the_language_of_each_job(monkeypatch, capsys):
    """Fönstret skickar med sitt språk. Samma process svarar på båda."""
    import io

    from skald import cli

    jobs = [
        {"id": 1, "args": ["book", "0123456789ab"], "lang": "sv"},
        {"id": 2, "args": ["book", "0123456789ab"], "lang": "en"},
        {"id": 3, "args": ["finns-inte"]},
        {"id": 4, "cmd": "quit"},
    ]
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO("".join(json.dumps(job) + "\n" for job in jobs)))
    monkeypatch.setattr(cli.sys.stdout, "reconfigure", lambda **_: None, raising=False)
    monkeypatch.setattr(cli.sys.stderr, "reconfigure", lambda **_: None, raising=False)
    assert cli.serve() == 0
    replies = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert replies[0]["error"] == "Boken finns inte."
    assert replies[1]["error"] == "That book does not exist."
    assert replies[2]["error"] == "Unknown command: finns-inte"


def test_voice_names_stay_and_only_the_description_is_translated(lang):
    from skald.piper import as_voices

    voices = {voice["name"]: voice["label"] for voice in as_voices()}
    assert set(voices) == {
        "piper:sv_SE-nst-medium", "piper:sv_SE-lisa-medium", "piper:sv_SE-alma-medium",
        "piper:en_US-lessac-medium", "piper:en_US-ryan-medium", "piper:en_GB-alba-medium",
    }
    assert voices["piper:sv_SE-nst-medium"] == {"sv": "Nst · svensk berättare", "en": "Nst · Swedish narrator"}[lang]
    assert voices["piper:en_US-lessac-medium"] == {"sv": "Lessac · engelsk reserv", "en": "Lessac · English backup"}[lang]


def test_library_keeps_swedish_values_and_adds_a_label(lang):
    from skald.library import import_sample, list_books

    import_sample()
    book = list_books()["books"][0]
    assert book["difficulty"] == "Lätt"
    assert book["difficulty_label"] == {"sv": "Lätt", "en": "Easy"}[lang]
    assert book["author"] == "Okänd"


def test_each_language_has_its_own_sample_book():
    from skald.library import import_sample, list_books

    with i18n.use("sv"):
        swedish = import_sample()
        again = import_sample()
    with i18n.use("en"):
        english = import_sample()
    assert swedish["book"]["title"] == "Bryggan"
    assert again["book"]["book_id"] == swedish["book"]["book_id"]
    assert english["book"]["title"] == "The Jetty"
    assert [chapter["title"] for chapter in english["chapters"]] == ["Chapter 1", "Chapter 2"]
    assert {person["name"] for person in english["cast"]} >= {"Berättare", "Elsa", "Aron"}
    assert len(list_books()["books"]) == 2


def test_english_dialogue_gets_speakers_and_feelings():
    from skald.perform import perform
    from skald.sample import SAMPLE_TEXT_EN
    from skald.textsplit import split_chapters

    segments = perform(split_chapters(SAMPLE_TEXT_EN)[0].body)
    elsa = next(segment for segment in segments if "waves" in segment["text"])
    aron = next(segment for segment in segments if "waiting" in segment["text"])
    assert (elsa["speaker"], elsa["emotion"]) == ("Elsa", "whisper")
    assert aron["speaker"] == "Aron"


def _js_catalog(lang: str) -> dict:
    source = (ROOT / "desktop" / "renderer" / "i18n.js").read_text(encoding="utf-8")
    start = source.index(f"    {lang}: {{\n", source.index("const CATALOG = {"))
    block = source[start + len(f"    {lang}: {{\n"):source.index("\n    },", start)]
    return json.loads("{" + block.rstrip().rstrip(",") + "}")


def test_window_catalogs_match_and_agree_with_the_engine():
    english, swedish = _js_catalog("en"), _js_catalog("sv")
    assert set(english) == set(swedish)
    assert len(english) > 300
    for key in english:
        fields = lambda value: sorted(re.findall(r"\{(\w+)\}", json.dumps(value, ensure_ascii=False)))  # noqa: E731
        assert fields(english[key]) == fields(swedish[key]), key
    assert english["app.name"] == t("app.name", "en") == "Grandma's Reading Room"
    assert swedish["app.name"] == t("app.name", "sv") == "Mormors Läsesal"
    assert english["figure.name"] == t("figure.name", "en") == "Grandma"
    assert swedish["figure.name"] == t("figure.name", "sv") == "Mormor"
    for emotion in ("calm", "tense", "whisper", "joy", "grief", "anger", "fear", "wonder"):
        assert english[f"emotion.{emotion}"] == t(f"emotion.{emotion}", "en")
        assert swedish[f"emotion.{emotion}"] == t(f"emotion.{emotion}", "sv")


def test_page_has_a_key_for_every_text_it_shows():
    page = (ROOT / "desktop" / "renderer" / "index.html").read_text(encoding="utf-8")
    english = _js_catalog("en")
    used = set(re.findall(r'data-i18n(?:-[a-z-]+)?="([^"]+)"', page))
    assert used and used <= set(english), sorted(used - set(english))
    assert not re.search(r"[åäöÅÄÖ]", re.sub(r"(?s)<!--.*?-->", "", page).replace(">Svenska<", "><"))
    assert '<script src="i18n.js"></script>' in page
    assert page.index('src="i18n.js"') < page.index('src="mormor.js"') < page.index('src="app.js"')


def test_app_script_has_no_text_of_its_own():
    """Det som visas ska komma ur katalogen. Svenska bokstäver i en sträng i app.js betyder att något glömts."""
    source = (ROOT / "desktop" / "renderer" / "app.js").read_text(encoding="utf-8")
    allowed = {"Berättare", "Okänd", "spänt", "glädje", "rädsla"}
    found = set()
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith(("//", "/*", "*")):
            continue
        code = re.sub(r"/\*.*?\*/", "", stripped)
        for literal in re.findall(r"""\"(?:[^\"\\]|\\.)*\"|`(?:[^`\\]|\\.)*`""", code):
            if re.search(r"[åäöÅÄÖ]", literal):
                found.add(literal.strip('"`'))
    assert found <= allowed, sorted(found - allowed)
