"""Omslag. En bild från pdf:en, annars en enkel framsida med titeln."""

from __future__ import annotations

import html
from pathlib import Path

from skald.paths import ensure_home


def cover_dir() -> Path:
    folder = ensure_home() / "covers"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _svg(title: str) -> str:
    text = html.escape((title or "Skald").strip()[:80] or "Skald")
    hue = sum(ord(char) for char in text) % 360
    words = text.split()
    lines = []
    buf = ""
    for word in words:
        trial = f"{buf} {word}".strip()
        if buf and len(trial) > 16:
            lines.append(buf)
            buf = word
        else:
            buf = trial
    if buf:
        lines.append(buf)
    lines = lines[:6] or ["Skald"]
    start = 168 - (len(lines) - 1) * 16
    tspans = "\n".join(
        f'<tspan x="28" dy="{"0" if index == 0 else "32"}">{line}</tspan>'
        for index, line in enumerate(lines)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 360">'
        f'<rect width="240" height="360" fill="hsl({hue} 28% 28%)"/>'
        f'<rect x="16" y="16" width="208" height="328" fill="none" stroke="hsl({hue} 30% 72%)" stroke-width="1"/>'
        f'<text y="{start}" fill="#f3eee6" font-family="Georgia, serif" font-size="26">{tspans}</text>'
        "</svg>"
    )


def paint(book_id: str, title: str, image: tuple[bytes, str] | None = None) -> str:
    """Sparar omslaget och returnerar sökvägen relativ till Skalds hem."""
    folder = cover_dir()
    for old in folder.glob(f"{book_id}.*"):
        if image is None and old.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return f"covers/{old.name}"
        if image is not None:
            old.unlink(missing_ok=True)
    if image is not None:
        mime = image[1]
        suffix = ".png" if mime == "image/png" else ".jpg"
        dest = folder / f"{book_id}{suffix}"
        dest.write_bytes(image[0])
        return f"covers/{dest.name}"
    dest = folder / f"{book_id}.svg"
    dest.write_text(_svg(title), encoding="utf-8")
    return f"covers/{dest.name}"
