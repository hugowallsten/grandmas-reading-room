"""Inställningar. Nyckeln för förståelse ligger i en egen fil, inte här."""

from __future__ import annotations

import json
import re
from urllib.parse import urlparse

from skald.errors import SkaldError
from skald.i18n import choice as lang_choice
from skald.i18n import t
from skald.paths import ensure_home, settings_path
from skald.voices import safe_voice_name

_MINDS = {"ollama", "grok", "flash", "opus", "own"}
_DEFAULTS = {
    "ollama_base": "http://127.0.0.1:11434",
    "ollama_model": "",
    "use_ai": True,
    "engine": "sapi",
    "mind": "ollama",
    "mind_model": "",
    "mind_base": "",
    "narrator_voice": "",
    "voice_pool": [],
    "improvise": True,
    "rewrite": False,
    "talk": False,
    "lang": "auto",
}


def _local_base(base: str) -> str:
    raw = (base or "").strip()
    if not raw:
        return _DEFAULTS["ollama_base"]
    if not (raw.startswith("http://") or raw.startswith("https://")):
        raise SkaldError(t("set.ollama_http"))
    host = (urlparse(raw).hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SkaldError(t("set.ollama_local"))
    return raw[:200]


def _model(value: str) -> str:
    model = (value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.:/\-]{0,80}", model):
        raise SkaldError(t("set.bad_model"))
    return model


def _mind(value: str) -> str:
    mind = (value or "").strip().lower()
    if mind not in _MINDS:
        raise SkaldError(t("set.pick_mind"))
    return mind


def _mind_base(value: str) -> str:
    raw = (value or "").strip()[:200]
    if not raw:
        return ""
    if not (raw.startswith("http://") or raw.startswith("https://")):
        raise SkaldError(t("set.base_http"))
    host = (urlparse(raw).hostname or "").lower()
    if raw.startswith("http://") and host not in {"127.0.0.1", "localhost", "::1"}:
        raise SkaldError(t("set.base_https"))
    return raw.rstrip("/")


def _pool(value) -> list[str]:
    if not isinstance(value, list):
        return []
    names = []
    for item in value[:40]:
        voice = safe_voice_name(str(item or ""))
        if voice and voice not in names:
            names.append(voice)
    return names


def load() -> dict:
    path = settings_path()
    data: dict = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError:
            loaded = {}
        if isinstance(loaded, dict):
            data = loaded
    out = dict(_DEFAULTS)
    if "use_ai" in data:
        out["use_ai"] = bool(data["use_ai"])
    if "ollama_base" in data:
        try:
            out["ollama_base"] = _local_base(str(data.get("ollama_base") or ""))
        except SkaldError:
            out["ollama_base"] = _DEFAULTS["ollama_base"]
    if "ollama_model" in data:
        try:
            out["ollama_model"] = _model(str(data.get("ollama_model") or ""))
        except SkaldError:
            out["ollama_model"] = ""
    if "mind" in data:
        try:
            out["mind"] = _mind(str(data.get("mind") or ""))
        except SkaldError:
            out["mind"] = "ollama"
    if "mind_model" in data:
        try:
            out["mind_model"] = _model(str(data.get("mind_model") or ""))
        except SkaldError:
            out["mind_model"] = ""
    if "mind_base" in data:
        try:
            out["mind_base"] = _mind_base(str(data.get("mind_base") or ""))
        except SkaldError:
            out["mind_base"] = ""
    out["narrator_voice"] = safe_voice_name(str(data.get("narrator_voice") or ""))
    out["voice_pool"] = _pool(data.get("voice_pool") or [])
    if "improvise" in data:
        out["improvise"] = bool(data.get("improvise"))
    if "rewrite" in data:
        out["rewrite"] = bool(data.get("rewrite"))
    if "talk" in data:
        out["talk"] = bool(data.get("talk"))
    out["lang"] = lang_choice(data.get("lang"))
    out["engine"] = "sapi"
    from skald.mind import key_is_set

    out["mind_key"] = key_is_set(out["mind"]) if out["mind"] != "ollama" else False
    return out


def save(patch: dict) -> dict:
    if not isinstance(patch, dict):
        raise SkaldError(t("set.not_object"))
    current = load()
    if "use_ai" in patch:
        current["use_ai"] = bool(patch["use_ai"])
    if "ollama_base" in patch:
        current["ollama_base"] = _local_base(str(patch.get("ollama_base") or ""))
    if "ollama_model" in patch:
        current["ollama_model"] = _model(str(patch.get("ollama_model") or ""))
    if "mind" in patch:
        current["mind"] = _mind(str(patch.get("mind") or ""))
    if "mind_model" in patch:
        current["mind_model"] = _model(str(patch.get("mind_model") or ""))
    if "mind_base" in patch:
        current["mind_base"] = _mind_base(str(patch.get("mind_base") or ""))
    if "narrator_voice" in patch:
        current["narrator_voice"] = safe_voice_name(str(patch.get("narrator_voice") or ""))
    if "voice_pool" in patch:
        current["voice_pool"] = _pool(patch.get("voice_pool"))
    if "improvise" in patch:
        current["improvise"] = bool(patch.get("improvise"))
    if "rewrite" in patch:
        current["rewrite"] = bool(patch.get("rewrite"))
    if "talk" in patch:
        current["talk"] = bool(patch.get("talk"))
    if "lang" in patch:
        current["lang"] = lang_choice(patch.get("lang"))
    current["engine"] = "sapi"
    stored = {key: current[key] for key in _DEFAULTS}
    ensure_home()
    settings_path().write_text(json.dumps(stored, ensure_ascii=False, indent=2), encoding="utf-8")
    from skald.mind import key_is_set

    current["mind_key"] = key_is_set(current["mind"]) if current["mind"] != "ollama" else False
    return current
