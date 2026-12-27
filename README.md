<p align="center"><img src="docs/images/banner.png" alt="Grandma's Reading Room: free offline text-to-speech read-aloud app for Windows" width="900"></p>

# Grandma's Reading Room – offline read-aloud app with text-to-speech

*På svenska: [README.sv.md](README.sv.md). In Swedish the app is called Mormors Läsesal.*

Grandma's Reading Room is a program for your own computer. It reads books aloud, shows a PDF page the way it looks, and can make a book out of a film or a sound file. Everything stays on the computer. No account is needed.

**Keywords:** text-to-speech (TTS), read aloud, audiobook maker, PDF reader, EPUB reader, offline, local-first, Piper, Whisper, accessibility, Windows.

Grandma is the librarian who does the reading. She is a purple speech bubble with curly white hair and reading glasses. She greets you at the shelf, sits beside the book while she reads, and tells you when something is waiting or has gone wrong.

The program used to be called Högläsaren. The package in the code is still called Skald, and the library still lives in `.skald`, so the books you already have are still there.

To get the program, clone the repository:

```powershell
git clone https://github.com/hugowallsten/grandmas-reading-room.git
cd grandmas-reading-room
```

## See it

*Recorded from the app window with sample books. The clips have no sound.*

**The shelf and the library cards** ([MP4](docs/demos/01-shelf.mp4))

<p align="center"><img src="docs/demos/01-shelf.gif" width="760" alt="The shelf and the library cards"></p>

**Reading aloud with the highlight following** ([MP4](docs/demos/02-read-aloud.mp4))

<p align="center"><img src="docs/demos/02-read-aloud.gif" width="760" alt="Reading aloud with the highlight following"></p>

**The PDF page as it looks** ([MP4](docs/demos/03-pdf-page.mp4))

<p align="center"><img src="docs/demos/03-pdf-page.gif" width="760" alt="The PDF page as it looks"></p>

**Voices, help links and language** ([MP4](docs/demos/04-settings.mp4))

<p align="center"><img src="docs/demos/04-settings.gif" width="760" alt="Voices, help links and language"></p>

## Language

The app comes in English and Swedish. It starts in Swedish on a Swedish computer and in English everywhere else. To choose yourself, open **Settings** and pick **Auto**, **English** or **Svenska** under **Language**. Everything changes at once: the name, the buttons, the date stamps, the messages and what Grandma says. The choice is remembered.

The books are not translated. A book is read in the language it was written in.

The same choice is saved as `lang` (`auto`, `en` or `sv`) in `settings.json`, so the command line and the MCP server follow it too. `SKALD_LANG=en` or `SKALD_LANG=sv` overrides it for one run.

## What you need

- Windows 10 or 11
- [Python 3.11 or newer](https://www.python.org/downloads/). Tick **Add python.exe to PATH** when installing.
- [Node.js 22.12 or newer](https://nodejs.org/), so the window can start.
- About 2 GB of free disk space once the voices and one book are in.

The app is built for Windows. Windows' own voices exist only there. On another computer the window can still start if Python and Node are installed, but then you need the Piper voices below.

## Getting started

Open PowerShell in the folder you cloned and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

The first run takes a while. The script does four things:

1. Creates a Python environment in `.venv`.
2. Installs the reading, the PDF support and the listening for film and sound, and downloads Piper, the separate program that speaks the voices. Two voices, Nst (Swedish) and Alba (English), are already included.
3. Installs the window (`desktop\node_modules`).
4. Opens Grandma's Reading Room in full screen.

Next time the same command is enough. It just starts, unless something is missing.

For a desktop shortcut with Grandma's icon, run `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-shortcut.ps1`.

If you would rather do the steps yourself:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[hearing]"
py -3 -m venv .piper
.\.piper\Scripts\python -m pip install "piper-tts[http]"
cd desktop
npm install
npm start
```

Close the window with the cross at the top right of the shelf. The minus sign next to it minimizes. **Full**, **Half** and **Small** choose how large the window is, and **Screen** moves it to the next screen.

The window fetches nothing from the internet. The typefaces are the computer's own, so it looks the same without a connection.

## How to use it

### The shelf

The first page is the library, arranged as a card catalog. Each book is a drawer with the title and author on the label. If you have read the book to the end, the level is shown there, with the date of the latest reading stamped above it.

Grandma sits at the top right and says hello. Press her to hear the name of the program.

- **Add text** pastes a text in and makes a book.
- **Open file** takes a pdf, epub, docx, txt, md or html.
- Drag a file onto the window. A film or a sound file becomes a book too, see below.
- **Try The Jetty** adds a short sample book. In Swedish the sample is Bryggan.
- **Up** and **Down** scroll the catalog when the drawers do not fit.
- Press and hold a book and drag it up or down to change the order.
- Press and hold a book, or right-click it, to move it to another shelf or throw it away. You can also drag it to **Drop here to throw away**. Grandma's Reading Room always asks before a book is thrown away.
- **New shelf** is among the tabs.
- Hold the mouse over a book to see its library card: title, author, date, a short description, difficulty, level, and stamps for the latest times you read it to the end. Six stamps at most are kept.
- If the shelf is empty Grandma says so, and tells you how to add a book.

With the keyboard: Tab goes to the books, the up and down arrows go to the next and previous one, Enter opens, Shift+F10 opens the move menu and Delete throws away.

### Reading

Open a book. The text is laid out on two pages, or one page in a narrow window. **Shelf ×** at the top right leaves the book and goes back to the shelf. Escape does the same, but first closes any open menu or panel. The next time you open the program it carries on where you stopped.

The buttons are at the bottom. In a narrow window they become two rows, and the lower one can be dragged sideways.

| Button | What it does |
| --- | --- |
| Previous / Next | Jumps one sentence, or to the next chapter when the sentences run out. The left and right arrows do the same |
| Play chapter | Reads aloud. The same button pauses. So does the space bar |
| Talk | Control with your voice: pause, start, rewind, restart the paragraph or the page |
| Speed | 0.5 to 2 times. The voice gets slower or faster, not lower or higher |
| Back / Forward | Turns one spread, or one PDF page. Page Up and Page Down turn the pages too, as do the arrows at the edge of the page |
| Index | The chapters and your notes. **Menu** at the top left opens the same list, with the **Pages** tab |
| Book | The text on paper |
| Original | The PDF the way it looks, with its figures |
| − / percent / + | Text size. The same with Ctrl and the mouse wheel. Ctrl and 0, or a click on the percentage, goes back to 100% |
| Paper | White, sepia, dimmed, aged, screen, handwriting, dusk and night, or a color of your own. Screen and handwriting change the typeface too. Dark choices dim the PDF picture |
| Grandma | Shows or hides Grandma and her library card. The choice is remembered |
| Small reader | A small window that stays on top of other programs, with the sentence being read |

The row above the buttons shows the book's level and goal, who is reading with which voice, and which sentence you are on.

The volume is always on the right, as a vertical slider. Up is louder. The first time it is set to 85.

Click a sentence to carry on from there.

### Grandma and the library card

Grandma sits to the right of the book, or below it in a narrow window. In front of her is a library card, and on it is the sentence being read right now. The card changes when the next sentence begins, the word being spoken is marked, and a long sentence scrolls line by line. At the top it says who is speaking, and the stamp shows which sentence it is.

Her face shows what is going on:

- She waits and blinks until you press Play.
- She reads. Her mouth moves with the words and her eyes follow the line.
- When paused she looks up over her glasses.
- In talk mode she listens. What you say or choose appears in a green bubble opposite her card.
- When the book has been read to the end she is glad.
- If something goes wrong she looks puzzled, and the card explains what happened.
- While something is being prepared she stamps.

The book is read exactly as it is written. Only Grandma's own words are hers. She speaks English or Swedish, whichever the app is set to.

The **Grandma** button in the bottom row hides her and the card, so the book gets the full width. Messages then appear in a small bubble at the bottom. Press again to show her.

If you have set the computer to reduce motion, Grandma stands still. Her expressions still change.

While it reads, two red lines are drawn, one above the paragraph and one below. The middle is transparent. The lines move when the next paragraph begins. They do not follow a single word.

### PDF

A PDF opens as pages, not as rewritten text. The pictures are the ones in the file. A click on a word jumps to that sentence.

Drag across a few words to select them. Then you can put a **Note** or a **Highlight** there, or ask the model about the passage with **AI**. **Note** in the bottom row puts a yellow note on the page you are looking at. The notes are listed in the index as well.

Only the page you are looking at and the five pages after it are drawn. The rest are drawn when you turn to them, so a thick file is not loaded into memory all at once.

**Rewrite the text** in the settings is off. Turn it on and save only if you want the chapter divided again into lines of dialogue. Otherwise the words are read as written.

### Film and sound

Drop an mp4, mov, webm, mkv, m4v, mp3, m4a, wav, aac, flac or ogg on the shelf. The file is listened through on this computer. The first time, a small speech model is downloaded, and that can take a while.

After that there are two modes:

- **Video** or **Sound** plays the file, with the line being spoken under the picture.
- **Book** is the whole transcript, divided into paragraphs, so it can be read afterwards.

Listening needs the `hearing` extra (faster-whisper). `scripts\start.ps1` includes it.

### Settings

The **Settings** button is at the top left and can stay open while you read.

- The language: Auto, English or Svenska.
- The picture behind the catalog, and whether a PDF should open as the original or as a book. The reading room's own bookshelves are used unless you choose a picture.
- The model for understanding the text: Ollama on this computer, or an address of your own. The cloud choices ask for a key. The key is saved in the library's folder, not in this folder.
- The narrator's voice, which voices may be used, and which voice each character in the open book gets.
- **Rewrite the text** is off until you save it turned on.
- Backup voices, Soniox and a voice of your own.

Ollama, if you want to use it, has to run at `http://127.0.0.1:11434`. The address may not point anywhere else. Without Ollama the program divides chapters and sentences by itself.

### No network server

The app opens no port on your network. Nothing on your phone or another computer can reach your books.

## Voices

Swedish books use these Piper voices. Nst is included, the other two you download:

| Voice | Part | License according to the model card |
| --- | --- | --- |
| Nst | The narrator | CC0, trained by KBLab |
| Lisa | The next character | Unverified. The model card states no license |
| Alma | The character after that | CC BY 4.0, Daniel Nylander, trained on NST's Swedish speech data |

English books, and the backup when a Swedish voice is missing: Lessac (en-US), Ryan (en-US), Alba (en-GB). Ryan may not be used commercially.

**Nst and Alba come with the app** ([credits](voices/README.md)). The other voices are downloaded from Hugging Face when you press **Download backup voices** in the settings. Sources and terms for each voice are in [THIRD-PARTY.md](THIRD-PARTY.md). Read it before you distribute anything recorded with them.

Download them again with:

```powershell
.\.venv\Scripts\python -m skald.cli download-voices
```

Windows' own voices, for example David and Zira, stay in the list without any download.

Soniox is optional. Put the key in the settings, or in the environment variable `SONIOX_API_KEY`. It is written to the library's folder as `soniox.key` and should not be put in git.

### Get and download voices

- [Listen to Piper voices](https://rhasspy.github.io/piper-samples/)
- [Piper voice files](https://huggingface.co/rhasspy/piper-voices). The app has six voices: two included, four more with **Download backup voices** in the settings. Other files from this page do not show up in the app.
- [Add voices to Windows](https://support.microsoft.com/en-us/accessibility/windows/narrator/appendix-a-supported-languages-and-voices). The app lists the voices Windows offers to desktop programs.
- [Soniox](https://soniox.com), an optional paid service

The same links are in the app, under **Settings**, **More voices**.

## Where everything is kept

Books, voices, settings and keys live outside this folder:

| | |
| --- | --- |
| Windows | `%USERPROFILE%\.skald` |
| Mac and Linux | `~/.skald` |

There you will find, among other things, `skald.db`, `sources` (the original file), `images` (PDF pages), `voices`, `texts` and `settings.json`.

Throw a book away on the shelf if you want to delete it. Deleting the clone does not remove the library.

`SKALD_HOME` can point to another folder if the library should live somewhere else. `SKALD_PYTHON` can point to a Python other than `.venv`.

## The folders

```
desktop/electron/   the window and the bridge to Python
desktop/renderer/   what you see: index.html, i18n.js, app.js, mormor.js, styles.css, room.svg
desktop/dev/        preview and click test without Electron, and draw_art.py which draws the pictures
src/skald/          the reading, the library, the voices, and i18n.py with the engine's texts
tests/              tests
scripts/            start.ps1
```

`npm start` in `desktop` starts the window. It uses `.venv\Scripts\python.exe` if it exists, otherwise `py -3`. On Mac and Linux it uses `.venv/bin/python`, otherwise `python3`.

The texts of the window are in `desktop/renderer/i18n.js`, with one catalog for English and one for Swedish. What Grandma says is in `desktop/renderer/mormor.js`. The engine's messages are in `src/skald/i18n.py`. Swedish is the fallback if a key is ever missing in English. In the code the figure is still called `mormor`.

## Tests

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest
```

The tests use a temporary folder. They do not touch your library. Tests that depend on the language run once in Swedish and once in English.

### Looking at the window without Electron

`desktop\dev` has a made-up engine (`mock-api.js`) with a few sample books in both languages, so that what you see can be opened in an ordinary browser:

```powershell
.\.venv\Scripts\python desktop\dev\preview.py
```

Then open `http://127.0.0.1:8765/`. Add `?lang=en` or `?lang=sv` to choose the language, and `?scenario=empty`, `?scenario=offline` or `?scenario=errors` for an empty library, an engine that does not answer, or an error on every action. Combine them with `&`, as in `?lang=en&scenario=empty`.

The click test goes through the language choice, the shelf, the reading view, Grandma and the library card, PDF, themes, settings, the small reader, the phone view and error messages in a headless Chromium, once in English and once in Swedish. It takes screenshots, checks that no text is cut off at 1440, 1024, 720 and 390 pixels in every paper theme, and looks for errors in the console:

```powershell
.\.venv\Scripts\python -m pip install playwright
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python desktop\dev\ui_check.py
```

The pictures end up in `desktop\dev\shots\en` and `desktop\dev\shots\sv`. `--lang en` runs one language only. This does not test Electron or real voices.

`node desktop\dev\main_check.js` tests the bridge between the window and Python with a made-up Electron module and a temporary library, including the change of language.

`python desktop\dev\draw_art.py` redraws the bookshelves behind the catalog (`room.svg`) and the icons from `desktop\dev\art\mormor.svg`. It is only needed if you change the figure. The script needs Pillow, and either `rsvg-convert` or Playwright.

## MCP, if another app is to ask Grandma's Reading Room

It is not needed for reading. Install it only if an MCP client should be able to list books and prepare a chapter:

```powershell
.\.venv\Scripts\python -m pip install -e ".[mcp]"
```

The example is in `cursor-mcp.fragment.json`. Replace the paths with the folder you cloned. Do not put keys in it.

The tools are `skald_status`, `skald_list_books`, `skald_import_text`, `skald_import_file`, `skald_analyze`, `skald_get_book`, `skald_prepare_chapter`, `skald_set_voice`, `skald_list_voices`, `skald_download_voices` and `skald_speak_segment`. Their descriptions and error messages follow the language in the settings.

`skald_speak_segment` reads 500 characters at most.

## When something goes wrong

- **Python was not found.** Install Python 3.11+ and open a new PowerShell window so that `py -3` works.
- **npm was not found.** Install Node.js and open PowerShell again.
- **The shelf says the reading engine did not start.** Python was not found, or the packages are missing. Run `scripts\start.ps1` again.
- **The window is silent.** Choose a voice in the settings. Run `download-voices` if the Piper list is empty. The volume on the right should not be at zero.
- **A film says that listening is not installed.** Run `pip install -e ".[hearing]"` in `.venv`.
- **The PDF has no page picture.** Open the book again. The pages are drawn five at a time. Older books that were added before the original file was saved need to be dropped in once more.
- **The app is in the wrong language.** Open Settings (Inställningar) and choose under Language (Språk).
- **GPU cache Access is denied** on a second start is harmless. The window starts anyway.

## What is not included

Keys, books and voice files belong in `.skald`, not in this clone. Leave them there.

## License

Grandma's Reading Room is free software under the [MIT License](LICENSE). Piper, which speaks the voices, is a separate program under GPL-3.0 that you download. The voices have their own licenses.

The program comes with no warranty.

The packages the program builds on, the voices, and the figure Grandma have their own licenses and authors. Grandma is a recolored adaptation of the mascot Messy (MIT). It is all in [THIRD-PARTY.md](THIRD-PARTY.md).
