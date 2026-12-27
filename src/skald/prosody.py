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
    ("whisper", re.compile(r"\b(visk\w*|whisper\w*|murmur\w*|muml\w*|tystnade|under (?:sin|hennes|hans) andedräkt|låg röst|hushed)\b", re.I)),
    ("anger", re.compile(r"\b(skrek|skriker|fräste|ilska|rasande|slängde|shout\w*|scream\w*|snarl\w*|rage|furious|slammed)\b", re.I)),
    ("grief", re.compile(r"\b(grät|gråter|sorg|tår\w*|snyft\w*|ensam|förlust|död\w*|cry|cried|tears|grief|mourn\w*|died|alone|loss)\b", re.I)),
    ("fear", re.compile(r"\b(rädd|skakade|vågar inte|panik|afraid|fear\w*|terror|trembl\w*|don't dare|do not dare)\b", re.I)),
    ("joy", re.compile(r"\b(skratt\w*|glad\w*|jubl\w*|leende|älskar|underbar|laugh\w*|happy|smile\w*|joy|love[sd]?|wonderful)\b", re.I)),
    ("wonder", re.compile(r"\b(aldrig sett|stjärn\w*|märkligt|tänk om|hur kunde|never seen|strange|what if|how could|starlit|stars)\b", re.I)),
    ("tense", re.compile(r"\b(plötsligt|sprang|höll andan|however|suddenly|ran\b|held (?:his|her|their) breath)\b", re.I)),
)


def normalize_emotion(value: str) -> str:
    key = (value or "").strip().lower()
    return key if key in SHAPES else "calm"


def narrate(text: str) -> str:
    """Hur en berättare tar meningen. Orden rörs inte."""
    raw = (text or "").strip()
    low = raw.lower()
    if not low:
        return "calm"
    found: list[tuple[int, str]] = []
    for emotion, pattern in _CUES:
        if pattern.search(low):
            found.append((1, emotion))
    if raw.endswith("?"):
        found.append((3, "wonder"))
    if raw.endswith("!"):
        angry = any(emotion == "anger" for _, emotion in found)
        found.append((3, "anger" if angry else "joy"))
    if "…" in raw or "..." in raw:
        heavy = any(emotion == "grief" for _, emotion in found)
        found.append((2, "grief" if heavy else "whisper"))
    if not found:
        return "calm"
    found.sort(reverse=True)
    return found[0][1]


def emotion_for_text(text: str) -> str:
    return narrate(text)


def user_tempo(value: object) -> float:
    """0,5–2,0. 1 är vanlig takt. Rösten ska bara gå långsammare, inte ändra tonläge."""
    try:
        tempo = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1.0
    if tempo != tempo or tempo <= 0:
        return 1.0
    return max(0.5, min(2.0, tempo))


def pause_for(text: str, heading: bool = False) -> int:
    """Kort andning så uppläsningen inte stannar. Rubrik får en aning mer."""
    if heading:
        return 220
    end = (text or "").rstrip()
    if end.endswith(("...", "…", "?", "!")):
        return 180
    if end.endswith("."):
        return 150
    if end.endswith((":", ";", ",")):
        return 80
    return 60


def clauses(text: str) -> list[str]:
    """Delar vid komma, semikolon och kolon så rösten kan andas där."""
    raw = re.sub(r"\s+", " ", (text or "").strip())
    if not raw:
        return []
    parts = [part.strip() for part in re.split(r"(?<=[,;:])(?!\d)\s+|\s+[—–]\s+", raw) if part.strip()]
    return parts or [raw]


def shape(emotion: str) -> dict:
    rate, volume, pause_ms = SHAPES[normalize_emotion(emotion)]
    return {"rate": rate, "volume": volume, "pause_ms": pause_ms}


def label(emotion: str, lang: str | None = None) -> str:
    """Känslan med ord, på språket som visas. LABELS är de svenska orden."""
    from skald.i18n import t

    return t(f"emotion.{normalize_emotion(emotion)}", lang)
