"""Läser en replik. Electron dödar processen när uppläsningen ska tystna."""

from __future__ import annotations

from skald.i18n import t

import json
import sys

from skald.prosody import normalize_emotion, shape
from skald.tts import speak


def main() -> int:
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        job = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        sys.stderr.write(t("say.bad_job"))
        return 1
    if not isinstance(job, dict):
        sys.stderr.write(t("say.bad_job"))
        return 1
    text = str(job.get("text") or "").strip()
    if not text:
        return 0
    emotion = normalize_emotion(str(job.get("emotion") or "calm"))
    shaped = shape(emotion)
    rate = job.get("rate", shaped["rate"])
    volume = job.get("volume", shaped["volume"])
    try:
        rate = int(rate)
        volume = int(volume)
    except (TypeError, ValueError):
        sys.stderr.write(t("say.bad_numbers"))
        return 1
    return speak(
        text,
        str(job.get("voice") or job.get("voice_name") or ""),
        rate,
        volume,
        emotion,
        str(job.get("language") or "sv"),
    )


if __name__ == "__main__":
    raise SystemExit(main())
