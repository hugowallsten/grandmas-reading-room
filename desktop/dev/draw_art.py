"""Ritar om bilderna som följer med appen: rummet bakom hyllan och ikonerna.

    python desktop/dev/draw_art.py

  renderer/room.svg    bokhyllorna bakom katalogen. Ritas här, av kod, med ett fast frö.
  renderer/icon.png    mormor, 256 x 256
  electron/icon.ico    mormor i 16 till 256 bildpunkter

Mormor ritas från dev/art/mormor.svg. Det behövs Pillow och antingen rsvg-convert
eller Playwright med Chromium (samma som ui_check.py använder).
"""

from __future__ import annotations

import io
import random
import shutil
import subprocess
from pathlib import Path

DEV = Path(__file__).resolve().parent
DESKTOP = DEV.parent
MORMOR = DEV / "art" / "mormor.svg"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]

CLOTH = ["#5a2326", "#27413a", "#23344a", "#7a5a22", "#4a2f5e", "#6b4a33", "#3a2a22", "#354a2c", "#5e3f86", "#7a3b2e", "#2c3f46", "#8a6a3a"]
W, H = 1600, 1000


def room_svg(seed: int = 1907) -> str:
    """Fem hyllplan med bokryggar. Mörkt i kanterna, lite ljusare i mitten där lampan står."""
    rng = random.Random(seed)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice">',
        "<defs>"
        '<linearGradient id="plank" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8a5a32"/><stop offset=".5" stop-color="#5c3a22"/><stop offset="1" stop-color="#2a1a11"/></linearGradient>'
        '<linearGradient id="post" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2a1a11"/><stop offset=".5" stop-color="#6b4224"/><stop offset="1" stop-color="#2a1a11"/></linearGradient>'
        '<radialGradient id="lamp" cx=".5" cy=".42" r=".7"><stop offset="0" stop-color="#ffd98a" stop-opacity=".16"/><stop offset=".5" stop-color="#1c120c" stop-opacity=".25"/><stop offset="1" stop-color="#0a0604" stop-opacity=".82"/></radialGradient>'
        "</defs>",
        f'<rect width="{W}" height="{H}" fill="#140c08"/>',
    ]
    row_h = H / 5
    for row in range(5):
        top = row * row_h
        floor = top + row_h - 16
        x = 6.0
        while x < W - 10:
            if rng.random() < 0.045:
                x += rng.uniform(26, 60)
                continue
            wide = rng.uniform(15, 38)
            tall = rng.uniform(row_h * 0.52, row_h * 0.84)
            cloth = rng.choice(CLOTH)
            lean = rng.uniform(-7, 7) if rng.random() < 0.07 else 0
            turn = f' transform="rotate({lean:.1f} {x + wide / 2:.0f} {floor:.0f})"' if lean else ""
            y = floor - tall
            band = rng.choice(["#e2b65a", "#cfc3ae", "#c9a8e6", ""])
            piece = f'<g{turn}><rect x="{x:.1f}" y="{y:.1f}" width="{wide:.1f}" height="{tall:.1f}" rx="2" fill="{cloth}"/>'
            piece += f'<rect x="{x:.1f}" y="{y:.1f}" width="{wide * 0.22:.1f}" height="{tall:.1f}" rx="2" fill="#fff" opacity=".07"/>'
            if band:
                at = y + tall * rng.uniform(0.14, 0.3)
                piece += f'<rect x="{x:.1f}" y="{at:.1f}" width="{wide:.1f}" height="3" fill="{band}" opacity=".55"/>'
                if rng.random() < 0.5:
                    piece += f'<rect x="{x:.1f}" y="{at + tall * 0.45:.1f}" width="{wide:.1f}" height="3" fill="{band}" opacity=".4"/>'
            parts.append(piece + "</g>")
            x += wide + rng.uniform(0.5, 2.5)
        parts.append(f'<rect x="0" y="{floor:.1f}" width="{W}" height="16" fill="url(#plank)"/>')
        parts.append(f'<rect x="0" y="{top:.1f}" width="{W}" height="{row_h * 0.3:.1f}" fill="#000" opacity=".38"/>')
    for x in (0, 392, 792, 1192, W - 16):
        parts.append(f'<rect x="{x}" y="0" width="16" height="{H}" fill="url(#post)"/>')
    parts.append(f'<rect width="{W}" height="{H}" fill="url(#lamp)"/>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def mormor_png(size: int) -> bytes:
    """Mormor som png. rsvg-convert om det finns, annars Chromium genom Playwright."""
    tool = shutil.which("rsvg-convert")
    if tool:
        return subprocess.run([tool, "-w", str(size), "-h", str(size), str(MORMOR)], check=True, capture_output=True).stdout
    from playwright.sync_api import sync_playwright

    with sync_playwright() as play:
        browser = play.chromium.launch()
        page = browser.new_page(viewport={"width": size, "height": size})
        page.set_content(f'<body style="margin:0;background:transparent">{MORMOR.read_text(encoding="utf-8")}</body>')
        data = page.screenshot(omit_background=True)
        browser.close()
    return data


def main() -> int:
    from PIL import Image

    (DESKTOP / "renderer" / "room.svg").write_text(room_svg(), encoding="utf-8")
    big = Image.open(io.BytesIO(mormor_png(1024))).convert("RGBA")
    big.resize((256, 256), Image.LANCZOS).save(DESKTOP / "renderer" / "icon.png", optimize=True)
    big.save(DESKTOP / "electron" / "icon.ico", sizes=[(size, size) for size in ICO_SIZES])
    print("room.svg, icon.png och icon.ico är ritade.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
