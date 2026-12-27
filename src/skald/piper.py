"""Berättarröster från Piper.

Piper (GPL-3.0) is not part of this program and is never imported. It is installed by the user in its own
environment and runs as a separate program; we talk to its local web server on 127.0.0.1. The voices Nst
and Alba come with the app (folder "voices"); the others are downloaded on request.
"""

from __future__ import annotations

import array
import atexit
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

from skald.errors import SkaldError
from skald.i18n import t
from skald.paths import clip_path, ensure_home

# Officiella modeller i rhasspy/piper-voices. En talare, medium, 22 kHz.
_HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


def _model(lang: str, locale: str, speaker: str) -> tuple[str, str]:
    stem = f"{locale}-{speaker}-medium"
    folder = f"{_HF}/{lang}/{locale}/{speaker}/medium"
    return f"{folder}/{stem}.onnx", f"{folder}/{stem}.onnx.json"


_NST_ONNX, _NST_JSON = _model("sv", "sv_SE", "nst")
_LISA_ONNX, _LISA_JSON = _model("sv", "sv_SE", "lisa")
_ALMA_ONNX, _ALMA_JSON = _model("sv", "sv_SE", "alma")
_LESSAC_ONNX, _LESSAC_JSON = _model("en", "en_US", "lessac")
_RYAN_ONNX, _RYAN_JSON = _model("en", "en_US", "ryan")
_ALBA_ONNX, _ALBA_JSON = _model("en", "en_GB", "alba")

CATALOG = (
    {
        "id": "sv_SE-nst-medium",
        "label": "Nst",
        "tag": "sv_narrator",
        "gender": "Male",
        "culture": "sv-SE",
        "license": "CC0",
        "onnx": _NST_ONNX,
        "config": _NST_JSON,
    },
    {
        "id": "sv_SE-lisa-medium",
        "label": "Lisa",
        "tag": "sv",
        "gender": "Female",
        "culture": "sv-SE",
        "license": "",
        "onnx": _LISA_ONNX,
        "config": _LISA_JSON,
    },
    {
        "id": "sv_SE-alma-medium",
        "label": "Alma",
        "tag": "sv",
        "gender": "",
        "culture": "sv-SE",
        "license": "CC BY 4.0",
        "onnx": _ALMA_ONNX,
        "config": _ALMA_JSON,
    },
    {
        "id": "en_US-lessac-medium",
        "label": "Lessac",
        "tag": "en_backup",
        "gender": "Female",
        "culture": "en-US",
        "license": "Blizzard 2013",
        "onnx": _LESSAC_ONNX,
        "config": _LESSAC_JSON,
    },
    {
        "id": "en_US-ryan-medium",
        "label": "Ryan",
        "tag": "en_backup",
        "gender": "Male",
        "culture": "en-US",
        "license": "CC BY-NC-SA 4.0",
        "onnx": _RYAN_ONNX,
        "config": _RYAN_JSON,
    },
    {
        "id": "en_GB-alba-medium",
        "label": "Alba",
        "tag": "en_backup",
        "gender": "Female",
        "culture": "en-GB",
        "license": "CC BY 4.0",
        "onnx": _ALBA_ONNX,
        "config": _ALBA_JSON,
    },
)
_BY_ID = {item["id"]: item for item in CATALOG}
_ROOT = Path(__file__).resolve().parents[2]
BUNDLED = _ROOT / "voices"
_lock = threading.Lock()
_server: dict[str, object] = {}


def voice_name(voice_id: str) -> str:
    return f"piper:{voice_id}"


def voice_id(name: str) -> str:
    prefix = "piper:"
    if not (name or "").startswith(prefix):
        raise SkaldError(t("piper.not_piper"))
    found = name[len(prefix):]
    if found not in _BY_ID:
        raise SkaldError(t("piper.unknown_voice"))
    return found


def is_piper(name: str) -> bool:
    return (name or "").startswith("piper:") and (name or "")[6:] in _BY_ID


def voices_dir() -> Path:
    folder = ensure_home() / "voices"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _paths(item: dict) -> tuple[Path, Path]:
    """The voice files: the copy that came with the app if there is one, else the user's voice folder."""
    name = f"{item['id']}.onnx"
    folder = BUNDLED if (BUNDLED / name).is_file() else voices_dir()
    return folder / name, folder / f"{name}.json"


def downloaded(item: dict) -> bool:
    onnx, config = _paths(item)
    return onnx.is_file() and onnx.stat().st_size > 1_000_000 and config.is_file() and config.stat().st_size > 50


def as_voices() -> list[dict]:
    rows = []
    for item in CATALOG:
        rows.append({
            "name": voice_name(item["id"]),
            "label": f"{item['label']} · {t('voice.tag.' + item['tag'])}",
            "gender": item["gender"],
            "culture": item["culture"],
            "engine": "piper",
            "license": item["license"] or t("piper.license_card"),
            "downloaded": downloaded(item),
        })
    return rows


def _candidates() -> list[Path]:
    exe = Path("Scripts/python.exe") if sys.platform == "win32" else Path("bin/python")
    named = os.environ.get("SKALD_PIPER_PYTHON")
    return ([Path(named)] if named else []) + [_ROOT / ".piper" / exe, ensure_home() / "piper" / exe]


def piper_python() -> Path | None:
    """The Python of the separate Piper installation, if it has Piper and its web server."""
    for python in _candidates():
        env = python.parent.parent
        found = list(env.glob("Lib/site-packages/piper*/http_server.py")) + list(env.glob("lib/python*/site-packages/piper*/http_server.py"))
        if python.is_file() and found and (list(env.glob("Lib/site-packages/flask")) + list(env.glob("lib/python*/site-packages/flask"))):
            return python
    return None


def piper_installed() -> bool:
    return piper_python() is not None


def _fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    temporary = dest.with_suffix(dest.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "Skald/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=180) as response, temporary.open("wb") as handle:
            total = 0
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > 80_000_000:
                    raise SkaldError(t("piper.too_big"))
                handle.write(chunk)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporary.unlink(missing_ok=True)
        raise SkaldError(t("piper.fetch_failed", detail=exc)) from exc
    if not temporary.is_file() or temporary.stat().st_size < 50:
        temporary.unlink(missing_ok=True)
        raise SkaldError(t("piper.empty"))
    temporary.replace(dest)


def download(ids: list[str] | None = None) -> dict:
    wanted = list(ids or [item["id"] for item in CATALOG])
    unknown = [item for item in wanted if item not in _BY_ID]
    if unknown:
        raise SkaldError(t("piper.unknown_ids", names=", ".join(unknown)))
    ready = []
    for voice_id_value in wanted:
        item = _BY_ID[voice_id_value]
        onnx, config = _paths(item)
        if not downloaded(item):
            _fetch(item["config"], config)
            if not config_is_json(config):
                config.unlink(missing_ok=True)
                raise SkaldError(t("piper.bad_config"))
            _fetch(item["onnx"], onnx)
        ready.append({
            "id": item["id"],
            "name": voice_name(item["id"]),
            "downloaded": downloaded(item),
            "bytes": onnx.stat().st_size if onnx.is_file() else 0,
        })
    return {"ok": True, "voices": ready, "piper_installed": piper_installed()}


def delivery(rate: int, emotion: str, tempo: float = 1.0) -> dict:
    """SAPI-tempo och känsla till Pipers längd och brus. Högre längd är långsammare, tonläget är detsamma."""
    from skald.prosody import user_tempo

    paced = max(-10, min(10, int(rate)))
    pace = user_tempo(tempo)
    feel = {
        "whisper": 1.2,
        "grief": 1.18,
        "wonder": 1.08,
        "calm": 1.0,
        "tense": 0.94,
        "fear": 0.92,
        "joy": 0.9,
        "anger": 0.84,
    }.get(emotion or "calm", 1.0)
    length = max(0.45, min(2.1, ((1.0 - (paced * 0.045)) / pace) * feel))
    noise_w = {
        "whisper": 0.3,
        "grief": 0.4,
        "calm": 0.55,
        "wonder": 0.65,
        "tense": 0.75,
        "fear": 0.8,
        "joy": 0.85,
        "anger": 1.0,
    }.get(emotion or "calm", 0.6)
    noise = 0.45 if emotion == "whisper" else 0.667
    return {"length_scale": length, "noise_scale": noise, "noise_w": noise_w}


def _end_with_us(process: subprocess.Popen) -> None:
    """Windows: put Piper in a job that Windows closes when this program ends, however it ends."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # kill on job close
    if job and kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        kernel.AssignProcessToJobObject(job, int(process._handle))
        _server["job"] = job  # the handle must stay open as long as we run


def stop_server() -> None:
    process = _server.pop("process", None)
    if process is not None and process.poll() is None:
        process.terminate()


atexit.register(stop_server)


def _server_url(model: Path) -> str:
    """Starts Piper's web server once, on a free port that only this computer can reach."""
    process = _server.get("process")
    if process is not None and process.poll() is None:
        return str(_server["url"])
    python = piper_python()
    if python is None:
        raise SkaldError(t("piper.missing"))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(
        [str(python), "-m", "piper.http_server", "--host", "127.0.0.1", "--port", str(port),
         "-m", str(model), "--data-dir", str(BUNDLED), "--data-dir", str(voices_dir())],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        cwd=str(voices_dir()), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    _end_with_us(process)
    url = f"http://127.0.0.1:{port}"
    _server.update(process=process, url=url)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with _local.open(url + "/health", timeout=2):
                return url
        except OSError:
            time.sleep(0.2)
    stop_server()
    raise SkaldError(t("piper.read_failed", detail="Piper did not start"))


_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never send text to a proxy


def _synthesize_into(item: dict, text: str, wav_path: Path, shaped: dict) -> None:
    with _lock:
        url = _server_url(_paths(item)[0])
    body = json.dumps({
        "text": text,
        "voice": item["id"],
        "length_scale": shaped["length_scale"],
        "noise_scale": shaped["noise_scale"],
        "noise_w_scale": shaped["noise_w"],
    }).encode("utf-8")
    request = urllib.request.Request(url + "/synthesize", data=body, headers={"Content-Type": "application/json"})
    with _local.open(request, timeout=120) as response:
        wav_path.write_bytes(response.read())


def scale_wav(wav_path: Path, volume: int) -> None:
    level = max(0, min(100, int(volume)))
    if level >= 100:
        return
    factor = level / 100
    with wave.open(str(wav_path), "rb") as handle:
        params = handle.getparams()
        frames = handle.readframes(handle.getnframes())
    if params.sampwidth != 2 or not frames:
        return
    samples = array.array("h")
    samples.frombytes(frames)
    for index, sample in enumerate(samples):
        samples[index] = max(-32768, min(32767, int(sample * factor)))
    with wave.open(str(wav_path), "wb") as handle:
        handle.setparams(params)
        handle.writeframes(samples.tobytes())


def synthesize(text: str, name: str, rate: int, volume: int, emotion: str, tempo: float = 1.0) -> Path:
    item = _BY_ID[voice_id(name)]
    if not downloaded(item):
        download([item["id"]])
    shaped = delivery(rate, emotion, tempo)
    if not piper_installed():
        raise SkaldError(t("piper.missing"))
    wav_path = clip_path()
    try:
        _synthesize_into(item, text, wav_path, shaped)
    except SkaldError:
        raise
    except Exception as exc:
        raise SkaldError(t("piper.read_failed", detail=exc)) from exc
    if not wav_path.is_file() or wav_path.stat().st_size < 44:
        raise SkaldError(t("piper.no_audio"))
    scale_wav(wav_path, volume)
    return wav_path


def play(wav_path: Path) -> None:
    if sys.platform != "win32":
        raise SkaldError(t("piper.windows_audio"))
    import winsound

    winsound.PlaySound(str(wav_path), winsound.SND_FILENAME)


def silence() -> None:
    if sys.platform != "win32":
        return
    import winsound

    winsound.PlaySound(None, winsound.SND_PURGE)


def config_is_json(path: Path) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(data, dict)
