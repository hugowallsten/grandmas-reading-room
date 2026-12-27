<p align="center"><img src="docs/images/banner.png" alt="Grandma's Reading Room: free offline text-to-speech read-aloud app for Windows" width="900"></p>

# Mormors Läsesal – uppläsningsapp med text till tal, helt lokalt

*In English: [README.md](README.md). På engelska heter appen Grandma's Reading Room.*

Mormors Läsesal är ett program för den egna datorn. Det läser böcker högt, visar pdf-sidan som den är, och kan göra en bok av en film eller en ljudfil. Allt stannar på datorn. Inget konto behövs.

**Sökord:** text till tal (TTS), högläsning, gör ljudbok, läs upp PDF, EPUB-läsare, offline, lokalt, Piper, Whisper, tillgänglighet, Windows.

Mormor är bibliotekarien som läser. Hon är en lila pratbubbla med krulligt vitt hår och läsglasögon. Hon hälsar på hyllan, sitter bredvid boken medan hon läser, och säger till när något väntar eller har gått fel.

Programmet hette förut Högläsaren. Paketet i koden heter fortfarande Skald, och biblioteket ligger kvar i `.skald`, så böckerna du redan har finns kvar.

Hämta programmet genom att klona repot:

```powershell
git clone https://github.com/hugowallsten/grandmas-reading-room.git
cd grandmas-reading-room
```

## Så ser det ut

*Inspelat ur appens fönster med exempelböcker. Rösten är tyst i klippen och knapptexterna är på engelska.*

**Hyllan och lånekorten** ([MP4](docs/demos/01-shelf.mp4))

<p align="center"><img src="docs/demos/01-shelf.gif" width="760" alt="Hyllan och lånekorten"></p>

**Uppläsning där markeringen följer med** ([MP4](docs/demos/02-read-aloud.mp4))

<p align="center"><img src="docs/demos/02-read-aloud.gif" width="760" alt="Uppläsning där markeringen följer med"></p>

**PDF-sidan som den ser ut** ([MP4](docs/demos/03-pdf-page.mp4))

<p align="center"><img src="docs/demos/03-pdf-page.gif" width="760" alt="PDF-sidan som den ser ut"></p>

**Röster, hjälplänkar och språk** ([MP4](docs/demos/04-settings.mp4))

<p align="center"><img src="docs/demos/04-settings.gif" width="760" alt="Röster, hjälplänkar och språk"></p>

## Språk

Appen finns på svenska och engelska. Den startar på svenska på en svensk dator och på engelska på alla andra. Vill du välja själv öppnar du **Inställningar** och väljer **Auto**, **English** eller **Svenska** under **Språk**. Allt byts direkt: namnet, knapparna, datumstämplarna, meddelandena och det mormor säger. Valet sparas. På engelska heter hon Grandma.

Böckerna översätts inte. En bok läses på det språk den är skriven på.

Samma val sparas som `lang` (`auto`, `en` eller `sv`) i `settings.json`, så kommandoraden och MCP-servern följer det. `SKALD_LANG=en` eller `SKALD_LANG=sv` gäller i stället för en enstaka körning.

## Det här behöver du

- Windows 10 eller 11
- [Python 3.11 eller nyare](https://www.python.org/downloads/). Kryssa i **Add python.exe to PATH** vid installationen.
- [Node.js 22.12 eller nyare](https://nodejs.org/), så att fönstret kan starta.
- Ungefär 2 GB ledigt diskutrymme när rösterna och en bok har lagts in.

Appen är byggd för Windows. Windows egna röster finns bara där. På en annan dator kan fönstret ändå starta om Python och Node finns, men då behövs Piper-rösterna nedan.

## Kom igång

Öppna PowerShell i mappen du just klonade och kör:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

Första gången tar det en stund. Skriptet gör fyra saker:

1. Skapar en Python-miljö i `.venv`.
2. Installerar läsningen, pdf-stödet och avlyssningen av film och ljud, och hämtar Piper, det separata programmet som läser med rösterna. Två röster, Nst (svenska) och Alba (engelska), följer redan med.
3. Installerar fönstret (`desktop\node_modules`).
4. Öppnar Mormors Läsesal i helskärm.

Nästa gång räcker samma kommando. Då startar den bara, om inget saknas.

Vill du göra stegen själv:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[hearing]"
py -3 -m venv .piper
.\.piper\Scripts\python -m pip install "piper-tts[http]"
cd desktop
npm install
npm start
```

Stäng fönstret med krysset uppe till höger på hyllan. Minustecknet bredvid minimerar. **Hel**, **Halv** och **Liten** väljer hur stort fönstret är, och **Skärm** flyttar det till nästa skärm.

Fönstret hämtar ingenting från nätet. Typsnitten är datorns egna, så det ser likadant ut utan uppkoppling.

Vill du ha en genväg på skrivbordet med Mormors bild, kör `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\make-shortcut.ps1`.

## Så använder du den

### Hyllan

Första sidan är biblioteket, ordnat som en kortkatalog. Varje bok är en låda med titel och författare på etiketten. Har du läst boken till slut står nivån där, och datumet för senaste varvet är stämplat ovanför.

Uppe till höger sitter mormor och hälsar. Tryck på henne för att höra programmets namn.

- **Lägg in text** klistrar in en text och gör en bok.
- **Öppna fil** tar en pdf, epub, docx, txt, md eller html.
- Dra en fil till fönstret. En film eller en ljudfil blir också en bok, se nedan.
- **Prova Bryggan** lägger in en kort exempelbok. På engelska heter exemplet The Jetty.
- **Upp** och **Ner** bläddrar i katalogen när lådorna inte ryms.
- Håll in en bok och dra den upp eller ner för att byta ordning.
- Håll in en bok, eller högerklicka på den, så kan du flytta den till en annan hylla eller slänga den. Du kan också dra den till **Släpp här för att slänga**. Mormors Läsesal frågar alltid innan en bok slängs.
- **Ny hylla** ligger bland flikarna.
- Håll musen över en bok så kommer lånekortet: titel, författare, datum, en kort beskrivning, svårighetsgrad, nivå, och stämplar för de senaste gångerna du läste den till slut. Högst sex stämplar sparas.
- Är hyllan tom säger mormor det, och berättar hur du lägger in en bok.

Med tangentbordet: Tabb går till böckerna, pil upp och ner går till nästa och föregående, Enter öppnar, Skift+F10 öppnar flyttmenyn och Delete slänger.

### Läsa

Öppna en bok. Texten ligger på två sidor, eller en sida i ett smalt fönster. **Hyllan ×** uppe till höger lämnar boken och går tillbaka till hyllan. Escape gör samma sak, men stänger först en öppen meny eller panel. Nästa gång du öppnar programmet fortsätter det där du slutade.

Längst ner ligger knapparna. I ett smalt fönster blir de två rader, och den undre går att dra i sidled.

| Knapp | Gör |
| --- | --- |
| Föregående / Nästa | Hoppar en mening, eller till nästa kapitel när meningarna tar slut. Vänsterpil och högerpil gör samma sak |
| Spela kapitlet | Läser högt. Samma knapp pausar. Mellanslag gör samma sak |
| Prata | Styr med rösten: paus, start, spola tillbaka, starta om stycket eller sidan |
| Hastighet | 0,5 till 2 gånger. Rösten blir långsammare eller snabbare, den blir inte mörkare eller ljusare |
| Bakåt / Framåt | Bläddrar ett uppslag, eller en pdf-sida. Page Up och Page Down bläddrar i boken, liksom pilarna i sidans kant |
| Index | Kapitlen och dina lappar. **Meny** uppe till vänster öppnar samma lista, med fliken **Sidor** |
| Boken | Texten på papper |
| Som filen | Pdf:en som den ser ut, med figurer |
| − / procent / + | Textstorlek. Samma sak med Ctrl och mushjulet. Ctrl och 0, eller ett klick på procenten, ställer tillbaka till 100 % |
| Papper | Vitt, sepia, dämpat, åldrat, skärm, handstil, skymning och natt, eller en egen färg. Skärm och handstil byter också typsnitt. Mörka val dämpar pdf-bilden |
| Mormor | Visar eller döljer mormor och hennes lånekort. Valet sparas |
| Liten läsare | Ett litet fönster som ligger över andra program, med meningen som läses |

Raden ovanför knapparna visar bokens nivå och mål, vem som läser med vilken röst, och vilken mening du är på.

Volymen sitter alltid till höger, som ett lodrätt reglage. Uppåt är högre. Första gången står den på 85.

Klicka på en mening för att fortsätta därifrån.

### Mormor och lånekortet

Mormor sitter till höger om boken, eller under den i ett smalt fönster. Framför sig har hon ett lånekort, och på det står meningen som läses just nu. Kortet byts när nästa mening börjar, ordet som sägs är markerat, och en lång mening rullar rad för rad. Överst står vem som talar, och stämpeln visar vilken mening det är.

Hennes ansikte visar vad som händer:

- Hon väntar och blinkar tills du trycker på Spela.
- Hon läser. Munnen rör sig med orden och blicken går längs raden.
- Vid paus tittar hon upp över glasögonen.
- I pratläge lyssnar hon. Det du säger eller väljer kommer i en grön bubbla mitt emot hennes kort.
- När boken är läst till slut blir hon glad.
- Går något fel ser hon förvirrad ut, och kortet förklarar vad som hände.
- Medan något förbereds stämplar hon.

Boken läses precis som den står. Det är bara mormors egna ord som är hennes. Hon pratar svenska eller engelska, efter språket appen står på.

Knappen **Mormor** i raden längst ner döljer henne och kortet, så att boken får hela bredden. Meddelanden kommer då i en liten bubbla längst ner. Tryck igen för att visa henne.

Har du ställt in datorn på mindre rörelse står mormor stilla. Uttrycken byts ändå.

Medan den läser ritas två röda linjer, en över stycket och en under. Mitten är genomskinlig. Linjerna flyttar sig när nästa stycke börjar. De följer inte ett enstaka ord.

### Pdf

En pdf öppnas som sidor, inte som omskriven text. Bilderna är samma som i filen. Ett klick på ett ord hoppar till den meningen.

Dra över några ord för att markera dem. Då kan du sätta en **Lapp** eller en **Markering**, eller fråga modellen om stycket med **AI**. **Lapp** i raden längst ner sätter en gul lapp på sidan du ser. Lapparna står också i indexet.

Bara sidan du ser och fem sidor framåt ritas upp. Resten ritas när du bläddrar dit, så en tjock fil inte läggs in i minnet på en gång.

**Skriv om texten** i inställningarna är av. Slå på den och spara bara om du vill att kapitlet ska delas om till repliker. Annars läses orden som de står.

### Film och ljud

Släpp en mp4, mov, webm, mkv, m4v, mp3, m4a, wav, aac, flac eller ogg på hyllan. Filen lyssnas av på den här datorn. Första gången hämtas en liten talmodell, och det kan ta en stund.

Sedan finns två lägen:

- **Video** eller **Ljud** spelar filen, med raden som sägs under bilden.
- **Boken** är hela avskriften, uppdelad i stycken, så den går att läsa efteråt.

Avlyssningen kräver tillägget `hearing` (faster-whisper). `scripts\start.ps1` tar med det.

### Inställningar

Knappen **Inställningar** sitter uppe till vänster och kan stå öppen medan du läser.

- Språket: Auto, English eller Svenska.
- Bilden bakom katalogen, och om en pdf ska öppnas som filen eller som bok. Läsesalens egna bokhyllor används om du inte väljer en bild.
- Modell för att förstå texten: Ollama på den här datorn, eller en egen adress. Molnvalen ber om en nyckel. Nyckeln sparas i bibliotekets mapp, inte i den här mappen.
- Berättarröst, vilka röster som får användas, och vilken röst varje roll i den öppna boken får.
- **Skriv om texten** är av tills du sparar den påslagen.
- Reservröster, Soniox och en egen röst.

Ollama, om du vill använda den, ska köra på `http://127.0.0.1:11434`. Adressen får inte peka någon annanstans. Utan Ollama delar programmet kapitel och meningar själv.

### Ingen server mot nätet

Appen öppnar ingen port mot ditt nätverk. Varken telefonen eller en annan dator kan nå dina böcker.

## Röster

Svenska böcker använder de här Piper-rösterna. Nst följer med, de andra två hämtar du:

| Röst | Roll | Licens enligt modellkortet |
| --- | --- | --- |
| Nst | Berättaren | CC0, tränad av KBLab |
| Lisa | Nästa roll | Overifierad. Modellkortet anger ingen licens |
| Alma | Rollen efter det | CC BY 4.0, Daniel Nylander, tränad på NST:s svenska taldata |

Engelska, och reserven när en svensk röst saknas: Lessac (en-US), Ryan (en-US), Alba (en-GB). Ryan får inte användas kommersiellt.

**Nst och Alba följer med appen** ([källor](voices/README.md)). De andra rösterna hämtas från Hugging Face när du trycker **Hämta reservröster** i inställningarna. Källor och villkor för varje röst står i [THIRD-PARTY.md](THIRD-PARTY.md). Läs den innan du sprider något som är inspelat med dem.

Hämta dem igen med:

```powershell
.\.venv\Scripts\python -m skald.cli download-voices
```

Windows egna röster, till exempel David och Zira, finns kvar i listan utan hämtning.

Soniox är valfritt. Lägg nyckeln i inställningarna, eller i miljövariabeln `SONIOX_API_KEY`. Den skrivs till hemmet som `soniox.key` och ska inte läggas i git.

### Hämta och ladda ner röster

- [Lyssna på Piper-röster](https://rhasspy.github.io/piper-samples/)
- [Piper-röstfiler](https://huggingface.co/rhasspy/piper-voices). Appen har sex röster: två följer med, fyra till hämtas med **Hämta reservröster** i inställningarna. Andra filer från sidan syns inte i appen.
- [Lägg till röster i Windows](https://support.microsoft.com/en-us/accessibility/windows/narrator/appendix-a-supported-languages-and-voices). Appen visar de röster Windows erbjuder till skrivbordsprogram.
- [Soniox](https://soniox.com), en valfri betaltjänst

Samma länkar finns i appen, under **Inställningar**, **Fler röster**.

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
desktop/electron/   fönstret och bryggan till Python
desktop/renderer/   det som syns: index.html, i18n.js, app.js, mormor.js, styles.css, room.svg
desktop/dev/        förhandsvisning och klicktest utan Electron, och draw_art.py som ritar bilderna
src/skald/          läsningen, biblioteket, rösterna, och i18n.py med motorns texter
tests/              tester
scripts/            start.ps1
```

`npm start` i `desktop` startar fönstret. Det använder `.venv\Scripts\python.exe` om den finns, annars `py -3`. På Mac och Linux används `.venv/bin/python`, annars `python3`.

Fönstrets texter står i `desktop/renderer/i18n.js`, med en katalog för engelska och en för svenska. Det mormor säger står i `desktop/renderer/mormor.js`. Motorns meddelanden står i `src/skald/i18n.py`. Svenska är reserven om en nyckel skulle saknas på engelska.

## Tester

```powershell
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest
```

Testerna använder en tillfällig mapp. De rör inte ditt bibliotek. Tester som beror på språket körs en gång på svenska och en gång på engelska.

### Titta på fönstret utan Electron

`desktop\dev` har en påhittad motor (`mock-api.js`) med några exempelböcker på båda språken, så att det som syns går att öppna i en vanlig webbläsare:

```powershell
.\.venv\Scripts\python desktop\dev\preview.py
```

Öppna sedan `http://127.0.0.1:8765/`. Lägg till `?lang=sv` eller `?lang=en` för att välja språk, och `?scenario=empty`, `?scenario=offline` eller `?scenario=errors` för tomt bibliotek, en motor som inte svarar, eller fel på varje åtgärd. Sätt ihop dem med `&`, som i `?lang=sv&scenario=empty`.

Klicktestet går igenom språkvalet, hyllan, läsvyn, mormor och lånekortet, pdf, teman, inställningar, liten läsare, telefonvyn och felmeddelanden i en huvudlös Chromium, en gång på engelska och en gång på svenska. Det tar skärmbilder, kontrollerar att ingen text klipps vid 1440, 1024, 720 och 390 bildpunkter i varje papper, och letar fel i konsolen:

```powershell
.\.venv\Scripts\python -m pip install playwright
.\.venv\Scripts\python -m playwright install chromium
.\.venv\Scripts\python desktop\dev\ui_check.py
```

Bilderna hamnar i `desktop\dev\shots\en` och `desktop\dev\shots\sv`. `--lang sv` kör bara ett språk. Det här provar inte Electron eller riktiga röster.

`node desktop\dev\main_check.js` provar bryggan mellan fönstret och Python med en påhittad Electron-modul och ett tillfälligt bibliotek, också bytet av språk.

`python desktop\dev\draw_art.py` ritar om bokhyllorna bakom katalogen (`room.svg`) och ikonerna från `desktop\dev\art\mormor.svg`. Det behövs bara om du ändrar figuren. Skriptet vill ha Pillow, och antingen `rsvg-convert` eller Playwright.

## MCP, om en annan app ska fråga Mormors Läsesal

Det behövs inte för att läsa. Installera bara om en MCP-klient ska kunna lista böcker och förbereda ett kapitel:

```powershell
.\.venv\Scripts\python -m pip install -e ".[mcp]"
```

Exemplet ligger i `cursor-mcp.fragment.json`. Byt ut sökvägarna mot mappen du klonade. Lägg inte in nycklar där.

Verktygen är `skald_status`, `skald_list_books`, `skald_import_text`, `skald_import_file`, `skald_analyze`, `skald_get_book`, `skald_prepare_chapter`, `skald_set_voice`, `skald_list_voices`, `skald_download_voices` och `skald_speak_segment`. Beskrivningarna och felmeddelandena följer språket i inställningarna.

`skald_speak_segment` läser högst 500 tecken.

## När något strular

- **Python hittades inte.** Installera Python 3.11+ och öppna ett nytt PowerShell-fönster så att `py -3` fungerar.
- **npm hittades inte.** Installera Node.js och öppna PowerShell igen.
- **Hyllan säger att läsmotorn inte startade.** Python hittades inte, eller så saknas paketen. Kör `scripts\start.ps1` igen.
- **Fönstret är tyst.** Välj en röst i inställningarna. Kör `download-voices` om Piper-listan är tom. Volymen till höger ska inte stå på noll.
- **En film säger att avlyssningen saknas.** Kör `pip install -e ".[hearing]"` i `.venv`.
- **Pdf:en har ingen sidbild.** Öppna boken igen. Sidorna ritas fem i taget. Äldre böcker som lades in innan originalfilen sparades behöver släppas in en gång till.
- **Appen är på fel språk.** Öppna Inställningar (Settings) och välj under Språk (Language).
- **GPU cache Access is denied** vid en andra start är ofarligt. Fönstret går ändå igång.

## Vad som inte följer med

Nycklar, böcker och röstfiler hör hemma i `.skald`, inte i den här klonen. Lämna dem där.

## Licens

Mormors Läsesal är fri programvara under [MIT-licensen](LICENSE). Piper, som läser med rösterna, är ett separat program under GPL-3.0 som du hämtar. Rösterna har egna licenser.

Programmet kommer utan garanti.

Paketen programmet bygger på, rösterna, och figuren Mormor har egna licenser och upphov. Mormor är en omfärgad bearbetning av maskoten Messy (MIT). Allt står i [THIRD-PARTY.md](THIRD-PARTY.md).
