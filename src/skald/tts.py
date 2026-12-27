"""Uppläsning. Piper för de svenska berättarrösterna, Windows-röst som alternativ."""

from __future__ import annotations

import json
import subprocess
import sys
import time
import wave

from skald.errors import SkaldError
from skald.i18n import t
from skald.piper import as_voices, is_piper, play, silence
from skald.piper import synthesize as synthesize_piper
from skald.soniox import is_soniox
from skald.soniox import list_voices as soniox_voices
from skald.soniox import synthesize as synthesize_soniox
from skald.voices import safe_voice_name

_voices_at = 0.0
_voices: list[dict] = []
_sapi_proc: subprocess.Popen[str] | None = None

_LIST = r"""
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = @($synth.GetInstalledVoices() | ForEach-Object {
  $info = $_.VoiceInfo
  [PSCustomObject]@{
    Name = $info.Name
    Gender = [string]$info.Gender
    Culture = $info.Culture.Name
    Age = [string]$info.Age
  }
})
$voices | ConvertTo-Json -Compress
"""


def parse_voices(raw: str) -> list[dict]:
    text = (raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    voices = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = safe_voice_name(str(item.get("Name") or ""))
        if not name:
            continue
        voices.append({
            "name": name,
            "gender": str(item.get("Gender") or ""),
            "culture": str(item.get("Culture") or ""),
            "age": str(item.get("Age") or ""),
        })
    return voices


def _sapi_voices(*, refresh: bool = False) -> list[dict]:
    global _voices_at, _voices
    now = time.monotonic()
    if _voices and not refresh and now - _voices_at < 60:
        return list(_voices)
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _LIST],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=25,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return list(_voices)
    found = parse_voices(proc.stdout)
    for voice in found:
        voice["engine"] = "sapi"
        voice["label"] = voice["name"]
        voice["downloaded"] = True
    _voices = found
    _voices_at = now
    return list(_voices)


def list_voices(*, refresh: bool = False) -> list[dict]:
    from skald.clone import cloned_voices

    try:
        remote = soniox_voices(refresh=refresh)
    except SkaldError:
        remote = []
    own = cloned_voices()
    seen = {str(voice.get("name") or "") for voice in own}
    remote = [voice for voice in remote if str(voice.get("name") or "") not in seen]
    return own + remote + as_voices() + _sapi_voices(refresh=refresh)


def stop_speech() -> None:
    global _sapi_proc
    proc = _sapi_proc
    if proc is not None and proc.poll() is None:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                check=False,
            )
        else:
            proc.kill()
    _sapi_proc = None
    silence()


def _script(text: str, voice: str, rate: int, volume: int, wave_path: str = "") -> str:
    import base64

    payload = base64.b64encode(text.encode("utf-8")).decode("ascii")
    voice_line = ""
    chosen = safe_voice_name(voice)
    if chosen:
        escaped = chosen.replace("'", "''")
        voice_line = f"try {{ $synth.SelectVoice('{escaped}') }} catch {{ }}\n"
    rate = max(-10, min(10, int(rate)))
    volume = max(0, min(100, int(volume)))
    output = ""
    if wave_path:
        escaped_path = wave_path.replace("'", "''")
        output = f"$synth.SetOutputToWaveFile('{escaped_path}')\n"
    closing = "$synth.Dispose()\n" if wave_path else ""
    return (
        "Add-Type -AssemblyName System.Speech\n"
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        f"$synth.Rate = {rate}\n"
        f"$synth.Volume = {volume}\n"
        + voice_line
        + output
        + f"$bytes = [Convert]::FromBase64String('{payload}')\n"
        "$text = [Text.Encoding]::UTF8.GetString($bytes)\n"
        "$synth.Speak($text)\n"
        + closing
    )


def _run_sapi(script: str) -> tuple[int, str]:
    global _sapi_proc
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return 1, str(exc)
    _sapi_proc = proc
    try:
        _stdout, stderr = proc.communicate(script, timeout=90)
    except subprocess.TimeoutExpired:
        stop_speech()
        return 1, t("tts.timeout")
    if proc.returncode != 0:
        return proc.returncode or 1, (stderr or t("tts.sapi_silent")).strip()
    return 0, ""


def _speak_sapi(text: str, voice: str, rate: int, volume: int) -> int:
    code, message = _run_sapi(_script(text, voice, rate, volume))
    if code != 0:
        sys.stderr.write(message)
    return code


def _speak_file(wav, speak_error: str) -> int:
    try:
        play(wav)
    except SkaldError as exc:
        sys.stderr.write(str(exc) or speak_error)
        return 1
    finally:
        if wav is not None:
            wav.unlink(missing_ok=True)
    return 0


def paced_rate(rate: int, tempo: float) -> int:
    """Windows-röstens egen takt. Lägre tal är långsammare, tonläget stannar."""
    import math

    from skald.prosody import user_tempo

    pace = user_tempo(tempo)
    shifted = int(rate) + int(round(math.log2(pace) * 10))
    return max(-10, min(10, shifted))


def _speak_piper(text: str, voice: str, rate: int, volume: int, emotion: str, tempo: float = 1.0) -> int:
    try:
        wav = synthesize_piper(text, voice, rate, volume, emotion, tempo)
    except SkaldError as exc:
        sys.stderr.write(str(exc))
        return 1
    return _speak_file(wav, t("tts.piper_play"))


def _speak_soniox(text: str, voice: str, rate: int, volume: int, emotion: str, language: str, tempo: float = 1.0) -> int:
    try:
        wav = synthesize_soniox(text, voice, rate, volume, emotion, language, tempo)
    except SkaldError as exc:
        sys.stderr.write(str(exc))
        return 1
    return _speak_file(wav, t("tts.soniox_play"))


def _one_clip(text, voice, rate, volume, emotion, language, tempo):
    from pathlib import Path

    from skald.paths import clip_path

    spoken = (text or "").strip()
    if is_soniox(voice):
        return synthesize_soniox(spoken, voice, rate, volume, emotion, language, tempo)
    if is_piper(voice):
        return synthesize_piper(spoken, voice, rate, volume, emotion, tempo)
    dest = clip_path()
    code, message = _run_sapi(_script(spoken, voice, paced_rate(rate, tempo), volume, str(dest)))
    if code != 0 or not dest.is_file() or dest.stat().st_size < 44:
        dest.unlink(missing_ok=True)
        raise SkaldError(message or t("tts.sapi_no_audio"))
    return Path(dest)


def _stitch(paths: list, gaps: list[int]):
    from skald.paths import clip_path

    with wave.open(str(paths[0]), "rb") as handle:
        params = handle.getparams()
        frames = [handle.readframes(handle.getnframes())]
    width = params.nchannels * params.sampwidth
    for path, gap in zip(paths[1:], gaps):
        with wave.open(str(path), "rb") as handle:
            if handle.getparams()[:3] != params[:3]:
                raise SkaldError(t("tts.format_mismatch"))
            if gap > 0:
                frames.append(b"\x00" * (int(params.framerate * gap / 1000) * width))
            frames.append(handle.readframes(handle.getnframes()))
    dest = clip_path()
    with wave.open(str(dest), "wb") as handle:
        handle.setparams(params)
        handle.writeframes(b"".join(frames))
    for path in paths:
        path.unlink(missing_ok=True)
    return dest


def render_speech(
    text: str,
    voice: str,
    rate: int,
    volume: int,
    emotion: str = "calm",
    language: str = "sv",
    tempo: float = 1.0,
):
    """Skriver en wav och spelar den inte. Fönstret spelar filen."""
    from skald.prosody import clauses, pause_for

    spoken = (text or "").strip()
    if not spoken:
        raise SkaldError(t("tts.empty"))
    if len(spoken) > 2000:
        spoken = spoken[:2000]
    pieces = clauses(spoken)
    if len(pieces) < 2:
        return _one_clip(spoken, voice, rate, volume, emotion, language, tempo)
    made = []
    try:
        for piece in pieces:
            made.append(_one_clip(piece, voice, rate, volume, emotion, language, tempo))
        gaps = [pause_for(piece) for piece in pieces[:-1]]
        return _stitch(made, gaps)
    except SkaldError:
        for path in made:
            path.unlink(missing_ok=True)
        return _one_clip(spoken, voice, rate, volume, emotion, language, tempo)


def speak(
    text: str,
    voice: str,
    rate: int,
    volume: int,
    emotion: str = "calm",
    language: str = "sv",
    tempo: float = 1.0,
) -> int:
    spoken = (text or "").strip()
    if not spoken:
        return 0
    if len(spoken) > 2000:
        spoken = spoken[:2000]
    if is_soniox(voice):
        return _speak_soniox(spoken, voice, rate, volume, emotion, language, tempo)
    if is_piper(voice):
        return _speak_piper(spoken, voice, rate, volume, emotion, tempo)
    return _speak_sapi(spoken, voice, paced_rate(rate, tempo), volume)
