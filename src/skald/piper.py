"""Svenska berättarröster från Piper. Filerna hämtas till den här datorn."""

from __future__ import annotations

import array
import json
import sys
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
        "license": "",
        "onnx": _LESSAC_ONNX,
        "config": _LESSAC_JSON,
    },
    {
        "id": "en_US-ryan-medium",
        "label": "Ryan",
        "tag": "en_backup",
        "gender": "Male",
        "culture": "en-US",
        "license": "",
        "onnx": _RYAN_ONNX,
        "config": _RYAN_JSON,
    },
    {
        "id": "en_GB-alba-medium",
        "label": "Alba",
        "tag": "en_backup",
        "gender": "Female",
        "culture": "en-GB",
        "license": "",
        "onnx": _ALBA_ONNX,
        "config": _ALBA_JSON,
    },
)
_BY_ID = {item["id"]: item for item in CATALOG}
_loaded: dict[str, object] = {}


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
    folder = voices_dir()
    return folder / f"{item['id']}.onnx", folder / f"{item['id']}.onnx.json"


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


def piper_installed() -> bool:
    try:
        import piper  # noqa: F401
    except ImportError:
        return False
    return True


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


def _load(item: dict):
    if not piper_installed():
        raise SkaldError(t("piper.missing"))
    cached = _loaded.get(item["id"])
    if cached is not None:
        return cached
    from piper import PiperVoice

    onnx, _config = _paths(item)
    model = PiperVoice.load(str(onnx))
    _loaded[item["id"]] = model
    return model


def _synthesize_into(model: object, text: str, wav_path: Path, shaped: dict) -> None:
    length = shaped["length_scale"]
    noise = shaped["noise_scale"]
    noise_w = shaped["noise_w"]
    with wave.open(str(wav_path), "wb") as handle:
        if hasattr(model, "synthesize_wav"):
            try:
                from piper.config import SynthesisConfig

                config = SynthesisConfig(
                    length_scale=length,
                    noise_scale=noise,
                    noise_w_scale=noise_w,
                )
                model.synthesize_wav(text, handle, syn_config=config)
                return
            except (TypeError, ImportError):
                pass
        synthesize = getattr(model, "synthesize")
        try:
            synthesize(text, handle, length_scale=length, noise_scale=noise, noise_w=noise_w)
        except TypeError:
            synthesize(text, handle)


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
    model = _load(item)
    wav_path = clip_path()
    try:
        _synthesize_into(model, text, wav_path, shaped)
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
