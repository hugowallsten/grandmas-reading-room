"""Lokal Ollama. Misslyckas tyst så kapitlen ändå kan delas."""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

from skald.perform import NARRATOR, accept_performance
from skald.prosody import EMOTIONS
from skald.settings import load

_probe_at = 0.0
_probe_up = False


def extract_json(raw: str) -> dict | None:
    text = (raw or "").strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def probe(timeout: float = 0.8) -> bool:
    global _probe_at, _probe_up
    now = time.monotonic()
    if now - _probe_at < 30:
        return _probe_up
    _probe_at = now
    _probe_up = False
    base = load()["ollama_base"].rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=timeout) as response:
            _probe_up = response.status == 200
    except (urllib.error.URLError, TimeoutError, OSError):
        _probe_up = False
    return _probe_up


def _model(settings: dict) -> str:
    chosen = str(settings.get("ollama_model") or "").strip()
    if chosen:
        return chosen
    base = str(settings["ollama_base"]).rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/tags", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return ""
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list) or not models:
        return ""
    name = str((models[0] or {}).get("name") or "").strip()
    return name


_SYSTEM = (
    "Du är lektör för en högläsare. Din uppgift är berättarrösten: "
    "förstå texten och sätt tonen den ska läsas med. "
    "Svara bara med ett JSON-objekt. "
    "Hitta inte på kapitel eller personer som inte finns i underlaget."
)


def understanding_ready() -> bool:
    settings = load()
    if not settings.get("use_ai"):
        return False
    if settings.get("mind", "ollama") == "ollama":
        return probe()
    from skald.mind import key_is_set

    return key_is_set(str(settings.get("mind") or ""))


def _chat(prompt: str, timeout: float) -> dict | None:
    settings = load()
    if not settings.get("use_ai"):
        return None
    if settings.get("mind", "ollama") != "ollama":
        from skald.mind import complete

        content = complete(settings, _SYSTEM, prompt, timeout)
        return extract_json(str(content or ""))
    if not probe():
        return None
    model = _model(settings)
    if not model:
        return None
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {
                "role": "system",
                "content": _SYSTEM,
            },
            {"role": "user", "content": prompt},
        ],
        "options": {"temperature": 0.2},
    }
    request = urllib.request.Request(
        settings["ollama_base"].rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None
    content = ((payload.get("message") or {}).get("content")) if isinstance(payload, dict) else ""
    return extract_json(str(content or ""))


def prose(system: str, prompt: str, timeout: float = 45) -> str | None:
    """Vanlig text från den valda modellen. Tomt om den inte svarar."""
    settings = load()
    if not settings.get("use_ai"):
        return None
    if settings.get("mind", "ollama") != "ollama":
        from skald.mind import complete

        text = complete(settings, system, prompt, timeout)
        return str(text or "").strip() or None
    if not probe():
        return None
    model = _model(settings)
    if not model:
        return None
    body = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "options": {"temperature": 0.3},
    }
    request = urllib.request.Request(
        settings["ollama_base"].rstrip("/") + "/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None
    content = ((payload.get("message") or {}).get("content")) if isinstance(payload, dict) else ""
    return str(content or "").strip() or None


def read_book(title: str, chapters: list[dict]) -> dict | None:
    """chapters: position, title, excerpt."""
    blocks = []
    for chapter in chapters[:12]:
        excerpt = str(chapter.get("excerpt") or "")[:500]
        blocks.append(f"[{chapter.get('position')}] {chapter.get('title')}\n{excerpt}")
    prompt = (
        f"Titel: {title}\n\n"
        "Kapitel som redan är delade:\n\n"
        + "\n\n".join(blocks)
        + "\n\nSvara med JSON: "
        '{"about":"vad texten handlar om, 2-4 meningar","tone":"kort ton","language":"sv",'
        '"author":"författare eller tomt","work_date":"årtal om det syns, annars tomt",'
        '"difficulty":"Lätt, Medel, Krävande eller Svår","blurb":"exakt tre korta meningar",'
        '"chapters":[{"position":1,"summary":"en mening","mood":"calm"}],'
        '"cast":[{"name":"Elsa","role":"speaker","trait":"kort","voice_hint":"warm"}]}'
        "\nmood är en av: " + ", ".join(EMOTIONS) + ". "
        "role är narrator eller speaker. En berättare räcker. voice_hint är warm, bright, low, light eller child."
    )
    data = _chat(prompt, timeout=45)
    if not data:
        return None
    about = re.sub(r"\s+", " ", str(data.get("about") or "")).strip()[:700]
    if len(about) < 20:
        return None
    return data


def sift_index(title: str, chapters: list[dict]) -> set[int] | None:
    """Ollama säger vilka indexrader som är kapitel. Övriga är innehåll, omslag eller skräp."""
    shown = chapters[:40]
    if len(shown) < 2:
        return None
    blocks = []
    for chapter in shown:
        excerpt = re.sub(r"\s+", " ", str(chapter.get("excerpt") or "")).strip()[:180]
        blocks.append(f"[{chapter.get('position')}] {chapter.get('title')}\n{excerpt}")
    prompt = (
        f"Bok: {title}\n\n"
        "Det här är ett index. Sålla ut vad som är vad. "
        "keep ska bara innehålla positioner som är riktiga kapitel att läsa högt. "
        "Hoppa över innehållsförteckning, copyright, kolofon, register, reklam och en ren titelsida.\n\n"
        + "\n\n".join(blocks)
        + '\n\nSvara med {"keep":[2,3]} och inget annat. keep får bara ha positioner från listan.'
    )
    data = _chat(prompt, timeout=60)
    if not data:
        return None
    allowed = {int(chapter.get("position")) for chapter in shown if str(chapter.get("position") or "").isdigit() or isinstance(chapter.get("position"), int)}
    keep: set[int] = set()
    for item in data.get("keep") or []:
        try:
            position = int(item)
        except (TypeError, ValueError):
            continue
        if position in allowed:
            keep.add(position)
    return keep or None


def perform_chapter(body: str, cast_names: list[str]) -> list[dict] | None:
    if len(body or "") > 12000:
        return None
    names = ", ".join(cast_names[:12]) or NARRATOR
    prompt = (
        "Dela kapitlet i uppläsningsstycken. Kopiera texten, skriv inte om den. "
        f"Talare får bara vara: {names}. Känsla är en av: {', '.join(EMOTIONS)}. "
        'Svara med {"segments":[{"speaker":"Berättare","emotion":"calm","text":"..."}]}\n\n'
        + body[:12000]
    )
    data = _chat(prompt, timeout=6)
    if not data:
        return None
    return accept_performance(body, data)
