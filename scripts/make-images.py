#!/usr/bin/env python3
"""Renders the README banner and the GitHub social preview from desktop/dev/art/mormor.svg.
Needs: pip install playwright && playwright install chromium"""
import base64, os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'docs', 'images')
svg = 'data:image/svg+xml;base64,' + base64.b64encode(open(os.path.join(ROOT, 'desktop', 'dev', 'art', 'mormor.svg'), 'rb').read()).decode()


def card(w, h, s):
    return f'''<body style="margin:0;width:{w}px;height:{h}px;overflow:hidden;background:radial-gradient(700px 420px at 8% 0%,#fff3c4,transparent 70%),radial-gradient(600px 400px at 100% 100%,#d9c3ee,transparent 70%),#f4edcf;font-family:Inter,'Segoe UI',system-ui,sans-serif;color:#2b1c38">
<div style="position:absolute;left:{70*s}px;top:50%;transform:translateY(-50%);width:{760*s}px">
 <div style="font-size:{72*s}px;font-weight:800;letter-spacing:-.03em;line-height:1.02">Grandma's<br><span style="color:#6d4596">Reading Room</span></div>
 <div style="font-size:{28*s}px;margin-top:{22*s}px;color:#41294f">Your books, read aloud. Offline.</div>
 <div style="font-size:{19*s}px;margin-top:{24*s}px;color:#6f6178">Free text-to-speech for Windows · PDF · EPUB · Word · Piper voices</div>
</div>
<div style="position:absolute;right:{70*s}px;top:50%;transform:translateY(-50%)"><img src="{svg}" style="width:{350*s}px;display:block"></div></body>'''


os.makedirs(OUT, exist_ok=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get('CHROME') or None)
    page = browser.new_page()
    for name, w, h, s in (('social-preview.png', 1280, 640, 1), ('banner.png', 1280, 440, .85)):
        page.set_viewport_size({'width': w, 'height': h})
        page.set_content(card(w, h, s))
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(OUT, name))
    browser.close()
