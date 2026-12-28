"""Fördela installerade röster så att rollerna inte låter likadant."""

from __future__ import annotations

import re

_CYCLE = (0, -3, 3, -5, 5, -2, 4)
_HINT_OFFSET = {"child": 2}
_HINT_GENDER = {
    "low": "male",
    "bright": "female",
    "light": "female",
    "warm": "female",
}


def _culture_rank(voice: dict) -> int:
    culture = str(voice.get("culture") or "").lower()
    if culture.startswith("sv"):
        return 0
    if culture.startswith("nb") or culture.startswith("da"):
        return 1
    return 2


# Voices that were removed because their licences were unclear or limited. Saved choices move to a voice that comes with the app.
RETIRED = {
    "piper:sv_SE-lisa-medium": "piper:sv_SE-nst-medium",
    "piper:en_US-lessac-medium": "piper:en_GB-alba-medium",
    "piper:en_US-ryan-medium": "piper:en_GB-alba-medium",
}


def _gender(voice: dict) -> str:
    return str(voice.get("gender") or "").lower()


def _order_key(pair: tuple[int, dict], language: str) -> tuple[int, int, int]:
    index, voice = pair
    culture = str(voice.get("culture") or "").lower()
    name = str(voice.get("name") or "").lower()
    uses = voice.get("use_case") or []
    if isinstance(uses, str):
        uses = [uses]
    narration = 0 if "narration" in uses else 1
    if str(voice.get("engine") or "") == "soniox":
        return (0, narration, index)
    if language.startswith("sv"):
        if culture.startswith("sv") and "nst" in name:
            return (1, 0, index)
        if culture.startswith("sv"):
            return (1, 1, index)
        return (5, 0, index)
    if language.startswith("en"):
        if culture.startswith("en") and "alba" in name:
            return (2, 0, index)
        if culture.startswith("en") and "ljspeech" in name:
            return (2, 1, index)
        if culture.startswith("en") and "norman" in name:
            return (2, 2, index)
        if culture.startswith("en"):
            return (2, 3, index)
        return (4, 0, index)
    return (_culture_rank(voice) + 1, 0, index)


def assign_voices(
    cast: list[dict],
    installed: list[dict],
    saved: dict[str, dict],
    language: str = "",
) -> dict[str, dict]:
    """Returnerar namn → {voice_name, rate_offset}. Sparad röst vinner."""
    from skald.settings import load

    settings = load()
    pool = {str(name) for name in settings.get("voice_pool") or []}
    narrator_voice = str(settings.get("narrator_voice") or "")
    named = [voice for voice in installed if str(voice.get("name") or "").strip()]
    if pool:
        named = [
            voice for voice in named
            if str(voice.get("name")) in pool or str(voice.get("name")) == narrator_voice
        ]
    ordered = [voice for _, voice in sorted(enumerate(named), key=lambda pair: _order_key(pair, language or ""))]
    ordered_names = [str(voice.get("name")) for voice in ordered]
    used: set[tuple[str, int]] = set()
    assigned: dict[str, dict] = {}

    def claim(preferred: list[str], offset_hint: int) -> tuple[str, int]:
        if not ordered_names:
            return "", offset_hint
        pools = [pool for pool in (preferred, ordered_names) if pool]
        offsets = (offset_hint,) + tuple(item for item in _CYCLE if item != offset_hint)
        for offset in offsets:
            for pool in pools:
                for voice_name in pool:
                    key = (voice_name, offset)
                    if key not in used:
                        used.add(key)
                        return voice_name, offset
        return ordered_names[0], offset_hint

    narrator = [item for item in cast if item.get("role") == "narrator"]
    speakers = [item for item in cast if item.get("role") != "narrator"]
    for person in narrator + speakers:
        name = str(person.get("name") or "").strip()
        if not name:
            continue
        kept = saved.get(name) or {}
        kept_voice = safe_voice_name(str(kept.get("voice_name") or ""))
        if kept_voice:
            offset = int(kept.get("rate_offset") or 0)
            used.add((kept_voice, offset))
            assigned[name] = {"voice_name": kept_voice, "rate_offset": offset}
            continue
        hint = str(person.get("voice_hint") or "").lower()
        gender = _HINT_GENDER.get(hint, "")
        preferred = [str(voice.get("name")) for voice in ordered if not gender or _gender(voice) == gender]
        if not preferred:
            preferred = [str(voice.get("name")) for voice in ordered]
        # Berättaren tar första lediga röst i språkordning, utan könsgissning.
        if person.get("role") == "narrator":
            preferred = [str(voice.get("name")) for voice in ordered]
            if narrator_voice:
                preferred = [narrator_voice] + [name for name in preferred if name != narrator_voice]
        voice_name, offset = claim(preferred, _HINT_OFFSET.get(hint, 0))
        assigned[name] = {"voice_name": voice_name, "rate_offset": offset}
    return assigned


def safe_voice_name(value: str) -> str:
    voice = (value or "").strip()
    voice = RETIRED.get(voice, voice)
    if not voice:
        return ""
    if not re.fullmatch(r"[\w .,'()\-:]{1,80}", voice, flags=re.UNICODE):
        return ""
    return voice
