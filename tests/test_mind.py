import json

import pytest

from skald.errors import SkaldError
from skald.mind import key_is_set, save_key
from skald.paths import settings_path
from skald.settings import load, save
from skald.voices import assign_voices

VOICES = [
    {"name": "Microsoft Hedvig Desktop", "gender": "Female", "culture": "sv-SE"},
    {"name": "Microsoft Bengt Desktop", "gender": "Male", "culture": "sv-SE"},
    {"name": "Microsoft Zira Desktop", "gender": "Female", "culture": "en-US"},
]


def test_understanding_key_stays_out_of_settings_and_narrator_is_optional():
    saved = save({
        "mind": "grok",
        "narrator_voice": "Microsoft Zira Desktop",
        "voice_pool": ["Microsoft Zira Desktop", "Microsoft Bengt Desktop"],
    })
    assert saved["mind"] == "grok"
    assert saved["narrator_voice"] == "Microsoft Zira Desktop"
    assert "mind_key" not in json.loads(settings_path().read_text(encoding="utf-8"))
    save_key("grok", "grok-test-key-123")
    assert key_is_set("grok")
    assert load()["mind_key"] is True
    text = settings_path().read_text(encoding="utf-8")
    assert "grok-test-key-123" not in text
    cast = [
        {"name": "Berättare", "role": "narrator", "voice_hint": ""},
        {"name": "Elsa", "role": "speaker", "voice_hint": "warm"},
    ]
    assigned = assign_voices(cast, VOICES, {}, language="sv")
    assert assigned["Berättare"]["voice_name"] == "Microsoft Zira Desktop"
    assert assigned["Elsa"]["voice_name"] != "Microsoft Hedvig Desktop"


def test_unknown_mind_is_refused():
    with pytest.raises(SkaldError):
        save({"mind": "någon-annan"})
