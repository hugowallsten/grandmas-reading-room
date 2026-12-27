"""Soniox läser texten. Nyckeln kommer från miljön, aldrig från källkoden."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from skald.errors import SkaldError
from skald.i18n import t
from skald.paths import clip_path, ensure_home, home
from skald.piper import play, scale_wav

_MODEL = "tts-rt-v2"
_VOICES_URL = "https://api.soniox.com/v1/shared-voices"
_TTS_URL = "https://tts-rt.soniox.com/tts"
_TAGS = {
    "calm": "[calm]",
    "whisper": "[whispering]",
    "joy": "[happy]",
    "grief": "[sad]",
    "anger": "[angry]",
    "fear": "[fearful]",
    "tense": "[serious]",
    "wonder": "[curious]",
}


def key_path():
    return home() / "soniox.key"


def api_key() -> str:
    key = os.environ.get("SONIOX_API_KEY", "").strip()
    if key:
        return key
    path = key_path()
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    return ""


def key_is_set() -> bool:
    return bool(api_key())


def save_key(key: str) -> None:
    cleaned = (key or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-\.=]{12,200}", cleaned):
        raise SkaldError(t("soniox.bad_key"))
    ensure_home()
    key_path().write_text(cleaned + "\n", encoding="utf-8")


def voice_name(voice_id: str) -> str:
    return f"soniox:{voice_id}"


def voice_id(name: str) -> str:
    if not (name or "").startswith("soniox:"):
        raise SkaldError(t("soniox.not_soniox"))
    found = name.split(":", 1)[1].strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _\-]{0,80}", found):
        raise SkaldError(t("soniox.bad_voice"))
    return found


def is_soniox(name: str) -> bool:
    return (name or "").startswith("soniox:")


def delivery(rate: int, emotion: str, tempo: float = 1.0) -> dict:
    from skald.prosody import user_tempo

    paced = max(-10, min(10, int(rate)))
    speed = max(0.7, min(1.3, round((1.0 + paced * 0.04) * user_tempo(tempo), 2)))
    return {"speed": speed, "tag": _TAGS.get(emotion or "calm", "[calm]")}


def _error_message(raw: str) -> str:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    if not isinstance(data, dict):
        return ""
    message = str(data.get("error_message") or "").strip()
    return message[:240]


def _request(url: str, payload: dict | None, timeout: float) -> tuple[bytes, str]:
    key = api_key()
    if not key:
        raise SkaldError(t("soniox.env_missing"))
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "Skald/0.1",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), str(response.headers.get("Content-Type") or "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        message = _error_message(detail) or t("soniox.rejected")
        raise SkaldError(message) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SkaldError(t("soniox.unreachable")) from exc


def _cache_path():
    return ensure_home() / "soniox-voices.json"


def voices_from_payload(rows: list) -> list[dict]:
    voices = []
    seen = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        found = str(item.get("id") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _\-]{0,80}", found) or found in seen:
            continue
        seen.add(found)
        gender = str(item.get("gender") or "").lower()
        uses = item.get("use_case") or []
        if not isinstance(uses, list):
            uses = []
        voices.append({
            "name": voice_name(found),
            "label": f"{found} · Soniox",
            "gender": gender,
            "culture": "sv-SE",
            "engine": "soniox",
            "use_case": [str(use) for use in uses if isinstance(use, str)],
            "downloaded": True,
        })
    return voices


def fetch_voices() -> list[dict]:
    rows: list = []
    cursor = ""
    for _ in range(5):
        query = {"model": _MODEL, "limit": "200"}
        if cursor:
            query["cursor"] = cursor
        url = _VOICES_URL + "?" + urllib.parse.urlencode(query)
        body, _kind = _request(url, None, 20)
        try:
            data = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise SkaldError(t("soniox.no_list")) from exc
        page = data.get("voices") if isinstance(data, dict) else None
        if isinstance(page, list):
            rows.extend(page)
        cursor = str((data or {}).get("next_page_cursor") or "") if isinstance(data, dict) else ""
        if not cursor:
            break
    voices = voices_from_payload(rows)
    if not voices:
        raise SkaldError(t("soniox.no_voices"))
    _cache_path().write_text(
        json.dumps({"fetched_at": time.time(), "voices": voices}, ensure_ascii=False),
        encoding="utf-8",
    )
    return voices


def list_voices(*, refresh: bool = False) -> list[dict]:
    if not api_key():
        return []
    path = home() / "soniox-voices.json"
    if path.is_file() and not refresh:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        age = time.time() - float(data.get("fetched_at") or 0)
        cached = data.get("voices") if isinstance(data, dict) else None
        if age < 6 * 3600 and isinstance(cached, list) and cached:
            return cached
    return fetch_voices()


def language_code(language: str) -> str:
    code = (language or "").strip().lower()[:2]
    if re.fullmatch(r"[a-z]{2}", code):
        return code
    return "sv"


def synthesize(text: str, name: str, rate: int, volume: int, emotion: str, language: str = "sv", tempo: float = 1.0):
    shaped = delivery(rate, emotion, tempo)
    spoken = f"{shaped['tag']} {text}".strip()
    payload = {
        "model": _MODEL,
        "language": language_code(language),
        "voice": voice_id(name),
        "audio_format": "wav",
        "text": spoken[:2000],
        "speed": shaped["speed"],
    }
    audio, content_type = _request(_TTS_URL, payload, 60)
    if len(audio) < 44 or len(audio) > 15_000_000 or not audio.startswith(b"RIFF"):
        if "json" in content_type:
            raise SkaldError(_error_message(audio.decode("utf-8", "replace")) or t("soniox.no_audio"))
        raise SkaldError(t("soniox.no_audio"))
    wav_path = clip_path()
    wav_path.write_bytes(audio)
    scale_wav(wav_path, volume)
    return wav_path


def speak_file(wav_path) -> None:
    play(wav_path)
