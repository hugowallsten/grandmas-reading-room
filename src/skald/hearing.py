"""Lyssnar av en film eller en ljudfil. Samma motor som Clip Farm: faster-whisper."""

from __future__ import annotations

from pathlib import Path

from skald.errors import SkaldError

MEDIA_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


def media_kind(suffix: str) -> str:
    suffix = (suffix or "").lower()
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in MEDIA_SUFFIXES:
        return "audio"
    return ""


def transcribe(path: Path) -> list[dict]:
    """Ger tillbaka stycken med start, slut och text. Tiderna är sekunder."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise SkaldError(
            "Avlyssningen saknas. Samma motor som Clip Farm, faster-whisper, behöver ligga i Skalds Python."
        ) from exc
    model = WhisperModel("base", device="cpu", compute_type="int8")
    try:
        segments, _info = model.transcribe(str(path), word_timestamps=False)
    except Exception as exc:
        raise SkaldError("Filen gick inte att lyssna av. En wav eller mp4 med ljud brukar gå.") from exc
    rows: list[dict] = []
    for segment in segments:
        text = str(segment.text or "").strip()
        if not text:
            continue
        start = max(0.0, float(segment.start))
        end = max(start, float(segment.end))
        rows.append({"start": start, "end": end, "text": text})
    if not rows:
        raise SkaldError("Jag hörde ingen röst i filen.")
    return rows


def clock(seconds: float) -> str:
    total = max(0, int(seconds))
    minutes, secs = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def chapter_drafts(segments: list[dict]) -> list[tuple[str, str]]:
    """Delar upp avlyssningen där det blir tyst, eller efter en och en halv minut."""
    groups: list[list[dict]] = []
    current: list[dict] = []
    for segment in segments:
        gap = float(segment["start"]) - float(current[-1]["end"]) if current else 0
        spoken = float(segment["end"]) - float(current[0]["start"]) if current else 0
        if current and (gap > 6 or spoken > 90):
            groups.append(current)
            current = []
        current.append(segment)
    if current:
        groups.append(current)
    drafts: list[tuple[str, str]] = []
    for group in groups:
        title = clock(float(group[0]["start"]))
        body = " ".join(str(item["text"]).strip() for item in group if str(item["text"]).strip())
        if body:
            drafts.append((title, body))
    return drafts or [("0:00", " ".join(str(item["text"]) for item in segments))]
