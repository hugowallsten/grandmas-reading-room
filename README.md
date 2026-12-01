# Högläsaren

Högläsaren är ett program för den egna datorn. Det läser böcker högt, visar pdf-sidan som den är, och kan göra en bok av en film eller en ljudfil. Allt stannar på datorn. Inget konto behövs.

Fönstret heter Högläsaren. Paketet i koden heter Skald.

## Det här behöver du

- Windows 10 eller 11
- [Python 3.11 eller nyare](https://www.python.org/downloads/). Kryssa i **Add python.exe to PATH** vid installationen.
- [Node.js 20 eller nyare](https://nodejs.org/), så att fönstret kan starta.
- Ungefär 2 GB ledigt diskutrymme när rösterna och en bok har lagts in.

Appen är byggd för Windows. Windows egna röster finns bara där. På en annan dator kan fönstret ändå starta om Python och Node finns, men då behövs Piper-rösterna nedan.

## Kom igång

Öppna PowerShell i mappen du just klonade och kör:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\starta.ps1
```

Första gången tar det en stund. Skriptet gör fyra saker:

1. Skapar en Python-miljö i `.venv`.
2. Installerar läsningen, pdf-stödet, Piper-rösterna och avlyssningen av film och ljud.
3. Installerar fönstret (`desktop\node_modules`).
4. Öppnar Högläsaren i helskärm.

Nästa gång räcker samma kommando. Då startar den bara, om inget saknas.

Vill du göra stegen själv:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[voices,hearing]"
.\.venv\Scripts\python -m skald.cli download-voices
cd desktop
npm install
npm start
```

Stäng fönstret med krysset uppe till höger på hyllan. Minusförminskar.

## Så använder du den

### Hyllan

Första sidan är biblioteket.

- **Lägg in text** klistrar in en text och gör en bok.
- **Öppna fil** tar en pdf, epub, docx, txt, md eller html.
- Dra en fil till fönstret. En film eller en ljudfil blir också en bok, se nedan.
- **Upp** och **Ner** bläddrar i hyllan.
- Dra en bok upp eller ner för att byta ordning.
- Håll in en bok så kan du slänga den eller flytta den till en annan hylla.
- **Ny hylla** ligger bland flikarna.
- Håll musen över en bok så kommer ett kort med titel, datum, författare, en kort beskrivning och svårighetsgrad, när det finns.

### Läsa

Öppna en bok. Texten ligger på två sidor. Krysset uppe till höger lämnar boken och går tillbaka till hyllan. Nästa gång du öppnar programmet fortsätter det där du slutade.

Längst ner ligger knapparna i en rad:

| Knapp | Gör |
| --- | --- |
| Föregående / Nästa | Hoppar en mening, eller till nästa kapitel när meningen tar slut |
| Spela kapitlet | Läser högt. Samma knapp pausar |
| Hastighet | 0,5 till 2 gånger. Rösten blir långsammare eller snabbare, den blir inte mörkare eller ljusare |
| Boken | Texten på papper |
| Som filen | Pdf:en som den ser ut, med figurer |
| − / procent / + | Textstorlek. Samma sak med Ctrl och mushjulet. Ctrl och 0 ställer tillbaka till 100 % |
| Papper | Vitt, sepia, dämpat, skymning, natt och några till. Mörka val dämpar också pdf-bilden |
| Liten | Ett litet fönster som ligger över andra program, med meningen som läses |

Volymen sitter alltid till höger, som ett lodrätt reglage. Uppåt är högre.

Medan den läser ritas två röda linjer, en över stycket och en under. Mitten är genomskinlig. Linjerna flyttar sig när nästa stycke börjar. De följer inte ett enstaka ord.

### Pdf

En pdf öppnas som sidor, inte som omskriven text. Bilderna är samma som i filen. Du kan markera texten på sidan. Ett klick på ett ord hoppar till den meningen.

Bara sidan du ser och fem sidor framåt ritas upp. Resten ritas när du bläddrar dit, så en tjock fil inte läggs in i minnet på en gång.

**Skriv om texten** i inställningarna är av. Slå på den och spara bara om du vill att kapitlet ska delas om till repliker. Annars läses orden som de står.

### Film och ljud

Släpp en mp4, mov, webm, mkv, m4v, mp3, m4a, wav, aac, flac eller ogg på hyllan. Filen lyssnas av på den här datorn. Första gången hämtas en liten talmodell, och det kan ta en stund.

Sedan finns två lägen:

- **Video** eller **Ljud** spelar filen, med raden som sägs under bilden.
- **Boken** är hela avskriften, uppdelad i stycken, så den går att läsa efteråt.

Avlyssningen kräver tillägget `hearing` (faster-whisper). `scripts\starta.ps1` tar med det.

### Inställningar

Knappen **Inställningar** sitter uppe till vänster och kan stå öppen.

- Modell för att förstå texten: Ollama på den här datorn, eller en egen adress. Molnvalen ber om en nyckel. Nyckeln sparas i Högläsarens hem, inte i den här mappen.
- Berättarröst, och vilken röst varje roll får.
- **Skriv om texten** är av tills du sparar den påslagen.

Ollama, om du vill använda den, ska köra på `http://127.0.0.1:11434`. Adressen får inte peka någon annanstans. Utan Ollama delar programmet kapitel och meningar själv.

### Telefonen

**Till telefonen** visar en länk och en QR-kod. Öppna den i Chrome på telefonen, i samma nät. Telefonen läser med telefonens egen röst. Fönstret på datorn läser med Piper eller Windows.

## Röster

Svenska böcker får tre Piper-röster, hämtade till hemmet (se nedan):

| Röst | Roll | Licens |
| --- | --- | --- |
| Nst | Berättaren | CC0, tränad av KBLab |
| Lisa | Nästa roll | Se modellkortet |
| Alma | Rollen efter det | CC BY 4.0 |

Engelska, och reserven när en svensk röst saknas: Lessac (en-US), Ryan (en-US), Alba (en-GB).

Hämta dem igen med:

```powershell
.\.venv\Scripts\python -m skald.cli download-voices
```

Windows egna röster, till exempel David och Zira, finns kvar i listan utan hämtning.

Soniox är valfritt. Lägg nyckeln i inställningarna, eller i miljövariabeln `SONIOX_API_KEY`. Den skrivs till hemmet som `soniox.key` och ska inte läggas i git.

## Var allt sparas

Böcker, röster, inställningar och nycklar ligger utanför den här mappen:

| | |
| --- | --- |
| Windows | `%USERPROFILE%\.skald` |
| Mac och Linux | `~/.skald` |

Där finns bland annat `skald.db`, `sources` (originalfilen), `images` (pdf-sidor), `voices`, `texts` och `settings.json`.

Ta bort en bok i hyllan om du vill radera den. Att radera klonen tar inte bort biblioteket.

`SKALD_HOME` kan peka på en annan mapp om biblioteket ska ligga någon annanstans. `SKALD_PYTHON` kan peka på en annan Python än `.venv`.

## Mapparna

```
desktop/     fönstret (Electron)
src/skald/   läsningen, biblioteket, rösterna
tests/       tester
scripts/     starta.ps1
```

`npm start` i `desktop` startar fönstret. Det använder `.venv\Scripts\python.exe` om den finns, annars `py -3`.

## Tester

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest
```

Testerna använder en tillfällig mapp. De rör inte ditt bibliotek.

## MCP, om en annan app ska fråga Högläsaren

Det behövs inte för att läsa. Installera bara om en MCP-klient ska kunna lista böcker och förbereda ett kapitel:

```powershell
.\.venv\Scripts\python -m pip install -e ".[mcp]"
```

Exemplet ligger i `cursor-mcp.fragment.json`. Byt ut sökvägarna mot mappen du klonade. Lägg inte in nycklar där.

Verktygen är `skald_status`, `skald_list_books`, `skald_import_text`, `skald_import_file`, `skald_analyze`, `skald_get_book`, `skald_prepare_chapter`, `skald_set_voice`, `skald_list_voices`, `skald_download_voices` och `skald_speak_segment`.

`skald_speak_segment` läser högst 500 tecken.

## När något strular

- **Python hittades inte.** Installera Python 3.11+ och öppna ett nytt PowerShell-fönster så att `py -3` fungerar.
- **npm hittades inte.** Installera Node.js och öppna PowerShell igen.
- **Fönstret är tyst.** Välj en röst i inställningarna. Kör `download-voices` om Piper-listan är tom. Volymen till höger ska inte stå på noll.
- **En film säger att avlyssningen saknas.** Kör `pip install -e ".[hearing]"` i `.venv`.
- **Pdf:en har ingen sidbild.** Öppna boken igen. Sidorna ritas fem i taget. Äldre böcker som lades in innan originalfilen sparades behöver släppas in en gång till.
- **GPU cache Access is denied** vid en andra start är ofarligt. Fönstret går ändå igång.

## Vad som inte följer med

Nycklar, böcker och röstfiler hör hemma i `.skald`, inte i den här klonen. Lämna dem där.
