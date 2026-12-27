import wave
from pathlib import Path

import pytest

from skald.clone import _guard, _remember, cloned_voices, write_clip
from skald.errors import SkaldError


def _wav(path: Path, seconds: float = 1.0) -> None:
    rate = 16000
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * frames)


def test_clone_refuses_a_link_and_a_voice_without_rights(tmp_path):
    clip = tmp_path / "min.wav"
    _wav(clip)
    with pytest.raises(SkaldError):
        _guard(str(clip), "Min röst", False)
    with pytest.raises(SkaldError):
        _guard("https://www.youtube.com/watch?v=abc", "Min röst", True)


def test_wav_clip_is_short_and_a_saved_voice_is_listed(tmp_path, monkeypatch, lang):
    monkeypatch.setenv("SKALD_HOME", str(tmp_path))
    source = tmp_path / "lång.wav"
    _wav(source, seconds=3)
    dest = tmp_path / "kort.wav"
    write_clip(source, dest)
    with wave.open(str(dest), "rb") as handle:
        assert handle.getnframes() / handle.getframerate() <= 20
    _remember({"id": "21b9c8e2-1c3a-4d5e-9f8a-123456789abc", "name": "Min röst"})
    voices = cloned_voices()
    assert voices[0]["label"] == {"sv": "Min röst · egen", "en": "Min röst · own"}[lang]
    assert voices[0]["name"].startswith("soniox:")
