"""Nyckel för förståelse. Nyckeln stannar i Skalds hem och skrivs aldrig ut."""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request

from skald.errors import SkaldError
from skald.i18n import t
from skald.paths import ensure_home, home

KINDS = {"grok", "flash", "opus", "own"}
_MODELS = {"grok": "grok-4", "flash": "gemini-2.5-flash", "opus": "claude-opus-4-5"}


def key_path(kind: str):
    if kind not in KINDS:
        raise SkaldError(t("mind.wrong_key"))
    return home() / f"mind-{kind}.key"


def api_key(kind: str) -> str:
    if kind not in KINDS:
        return ""
    path = key_path(kind)
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    return ""


def key_is_set(kind: str) -> bool:
    return bool(api_key(kind))


def save_key(kind: str, key: str) -> None:
    if kind not in KINDS:
        raise SkaldError(t("mind.wrong_key"))
    cleaned = (key or "").strip()
    path = key_path(kind)
    if not cleaned:
        if path.is_file():
            path.unlink()
        return
    if not re.fullmatch(r"[A-Za-z0-9_\-\.=]{12,300}", cleaned):
        raise SkaldError(t("mind.bad_key"))
    ensure_home()
    path.write_text(cleaned + "\n", encoding="utf-8")


def complete(settings: dict, system: str, prompt: str, timeout: float) -> str | None:
    kind = str(settings.get("mind") or "")
    if kind not in KINDS:
        return None
    secret = api_key(kind)
    if not secret:
        return None
    model = str(settings.get("mind_model") or "").strip() or _MODELS.get(kind, "")
    if not model:
        return None
    try:
        if kind == "flash":
            return _flash(secret, model, system, prompt, timeout)
        if kind == "opus":
            return _opus(secret, model, system, prompt, timeout)
        base = "https://api.x.ai/v1" if kind == "grok" else str(settings.get("mind_base") or "").rstrip("/")
        if not base:
            return None
        return _openai(base, secret, model, system, prompt, timeout)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def _openai(base: str, secret: str, model: str, system: str, prompt: str, timeout: float) -> str | None:
    body = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    request = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {secret}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        return None
    content = ((choices[0] or {}).get("message") or {}).get("content")
    return str(content or "") or None


def _flash(secret: str, model: str, system: str, prompt: str, timeout: float) -> str | None:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": secret},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    candidates = payload.get("candidates") if isinstance(payload, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return None
    parts = (((candidates[0] or {}).get("content") or {}).get("parts")) or []
    if not parts:
        return None
    return str((parts[0] or {}).get("text") or "") or None


def _opus(secret: str, model: str, system: str, prompt: str, timeout: float, image: tuple[str, str] | None = None) -> str | None:
    content: list[dict] = []
    if image:
        content.append({
            "type": "image",
            "source": {"type": "base64", "media_type": image[0], "data": image[1]},
        })
    content.append({"type": "text", "text": prompt})
    body = {"model": model, "max_tokens": 700, "system": system, "messages": [{"role": "user", "content": content}]}
    request = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": secret,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    blocks = payload.get("content") if isinstance(payload, dict) else None
    if not isinstance(blocks, list):
        return None
    text = "".join(str(block.get("text") or "") for block in blocks if isinstance(block, dict))
    return text.strip() or None


def look(settings: dict, system: str, prompt: str, image: bytes, mime: str, timeout: float = 60) -> str | None:
    """Titta på en bild. Nyckeln lämnar inte felmeddelandet."""
    kind = str(settings.get("mind") or "")
    coded = base64.standard_b64encode(image).decode("ascii")
    try:
        if kind == "ollama":
            return _ollama_look(settings, system, prompt, coded, timeout)
        if kind not in KINDS:
            return None
        secret = api_key(kind)
        if not secret:
            return None
        model = str(settings.get("mind_model") or "").strip() or _MODELS.get(kind, "")
        if kind == "opus":
            return _opus(secret, model, system, prompt, timeout, (mime, coded))
        if kind == "flash":
            return _flash_look(secret, model, system, prompt, mime, coded, timeout)
        base = "https://api.x.ai/v1" if kind == "grok" else str(settings.get("mind_base") or "").rstrip("/")
        if not base:
            return None
        return _openai_look(base, secret, model, system, prompt, mime, coded, timeout)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def _ollama_look(settings: dict, system: str, prompt: str, coded: str, timeout: float) -> str | None:
    model = str(settings.get("ollama_model") or "").strip()
    if not model:
        return None
    body = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt, "images": [coded]},
        ],
        "options": {"temperature": 0.2},
    }
    request = urllib.request.Request(
        str(settings.get("ollama_base") or "").rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    content = ((payload.get("message") or {}).get("content")) if isinstance(payload, dict) else ""
    return str(content or "").strip() or None


def _openai_look(base: str, secret: str, model: str, system: str, prompt: str, mime: str, coded: str, timeout: float) -> str | None:
    body = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{coded}"}},
            ]},
        ],
    }
    request = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {secret}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices:
        return None
    content = ((choices[0] or {}).get("message") or {}).get("content")
    return str(content or "").strip() or None


def _flash_look(secret: str, model: str, system: str, prompt: str, mime: str, coded: str, timeout: float) -> str | None:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [
            {"text": prompt},
            {"inlineData": {"mimeType": mime, "data": coded}},
        ]}],
        "generationConfig": {"temperature": 0.2},
    }
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": secret},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read(200_000).decode("utf-8"))
    candidates = payload.get("candidates") if isinstance(payload, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return None
    parts = (((candidates[0] or {}).get("content") or {}).get("parts")) or []
    text = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict))
    return text.strip() or None
