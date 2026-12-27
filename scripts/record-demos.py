#!/usr/bin/env python3
"""Records the README demos: scripted sessions of the real window, with sample books and no engine.

The voice is a silent stand-in, so the highlight moves at a reading pace without sound.

Needs: pip install playwright && playwright install chromium, and ffmpeg.
Usage: python3 scripts/record-demos.py [demo-number ...]
Output: docs/demos/NN-name.gif (README) and NN-name.mp4
"""
import os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'desktop', 'dev'))
import preview  # noqa: E402

OUT = os.path.join(ROOT, 'docs', 'demos')
W, H = 1280, 800

INIT_JS = r"""
document.addEventListener('DOMContentLoaded', () => {
  const css = document.createElement('style');
  css.textContent = `
  #dm-cur{position:fixed;z-index:100000;width:20px;height:20px;border-radius:50%;background:rgba(109,69,150,.9);border:2px solid #fff;pointer-events:none;transform:translate(-50%,-50%);left:-50px;top:-50px;box-shadow:0 2px 8px rgba(0,0,0,.5)}
  #dm-cur.down{transform:translate(-50%,-50%) scale(.6)}
  #dm-cap{position:fixed;z-index:100001;top:44px;pointer-events:none;left:50%;transform:translateX(-50%);background:#6d4596;color:#fff;padding:8px 20px;border-radius:99px;font:600 17px system-ui,sans-serif;box-shadow:0 4px 18px rgba(0,0,0,.5);white-space:nowrap;opacity:0;transition:opacity .25s}
  #dm-cap.on{opacity:1}
  #phone{display:none!important}`;
  document.head.appendChild(css);
  const cur = document.createElement('div'); cur.id = 'dm-cur'; document.body.appendChild(cur);
  const cap = document.createElement('div'); cap.id = 'dm-cap'; document.body.appendChild(cap);
  addEventListener('mousemove', (e) => { cur.style.left = e.clientX + 'px'; cur.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => cur.classList.add('down'), true);
  addEventListener('mouseup', () => cur.classList.remove('down'), true);
  // A silent voice whose length follows the sentence, with just enough signal for the word clock.
  window.skald.speak = (...args) => {
    const item = args.find((a) => a && typeof a === 'object' && a.text) || { text: args.find((a) => typeof a === 'string') || '' };
    const rate = 8000, count = Math.round(rate * Math.max(1.2, String(item.text).length * 0.062));
    const view = new DataView(new ArrayBuffer(44 + count * 2));
    const put = (at, text) => [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
    put(0, 'RIFF'); view.setUint32(4, 36 + count * 2, true); put(8, 'WAVE'); put(12, 'fmt ');
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    put(36, 'data'); view.setUint32(40, count * 2, true);
    for (let i = 0; i < count; i += 1) view.setInt16(44 + i * 2, i % 2 ? 260 : -260, true);
    return Promise.resolve({ ok: true, audio: new Uint8Array(view.buffer) });
  };
});
"""


class Demo:
    def __init__(self, pw, url, n, name):
        self.n, self.name = n, name
        self.tmp = tempfile.mkdtemp(prefix='grr-vid-')
        self.browser = pw.chromium.launch(executable_path=os.environ.get('CHROME') or None,
                                          args=['--autoplay-policy=no-user-gesture-required'])
        self.ctx = self.browser.new_context(viewport={'width': W, 'height': H}, locale='en-US',
                                            record_video_dir=self.tmp, record_video_size={'width': W, 'height': H})
        self.ctx.add_init_script(INIT_JS)
        self.pg = self.ctx.new_page()
        self.errors = []
        self.pg.on('pageerror', lambda e: self.errors.append(str(e)))
        self.pg.goto(url + '?lang=en')
        self.pg.wait_for_selector('#books .volume')
        self.pg.wait_for_timeout(900)

    def cap(self, text, ms=1500):
        self.pg.evaluate("t => { const c = document.getElementById('dm-cap'); c.textContent = t; c.classList.add('on'); }", text)
        self.pg.wait_for_timeout(ms)

    def move(self, sel, pause=300):
        el = self.pg.locator(sel).first
        el.scroll_into_view_if_needed()
        b = el.bounding_box()
        self.pg.mouse.move(b['x'] + b['width'] / 2, b['y'] + b['height'] / 2, steps=16)
        self.pg.wait_for_timeout(pause)

    def click(self, sel, pause=600):
        self.move(sel, 150)
        self.pg.mouse.down(); self.pg.mouse.up()
        self.pg.wait_for_timeout(pause)

    def finish(self):
        self.pg.wait_for_timeout(600)
        video = self.pg.video.path()
        self.ctx.close(); self.browser.close()
        if self.errors:
            raise SystemExit(f'demo {self.n}: page errors: {self.errors}')
        base = os.path.join(OUT, f'{self.n:02d}-{self.name}')
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', '0.6', '-i', video, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '26',
                        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', base + '.mp4'], check=True)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', base + '.mp4', '-vf',
                        'fps=8,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle',
                        base + '.gif'], check=True)
        shutil.rmtree(self.tmp, ignore_errors=True)
        print(f'  -> {os.path.basename(base)}: gif {os.path.getsize(base + ".gif") // 1024} KB, mp4 {os.path.getsize(base + ".mp4") // 1024} KB', flush=True)


def shelf(d):
    d.cap('Your books, in a card catalogue')
    d.move('.volume[data-book="udden02"]', 1700)
    d.cap('Hover for the library card', 800)
    d.move('.volume[data-book="harbor03"]', 1900)
    d.cap('Pick a book and Grandma opens it', 700)
    d.click('.volume[data-book="bryggan01"]', 1800)


def read_aloud(d):
    d.click('.volume[data-book="udden02"]', 1200)
    d.cap('Press Play: the highlight follows the voice', 800)
    d.click('#play', 7500)
    d.cap('Pause whenever you like', 600)
    d.click('#play', 1200)


def original(d):
    d.click('.volume[data-book="rapport04"]', 1500)
    d.cap('PDF: see the page as it looks', 900)
    if d.pg.get_attribute('#mode-original', 'aria-pressed') != 'true':
        d.click('#mode-original', 1200)
    d.cap('Read aloud, right on the page', 600)
    d.click('#play', 7000)
    d.click('#play', 900)


def settings(d):
    d.click('#open-settings', 1000)
    d.cap('Voices, language and help links', 1400)
    d.move('.voice-links', 2400)
    d.cap('English or Swedish, switched at once', 700)
    d.move('#lang-pick', 500)
    d.pg.select_option('#lang-pick', 'sv')
    d.pg.wait_for_timeout(2200)


DEMOS = [('shelf', shelf), ('read-aloud', read_aloud), ('pdf-page', original), ('settings', settings)]

if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    server = preview.start()
    url = f'http://127.0.0.1:{server.server_address[1]}/'
    want = {int(a) for a in sys.argv[1:]} or set(range(1, len(DEMOS) + 1))
    with sync_playwright() as pw:
        for i, (name, run) in enumerate(DEMOS, 1):
            if i in want:
                print(f'demo {i}: {name}', flush=True)
                demo = Demo(pw, url, i, name)
                run(demo)
                demo.finish()
    server.shutdown()
