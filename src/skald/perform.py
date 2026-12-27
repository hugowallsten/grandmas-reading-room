"""Gör om ett kapitel till repliker: vem som talar, och med vilken känsla."""

from __future__ import annotations

import re

from skald.prosody import emotion_for_text, normalize_emotion

NARRATOR = "Berättare"
UNKNOWN = "Okänd"

_VERBS = (
    "viskade|skrek|ropade|frågade|svarade|muttrade|suckade|skrattade|"
    "snyftade|utbrast|morrade|flämtade|vädjade|mumlade|fräste|jublade|"
    "sade|grät|bad|sa|"
    "whispered|shouted|screamed|called|asked|answered|replied|muttered|sighed|laughed|"
    "sobbed|exclaimed|growled|gasped|begged|pleaded|mumbled|murmured|snapped|cheered|cried|said"
)
_NAME = r"([A-ZÅÄÖ][A-Za-zÅÄÖåäöéÉ\-]{1,24})"
_VERB = f"({_VERBS})"

NOT_NAMES = {
    "Det", "Den", "Han", "Hon", "Jag", "Du", "Vi", "De", "Dem", "Men", "Och",
    "Så", "När", "Som", "Inte", "Kapitel", "Chapter", "Del", "Sedan", "Då",
    "Nu", "Här", "Där", "En", "Ett", "Mot", "Efter", "Under", "Över", "Bara",
    "Också", "The", "And", "He", "She", "It", "They", "We", "You", "But", "Then",
    "When", "There", "Here", "Now", "Part", "Not", "After", "Under", "Over", "Only",
}

VERB_EMOTION = {
    "viskade": "whisper",
    "mumlade": "whisper",
    "skrek": "anger",
    "ropade": "anger",
    "fräste": "anger",
    "morrade": "anger",
    "grät": "grief",
    "snyftade": "grief",
    "suckade": "grief",
    "vädjade": "grief",
    "skrattade": "joy",
    "jublade": "joy",
    "flämtade": "fear",
    "frågade": "tense",
    "bad": "tense",
    "tänkte": "calm",
    "sa": "calm",
    "sade": "calm",
    "svarade": "calm",
    "muttrade": "tense",
    "utbrast": "tense",
    "whispered": "whisper",
    "mumbled": "whisper",
    "murmured": "whisper",
    "shouted": "anger",
    "screamed": "anger",
    "called": "anger",
    "snapped": "anger",
    "growled": "anger",
    "cried": "grief",
    "sobbed": "grief",
    "sighed": "grief",
    "pleaded": "grief",
    "laughed": "joy",
    "cheered": "joy",
    "gasped": "fear",
    "asked": "tense",
    "begged": "tense",
    "said": "calm",
    "answered": "calm",
    "replied": "calm",
    "muttered": "tense",
    "exclaimed": "tense",
}

_QUOTES = re.compile(r"«([^»]+)»|“([^”]+)”|\"([^\"]+)\"")
_TAG_AFTER = re.compile(
    rf"^\s*,?\s*{_VERB}\s+{_NAME}(?:\s+[a-zåäö]{{2,16}}){{0,4}}[.!?…]?\s*"
)
_NAME_VERB = re.compile(rf"{_NAME}\s+{_VERB}\s*:?\s*$")
_VERB_NAME = re.compile(rf"{_VERB}\s+{_NAME}\s*:?\s*$")
_DASH = re.compile(r"^[—–\-]\s+")
_TRAIL = re.compile(rf",?\s*{_VERB}\s+{_NAME}\s*$")
_SENTENCE = re.compile(r"(?<=[.!?…])\s+")
_MAX = 380


def accept_name(name: str) -> bool:
    return bool(name) and name not in NOT_NAMES


def discover_cast(text: str, *, limit: int = 8) -> list[str]:
    counts: dict[str, int] = {}
    order: list[str] = []
    for match in re.finditer(rf"{_NAME}\s+{_VERB}\b|{_VERB}\s+{_NAME}\b", text or ""):
        groups = [group for group in match.groups() if group]
        name = next((group for group in groups if accept_name(group) and group not in VERB_EMOTION), "")
        if not name:
            continue
        if name not in counts:
            order.append(name)
        counts[name] = counts.get(name, 0) + 1
    ranked = sorted(order, key=lambda item: (-counts[item], order.index(item)))
    return ranked[:limit]


def _spoken(match: re.Match[str]) -> str:
    return next(group for group in match.groups() if group is not None).strip()


def _sentences(text: str) -> list[str]:
    parts = _SENTENCE.split((text or "").strip())
    return [part.strip() for part in parts if re.search(r"[\wÅÄÖåäö]", part or "")]


def _append(items: list[dict], speaker: str, emotion: str, text: str) -> None:
    feeling = normalize_emotion(emotion)
    for sentence in _sentences(text):
        items.append({"speaker": speaker, "emotion": feeling, "text": sentence})


def _append_narration(items: list[dict], text: str) -> None:
    for sentence in _sentences(text):
        items.append({"speaker": NARRATOR, "emotion": emotion_for_text(sentence), "text": sentence})


def _tag_before(text: str) -> tuple[str, str, str] | None:
    stripped = text.rstrip()
    match = _NAME_VERB.search(stripped)
    if match and accept_name(match.group(1)):
        return match.group(1), match.group(2), stripped[: match.start()].rstrip()
    match = _VERB_NAME.search(stripped)
    if match and accept_name(match.group(2)):
        return match.group(2), match.group(1), stripped[: match.start()].rstrip()
    return None


def _from_quotes(paragraph: str, last_speaker: str | None, last_emotion: str) -> tuple[list[dict], str | None, str]:
    items: list[dict] = []
    cursor = 0
    speaker = last_speaker
    emotion = last_emotion
    for match in _QUOTES.finditer(paragraph):
        before = paragraph[cursor:match.start()]
        after = paragraph[match.end():]
        name = None
        verb = None
        consumed = 0
        tag = _TAG_AFTER.match(after)
        if tag and accept_name(tag.group(2)):
            verb = tag.group(1)
            name = tag.group(2)
            consumed = tag.end()
        else:
            previous = _tag_before(before)
            if previous:
                name, verb, before = previous
        if name:
            speaker = name
            emotion = VERB_EMOTION.get(verb or "", "calm")
        elif speaker is None:
            speaker = UNKNOWN
            emotion = emotion_for_text(_spoken(match))
        _append_narration(items, before)
        _append(items, speaker, emotion, _spoken(match))
        cursor = match.end() + consumed
    _append_narration(items, paragraph[cursor:])
    return items, speaker, emotion


def _from_dash(paragraph: str, last_speaker: str | None, last_emotion: str) -> tuple[list[dict], str | None, str]:
    raw = _DASH.sub("", paragraph).strip()
    match = _TRAIL.search(raw)
    name = None
    verb = None
    speech = raw
    if match and accept_name(match.group(2)):
        verb = match.group(1)
        name = match.group(2)
        speech = raw[: match.start()].strip(" ,")
    speaker = name or last_speaker or UNKNOWN
    if verb:
        emotion = VERB_EMOTION.get(verb, "calm")
    elif speaker == last_speaker:
        emotion = last_emotion
    else:
        emotion = emotion_for_text(speech)
    return [{"speaker": speaker, "emotion": normalize_emotion(emotion), "text": sentence} for sentence in _sentences(speech)], speaker, emotion


def _pack(items: list[dict]) -> list[dict]:
    packed: list[dict] = []
    for item in items:
        if (
            packed
            and packed[-1]["speaker"] == item["speaker"]
            and packed[-1]["emotion"] == item["emotion"]
            and len(packed[-1]["text"]) + 1 + len(item["text"]) <= _MAX
        ):
            packed[-1]["text"] += " " + item["text"]
        else:
            packed.append(dict(item))
    return packed


def as_written(body: str) -> list[dict]:
    """Delar meningar utan att byta ord, talare eller figurer."""
    raw = (body or "").strip()
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+", raw) if part.strip()]
    if not parts and raw:
        parts = [raw]
    return [{"speaker": NARRATOR, "emotion": emotion_for_text(part), "text": part} for part in parts]


def perform(body: str) -> list[dict]:
    items: list[dict] = []
    last_speaker: str | None = None
    last_emotion = "calm"
    for paragraph in _paragraphs(body):
        if _DASH.match(paragraph) and not _QUOTES.search(paragraph):
            spoken, last_speaker, last_emotion = _from_dash(paragraph, last_speaker, last_emotion)
            items.extend(spoken)
            continue
        if _QUOTES.search(paragraph):
            spoken, last_speaker, last_emotion = _from_quotes(paragraph, last_speaker, last_emotion)
            items.extend(spoken)
            continue
        _append_narration(items, paragraph)
    return _pack(items)


def _paragraphs(body: str) -> list[str]:
    blocks = re.split(r"\n\s*\n", (body or "").strip())
    paragraphs: list[str] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        buf: list[str] = []
        for line in lines:
            if _DASH.match(line) and buf:
                paragraphs.append(" ".join(buf))
                buf = [line]
            else:
                buf.append(line)
        if buf:
            paragraphs.append(" ".join(buf))
    return paragraphs


def accept_performance(source: str, data: object) -> list[dict] | None:
    """Godkänn en modells indelning bara om den håller sig till texten."""
    if not isinstance(data, dict):
        return None
    raw = data.get("segments")
    if not isinstance(raw, list) or not raw:
        return None
    source_words = re.findall(r"\w+", (source or "").lower(), flags=re.UNICODE)
    if not source_words:
        return None
    source_set = set(source_words)
    segments: list[dict] = []
    got_words: list[str] = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        text = re.sub(r"\s+", " ", str(item.get("text") or "")).strip()
        speaker = re.sub(r"\s+", " ", str(item.get("speaker") or "")).strip()[:40]
        if not text or not speaker:
            return None
        segments.append({
            "speaker": speaker,
            "emotion": normalize_emotion(str(item.get("emotion") or "")),
            "text": text[:2000],
        })
        got_words.extend(re.findall(r"\w+", text.lower(), flags=re.UNICODE))
    if len(got_words) < len(source_words) * 0.45:
        return None
    overlap = sum(1 for word in got_words if word in source_set)
    if overlap < len(got_words) * 0.75:
        return None
    return segments
