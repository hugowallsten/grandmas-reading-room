"""Egen röst från en fil på den här datorn. Bara om användaren har rätt till den."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

from skald.errors import SkaldError
from skald.paths import clip_path, ensure_home, home
from skald.soniox import api_key, voice_name

_SUFFIXES = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".mp4", ".mov", ".webm", ".mkv"}
_NAME = re.compile(r"[\w .'\-]{1,80}", re.UNICODE)
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def _guard(path: str, name: str, rights: bool) -> Path:
    if rights is not True:
        raise SkaldError("Kryssa i att du har rätt att använda rösten.")
    raw = str(path or "").strip()
    lowered = raw.lower()
    if lowered.startswith(("http://", "https://", "youtube:", "yt:")) or "youtube.com" in lowered or "youtu.be" in lowered:
        raise SkaldError("Lägg in en fil från datorn. En länk klonas inte.")
    if not _NAME.fullmatch(str(name or "").strip()):
        raise SkaldError("Ge rösten ett kort namn.")
    source = Path(raw)
    if not source.is_file():
        raise SkaldError("Filen finns inte.")
    if source.suffix.lower() not in _SUFFIXES:
        raise SkaldError("Använd wav, mp3, m4a, flac, ogg, mp4, mov, webm eller mkv.")
    if source.stat().st_size > 200_000_000:
        raise SkaldError("Filen är för stor.")
    return source


def _trim_wav(source: Path, dest: Path, seconds: int = 20) -> None:
    with wave.open(str(source), "rb") as incoming:
        rate = incoming.getframerate() or 1
        frames = min(incoming.getnframes(), int(rate * seconds))
        audio = incoming.readframes(frames)
        params = incoming.getparams()
    with wave.open(str(dest), "wb") as outgoing:
        outgoing.setparams(params)
        outgoing.setnframes(frames)
        outgoing.writeframes(audio)


def _ffmpeg(source: Path, dest: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SkaldError("Den filen behöver ffmpeg. En wav-fil går utan det.")
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(source), "-t", "20", "-ac", "1", "-ar", "24000", "-vn", str(dest)],
            check=True,
            capture_output=True,
            timeout=90,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise SkaldError("Ljudet gick inte att läsa ur filen.") from exc


def write_clip(source: Path, dest: Path) -> None:
    if source.suffix.lower() == ".wav":
        try:
            _trim_wav(source, dest)
            return
        except (wave.Error, EOFError, OSError):
            pass
    _ffmpeg(source, dest)
    if not dest.is_file() or dest.stat().st_size < 44:
        raise SkaldError("Klippets ljud blev tomt.")


def _upload(clip: Path, name: str) -> dict:
    key = api_key()
    if not key:
        raise SkaldError("Soniox-nyckeln saknas. Spara den under Den här datorn.")
    boundary = uuid.uuid4().hex
    file_bytes = clip.read_bytes()
    if len(file_bytes) > 35_000_000:
        raise SkaldError("Klippet är för stort. Högst 35 MB.")
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="name"\r\n\r\n',
        name.encode("utf-8"),
        b"\r\n",
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{clip.name}"\r\n'.encode(),
        b"Content-Type: audio/wav\r\n\r\n",
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    request = urllib.request.Request(
        "https://api.soniox.com/v1/voices",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "Skald/0.1",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = json.loads(response.read(20_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        message = ""
        try:
            parsed = json.loads(detail)
            message = str(parsed.get("message") or parsed.get("error_message") or "")[:240]
        except json.JSONDecodeError:
            message = ""
        raise SkaldError(message or "Soniox tog inte emot rösten.") from exc
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise SkaldError("Soniox gick inte att nå.") from exc
    found = str((payload or {}).get("id") or "")
    if not _UUID.fullmatch(found):
        raise SkaldError("Soniox gav inget röst-id.")
    return {"id": found, "name": name}


def _catalog() -> list[dict]:
    path = home() / "clones.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def _remember(voice: dict) -> None:
    rows = [row for row in _catalog() if str(row.get("id") or "") != voice["id"]]
    rows.append({"id": voice["id"], "name": voice["name"]})
    ensure_home()
    (home() / "clones.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def cloned_voices() -> list[dict]:
    voices = []
    for row in _catalog():
        found = str(row.get("id") or "")
        label = str(row.get("name") or "").strip()
        if not _UUID.fullmatch(found) or not label:
            continue
        voices.append({
            "name": voice_name(found),
            "label": f"{label} · egen",
            "gender": "",
            "culture": "sv-SE",
            "engine": "soniox",
            "use_case": ["narration"],
            "downloaded": True,
        })
    return voices


def clone_voice(path: str, name: str, rights: bool) -> dict:
    source = _guard(path, name, rights)
    dest = clip_path()
    try:
        write_clip(source, dest)
        created = _upload(dest, str(name).strip())
    finally:
        dest.unlink(missing_ok=True)
    _remember(created)
    return {"ok": True, "voice": voice_name(created["id"]), "label": f"{created['name']} · egen"}
