"""Lyssnar av en film eller en ljudfil. Samma motor som Clip Farm: faster-whisper."""

from __future__ import annotations

from pathlib import Path

from skald.errors import SkaldError
from skald.i18n import t

MEDIA_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".mp3", ".m4a", ".wav", ".aac", ".flac", ".ogg"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


def media_kind(suffix: str) -> str:
    suffix = (suffix or "").lower()
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in MEDIA_SUFFIXES:
        return "audio"
    return ""


_HEARD = None


def _model():
    global _HEARD
    if _HEARD is not None:
        return _HEARD
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise SkaldError(
            t("hear.missing")
        ) from exc
    _HEARD = WhisperModel("base", device="cpu", compute_type="int8")
    return _HEARD


def hear_phrase(path: Path) -> dict:
    """Kort fras från mikrofonen, på språket som visas. Modellen ligger kvar i processen."""
    from skald.i18n import current

    model = _model()
    spoken = current()
    try:
        segments, _info = model.transcribe(
            str(path),
            language=spoken,
            beam_size=1,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        text = " ".join(str(segment.text or "").strip() for segment in segments).strip()
    except Exception:
        try:
            segments, _info = model.transcribe(
                str(path),
                language=spoken,
                beam_size=1,
                vad_filter=False,
                condition_on_previous_text=False,
            )
            text = " ".join(str(segment.text or "").strip() for segment in segments).strip()
        except Exception as exc:
            raise SkaldError(t("hear.no_command")) from exc
    return {"ok": True, "text": text[:500]}


def transcribe(path: Path) -> list[dict]:
    """Ger tillbaka stycken med start, slut och text. Tiderna är sekunder."""
    model = _model()
    try:
        segments, _info = model.transcribe(str(path), word_timestamps=False)
    except Exception as exc:
        raise SkaldError(t("hear.file_failed")) from exc
    rows: list[dict] = []
    for segment in segments:
        text = str(segment.text or "").strip()
        if not text:
            continue
        start = max(0.0, float(segment.start))
        end = max(start, float(segment.end))
        rows.append({"start": start, "end": end, "text": text})
    if not rows:
        raise SkaldError(t("hear.no_voice"))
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
