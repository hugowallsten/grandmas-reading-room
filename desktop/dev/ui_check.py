"""Klickar igenom renderern i en huvudlös Chromium, med påhittad data från mock-api.js.

    pip install playwright && playwright install chromium
    python desktop/dev/ui_check.py                 # bilder i desktop/dev/shots/
    python desktop/dev/ui_check.py --out /tmp/shots --chrome /usr/bin/google-chrome
    python desktop/dev/ui_check.py --lang en        # bara engelska. Utan --lang körs både en och sv.

Skriptet går igenom allt på engelska och på svenska (bilderna hamnar i shots/en och shots/sv),
tar skärmbilder av varje steg, kontrollerar några beteenden och samlar fel från konsolen. Det avslutar med kod 1 om något steg eller någon konsolrad felar.
Electron, IPC och riktiga röster provas inte här.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preview  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    raise SystemExit("Playwright saknas. Kör: pip install playwright && playwright install chromium")


# Det som står i fönstret på respektive språk. Samma nycklar, så varje steg provas på båda.
WORDS = {
    "sv": {
        "name": "Mormors Läsesal", "figure": "Mormor", "mock_engine": "Påhittad motor", "mock_error": "Påhittat fel", "mock_answer": "Påhittat svar",
        "empty": "tom", "throw": "Slänga", "saved": "sparad", "soniox": "Soniox svarade inte", "percent100": "100 %", "percent120": "120 %",
        "speed1": "1,00×", "speed15": "1,50×", "heading": "Rubrik", "pause": "Pausa", "sentence": "Mening", "play_chapter": "Spela kapitlet",
        "chapter2": "Bron", "width": "Bredd", "audio": "Ljud", "shelf_empty": "Hyllan är tom", "sample": "Bryggan", "no_engine": "startade inte",
        "stamp": "06 DEC 2026", "level": "Nivå 3 av 3", "unread": "Inte läst än", "paused_at": "Paus vid", "talk": "Prata", "mic": "Mikrofonen",
        "sentence1": "Mening 1", "restart": "Starta om stycket", "settings": "Inställningar", "narrator": "Berättare", "today_month": "DEC",
        "lang_saved": "svenska", "own_voice": "Egen röst",
    },
    "en": {
        "name": "Grandma's Reading Room", "figure": "Grandma", "mock_engine": "Made-up engine", "mock_error": "Made-up error", "mock_answer": "Made-up answer",
        "empty": "empty", "throw": "Throw", "saved": "saved", "soniox": "Soniox did not answer", "percent100": "100%", "percent120": "120%",
        "speed1": "1.00×", "speed15": "1.50×", "heading": "Heading", "pause": "Pause", "sentence": "Sentence", "play_chapter": "Play chapter",
        "chapter2": "The Bridge", "width": "Width", "audio": "Sound", "shelf_empty": "The shelf is empty", "sample": "The Jetty", "no_engine": "did not start",
        "stamp": "DEC 06 2026", "level": "Level 3 of 3", "unread": "Not read yet", "paused_at": "Paused at", "talk": "Talk", "mic": "microphone",
        "sentence1": "Sentence 1", "restart": "Restart the paragraph", "settings": "Settings", "narrator": "Narrator", "today_month": "DEC",
        "lang_saved": "English", "own_voice": "Own voice",
    },
}


class Run:
    def __init__(self, browser, base: str, out: Path, lang: str = "en") -> None:
        self.browser = browser
        self.base = base
        self.lang = lang
        self.w = WORDS[lang]
        self.out = out / lang
        self.out.mkdir(parents=True, exist_ok=True)
        self.problems: list[str] = []
        self.notes: list[str] = []
        self.passed = 0

    def page(self, query: str = "", width: int = 1440, height: int = 900, storage: dict | None = None, mobile: bool = False, base: str = "", lang: str | None = "", locale: str = ""):
        """lang: "" ger körningens språk i adressen (?lang=). None lämnar adressen utan språk, så att auto och valet provas."""
        chosen = self.lang if lang == "" else lang
        if chosen:
            query = f"{query}&lang={chosen}" if query else f"lang={chosen}"
        context = self.browser.new_context(
            **({"locale": locale} if locale else {}),
            viewport={"width": width, "height": height},
            has_touch=mobile,
            device_scale_factor=2 if mobile else 1,
        )
        if storage:
            pairs = "".join(f"localStorage.setItem({key!r}, {value!r});" for key, value in storage.items())
            context.add_init_script(pairs)
        page = context.new_page()
        label = f"{self.lang}: " + (query or ("telefon" if base else "standard"))
        page.on("console", lambda message: self._console(label, message))
        page.on("pageerror", lambda error: self.problems.append(f"[{label}] sidfel: {error}"))
        page.on("requestfailed", lambda request: self.problems.append(f"[{label}] hämtning misslyckades: {request.url[:120]}"))
        page.on("response", lambda response: self._response(label, response))
        page.goto((base or self.base) + (f"?{query}" if query else ""))
        page.wait_for_function("document.querySelector('#books') !== null")
        page.wait_for_timeout(450)
        return page

    def _console(self, label: str, message) -> None:
        if message.type in ("error", "warning"):
            self.problems.append(f"[{label}] konsol {message.type}: {message.text}")

    def _response(self, label: str, response) -> None:
        if response.status >= 400:
            self.problems.append(f"[{label}] {response.status} {response.url[:120]}")

    def shot(self, page, name: str) -> None:
        page.screenshot(path=str(self.out / f"{name}.png"))

    def check(self, what: str, ok: bool, detail: str = "") -> None:
        if ok:
            self.passed += 1
        else:
            self.problems.append(f"MISSLYCKADES [{self.lang}]: {what}{' (' + detail + ')' if detail else ''}")


def text(page, selector: str) -> str:
    return (page.text_content(selector) or "").strip()


FITS = """() => [...document.querySelectorAll('#quire .leaf')].every(leaf => {
  const box = leaf.getBoundingClientRect();
  if (!box.width) return true;
  return [...leaf.querySelectorAll('.sentence')].every(s => s.getBoundingClientRect().bottom <= box.bottom - 8);
})"""

LINE_FOLLOWS = """() => {
  const line = document.querySelector('#speak-line');
  const now = document.querySelector('#book .sentence.now');
  if (!line || line.hidden || !now) return false;
  const want = (now.closest('p') || now).getBoundingClientRect();
  const have = line.getBoundingClientRect();
  return Math.abs(have.top - (want.top - 6)) < 3 && Math.abs(have.left - (want.left - 6)) < 3;
}"""


# Text som inte ryms: knappar och etiketter där innehållet är bredare än rutan, eller som sticker ut ur fönstret.
CLIPPED = """() => [...document.querySelectorAll('button, .plaque, h1, h2, h3, label, .note, .stamp, .lvl, .card-level, .rank, .now, .progress, #top-title')].filter(el => {
  if (!el.offsetParent || el.closest('[hidden], .legacy, .volume, .sr-only, #drawer-index-list, #drawer-page-list, #people, .player-more')) return false;
  const box = el.getBoundingClientRect();
  if (box.width < 2 || box.height < 2) return false;
  const style = getComputedStyle(el);
  if (style.textOverflow === 'ellipsis') return false;
  const scroller = el.closest('.gear-body, .dock-read, .pdf-bar, .shelf-tabs, .catalog');
  const outside = !scroller && (box.left < -1 || box.right > innerWidth + 1);
  return el.scrollWidth > el.clientWidth + 2 && style.overflow !== 'visible' || outside;
}).map(el => (el.id || el.className || el.tagName) + ': ' + el.textContent.trim().slice(0, 30))"""

# Två knappar eller etiketter i samma rad som ligger över varandra.
OVERLAPS = """(sel) => { const items = [...document.querySelectorAll(sel)].filter(el => el.offsetParent && !el.closest('[hidden]')).map(el => [el, el.getBoundingClientRect()]).filter(([, b]) => b.width > 1);
  const out = [];
  for (let i = 0; i < items.length; i += 1) for (let j = i + 1; j < items.length; j += 1) {
    const [a, x] = items[i], [b, y] = items[j];
    if (a.contains(b) || b.contains(a)) continue;
    if (x.left < y.right - 1 && x.right > y.left + 1 && x.top < y.bottom - 1 && x.bottom > y.top + 1) out.push((a.id || a.textContent.trim()) + ' / ' + (b.id || b.textContent.trim()));
  }
  return out; }"""


def language(run: Run) -> None:
    """Språket: auto följer systemet, valet i inställningarna sparas, och inget står kvar på fel språk."""
    other = "sv" if run.lang == "en" else "en"
    locale = "sv-SE" if run.lang == "sv" else "en-GB"
    page = run.page(lang=None, locale=locale)
    run.check("auto: systemets språk väljer språk", page.evaluate("I18n.lang()") == run.lang and page.evaluate("I18n.choice()") == "auto", page.evaluate("I18n.lang()"))
    run.check("fönstrets titel och namn följer språket", page.title() == run.w["name"] and text(page, ".library h1") == run.w["name"], page.title())
    run.check("sidans språk är satt", page.evaluate("document.documentElement.lang") == run.lang)
    run.check("katalogerna har samma nycklar", page.evaluate("(() => { const a = I18n.keys('en').sort().join('|'), b = I18n.keys('sv').sort().join('|'); return a === b && I18n.keys('en').length > 300; })()"))
    missing = page.evaluate("""() => { const out = []; document.querySelectorAll('*').forEach(el => { for (const a of el.attributes) if (a.name.startsWith('data-i18n') && !I18n.keys('en').includes(a.value)) out.push(a.value); }); return out; }""")
    run.check("varje data-i18n har en nyckel", not missing, str(missing))
    stale = page.evaluate("""() => [...document.querySelectorAll('[data-i18n]')].filter(el => el.textContent !== I18n.t(el.dataset.i18n)).map(el => el.dataset.i18n)""")
    run.check("allt med data-i18n är ifyllt på språket", not stale, str(stale))
    bare = page.evaluate("""() => { const skip = '#books, #quire, #pdf-view, #lang-pick, #voice-pool, #narrator-voice, #people, #mind, script, style, template, #top-title, #chapters, #drawer-index-list, .legacy, #qr, #phone-url, #voice-gain-label, #pdf-page-count, #goal, #leaf-measure, #sentences, #original, #film-cue, #slip-paper, #greeter-line, #greeter-stamp, #mormor-line, #mormor-who, #mormor-stamp, #toast-line, #status, #shelf-tabs, #shelf-empty, #book-card, #you-bubble, #rank, #now, #progress, #speed, #zoom-label, #pdf-zoom-menu, #speed-panel, #pdf-zoom-label, #play, #slip-play, #mind-key-note, #voice-note, #dialog, #hold-shelves, #original-note, #copilot-quote, #copilot-log, #drawer-page-list, #talk, #mode-film, #artifacts';
      const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); const out = [];
      while (walk.nextNode()) { const node = walk.currentNode; const words = node.nodeValue.trim(); if (!/[A-Za-zÅÄÖåäö]{2}/.test(words)) continue; const host = node.parentElement; if (host.closest(skip) || host.closest('[data-i18n]')) continue; if (/^[A-Z]?[−+×]?$/.test(words) || ['A−', 'A+', 'OK'].includes(words)) continue; out.push(words.slice(0, 40)); }
      return out; }""")
    run.check("ingen text i sidan står utan nyckel", not bare, str(bare))
    run.check("mormors knapp heter som figuren", text(page, "#mormor-toggle") == run.w["figure"], text(page, "#mormor-toggle"))
    run.check("datumstämpeln följer språket", text(page, '.volume[data-book="bryggan01"] .stamp') == run.w["stamp"], text(page, '.volume[data-book="bryggan01"] .stamp'))

    # Byt språk i inställningarna: allt byts direkt, valet sparas och motorn får veta
    page.click("#open-settings")
    run.check("språkväljaren finns med Auto, English och Svenska", page.evaluate("[...document.querySelectorAll('#lang-pick option')].map(o => o.value).join()") == "auto,en,sv" and page.input_value("#lang-pick") == "auto")
    run.shot(page, "00-sprak")
    page.select_option("#lang-pick", other)
    page.wait_for_timeout(350)
    there = WORDS[other]
    run.check("byte av språk: titel, rubrik och knappar byts direkt", page.title() == there["name"] and text(page, ".library h1") == there["name"] and text(page, "#open-settings") == there["settings"] and text(page, "#mormor-toggle") == there["figure"], page.title())
    run.check("byte av språk: hyllan ritas om", text(page, '.volume[data-book="bryggan01"] .stamp') == there["stamp"], text(page, '.volume[data-book="bryggan01"] .stamp'))
    run.check("byte av språk: mormor säger det på det nya språket", there["lang_saved"] in text(page, "#status"), text(page, "#status"))
    run.check("byte av språk: valet sparas i fönstret", page.evaluate("localStorage.getItem('hogl.lang')") == other)
    calls = page.evaluate("window.__skaldMock.calls.filter(c => c.name === 'settingsSet' || c.name === 'setLang').map(c => JSON.stringify(c.args))")
    run.check("byte av språk: motorn och inställningsfilen får veta", any(f'"lang":"{other}"' in call for call in calls) and any(f'"{other}"' == call.strip("[]") for call in calls), str(calls))
    stale = page.evaluate("""() => [...document.querySelectorAll('[data-i18n]')].filter(el => el.textContent !== I18n.t(el.dataset.i18n)).map(el => el.dataset.i18n)""")
    run.check("byte av språk: inget står kvar på det gamla språket", not stale and page.evaluate("document.documentElement.lang") == other, str(stale))
    page.reload()
    page.wait_for_function("document.querySelector('#books') !== null")
    page.wait_for_timeout(450)
    run.check("valet finns kvar efter omstart", page.evaluate("I18n.lang()") == other and page.title() == there["name"])
    page.click("#open-settings")
    page.select_option("#lang-pick", "auto")
    page.wait_for_timeout(300)
    run.check("auto går tillbaka till systemets språk", page.evaluate("I18n.lang()") == run.lang and page.title() == run.w["name"])
    page.keyboard.press("Escape")

    # Språket byts mitt i en bok: läsvyn skrivs om utan att tappa platsen
    page.click('.volume[data-book="bryggan01"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    page.click("#next")
    page.wait_for_timeout(200)
    before = page.evaluate("state.index")
    page.evaluate("(code) => { I18n.setChoice(code); relabel(); }", other)
    page.wait_for_timeout(350)
    run.check("språkbyte i läsvyn: raden, nivån och knapparna byts", there["sentence"] in text(page, "#progress") and text(page, "#play") == there["play_chapter"] and there["narrator"] in text(page, "#now"), text(page, "#progress") + " | " + text(page, "#now"))
    run.check("språkbyte i läsvyn: platsen ligger kvar", page.evaluate("state.index") == before)
    run.check("språkbyte i läsvyn: mormor byter språk", len(text(page, "#mormor-line")) > 15)
    page.context.close()

    # Auto på en dator med det andra språket
    page = run.page(lang=None, locale="sv-SE" if other == "sv" else "en-US")
    run.check("auto med det andra systemspråket", page.evaluate("I18n.lang()") == other and page.title() == WORDS[other]["name"], page.evaluate("I18n.lang()"))
    page.context.close()


def shelf(run: Run) -> None:
    page = run.page()
    run.shot(page, "01-hylla")
    run.check("fem böcker på hyllan", page.locator(".volume").count() == 5)
    run.check("volymen står på 85 första gången", text(page, "#voice-gain-label") == "85", text(page, "#voice-gain-label"))
    run.check("ingen extern resurs", page.evaluate("performance.getEntriesByType('resource').every(e => e.name.startsWith(location.origin) || e.name.startsWith('data:'))"))

    page.hover('.volume[data-book="udden02"]')
    page.wait_for_timeout(250)
    run.check("bokkortet visas vid hovring", page.is_visible("#book-card"))
    run.shot(page, "02-hylla-bokkort")
    page.mouse.move(5, 5)

    # Håll in och dra: byt ordning, och släpp på papperskorgen
    order = lambda: page.evaluate("[...document.querySelectorAll('.volume')].map(b => b.dataset.book)")  # noqa: E731
    first = page.locator('.volume[data-book="bryggan01"]').bounding_box()
    third = page.locator('.volume[data-book="harbor03"]').bounding_box()
    page.mouse.move(first["x"] + 200, first["y"] + first["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(520)
    run.check("håll in visar papperskorgen och menyn", page.is_visible("#shelf-bin") and page.is_visible("#hold-menu"))
    page.mouse.move(third["x"] + 200, third["y"] + third["height"] - 4, steps=8)
    run.shot(page, "02b-hylla-dra")
    page.mouse.up()
    page.wait_for_timeout(150)
    run.check("boken flyttades ner i traven", order()[:3] == ["udden02", "harbor03", "bryggan01"], str(order()))
    run.check("ordningen sparas", page.evaluate("JSON.parse(localStorage.getItem('hogl.shelf'))[2]") == "bryggan01")
    run.check("ett drag öppnar inte boken", page.is_visible("#shelf"))
    box = page.locator('.volume[data-book="bryggan01"]').bounding_box()
    page.mouse.move(box["x"] + 200, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(520)
    bin_box = page.locator("#shelf-bin").bounding_box()
    page.mouse.move(box["x"] + 220, box["y"] + 30, steps=3)
    page.mouse.move(bin_box["x"] + bin_box["width"] / 2, bin_box["y"] + bin_box["height"] / 2, steps=8)
    run.check("papperskorgen tänds när boken är över den", "over" in (page.get_attribute("#shelf-bin", "class") or ""))
    page.mouse.up()
    page.wait_for_timeout(150)
    run.check("släpp på papperskorgen frågar först", page.is_visible("#dialog"))
    page.click("#dialog-cancel")
    page.wait_for_timeout(100)
    run.check("avbryt lägger tillbaka boken", page.locator(".volume").count() == 5 and not page.is_visible("#shelf-bin"))

    # Släpp en fil på fönstret
    page.evaluate("""() => { const dt = new DataTransfer(); dt.items.add(new File(['x'], 'bok.txt')); window.__dt = dt;
      document.body.dispatchEvent(new DragEvent('dragenter', { dataTransfer: dt, bubbles: true })); }""")
    run.check("släppytan visas när en fil dras in", page.is_visible("#drop"))
    run.shot(page, "02c-slapp-fil")
    page.evaluate("document.body.dispatchEvent(new DragEvent('dragleave', { dataTransfer: window.__dt, bubbles: true }))")
    run.check("släppytan försvinner när filen dras ut", not page.is_visible("#drop"))
    page.evaluate("""() => { document.body.dispatchEvent(new DragEvent('dragenter', { dataTransfer: window.__dt, bubbles: true }));
      document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: window.__dt, bubbles: true, cancelable: true })); }""")
    page.wait_for_timeout(250)
    run.check("fel från filinläsningen visas", run.w["mock_engine"] in text(page, "#status") and not page.is_visible("#drop"), text(page, "#status"))

    # Tangentbord: tabba till en bok, öppna menyn, stäng med Escape
    page.focus('.volume[data-book="bryggan01"]')
    page.keyboard.press("Shift+F10")
    run.check("hållmenyn öppnas från tangentbordet", page.is_visible("#hold-menu"))
    run.shot(page, "03-hylla-hallmeny")
    page.keyboard.press("Escape")
    run.check("Escape stänger hållmenyn", not page.is_visible("#hold-menu"))

    # Ny hylla utan window.prompt
    page.click("[data-shelf-new]")
    run.check("dialogen för ny hylla öppnas", page.is_visible("#dialog"))
    page.fill("#dialog-input", "Sommar")
    run.shot(page, "04-ny-hylla")
    page.keyboard.press("Enter")
    page.wait_for_timeout(150)
    run.check("den nya hyllan finns och är vald", "Sommar" in text(page, '#shelf-tabs [aria-pressed="true"]'))
    run.check("tom hylla förklarar sig", page.is_visible("#shelf-empty") and run.w["empty"] in text(page, "#shelf-empty-title"))
    run.shot(page, "05-tom-andra-hylla")
    page.click('#shelf-tabs [data-shelf="hyllan"]')

    # Flytta en bok med högerklick
    page.click('.volume[data-book="harbor03"]', button="right")
    page.click("#hold-menu [data-move]")
    run.check("boken flyttades från första hyllan", page.locator(".volume").count() == 4)

    # Släng en bok, med fråga först
    page.focus('.volume[data-book="radio05"]')
    page.keyboard.press("Delete")
    run.check("slänga frågar först", page.is_visible("#dialog") and run.w["throw"] in text(page, "#dialog-title"))
    run.shot(page, "06-slang-fraga")
    page.click("#dialog-cancel")
    run.check("avbryt behåller boken", page.locator('.volume[data-book="radio05"]').count() == 1)
    page.focus('.volume[data-book="radio05"]')
    page.keyboard.press("Delete")
    page.click("#dialog-ok")
    page.wait_for_timeout(250)
    run.check("boken slängdes", page.locator('.volume[data-book="radio05"]').count() == 0)

    # Lägg in text
    page.click("#add")
    run.check("bladet för text öppnas med fokus i texten", page.evaluate("document.activeElement.id") == "paste")
    page.click('#sheet button[type="submit"]')
    run.check("tom text ger ett fel", page.is_visible("#sheet-error"))
    run.shot(page, "07-lagg-in-text-fel")
    page.keyboard.press("Escape")
    run.check("Escape stänger bladet", not page.is_visible("#sheet"))
    page.click("#add")
    page.fill("#title", "Min text")
    page.fill("#paste", "Första meningen står här. Den andra kommer efter. Och en tredje.")
    page.click('#sheet button[type="submit"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(500)
    run.check("den inklistrade texten öppnas som bok", "Min text" in text(page, "#top-title"), text(page, "#top-title"))
    run.shot(page, "08-inklistrad-bok")
    page.click("#close-read")
    page.wait_for_selector("#shelf", state="visible")
    run.check("tillbaka på hyllan", page.is_visible("#shelf"))

    # Telefonkortet
    page.click("#phone")
    page.wait_for_timeout(200)
    run.check("telefonkortet visar en länk", "http://" in text(page, "#phone-url"))
    run.shot(page, "09-telefonkort")
    page.keyboard.press("Escape")
    run.check("Escape stänger telefonkortet", not page.is_visible("#phone-card"))

    # Inställningar
    page.click("#open-settings")
    run.check("inställningarna öppnas", page.is_visible("#gear"))
    run.shot(page, "10-installningar")
    page.select_option("#mind", "own")
    run.check("egen modell visar adressfältet", page.is_visible("#mind-base") and not page.is_visible("#ollama"))
    page.locator("#gear .gear-body").evaluate("el => el.scrollTo(0, el.scrollHeight)")
    run.shot(page, "11-installningar-nederst")
    page.locator("#gear .gear-body").evaluate("el => el.scrollTo(0, 0)")
    page.click('#settings button[type="submit"]')
    page.wait_for_timeout(150)
    run.check("spara ger kvitto", run.w["saved"] in text(page, "#status"), text(page, "#status"))
    page.click("#soniox-voices")
    page.wait_for_timeout(150)
    run.check("fel från motorn visas", run.w["soniox"] in text(page, "#status"), text(page, "#status"))
    run.shot(page, "12-felmeddelande")
    page.click("#close-settings")
    page.context.close()


def silent_voice(run: Run) -> None:
    """En trasig röst får inte bläddra igenom boken och räkna den som hörd."""
    page = run.page()
    page.click('.volume[data-book="udden02"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    page.evaluate("""() => { window.laps = 0; const lap = window.skald.finishLoop;
      window.skald.finishLoop = (id) => { window.laps += 1; return lap(id); };
      window.skald.speak = () => Promise.resolve({ ok: false, error: "no voice" }); }""")
    page.click("#play")
    page.wait_for_timeout(1500)
    run.check("trasig röst: uppläsningen stannar", text(page, "#play") == run.w["play_chapter"], text(page, "#play"))
    run.check("trasig röst: inget varv räknas", page.evaluate("window.laps") == 0, str(page.evaluate("window.laps")))
    page.context.close()


def follow_clock(run: Run) -> None:
    """Markeringen följer talet: en paus i ljudet får inte flytta den framåt."""
    page = run.page()
    shares = page.evaluate("""() => {
      const rate = 8000, seconds = 3, count = rate * seconds;
      const view = new DataView(new ArrayBuffer(44 + count * 2));
      const put = (at, text) => [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
      put(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); put(8, "WAVE"); put(12, "fmt ");
      view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
      view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
      put(36, "data"); view.setUint32(40, count * 2, true);
      for (let i = 0; i < count; i += 1) if (i < rate || i >= rate * 2) view.setInt16(44 + i * 2, i % 2 ? 9000 : -9000, true);
      const clock = speechClock(new Uint8Array(view.buffer));
      return [clock(0), clock(1), clock(1.5), clock(2), clock(2.99)];
    }""")
    run.check("följning: pausen i mitten räknas inte", abs(shares[1] - 0.5) < 0.02 and abs(shares[2] - 0.5) < 0.02 and abs(shares[3] - 0.5) < 0.02 and shares[0] == 0 and shares[4] > 0.98, str(shares))
    page.context.close()


def reader(run: Run) -> None:
    page = run.page()
    page.click('.volume[data-book="udden02"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    run.shot(page, "20-lasvy")
    run.check("två sidor med text", page.locator("#leaf-left .sentence").count() > 3 and page.locator("#leaf-right .sentence").count() > 3)
    run.check("texten är 100 % första gången", text(page, "#zoom-label") == run.w["percent100"], text(page, "#zoom-label"))
    run.check("hastigheten är 1,00× första gången", text(page, "#speed") == run.w["speed1"], text(page, "#speed"))
    run.check("rubriken räknas inte som mening", text(page, "#progress").startswith(run.w["heading"]), text(page, "#progress"))
    run.check("ingen mening klipps i sidans nederkant", page.evaluate(FITS))

    # Spela och pausa
    page.click("#play")
    page.wait_for_timeout(1300)
    run.check("spelar: knappen säger Pausa", text(page, "#play") == run.w["pause"])
    run.check("läslinjen syns", page.is_visible("#speak-line"))
    run.check("meningen flyttar sig", run.w["sentence"] in text(page, "#progress"), text(page, "#progress"))
    run.shot(page, "21-lasvy-spelar")
    page.click("#play")
    page.wait_for_timeout(200)
    run.check("pausad: knappen säger Spela kapitlet", text(page, "#play") == run.w["play_chapter"])

    # Tangenter
    before = text(page, "#progress")
    page.locator("body").press("ArrowRight")
    page.wait_for_timeout(150)
    run.check("högerpil går till nästa mening", text(page, "#progress") != before, text(page, "#progress"))
    page.locator("body").press("Space")
    page.wait_for_timeout(300)
    run.check("mellanslag spelar", text(page, "#play") == run.w["pause"])
    page.locator("body").press("Space")
    page.wait_for_timeout(200)
    left_before = page.inner_text("#leaf-left")
    page.locator("body").press("PageDown")
    page.wait_for_timeout(600)
    run.check("Page Down bläddrar", page.inner_text("#leaf-left") != left_before)
    page.click("#page-back")
    page.wait_for_timeout(600)
    run.check("Bakåt bläddrar tillbaka", page.inner_text("#leaf-left") == left_before)

    # Hastighet
    page.click("#speed")
    run.check("hastighetspanelen öppnas", page.is_visible("#speed-panel"))
    page.click('[data-speed="1.5"]')
    run.check("hastigheten byts", text(page, "#speed") == run.w["speed15"])
    run.shot(page, "22-hastighet")
    page.mouse.click(600, 300)
    run.check("klick utanför stänger panelen", not page.is_visible("#speed-panel"))

    # Textstorlek
    page.click("#zoom-in")
    page.click("#zoom-in")
    page.wait_for_timeout(400)
    run.check("texten blir större", text(page, "#zoom-label") == run.w["percent120"], text(page, "#zoom-label"))
    run.check("större text klipps inte", page.evaluate(FITS))
    run.shot(page, "23-storre-text")
    page.click("#zoom-label")
    page.wait_for_timeout(300)
    run.check("klick på procenten återställer", text(page, "#zoom-label") == run.w["percent100"])

    # Papper
    page.click("#paper")
    run.check("papperspanelen öppnas", page.is_visible("#paper-panel"))
    run.shot(page, "24-papper-panel")
    for theme in ["sepia", "dim", "aged", "digital", "script", "dusk", "night"]:
        page.click(f'#paper-panel [data-theme="{theme}"]')
        page.wait_for_timeout(250)
        run.check(f"temat {theme} sätts", page.evaluate("document.body.dataset.theme") == theme)
        contrast = page.evaluate("""() => {
          const lum = (c) => { const m = c.match(/[\\d.]+/g).map(Number); const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
          const leaf = document.querySelector('#leaf-left');
          const s = leaf.querySelector('.sentence');
          const a = lum(getComputedStyle(s).color), b = lum(getComputedStyle(leaf).backgroundColor);
          return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        }""")
        run.check(f"temat {theme} har läsbar kontrast", contrast >= 7, f"{contrast:.1f}")
        page.keyboard.press("Escape")
        page.wait_for_timeout(450)
        run.check(f"temat {theme}: sidorna läggs om så att inget klipps", page.evaluate(FITS))
        run.check(f"temat {theme}: läslinjen ligger kvar runt stycket", page.evaluate(LINE_FOLLOWS))
        run.shot(page, f"25-tema-{theme}")
        page.click("#paper")
    page.evaluate("document.querySelector('#paper-color').value = '#203040'; document.querySelector('#paper-color').dispatchEvent(new Event('input', {bubbles: true}))")
    page.wait_for_timeout(250)
    run.check("egen färg sätts", page.evaluate("document.body.dataset.theme") == "color")
    page.keyboard.press("Escape")
    run.shot(page, "26-egen-farg")
    page.click("#paper")
    page.click('#paper-panel [data-theme="white"]')
    page.keyboard.press("Escape")

    # Index och sidor
    page.click("#read-menu")
    page.wait_for_timeout(350)
    run.check("index visar kapitlen", page.locator("#drawer-index-list [data-chapter]").count() == 3)
    run.shot(page, "27-index")
    page.click("#drawer-pages")
    run.check("sidlistan fylls", page.locator("#drawer-page-list [data-preview]").count() >= 2)
    page.click("#drawer-index")
    page.click('#drawer-index-list [data-chapter="2"]')
    page.wait_for_timeout(700)
    run.check("kapitelbyte syns uppe", run.w["chapter2"] in text(page, "#top-title"), text(page, "#top-title"))
    page.click("#play") if text(page, "#play") == run.w["pause"] else None
    page.click("#read-menu")
    page.wait_for_timeout(700)
    run.check("läslinjen följer med när indexet stängs och sidan flyttar sig", page.evaluate(LINE_FOLLOWS))
    run.check("sidorna läggs om när indexet stängs", page.evaluate(FITS))

    # Inställningar i läsvyn: rollernas röster
    page.click("#open-settings")
    page.locator("#people").scroll_into_view_if_needed()
    run.check("rollerna listas", page.locator("#people .person").count() == 2)
    run.shot(page, "28-roller")
    page.keyboard.press("Escape")
    run.check("Escape stänger inställningarna före boken", page.is_visible("#spread") and not page.is_visible("#gear"))

    # Liten läsare
    page.click("#slip-open")
    page.wait_for_timeout(250)
    run.check("liten läsare visas", page.is_visible("#slip") and page.locator("#slip-paper .sentence").count() == 2)
    page.set_viewport_size({"width": 520, "height": 220})
    page.wait_for_timeout(200)
    run.shot(page, "29-liten-lasare")
    page.click('.slip-lines [data-lines="3"]')
    run.check("tre meningar i lilla läsaren", page.locator("#slip-paper .sentence").count() == 3)
    page.click("#slip-close")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(500)
    run.check("tillbaka i boken efter lilla läsaren", page.is_visible("#quire") and not page.is_visible("#slip"))

    # Escape lämnar boken, och platsen finns kvar
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    run.check("Escape går till hyllan", page.is_visible("#shelf"))
    place = page.evaluate("JSON.parse(localStorage.getItem('hogl.place') || 'null')")
    run.check("platsen sparas", bool(place) and place.get("book") == "udden02" and place.get("chapter") == 2, str(place))
    page.context.close()


def pdf(run: Run) -> None:
    page = run.page()
    page.click('.volume[data-book="rapport04"]')
    page.wait_for_selector("body.original-mode")
    page.wait_for_timeout(900)
    run.shot(page, "30-pdf")
    run.check("pdf-sidor ritas", page.locator(".pdf-page img").count() >= 2)
    run.check("orden ligger över sidan", page.locator(".pdf-word").count() > 10)
    run.check("lappen från biblioteket syns", page.locator(".post-it").count() == 1 and page.is_visible(".post-it"))
    run.check("index öppnas av sig självt", page.is_visible("#read-drawer"))

    page.click("#dock-note")
    page.wait_for_timeout(150)
    run.check("ny lapp går att skriva", page.is_visible(".post-it.drafting textarea"))
    page.keyboard.type("Fråga om lokalerna")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    run.check("lappen sparas och visas", page.locator(".post-it").count() == 2)
    run.shot(page, "31-pdf-lappar")

    page.click("#pdf-zoom-label")
    run.check("zoommenyn öppnas", page.is_visible("#pdf-zoom-menu"))
    page.click('#pdf-zoom-menu [data-zoom="width"]')
    page.wait_for_timeout(200)
    run.check("anpassa till bredd", text(page, "#pdf-zoom-label") == run.w["width"])
    page.click("#dock-zoom-out")
    page.click("#pdf-menu")
    run.shot(page, "32-pdf-meny")
    page.keyboard.press("Escape")
    run.check("Escape stänger pdf-menyn men inte boken", page.is_visible("#pdf-view") and not page.is_visible("#pdf-menu-panel"))

    # Markera ord genom att dra, och öppna AI-panelen
    words = page.locator("#pdf-page-1 .pdf-word")
    first = words.nth(2).bounding_box()
    last = words.nth(5).bounding_box()
    if first and last:
        page.mouse.move(first["x"] + 2, first["y"] + first["height"] / 2)
        page.mouse.down()
        page.mouse.move(last["x"] + last["width"] - 2, last["y"] + last["height"] / 2, steps=6)
        page.mouse.up()
        page.wait_for_timeout(200)
        run.check("markeringsmenyn visas", page.is_visible("#mark-menu"))
        run.shot(page, "33-pdf-markering")
        page.click('#mark-menu [data-mark="ai"]')
        page.wait_for_timeout(150)
        run.check("AI-panelen syns i läsvyn", page.is_visible("#copilot"))
        page.click('#copilot [data-ai="question"]')
        page.wait_for_timeout(300)
        run.check("svaret skrivs i panelen", run.w["mock_answer"] in text(page, "#copilot-log"))
        run.shot(page, "34-pdf-ai")
        page.click("#copilot-close")
    else:
        run.check("pdf-ord går att mäta", False)

    page.click("#play")
    page.wait_for_timeout(900)
    run.check("pdf: spelar", text(page, "#play") == run.w["pause"])
    run.shot(page, "35-pdf-spelar")
    page.click("#play")

    page.click("#mode-karaoke")
    page.wait_for_timeout(600)
    run.check("Boken visar texten på papper", page.is_visible("#quire") and not page.is_visible("#pdf-view"))
    run.shot(page, "36-pdf-som-bok")
    page.click("#mode-original")
    page.wait_for_timeout(500)
    run.check("Som filen visar pdf:en igen", page.is_visible("#pdf-view"))
    page.context.close()


def audio(run: Run) -> None:
    page = run.page()
    page.click('.volume[data-book="radio05"]')
    page.wait_for_selector("body.film-mode")
    page.wait_for_timeout(600)
    run.check("ljudfilen får en spelare", page.is_visible("#film-audio") and text(page, "#mode-film") == run.w["audio"])
    run.shot(page, "40-ljud")
    page.click("#mode-karaoke")
    page.wait_for_timeout(500)
    run.check("avskriften går att läsa som bok", page.locator("#leaf-left .sentence").count() >= 2)
    page.context.close()


def states(run: Run) -> None:
    page = run.page("scenario=empty")
    run.check("tomt bibliotek förklarar sig", page.is_visible("#shelf-empty") and text(page, "#shelf-empty-title") == run.w["shelf_empty"])
    run.check("bläddringsknapparna är av när inget finns att bläddra", page.is_disabled("#shelf-up") and page.is_disabled("#shelf-down"))
    run.shot(page, "50-tomt-bibliotek")
    page.click("#sample")
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(500)
    run.check("Prova Bryggan öppnar exempelboken", run.w["sample"] in text(page, "#top-title"))
    page.context.close()

    page = run.page("scenario=offline")
    run.check("motorfel visas på hyllan", run.w["no_engine"] in text(page, "#shelf-empty-title"))
    run.check("knapparna är av utan motor", page.is_disabled("#add") and page.is_disabled("#open"))
    run.shot(page, "51-motorn-svarar-inte")
    page.context.close()

    page = run.page("scenario=errors")
    page.click('.volume[data-book="bryggan01"]')
    page.wait_for_timeout(400)
    run.check("fel när boken inte går att öppna", run.w["mock_error"] in text(page, "#status") and page.is_visible("#shelf"))
    run.shot(page, "52-bok-gar-inte-att-oppna")
    page.context.close()


CONTRAST = r"""(sel) => {
  const lum = (c) => { const m = c.match(/[\d.]+/g).map(Number); const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(m[0]) + 0.7152 * f(m[1]) + 0.0722 * f(m[2]); };
  const probe = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgb = (c) => { probe.fillStyle = c; probe.fillRect(0, 0, 1, 1); const d = probe.getImageData(0, 0, 1, 1).data; return `rgb(${d[0]}, ${d[1]}, ${d[2]})`; };
  const node = document.querySelector(sel);
  const card = node.closest('.loan-card');
  const a = lum(rgb(getComputedStyle(node).color)), b = lum(rgb(getComputedStyle(card).backgroundColor));
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}"""

# Mormors kort ligger inom fönstret och varken över boksidorna eller knappraden.
DESK_CLEAR = """() => {
  const card = document.querySelector('#mormor-say .loan-card').getBoundingClientRect();
  const fig = document.querySelector('#mormor-say .mormor-fig').getBoundingClientRect();
  const page = (document.querySelector('#quire').offsetParent ? document.querySelector('#quire') : document.querySelector('#page')).getBoundingClientRect();
  const dock = document.querySelector('#player').getBoundingClientRect();
  const gain = document.querySelector('.voice-gain').getBoundingClientRect();
  const hit = (a, b) => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1;
  const inside = (r) => r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && r.width > 40 && r.height > 20;
  const problems = [];
  for (const [name, box] of [['kortet', card], ['mormor', fig]]) {
    if (!inside(box)) problems.push(name + ' utanför fönstret');
    if (hit(box, page)) problems.push(name + ' över sidan');
    if (hit(box, dock)) problems.push(name + ' över knappraden');
    if (hit(box, gain)) problems.push(name + ' över volymen');
  }
  if (hit(card, fig)) problems.push('kortet över mormor');
  return problems;
}"""

LINE_SHOWN = """() => {
  const line = document.querySelector('#mormor-line');
  const box = line.getBoundingClientRect(), card = line.closest('.loan-card').getBoundingClientRect();
  return box.bottom <= card.bottom + 1 && box.right <= card.right + 1 && line.scrollWidth <= line.clientWidth + 1;
}"""


def mood(page, selector: str) -> str:
    return page.get_attribute(selector, "data-mood") or ""


def mormor(run: Run) -> None:
    """Mormor och lånekortet: hyllan, läsvyn, uttrycken, temana, dölj och visa, små fönster."""
    page = run.page()
    run.check("mormor: figuren ritas på hyllan", page.locator("#greeter .mormor-fig svg").count() == 1 and page.is_visible("#greeter"))
    run.check("mormor: hon hälsar", len(text(page, "#greeter-line")) > 15, text(page, "#greeter-line"))
    run.check("mormor: dagens datum är stämplat", bool(text(page, "#greeter-stamp")))
    run.check("mormor: varje kopia har en egen färgtoning", page.evaluate("(() => { const ids = [...document.querySelectorAll('.mormor-fig linearGradient')].map(g => g.id); return ids.length >= 4 && new Set(ids).size === ids.length; })()"))
    kinds = page.evaluate("Mormor.kinds().map(kind => [kind, Mormor.count(kind)])")
    run.check("mormor: minst tre repliker per läge", all(count >= 3 for _, count in kinds), str(kinds))
    thin = page.evaluate("Mormor.langs().flatMap(lang => Mormor.kinds().filter(kind => Mormor.countIn(lang, kind) < 3).map(kind => lang + ':' + kind))")
    run.check("mormor: minst tre repliker per läge på båda språken", page.evaluate("Mormor.langs().length") == 2 and not thin, str(thin))
    repeats = page.evaluate("Mormor.kinds().filter(kind => { let last = ''; for (let i = 0; i < 40; i += 1) { const now = Mormor.line(kind); if (now === last) return true; last = now; } return false; })")
    run.check("mormor: samma replik kommer inte två gånger i rad", not repeats, str(repeats))
    run.check("mormor: felord och väntord läggs före meddelandet", page.evaluate("Mormor.voice('Påhittat fel.', 'confused').endsWith(' Påhittat fel.') && Mormor.voice('Läser…', 'working').endsWith('…') && Mormor.voice('Klart.', 'idle') === 'Klart.'"))
    run.check("katalogen: stämplat datum på lådan", text(page, '.volume[data-book="bryggan01"] .stamp') == run.w["stamp"], text(page, '.volume[data-book="bryggan01"] .stamp'))
    run.check("katalogen: lådorna ligger i två kolumner", page.evaluate("(() => { const b = [...document.querySelectorAll('.volume')].map(v => v.getBoundingClientRect()); return Math.abs(b[0].top - b[1].top) < 2 && b[1].left > b[0].right; })()"))
    run.check("katalogen: ingen titel sticker ut ur sin låda", page.evaluate("[...document.querySelectorAll('.volume')].every(v => { const box = v.getBoundingClientRect(); return [...v.querySelectorAll('.spine-title, .stamp, .lvl, .drawer-pull')].every(n => { const r = n.getBoundingClientRect(); return r.left >= box.left && r.right <= box.right + 1; }); })"))
    page.hover('.volume[data-book="udden02"]')
    page.wait_for_timeout(250)
    run.check("lånekortet: tre stämplar för senast läst", page.locator("#book-card .card-stamps .stamp").count() == 3 and run.w["level"] in text(page, "#book-card .card-level"), text(page, "#book-card .card-level"))
    run.check("lånekortet ryms i fönstret", page.evaluate("(() => { const r = document.querySelector('#book-card').getBoundingClientRect(); const s = document.querySelector('#book-card .card-stamps').getBoundingClientRect(); return r.bottom <= innerHeight && s.bottom <= r.bottom; })()"))
    run.shot(page, "80-lanekort")
    page.hover('.volume[data-book="harbor03"]')
    page.wait_for_timeout(250)
    run.check("lånekortet: oläst bok säger det", run.w["unread"] in text(page, "#book-card .card-stamps"))
    page.mouse.move(5, 5)

    # Läsvyn: redo, läser, följer meningarna, pausad
    page.click('.volume[data-book="bryggan01"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    run.check("mormor sitter bredvid boken", page.is_visible("#mormor-desk") and page.locator("#mormor-say .mormor-fig svg").count() == 1)
    run.check("mormor väntar innan läsningen", mood(page, "#mormor-say") == "idle" and len(text(page, "#mormor-line")) > 15, text(page, "#mormor-line"))
    run.check("mormor skymmer varken sidan eller knapparna", not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
    run.check("boken har fortfarande två sidor", page.is_visible("#leaf-left") and page.is_visible("#leaf-right"))
    run.shot(page, "81-mormor-vantar")
    page.click("#play")
    page.wait_for_timeout(500)
    seen = []
    for _ in range(12):
        seen.append(page.evaluate("[state.index, document.querySelector('#mormor-line').textContent.trim(), state.segments[state.index].text, document.querySelector('#mormor-say').dataset.mood]"))
        page.wait_for_timeout(350)
    run.check("mormor läser: munnen rör sig", all(row[3] == "reading" for row in seen), str({row[3] for row in seen}))
    run.check("bubblan visar meningen som läses", all(row[1] == row[2] for row in seen), str([row[:2] for row in seen if row[1] != row[2]][:2]))
    run.check("bubblan följer med till nästa mening", len({row[0] for row in seen}) >= 2, str([row[0] for row in seen]))
    run.check("bubblan visar vem som talar", bool(text(page, "#mormor-who")), text(page, "#mormor-who"))
    run.check("bubblan har meningens nummer som stämpel", "/" in text(page, "#mormor-stamp"), text(page, "#mormor-stamp"))
    page.wait_for_function("document.querySelector('#mormor-line .now-word, #mormor-line .said') !== null", timeout=5000)
    run.check("orden i bubblan följer rösten", True)
    run.check("ögonen följer raden", page.evaluate("document.querySelector('#mormor-say').style.getPropertyValue('--look') !== ''"))
    run.shot(page, "82-mormor-laser")
    page.click("#play")
    page.wait_for_timeout(450)
    run.check("pausad: mormor lyfter blicken och säger det", mood(page, "#mormor-say") == "paused" and run.w["paused_at"] in text(page, "#mormor-who"), mood(page, "#mormor-say") + " " + text(page, "#mormor-who"))
    run.shot(page, "83-mormor-pausad")
    page.click("#next")
    page.wait_for_timeout(300)
    run.check("ett hopp mellan meningar byter inte replik i onödan", mood(page, "#mormor-say") == "paused")

    # En lång mening rullar i kortet och håller sig inom raden
    long_text = " ".join(["Det var en gång en mycket lång mening som aldrig ville ta slut, hur mycket mormor än läste och bläddrade,"] * 9)
    page.evaluate("""(text) => { state.segments[state.index].text = text; state.playing = true; paintMormor(); followMormor(150, 162); }""", long_text)
    page.wait_for_timeout(500)
    run.check("lång mening: kortet rullar till ordet som sägs", page.evaluate("document.querySelector('#mormor-line').scrollTop > 20"))
    run.check("lång mening: texten hålls inom kortet", page.evaluate(LINE_SHOWN))
    run.check("lång mening: kortet växer inte över sidan", not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
    run.shot(page, "84-mormor-lang-mening")
    page.evaluate("state.playing = false; paintMormor()")

    # Prata utan mikrofon: din bubbla mitt emot, och mormor förklarar felet
    page.click("#talk")
    page.wait_for_timeout(500)
    run.check("ditt val visas som en egen bubbla", page.is_visible("#you-bubble") and text(page, "#you-bubble") == run.w["talk"])
    run.check("din bubbla ligger på motsatt sida", page.evaluate("(() => { const you = document.querySelector('#you-bubble').getBoundingClientRect(); const desk = document.querySelector('#mormor-desk').getBoundingClientRect(); return desk.right - you.right < you.left - desk.left; })()"))
    run.check("fel: mormor ser förvirrad ut och förklarar", mood(page, "#mormor-say") == "confused" and run.w["mic"] in text(page, "#mormor-line"), mood(page, "#mormor-say") + ": " + text(page, "#mormor-line"))
    run.check("fel: samma text finns för skärmläsare", text(page, "#status") == text(page, "#mormor-line"))
    run.check("fel: frågetecknet syns", page.evaluate("getComputedStyle(document.querySelector('#mormor-say .m-ask')).display !== 'none' && getComputedStyle(document.querySelector('#mormor-say .m-wavy')).display !== 'none'"))
    run.shot(page, "85-mormor-fel-och-din-bubbla")
    page.evaluate("say('')")

    # Övriga uttryck
    for name, script, want in [
        ("stämplar", "say('Gör en bok av filen…')", "working"),
        ("glad", "say(''); deskSay('done'); paintMormor()", "happy"),
        ("lyssnar", "talkLive = { processor: {}, source: { disconnect() {} }, context: { close() {} }, stream: { getTracks: () => [] } }; deskSay('ready'); paintMormor()", "listening"),
    ]:
        page.evaluate(script)
        page.wait_for_timeout(350)
        run.check(f"uttryck: {name}", mood(page, "#mormor-say") == want, mood(page, "#mormor-say"))
        run.check(f"uttryck {name}: texten ryms", page.evaluate(LINE_SHOWN) and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
        run.shot(page, f"86-mormor-{want}")
    run.check("lyssnar: ljudvågorna syns vid örat", page.evaluate("getComputedStyle(document.querySelector('#mormor-say .m-waves')).display !== 'none'"))
    page.evaluate("talkLive.processor.disconnect = () => {}; stopTalk(); deskSay('ready'); paintMormor()")

    # Alla papper: kortet går att läsa
    for theme in ["white", "sepia", "dim", "aged", "digital", "script", "dusk", "night"]:
        page.evaluate("(theme) => applyTheme(theme)", theme)
        page.wait_for_timeout(350)
        ratio = page.evaluate(CONTRAST, "#mormor-line")
        run.check(f"mormor i temat {theme}: kortet har läsbar kontrast", ratio >= 7, f"{ratio:.1f}")
        run.check(f"mormor i temat {theme}: inget skyms", page.evaluate(LINE_SHOWN) and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
        page.locator("#mormor-desk").screenshot(path=str(run.out / f"87-mormor-tema-{theme}.png"))
    for color in ["#203040", "#ffe9f2"]:
        page.evaluate("(color) => applyPaperColor(color)", color)
        page.wait_for_timeout(300)
        ratio = page.evaluate(CONTRAST, "#mormor-line")
        run.check(f"mormor med egen färg {color}: läsbar kontrast", ratio >= 7, f"{ratio:.1f}")
    page.locator("#mormor-desk").screenshot(path=str(run.out / "87-mormor-egen-farg.png"))
    page.evaluate("applyTheme('white')")
    page.wait_for_timeout(300)

    # Dölj och visa. Valet sparas.
    wide = page.evaluate("document.querySelector('#quire').getBoundingClientRect().width")
    page.click("#mormor-toggle")
    page.wait_for_timeout(500)
    run.check("dölj mormor: hon och kortet försvinner", not page.is_visible("#mormor-desk") and page.get_attribute("#mormor-toggle", "aria-pressed") == "false")
    run.check("dölj mormor: boken får platsen", page.evaluate("document.querySelector('#quire').getBoundingClientRect().width") > wide + 100)
    run.check("dölj mormor: sidorna läggs om utan att klippas", page.evaluate(FITS))
    run.check("dölj mormor: valet sparas", page.evaluate("localStorage.getItem('hogl.mormor')") == "0")
    page.evaluate("oops('Påhittat fel i läsvyn.')")
    page.wait_for_timeout(200)
    run.check("dold mormor: meddelanden kommer i en liten bubbla", page.is_visible("#toast") and "Påhittat fel i läsvyn." in text(page, "#toast-line") and mood(page, "#toast") == "confused")
    run.shot(page, "88-mormor-dold-med-meddelande")
    page.evaluate("say('')")
    page.reload()
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    run.check("dold mormor: fortfarande dold efter omstart", not page.is_visible("#mormor-desk") and page.is_visible("#quire"))
    page.click("#mormor-toggle")
    page.wait_for_timeout(500)
    run.check("visa mormor igen", page.is_visible("#mormor-desk") and page.evaluate("localStorage.getItem('hogl.mormor')") == "1")
    run.check("visa mormor: sidorna läggs om utan att klippas", page.evaluate(FITS) and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))

    # Som filen: mormor följer med till pdf-vyn
    page.keyboard.press("Escape")
    page.wait_for_selector("#shelf", state="visible")
    run.check("tillbaka på hyllan: mormor säger något nytt", len(text(page, "#greeter-line")) > 15 and mood(page, "#greeter") in ("idle", "reading"))
    page.click('.volume[data-book="rapport04"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(1200)
    run.check("pdf: mormor sitter bredvid sidan", page.is_visible("#mormor-desk") and page.is_visible("#pdf-view") and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
    page.click("#play")
    page.wait_for_timeout(900)
    run.check("pdf: bubblan visar meningen", page.evaluate("document.querySelector('#mormor-line').textContent.trim() === state.segments[state.index].text"))
    run.shot(page, "89-mormor-pdf")
    page.click("#play")

    # Liten läsare
    page.click("#slip-open")
    page.wait_for_timeout(250)
    page.set_viewport_size({"width": 520, "height": 220})
    page.wait_for_timeout(200)
    run.check("liten läsare: mormor sitter i raden och kortet är undanlagt", page.locator("#slip-mormor svg").count() == 1 and page.is_visible("#slip-mormor") and not page.is_visible("#mormor-desk"))
    run.check("liten läsare: knapparna ryms bredvid mormor", page.evaluate("[...document.querySelectorAll('.slip-bar > *')].every(n => { const r = n.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })"))
    page.click("#slip-play")
    page.wait_for_timeout(500)
    run.check("liten läsare: mormor läser", mood(page, "#slip-mormor") == "reading")
    page.evaluate("oops('Påhittat fel i lilla läsaren.')")
    page.wait_for_timeout(150)
    run.check("liten läsare: meddelandet ryms", page.evaluate("(() => { const r = document.querySelector('#toast').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight && r.top >= 0; })()"))
    run.shot(page, "90-liten-lasare-mormor")
    page.evaluate("say('')")
    page.click("#slip-play")
    page.click("#slip-close")
    page.context.close()

    # Tom hylla, motor som inte svarar, fel
    page = run.page("scenario=empty")
    run.check("tom hylla: mormor tar emot i katalogen", page.locator("#shelf-empty .mormor-fig svg").count() == 1 and len(text(page, "#shelf-empty-text")) > 40 and mood(page, "#shelf-empty") == "idle", text(page, "#shelf-empty-text"))
    run.check("tom hylla: bara en mormor syns", not page.is_visible("#greeter"))
    run.check("tom hylla: kortet ryms i katalogen", page.evaluate("(() => { const w = document.querySelector('#shelf-well').getBoundingClientRect(); const c = document.querySelector('#shelf-empty .loan-card').getBoundingClientRect(); const t = document.querySelector('#shelf-empty-text'); return c.top >= w.top && c.bottom <= w.bottom && c.left >= w.left && c.right <= w.right && t.scrollHeight <= t.clientHeight + 1; })()"))
    page.context.close()
    page = run.page("scenario=offline")
    run.check("motorn svarar inte: mormor ser förvirrad ut", mood(page, "#shelf-empty") == "confused" and "Python" in text(page, "#shelf-empty-text"), text(page, "#shelf-empty-text"))
    run.check("motorn svarar inte: skärmläsaren får veta", run.w["no_engine"] in text(page, "#status"))
    page.context.close()
    page = run.page("scenario=errors")
    page.click('.volume[data-book="bryggan01"]')
    page.wait_for_timeout(400)
    run.check("fel på hyllan: mormor förklarar i sin bubbla", mood(page, "#greeter") == "confused" and run.w["mock_error"] in text(page, "#greeter-line") and not page.is_visible("#toast"), text(page, "#greeter-line"))
    run.check("fel på hyllan: texten ryms", page.evaluate("(() => { const t = document.querySelector('#greeter-line'); return t.scrollHeight <= t.clientHeight + 1; })()"))
    run.shot(page, "91-fel-pa-hyllan")
    page.context.close()

    # Smalare fönster och telefonbredd
    for name, width, height, mobile in [("1024", 1024, 700, False), ("halv", 720, 900, False), ("telefon", 390, 780, True)]:
        page = run.page(width=width, height=height, mobile=mobile)
        run.check(f"{name}: mormor och kortet ryms på hyllan", page.evaluate("[...document.querySelectorAll('#greeter .mormor-fig, #greeter .loan-card, .library h1')].every(n => { const r = n.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.width > 30; })"))
        run.check(f"{name}: hälsningen klipps inte", page.evaluate("(() => { const t = document.querySelector('#greeter-line'); return t.scrollHeight <= t.clientHeight + 1; })()"))
        (page.tap if mobile else page.click)('.volume[data-book="udden02"]')
        page.wait_for_selector("body.reader")
        page.wait_for_timeout(800)
        run.check(f"{name}: mormor sitter under boken", page.is_visible("#mormor-desk") and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
        run.check(f"{name}: ingen mening klipps med mormor framme", page.evaluate(FITS))
        (page.tap if mobile else page.click)("#play")
        page.wait_for_timeout(1500)
        run.check(f"{name}: bubblan visar meningen", page.evaluate("document.querySelector('#mormor-line').textContent.trim() === state.segments[state.index].text"))
        run.check(f"{name}: texten hålls inom kortet", page.evaluate(LINE_SHOWN) and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
        run.shot(page, f"92-mormor-{name}")
        (page.tap if mobile else page.click)("#play")
        page.wait_for_timeout(400)
        page.evaluate("(words) => youSay(words)", run.w["restart"])
        page.wait_for_timeout(250)
        run.check(f"{name}: din bubbla ryms", page.evaluate("(() => { const r = document.querySelector('#you-bubble').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0; })()"))
        run.shot(page, f"93-mormor-{name}-pausad")
        page.evaluate("document.querySelector('#mormor-toggle').scrollIntoView({ inline: 'center' })")
        (page.tap if mobile else page.click)("#mormor-toggle")
        page.wait_for_timeout(500)
        run.check(f"{name}: mormor går att dölja", not page.is_visible("#mormor-desk") and page.evaluate(FITS))
        page.context.close()

    # Den som har bett om mindre rörelse får en stilla mormor
    context = run.browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    page.goto(run.base + f"?lang={run.lang}")
    page.wait_for_timeout(600)
    still = page.evaluate("[...document.querySelectorAll('.m-eye, .m-talk, .m-head, .dust, .loan-card')].every(n => getComputedStyle(n).animationName === 'none')")
    run.check("mindre rörelse: inget blinkar eller driver", still)
    context.close()


def layout(run: Run) -> None:
    """Texten ryms på båda språken: inget klipps och inget ligger över något annat, i alla papper och bredder."""
    for name, width, height, mobile in [("1440", 1440, 900, False), ("1024", 1024, 700, False), ("720", 720, 900, False), ("390", 390, 780, True)]:
        page = run.page(width=width, height=height, mobile=mobile)
        tap = page.tap if mobile else page.click
        run.check(f"{name}: inget klipps på hyllan", not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
        run.check(f"{name}: inget överlappar på hyllan", not page.evaluate(OVERLAPS, ".topbar button, .library h1, #greeter .loan-card, #greeter .mormor-fig, .catalog button, #shelf-tabs button"), str(page.evaluate(OVERLAPS, ".topbar button, .library h1, #greeter .loan-card, #greeter .mormor-fig, .catalog button, #shelf-tabs button")))
        run.check(f"{name}: ingen vågrät rullning på hyllan", not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"))
        tap("#open-settings")
        page.wait_for_timeout(250)
        run.check(f"{name}: inget klipps i inställningarna", not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
        wide = page.evaluate("(() => { const body = document.querySelector('#gear .gear-body'); return body.scrollWidth > body.clientWidth + 1; })()")
        run.check(f"{name}: inställningarna rullar inte i sidled", not wide)
        page.locator("#clone-voice").scroll_into_view_if_needed()
        run.shot(page, f"95-installningar-egen-rost-{name}")
        tap("#close-settings")
        tap("#add")
        page.wait_for_timeout(200)
        run.check(f"{name}: inget klipps i bladet för text", not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
        page.keyboard.press("Escape")
        tap('.volume[data-book="udden02"]')
        page.wait_for_selector("body.reader")
        page.wait_for_timeout(800)
        for theme in ["white", "sepia", "dim", "aged", "digital", "script", "dusk", "night"]:
            page.evaluate("(theme) => applyTheme(theme)", theme)
            page.wait_for_timeout(250)
            clipped = page.evaluate(CLIPPED)
            run.check(f"{name}, {theme}: inget klipps i läsvyn", not clipped, str(clipped))
            over = page.evaluate(OVERLAPS, ".topbar button, #top-title, .player-info > *, .dock-read > .btn, .dock-read > .speed, #mormor-say .loan-card, #mormor-say .mormor-fig")
            run.check(f"{name}, {theme}: inget överlappar i läsvyn", not over, str(over))
        run.check(f"{name}: ingen vågrät rullning i läsvyn", not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"))
        run.shot(page, f"96-lasvy-natt-{name}")
        page.evaluate("applyTheme('white')")
        page.evaluate("document.querySelector('#paper').scrollIntoView({ inline: 'center' })")
        tap("#paper")
        page.wait_for_timeout(200)
        run.check(f"{name}: pappersvalen ryms", not page.evaluate(CLIPPED) and page.evaluate("(() => { const r = document.querySelector('#paper-panel').getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth && r.top >= 0; })()"), str(page.evaluate(CLIPPED)))
        run.shot(page, f"97-papper-{name}")
        page.context.close()
    page = run.page()
    page.click('.volume[data-book="rapport04"]')
    page.wait_for_selector("body.original-mode")
    page.wait_for_timeout(900)
    run.check("pdf: inget klipps i verktygsraden", not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
    page.click("#pdf-menu")
    run.check("pdf: menyn ryms", page.evaluate("(() => { const r = document.querySelector('#pdf-menu-panel').getBoundingClientRect(); return r.right <= innerWidth && r.bottom <= innerHeight; })()") and not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
    page.context.close()
    page = run.page()
    page.click("#phone")
    page.wait_for_timeout(250)
    run.check("telefonkortet: inget klipps", not page.evaluate(CLIPPED), str(page.evaluate(CLIPPED)))
    page.context.close()


def narrow(run: Run) -> None:
    page = run.page(width=1024, height=700)
    run.shot(page, "60-hylla-1024")
    page.click('.volume[data-book="udden02"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(700)
    run.shot(page, "61-lasvy-1024")
    run.check("1024: ingen mening klipps", page.evaluate(FITS))
    over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
    run.check("ingen vågrät rullning vid 1024", not over)
    page.context.close()

    page = run.page(width=390, height=780, mobile=True)
    run.shot(page, "62-hylla-telefon")
    page.tap('.volume[data-book="udden02"]')
    page.wait_for_selector("body.reader")
    page.wait_for_timeout(800)
    run.shot(page, "63-lasvy-telefon")
    run.check("telefonbredd: ingen mening klipps", page.evaluate(FITS))
    run.check("en sida i taget på telefonen", not page.is_visible("#leaf-right"))
    hidden = page.evaluate("""() => { const p = document.querySelector('#play').getBoundingClientRect(); return p.left < 0 || p.right > innerWidth || p.bottom > innerHeight; }""")
    run.check("spelknappen ryms på telefonen", not hidden)
    page.tap("#open-settings")
    page.wait_for_timeout(200)
    run.shot(page, "64-installningar-telefon")
    page.context.close()


def phone(run: Run) -> None:
    """Den riktiga telefonservern (skald.phone) med exempelboken i ett tillfälligt hem."""
    import json
    import os
    import tempfile
    import threading

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    try:
        from skald.library import import_sample
        from skald.phone import phone_key, serve
    except ImportError as exc:
        run.notes.append(f"Telefonvyn provades inte: {exc}")
        return
    old_home = os.environ.get("SKALD_HOME")
    with tempfile.TemporaryDirectory(prefix="skald-ui-") as home:
        os.environ["SKALD_HOME"] = home
        Path(home, "settings.json").write_text(json.dumps({"use_ai": False, "lang": run.lang}), encoding="utf-8")
        try:
            import_sample()
            httpd = serve(0)
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{httpd.server_address[1]}/"
            page = run.page(f"k={phone_key()}", width=390, height=780, mobile=True, base=base)
            run.check("telefon: webbläget är på", page.evaluate("document.body.classList.contains('web')"))
            run.check("telefon: sidan har appens namn på språket", page.title() == run.w["name"] and text(page, ".library h1") == run.w["name"], page.title())
            run.check("telefon: exempelboken är på språket", run.w["sample"] in text(page, ".volume .spine-title"), text(page, ".volume .spine-title"))
            manifest = page.evaluate("fetch(document.querySelector('link[rel=manifest]').href).then(r => r.json())")
            run.check("telefon: manifestet följer språket", manifest.get("name") == run.w["name"] and manifest.get("lang") == run.lang, str(manifest.get("name")))
            wrong = page.request.get(base + "api/book?id=nope", headers={"X-Skald-Lang": run.lang}).json()
            other = page.request.get(base + "api/book?id=nope", headers={"X-Skald-Lang": "sv" if run.lang == "en" else "en"}).json()
            run.check("telefon: fel från datorn kommer på sidans språk", wrong.get("error") != other.get("error") and bool(wrong.get("error")), str(wrong) + str(other))
            run.check("telefon: fönsterknapparna är dolda", not page.is_visible(".window-controls"))
            run.check("telefon: rummet laddas", page.evaluate("fetch('/room.svg').then(r => r.ok)"))
            run.check("telefon: Bryggan står på hyllan", page.locator(".volume").count() == 1)
            run.shot(page, "65-telefon-hylla")
            page.tap(".volume")
            page.wait_for_selector("body.reader")
            page.wait_for_timeout(900)
            run.check("telefon: boken öppnas med text", page.locator("#leaf-left .sentence").count() >= 2)
            run.check("telefon: översta raden ryms", page.evaluate("[...document.querySelectorAll('.topbar button')].filter(b => b.offsetParent).every(b => b.getBoundingClientRect().right <= innerWidth)"))
            run.check("telefon: spelraden ryms", page.evaluate("[...document.querySelectorAll('.dock-read button')].filter(b => b.offsetParent).every(b => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth; })"))
            run.check("telefon: mormor ritas och sitter under boken", page.locator("#mormor-say .mormor-fig svg").count() == 1 and page.is_visible("#mormor-desk") and not page.evaluate(DESK_CLEAR), str(page.evaluate(DESK_CLEAR)))
            run.check("telefon: mormor säger något innan läsningen", len(text(page, "#mormor-line")) > 15 and page.evaluate(LINE_SHOWN))
            run.shot(page, "66-telefon-lasvy")
            page.tap("#next")
            page.wait_for_timeout(200)
            run.check("telefon: nästa mening", run.w["sentence1"] in text(page, "#progress"), text(page, "#progress"))
            goal = page.evaluate("window.skald.setGoal(document.querySelector('.sentence') ? JSON.parse(localStorage.getItem('hogl.place')).book : '', 4)")
            run.check("telefon: målet går att spara", bool(goal.get("ok")) and goal.get("goal_loops") == 4, str(goal))
            notes = page.evaluate("window.skald.notes(JSON.parse(localStorage.getItem('hogl.place')).book)")
            run.check("telefon: lapparna går att hämta", bool(notes.get("ok")), str(notes))
            page.evaluate("document.querySelector('#mormor-toggle').scrollIntoView({ inline: 'center' })")
            page.tap("#mormor-toggle")
            page.wait_for_timeout(400)
            run.check("telefon: mormor går att dölja", not page.is_visible("#mormor-desk") and page.evaluate("localStorage.getItem('hogl.mormor')") == "0")
            page.tap("#mormor-toggle")
            page.tap("#close-read")
            page.wait_for_selector("#shelf", state="visible")
            run.check("telefon: mormor hälsar på hyllan", page.is_visible("#greeter") and len(text(page, "#greeter-line")) > 15)
            page.context.close()
            httpd.shutdown()
        finally:
            if old_home is None:
                os.environ.pop("SKALD_HOME", None)
            else:
                os.environ["SKALD_HOME"] = old_home


def keyboard(run: Run) -> None:
    page = run.page()
    seen = []
    for _ in range(14):
        page.keyboard.press("Tab")
        seen.append(page.evaluate("""() => { const el = document.activeElement; const s = getComputedStyle(el); return [el.id || el.className || el.tagName, s.boxShadow !== 'none' || s.outlineStyle !== 'none']; }"""))
    run.check("fokus syns på allt som går att tabba till", all(ring for _, ring in seen), str([name for name, ring in seen if not ring]))
    run.check("tabb når böckerna", any("volume" in str(name) for name, _ in seen), str([name for name, _ in seen]))
    page.focus('.volume[data-book="bryggan01"]')
    run.shot(page, "70-fokus-bok")
    page.keyboard.press("Enter")
    page.wait_for_selector("body.reader")
    run.check("Enter öppnar boken", True)
    unlabeled = page.evaluate("""() => [...document.querySelectorAll('button, input, select, textarea')].filter(el => {
      if (el.closest('[hidden], .legacy') || el.type === 'hidden') return false;
      if (el.tagName === 'BUTTON') return !(el.textContent.trim() || el.getAttribute('aria-label'));
      if (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby')) return false;
      if (el.id && document.querySelector(`label[for="${el.id}"]`)) return false;
      return !el.closest('label');
    }).map(el => el.id || el.outerHTML.slice(0, 60))""")
    run.check("alla knappar och fält har en etikett", not unlabeled, str(unlabeled))
    page.context.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent / "shots"))
    parser.add_argument("--chrome", default="", help="sökväg till en egen Chrome eller Chromium")
    parser.add_argument("--lang", default="en,sv", help="språk att gå igenom: en, sv eller en,sv")
    args = parser.parse_args()
    langs = [code for code in args.lang.split(",") if code in WORDS] or ["en", "sv"]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    httpd = preview.start(0)
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    with sync_playwright() as play:
        options = {"args": ["--autoplay-policy=no-user-gesture-required"]}
        if args.chrome:
            options["executable_path"] = args.chrome
        browser = play.chromium.launch(**options)
        runs = []
        for lang in langs:
            run = Run(browser, base, out, lang)
            runs.append(run)
            for step in (language, shelf, silent_voice, follow_clock, reader, pdf, audio, states, mormor, layout, narrow, phone, keyboard):
                try:
                    step(run)
                except Exception as exc:  # ett steg som kraschar ska inte dölja de andra
                    run.problems.append(f"MISSLYCKADES [{lang}]: steget {step.__name__} avbröts: {' '.join(str(exc).split())[:400]}")
        browser.close()
    httpd.shutdown()
    failed = False
    for run in runs:
        print(f"{run.lang}: {run.passed} kontroller gick igenom. Bilder i {run.out}")
        for note in run.notes:
            print(note)
        for problem in run.problems:
            print(problem)
        failed = failed or bool(run.problems)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
