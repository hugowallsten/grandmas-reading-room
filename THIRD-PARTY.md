# Third-party licenses

Grandma's Reading Room (in Swedish: Mormors Läsesal) is free software under the [MIT License](LICENSE). The parts it builds on keep their own licenses, listed here.

Two voices come with the program (see [voices](voices/README.md)). The other packages are fetched by `pip` and `npm` when you install.

Checked in December 2026. Licenses can change between versions. Look in each package's own files if you are going to distribute the program.

## Python packages

| Package | Used for | License | Source |
| --- | --- | --- | --- |
| pypdf | reading text out of a PDF | BSD-3-Clause | https://github.com/py-pdf/pypdf |
| pypdfium2 (with PDFium) | drawing PDF pages and finding the words on them | Apache-2.0 or BSD-3-Clause, PDFium BSD-3-Clause and others | https://github.com/pypdfium2-team/pypdfium2 |
| Pillow | saving pictures | MIT-CMU | https://github.com/python-pillow/Pillow |
| segno | the QR code for the local web view | BSD-3-Clause | https://github.com/heuer/segno |
| faster-whisper, optional (`hearing`) | listening to film, sound and talk mode | MIT | https://github.com/SYSTRAN/faster-whisper |
| mcp, optional (`mcp`) | the MCP server | MIT | https://github.com/modelcontextprotocol/python-sdk |
| pytest, tests only (`dev`) | the tests | MIT | https://github.com/pytest-dev/pytest |
| Playwright, click test only | `desktop/dev/ui_check.py` | Apache-2.0 | https://github.com/microsoft/playwright-python |
| reportlab, tests only (`dev`) | making test PDFs | BSD-3-Clause | https://www.reportlab.com |

The packages have dependencies of their own, with their own licenses. `pip` shows them with `pip show <package>`. The optional listening uses faster-whisper, which brings in PyAV with FFmpeg libraries under their own licenses.

## Piper, a separate program

The voices are spoken by [Piper](https://github.com/OHF-Voice/piper1-gpl), which is **GPL-3.0-or-later**. Piper is not part of Grandma's Reading Room: no Piper code is in this repository and the program never imports it. `scripts/start.ps1` downloads it into its own folder (`.piper`), and the program talks to it as a separate program over a web address that only your own computer can reach. If you build a package that includes Piper, Piper's GPL terms apply to what you ship.

## npm packages

| Package | Used for | License | Source |
| --- | --- | --- | --- |
| electron | the window | MIT | https://github.com/electron/electron |

Electron pulls in more packages, and contains Chromium and Node.js with licenses of their own. They are listed in `desktop/node_modules/electron/dist/LICENSES.chromium.html` once Electron is installed.

## Voices

Nst and Alba come with the program. The others are not part of this repository: **Download backup voices** fetches them from https://huggingface.co/rhasspy/piper-voices to the `voices` folder of the library. The details below come from each voice's model card (`MODEL_CARD`) there.

| Voice | Model | License according to the model card | Source and authorship |
| --- | --- | --- | --- |
| Nst | sv_SE-nst-medium | CC0 | Trained from scratch by KBLab at Kungliga biblioteket, the National Library of Sweden. Data: NST's Swedish speech synthesis data, Språkbanken at Nasjonalbiblioteket, https://www.nb.no/sprakbanken/en/resource-catalogue/oai-nb-no-sbr-17/ |
| Alma | sv_SE-alma-medium | CC BY 4.0 | The model: Daniel Nylander (yeagersthlm), https://huggingface.co/yeagersthlm/piper-voice-sv-alma. Data: NST Swedish TTS Dataset, Språkbanken at Nasjonalbiblioteket. License text: https://creativecommons.org/licenses/by/4.0/ |
| Lisa | sv_SE-lisa-medium | **Unverified** | The model card states no license and no data source. It only says that the voice is fine-tuned from a Norwegian voice. |
| Lessac | en_US-lessac-medium | Its own license for Blizzard 2013 | https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/ and the license at https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html |
| Ryan | en_US-ryan-medium | CC BY-NC-SA 4.0 | https://www.kaggle.com/datasets/roholazandie/ryanspeech |
| Alba | en_GB-alba-medium | CC BY 4.0 | https://datashare.ed.ac.uk/handle/10283/3270 |

Things to keep in mind:

- **Alma** requires attribution. The row above is that attribution. Include it if you distribute recordings or the voice itself.
- **Lisa** has no license that could be verified. Check the model card yourself at https://huggingface.co/rhasspy/piper-voices/tree/main/sv/sv_SE/lisa/medium before you use the voice for anything other than listening at home. If you would rather not use it, untick it under Settings, Voices.
- **Ryan** may not be used commercially (NC). **Lessac** has a license of its own, with conditions. Read it at the link above before you distribute anything recorded with the voice.
- Windows' own voices belong to Windows. Soniox is an online service with terms of its own, and is only used if you enter a key.

## Pictures and figures

**Grandma** (Mormor in Swedish), the figure in the window, in the icons (`desktop/renderer/icon.png`, `desktop/electron/icon.ico`) and in `desktop/dev/art/mormor.svg`, is a recolored adaptation of the mascot Messy from ASKmessy. Messy is a brown and gold speech bubble. Here she is purple, and has been given curly white hair, round reading glasses, rosy cheeks and moving expressions. Messy is licensed under MIT, and the copyright line and the license text are included here:

```
MIT License

Copyright (c) 2026 Ivrell Wallsten AB och Ravalation AB

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

The adaptation, that is the colors, the expressions and the movements, is covered by the project's MIT license.

**Everything else you see** was made for this project and is covered by the project's MIT license: the bookshelves behind the catalog (`desktop/renderer/room.svg`, drawn by the code in `desktop/dev/draw_art.py`), the reading lamp, the card catalog, the library cards, the stamps and the symbols on the buttons. No photograph and no picture from anyone else is included.

No typefaces are included. The window uses the computer's own.
