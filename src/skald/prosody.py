"""Känsla → tempo, styrka och paus. SAPI-skalan är -10 till 10."""

from __future__ import annotations

import re

EMOTIONS = ("calm", "tense", "whisper", "joy", "grief", "anger", "fear", "wonder")

LABELS = {
    "calm": "lugnt",
    "tense": "spänt",
    "whisper": "viskning",
    "joy": "glädje",
    "grief": "sorg",
    "anger": "ilska",
    "fear": "rädsla",
    "wonder": "undran",
}

# rate, volume 0-100, pause after the line in milliseconds
SHAPES = {
    "calm": (-1, 84, 200),
    "tense": (1, 90, 130),
    "whisper": (-2, 46, 300),
    "joy": (1, 100, 150),
    "grief": (-2, 70, 360),
    "anger": (2, 100, 90),
    "fear": (1, 72, 170),
    "wonder": (0, 88, 220),
}

_CUES = (
    ("whisper", ("visk", "tystnade", "knappt hör", "låg röst")),
    ("anger", ("skrek", "ilska", "fräste", "slängde")),
    ("grief", ("grät", "sorg", "tår", "snyft")),
    ("joy", ("skratt", "glad", "jubla")),
    ("fear", ("rädd", "skakade", "vågar inte")),
    ("tense", ("plötsligt", "sprang", "höll andan")),
    ("wonder", ("aldrig sett", "stjärn")),
)


def normalize_emotion(value: str) -> str:
    key = (value or "").strip().lower()
    return key if key in SHAPES else "calm"


def emotion_for_text(text: str) -> str:
    low = (text or "").lower()
    for emotion, cues in _CUES:
        for cue in cues:
            if re.search(rf"(?<![\wåäö]){re.escape(cue)}", low):
                return emotion
    return "calm"


def user_tempo(value: object) -> float:
    """0,5–2,0. 1 är vanlig takt. Rösten ska bara gå långsammare, inte ändra tonläge."""
    try:
        tempo = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1.0
    if tempo != tempo or tempo <= 0:
        return 1.0
    return max(0.5, min(2.0, tempo))


def shape(emotion: str) -> dict:
    rate, volume, pause_ms = SHAPES[normalize_emotion(emotion)]
    return {"rate": rate, "volume": volume, "pause_ms": pause_ms}


def label(emotion: str) -> str:
    return LABELS[normalize_emotion(emotion)]
