"""Språk. Svenska och engelska för det motorn säger till den som läser.

Språket väljs i den här ordningen:
  1. ett språk som gäller just det här anropet (fönstret och telefonen skickar med sitt),
  2. miljövariabeln SKALD_LANG (en eller sv),
  3. "lang" i settings.json (auto, en eller sv),
  4. systemets språk: svenska om det börjar med sv, annars engelska.

Svenska är reserven när en nyckel saknas på engelska. Röstnamn och id översätts aldrig.
"""

from __future__ import annotations

import json
import locale
import os
from contextlib import contextmanager
from contextvars import ContextVar

LANGS = ("en", "sv")
CHOICES = ("auto", "en", "sv")
DEFAULT = "en"
FALLBACK = "sv"

_request: ContextVar[str] = ContextVar("skald_lang", default="")


def normalize(value) -> str:
    """en eller sv ur vad som helst som liknar en språkkod. Tomt om det inte går."""
    code = str(value or "").strip().lower().replace("_", "-")
    if not code or code == "auto":
        return ""
    if code.startswith("sv"):
        return "sv"
    if code.startswith("en"):
        return "en"
    return ""


def choice(value) -> str:
    """Det som får stå i settings.json: auto, en eller sv."""
    code = str(value or "").strip().lower()
    return code if code in CHOICES else "auto"


def system_lang() -> str:
    """Svenska för ett svenskt system, annars engelska."""
    hint = os.environ.get("SKALD_LOCALE", "")
    if not hint:
        for name in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
            hint = os.environ.get(name, "")
            if hint:
                break
    if not hint and os.name == "nt":
        try:
            import ctypes

            hint = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        except Exception:
            hint = ""
    if not hint:
        try:
            hint = locale.getlocale()[0] or ""
        except (ValueError, TypeError):
            hint = ""
    low = hint.strip().lower()
    return "sv" if low.startswith("sv") or low.startswith("swedish") else DEFAULT


def _saved() -> str:
    from skald.paths import settings_path

    try:
        data = json.loads(settings_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ""
    return normalize(data.get("lang")) if isinstance(data, dict) else ""


def current() -> str:
    return (
        normalize(_request.get())
        or normalize(os.environ.get("SKALD_LANG"))
        or _saved()
        or system_lang()
    )


@contextmanager
def use(lang):
    """Ett språk för ett anrop, till exempel det telefonen bad om."""
    token = _request.set(normalize(lang))
    try:
        yield
    finally:
        _request.reset(token)


def set_request(lang) -> None:
    """Språket för resten av den här tråden. Uppläsaren sätter det för varje jobb."""
    _request.set(normalize(lang))


def from_header(value) -> str:
    """Första språket i en Accept-Language-rad som appen kan."""
    for part in str(value or "").split(","):
        found = normalize(part.split(";")[0])
        if found:
            return found
    return ""


def t(key: str, lang: str | None = None, **values) -> str:
    code = normalize(lang) or current()
    text = _CATALOG.get(code, {}).get(key)
    if text is None:
        text = _CATALOG[FALLBACK].get(key, key)
    if values:
        try:
            return text.format(**values)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def keys() -> list[str]:
    return sorted(_CATALOG[FALLBACK])


_SV_DIFFICULTY = {"Lätt": "easy", "Medel": "medium", "Krävande": "demanding", "Svår": "hard"}


def difficulty_label(stored: str, lang: str | None = None) -> str:
    """Svårighetsgraden sparas på svenska i biblioteket. Här blir den det språk som visas."""
    key = _SV_DIFFICULTY.get(str(stored or "").strip())
    return t(f"difficulty.{key}", lang) if key else str(stored or "")


_SV = {
    "cli.goal_json": "Målet måste vara JSON.",
    "cli.text_json": "Texten måste skickas som JSON.",
    "cli.voice_choice_json": "Röstvalet måste vara JSON.",
    "cli.key_json": "Nyckeln måste skickas som JSON.",
    "cli.note_json": "Lappen måste skickas som JSON.",
    "cli.mark_json": "Markeringen måste skickas som JSON.",
    "cli.question_json": "Frågan måste skickas som JSON.",
    "cli.image_json": "Bilden måste skickas som JSON.",
    "cli.voice_json": "Rösten måste skickas som JSON.",
    "cli.settings_json": "Inställningarna måste vara JSON.",
    "cli.bad_line": "Ogiltig rad.",
    "clone.rights": "Kryssa i att du har rätt att använda rösten.",
    "clone.no_link": "Lägg in en fil från datorn. En länk klonas inte.",
    "clone.name": "Ge rösten ett kort namn.",
    "file.missing": "Filen finns inte.",
    "clone.formats": "Använd wav, mp3, m4a, flac, ogg, mp4, mov, webm eller mkv.",
    "file.too_big": "Filen är för stor.",
    "clone.ffmpeg": "Den filen behöver ffmpeg. En wav-fil går utan det.",
    "clone.unreadable": "Ljudet gick inte att läsa ur filen.",
    "clone.empty": "Klippets ljud blev tomt.",
    "clone.no_key": "Soniox-nyckeln saknas. Spara den under Fler röster i inställningarna.",
    "clone.clip_too_big": "Klippet är för stort. Högst 35 MB.",
    "clone.rejected": "Soniox tog inte emot rösten.",
    "soniox.unreachable": "Soniox gick inte att nå.",
    "clone.no_id": "Soniox gav inget röst-id.",
    "doc.pdf_needs_pypdf": "PDF behöver pypdf i Skalds miljö.",
    "doc.pdf_open": "PDF:en gick inte att öppna.",
    "doc.pdf_locked": "PDF:en är låst.",
    "doc.pdf_no_text": "PDF:en hade ingen text. En skannad bok behöver ett textlager.",
    "doc.word_open": "Word-filen gick inte att öppna.",
    "doc.word_read": "Word-filen gick inte att läsa.",
    "doc.word_no_text": "Word-filen hade ingen läsbar text.",
    "doc.epub_no_toc": "EPUB-filen saknar innehållsförteckning.",
    "doc.epub_read": "EPUB-filen gick inte att läsa.",
    "doc.epub_open": "EPUB-filen gick inte att öppna.",
    "doc.epub_no_text": "EPUB-filen hade ingen läsbar text.",
    "book.missing": "Boken finns inte.",
    "section.pick": "Välj ett avsnitt.",
    "image.missing": "Bilden finns inte.",
    "image.too_big": "Bilden är för stor att titta på.",
    "glance.kinds": "Välj enklare, metafor, ta reda på, eller ställ en fråga.",
    "glance.ask_what": "Säg vad du vill fråga.",
    "glance.title.explain": "Bilden",
    "glance.title.simpler": "Enklare",
    "glance.title.metaphor": "En bild att tänka med",
    "glance.title.research": "Det här avsnittet",
    "glance.title.question": "Frågan",
    "glance.this_section": "det här avsnittet",
    "glance.fallback.explain": "Här finns en bild. Jag stannar så du hinner se den. Modellen såg den inte, så jag beskriver den inte.",
    "hear.missing": "Avlyssningen saknas. Samma motor som Clip Farm, faster-whisper, behöver ligga i Skalds Python.",
    "hear.no_command": "Jag hörde inte kommandot.",
    "hear.file_failed": "Filen gick inte att lyssna av. En wav eller mp4 med ljud brukar gå.",
    "hear.no_voice": "Jag hörde ingen röst i filen.",
    "book.bad_id": "Ogiltigt bok-id.",
    "lib.text_file_missing": "Textfilen saknas.",
    "lib.split_failed": "Texten gick inte att dela.",
    "lib.too_short": "Texten är för kort.",
    "lib.too_long": "Texten är för lång för den här versionen.",
    "lib.untitled": "Namnlös text",
    "lib.formats": "Skald läser pdf, epub, docx, txt, md, html, och film eller ljud.",
    "chapter.pick": "Välj ett kapitel.",
    "voice.bad_name": "Röstnamnet kan inte användas.",
    "lib.no_role": "Rollen finns inte i den här boken.",
    "chapter.missing": "Kapitlet finns inte.",
    "mark.select_first": "Markera en bit text först.",
    "mark.note_missing": "Lappen finns inte.",
    "mark.kinds": "Välj note, markering eller AI.",
    "mark.tasks": "Välj fråga, sök, förenkling eller tabell.",
    "mark.title.highlight": "Markering",
    "mark.title.rewrite": "Omskrivning",
    "mark.title.search": "Från nätet",
    "mark.title.table": "Tabell",
    "mcp.no_text": "Ingen text att läsa.",
    "mcp.too_long": "Repliken är för lång här. Spela kapitlet i Skald-appen.",
    "mcp.voice_failed": "Rösten kunde inte läsa repliken.",
    "mind.wrong_key": "Den nyckeln hör inte till förståelsen.",
    "mind.bad_key": "Nyckeln ser ogiltig ut.",
    "phone.no_page": "Sidan finns inte.",
    "phone.file_missing": "Filen saknas i appen.",
    "phone.no_length": "Längden på texten saknas.",
    "phone.too_big": "Texten är för stor.",
    "phone.text_json": "Texten måste vara JSON.",
    "phone.on_computer": "Det görs på datorn.",
    "phone.need_code": "Skanna QR-koden på datorn igen för att öppna läsesalen.",
    "piper.not_piper": "Det är ingen Piper-röst.",
    "piper.unknown_voice": "Den rösten finns inte bland Skalds svenska berättarröster.",
    "piper.too_big": "Röstfilen är för stor.",
    "piper.empty": "Röstfilen kom tom tillbaka.",
    "piper.bad_config": "Röstens inställningsfil var inte JSON.",
    "piper.missing": "Piper saknas. Starta appen med start.ps1, eller kör: py -3 -m venv .piper och sedan .piper\\Scripts\\pip install \"piper-tts[http]\"",
    "piper.no_audio": "Piper gav ingen ljudfil.",
    "piper.windows_audio": "Piper spelas upp med Windows ljud just nu.",
    "piper.license_card": "se modellkort",
    "say.bad_job": "Ogiltig uppläsning.",
    "say.bad_numbers": "Tempo eller styrka är ogiltig.",
    "speaker.cancelled": "Avbruten.",
    "speaker.failed": "Rösten kunde inte läsa meningen.",
    "tts.timeout": "Rösten tog för lång tid.",
    "tts.sapi_silent": "Windows-rösten svarade inte.",
    "tts.piper_play": "Piper kunde inte spela.",
    "tts.soniox_play": "Soniox kunde inte spela.",
    "tts.sapi_no_audio": "Windows-rösten gav inget ljud.",
    "tts.format_mismatch": "Röstdelarna har inte samma format.",
    "tts.empty": "Meningen är tom.",
    "set.ollama_http": "Ollama-adressen måste börja med http://",
    "set.ollama_local": "Skald pratar bara med Ollama på den här datorn.",
    "set.bad_model": "Modellnamnet ser ogiltigt ut.",
    "set.pick_mind": "Välj Ollama, Grok, Flash eller en egen modell.",
    "set.base_http": "Adressen måste börja med http:// eller https://",
    "set.base_https": "En egen adress på nätet måste vara https.",
    "set.not_object": "Inställningarna måste vara ett objekt.",
    "soniox.bad_key": "Soniox-nyckeln ser ogiltig ut.",
    "soniox.not_soniox": "Det är ingen Soniox-röst.",
    "soniox.bad_voice": "Soniox-rösten kan inte användas.",
    "soniox.env_missing": "SONIOX_API_KEY saknas.",
    "soniox.rejected": "Soniox avvisade anropet.",
    "soniox.no_list": "Soniox svarade inte med en röstlista.",
    "soniox.no_voices": "Soniox hade inga röster.",
    "soniox.no_audio": "Soniox gav inget ljud.",
    "split.chapter": "Kapitel",
    "split.intro": "Inledning",
    "split.whole": "Hela texten",
    "cli.unknown_command": "Okänt kommando: {command}",
    "glance.fallback.metaphor": "Tänk dig en stig du redan gått. {bit} är nästa steg på den.",
    "glance.fallback.research": "I avsnittet står det här: {bit}",
    "glance.fallback.asked": "Du frågade: {asked}. Det som står är: {bit}",
    "glance.fallback.plain": "Det som står är: {bit}",
    "lib.about_no_model": "Ollama svarade inte, så Skald delade texten själv i {chapters} kapitel och lyssnade efter vem som talar. Analysera igen när modellen är igång om du vill ha en bild av handlingen.",
    "lib.about_plain": "Skald delade texten i {chapters} kapitel och lyssnade efter repliker. Slå på Ollama i inställningarna om du vill att en modell ska säga vad texten handlar om.",
    "phone.failed": "Datorn kunde inte göra det. {detail}",
    "phone.port_busy": "Telefonporten är upptagen. {detail}",
    "piper.fetch_failed": "Kunde inte hämta rösten. {detail}",
    "piper.unknown_ids": "Okänd röst: {names}",
    "piper.read_failed": "Piper kunde inte läsa meningen. {detail}",
    "split.part": "Del {index}",
    "mcp.install": "Installera Skalds MCP med: pip install -e \".[mcp]\"",
    "app.name": "Mormors Läsesal",
    "app.short_name": "Läsesalen",
    "figure.name": "Mormor",
    "voice.tag.sv_narrator": "svensk berättare",
    "voice.tag.sv": "svenska",
    "voice.tag.en_backup": "engelsk reserv",
    "voice.tag.en": "engelska",
    "voice.tag.own": "egen",
    "emotion.calm": "lugnt",
    "emotion.tense": "spänt",
    "emotion.whisper": "viskning",
    "emotion.joy": "glädje",
    "emotion.grief": "sorg",
    "emotion.anger": "ilska",
    "emotion.fear": "rädsla",
    "emotion.wonder": "undran",
    "difficulty.easy": "Lätt",
    "difficulty.medium": "Medel",
    "difficulty.demanding": "Krävande",
    "difficulty.hard": "Svår",
    "mark.title.note": "Lapp",
    "ai.answer_in": "Svara på svenska.",
    "mcp.instructions": "Skald är motorn i Mormors Läsesal, en lokal högläsare. Den läser text som redan finns på den här datorn, delar upp kapitel, avgör vad texten handlar om och ger varje talare en egen röst. Hela kapitel spelas i appen. Här förbereder du och kan läsa en kort replik. Skicka inte texten någon annanstans. Publicera inte.",
    "mcp.tool.status": "Var böckerna ligger, om Ollama svarar, och att appen är Skald.",
    "mcp.tool.list_voices": "Röster som kan läsa upp text på den här datorn.",
    "mcp.tool.list_books": "Böcker som redan lagts in i Skald.",
    "mcp.tool.import_text": "Lägg in text, dela kapitel och ta reda på vad den handlar om.",
    "mcp.tool.import_file": "Läs en lokal fil (pdf, epub, docx, txt, md, html) in i Skald.",
    "mcp.tool.analyze": "Analysera boken igen: handling, kapitel, roller och känsla.",
    "mcp.tool.get_book": "Hämta handling, kapitel och roller för en bok.",
    "mcp.tool.set_voice": "Välj vilken installerad röst en roll ska ha.",
    "mcp.tool.prepare": "Gör replikerna för ett kapitel: talare, känsla, röst, tempo. Läser inte upp.",
    "mcp.tool.download": "Hämta Piper-rösterna till den här datorn.",
    "mcp.tool.speak": "Läs upp en kort replik. Piper-röst om voice_name börjar med piper:, annars Windows-röst. Högst 500 tecken.",
}

_EN = {
    "cli.goal_json": "The goal has to be JSON.",
    "cli.text_json": "The text has to be sent as JSON.",
    "cli.voice_choice_json": "The voice choice has to be JSON.",
    "cli.key_json": "The key has to be sent as JSON.",
    "cli.note_json": "The note has to be sent as JSON.",
    "cli.mark_json": "The highlight has to be sent as JSON.",
    "cli.question_json": "The question has to be sent as JSON.",
    "cli.image_json": "The picture has to be sent as JSON.",
    "cli.voice_json": "The voice has to be sent as JSON.",
    "cli.settings_json": "The settings have to be JSON.",
    "cli.bad_line": "Invalid line.",
    "clone.rights": "Tick the box to say you have the right to use this voice.",
    "clone.no_link": "Add a file from this computer. A link is not cloned.",
    "clone.name": "Give the voice a short name.",
    "file.missing": "That file does not exist.",
    "clone.formats": "Use wav, mp3, m4a, flac, ogg, mp4, mov, webm or mkv.",
    "file.too_big": "That file is too large.",
    "clone.ffmpeg": "That file needs ffmpeg. A wav file works without it.",
    "clone.unreadable": "The sound could not be read from the file.",
    "clone.empty": "The clip came out silent.",
    "clone.no_key": "The Soniox key is missing. Save it under More voices in Settings.",
    "clone.clip_too_big": "The clip is too large. 35 MB at most.",
    "clone.rejected": "Soniox did not accept the voice.",
    "soniox.unreachable": "Soniox could not be reached.",
    "clone.no_id": "Soniox gave no voice id.",
    "doc.pdf_needs_pypdf": "PDF needs pypdf in Skald's Python environment.",
    "doc.pdf_open": "The PDF could not be opened.",
    "doc.pdf_locked": "The PDF is locked.",
    "doc.pdf_no_text": "The PDF had no text. A scanned book needs a text layer.",
    "doc.word_open": "The Word file could not be opened.",
    "doc.word_read": "The Word file could not be read.",
    "doc.word_no_text": "The Word file had no readable text.",
    "doc.epub_no_toc": "The EPUB file has no table of contents.",
    "doc.epub_read": "The EPUB file could not be read.",
    "doc.epub_open": "The EPUB file could not be opened.",
    "doc.epub_no_text": "The EPUB file had no readable text.",
    "book.missing": "That book does not exist.",
    "section.pick": "Choose a section.",
    "image.missing": "That picture does not exist.",
    "image.too_big": "The picture is too large to look at.",
    "glance.kinds": "Choose simpler, metaphor, find out, or ask a question.",
    "glance.ask_what": "Say what you would like to ask.",
    "glance.title.explain": "The picture",
    "glance.title.simpler": "Simpler",
    "glance.title.metaphor": "A picture to think with",
    "glance.title.research": "This section",
    "glance.title.question": "The question",
    "glance.this_section": "this section",
    "glance.fallback.explain": "There is a picture here. I will stop so you have time to look. The model did not see it, so I will not describe it.",
    "hear.missing": "Listening is not installed. faster-whisper, the same engine Clip Farm uses, has to be in Skald's Python.",
    "hear.no_command": "I did not catch the command.",
    "hear.file_failed": "The file could not be listened to. A wav or an mp4 with sound usually works.",
    "hear.no_voice": "I heard no voice in the file.",
    "book.bad_id": "Invalid book id.",
    "lib.text_file_missing": "The text file is missing.",
    "lib.split_failed": "The text could not be divided.",
    "lib.too_short": "The text is too short.",
    "lib.too_long": "The text is too long for this version.",
    "lib.untitled": "Untitled text",
    "lib.formats": "Skald reads pdf, epub, docx, txt, md, html, and film or sound.",
    "chapter.pick": "Choose a chapter.",
    "voice.bad_name": "That voice name cannot be used.",
    "lib.no_role": "That character is not in this book.",
    "chapter.missing": "That chapter does not exist.",
    "mark.select_first": "Select a piece of text first.",
    "mark.note_missing": "That note does not exist.",
    "mark.kinds": "Choose note, highlight or AI.",
    "mark.tasks": "Choose question, search, simplify or table.",
    "mark.title.highlight": "Highlight",
    "mark.title.rewrite": "Rewrite",
    "mark.title.search": "From the web",
    "mark.title.table": "Table",
    "mcp.no_text": "No text to read.",
    "mcp.too_long": "The line is too long for this tool. Play the chapter in the app.",
    "mcp.voice_failed": "The voice could not read the line.",
    "mind.wrong_key": "That key does not belong to a model here.",
    "mind.bad_key": "The key does not look valid.",
    "phone.no_page": "That page does not exist.",
    "phone.file_missing": "The file is missing from the app.",
    "phone.no_length": "The length of the text is missing.",
    "phone.too_big": "The text is too large.",
    "phone.text_json": "The text has to be JSON.",
    "phone.on_computer": "That is done on the computer.",
    "phone.need_code": "Scan the QR code on the computer again to open the reading room.",
    "piper.not_piper": "That is not a Piper voice.",
    "piper.unknown_voice": "That voice is not among Skald's narrator voices.",
    "piper.too_big": "The voice file is too large.",
    "piper.empty": "The voice file came back empty.",
    "piper.bad_config": "The voice's settings file was not JSON.",
    "piper.missing": "Piper is missing. Start the app with start.ps1, or run: py -3 -m venv .piper and then .piper\\Scripts\\pip install \"piper-tts[http]\"",
    "piper.no_audio": "Piper gave no sound file.",
    "piper.windows_audio": "Piper is played with Windows sound for now.",
    "piper.license_card": "see model card",
    "say.bad_job": "Invalid reading job.",
    "say.bad_numbers": "The tempo or volume is invalid.",
    "speaker.cancelled": "Cancelled.",
    "speaker.failed": "The voice could not read the sentence.",
    "tts.timeout": "The voice took too long.",
    "tts.sapi_silent": "The Windows voice did not answer.",
    "tts.piper_play": "Piper could not play.",
    "tts.soniox_play": "Soniox could not play.",
    "tts.sapi_no_audio": "The Windows voice gave no sound.",
    "tts.format_mismatch": "The voice clips are not in the same format.",
    "tts.empty": "The sentence is empty.",
    "set.ollama_http": "The Ollama address has to start with http://",
    "set.ollama_local": "Skald only talks to Ollama on this computer.",
    "set.bad_model": "The model name does not look valid.",
    "set.pick_mind": "Choose Ollama, Grok, Flash or a model of your own.",
    "set.base_http": "The address has to start with http:// or https://",
    "set.base_https": "An address on the internet has to be https.",
    "set.not_object": "The settings have to be an object.",
    "soniox.bad_key": "The Soniox key does not look valid.",
    "soniox.not_soniox": "That is not a Soniox voice.",
    "soniox.bad_voice": "That Soniox voice cannot be used.",
    "soniox.env_missing": "SONIOX_API_KEY is missing.",
    "soniox.rejected": "Soniox turned the request down.",
    "soniox.no_list": "Soniox did not answer with a list of voices.",
    "soniox.no_voices": "Soniox had no voices.",
    "soniox.no_audio": "Soniox gave no sound.",
    "split.chapter": "Chapter",
    "split.intro": "Introduction",
    "split.whole": "The whole text",
    "cli.unknown_command": "Unknown command: {command}",
    "glance.fallback.metaphor": "Picture a path you have already walked. {bit} is the next step along it.",
    "glance.fallback.research": "This is what the section says: {bit}",
    "glance.fallback.asked": "You asked: {asked}. What it says is: {bit}",
    "glance.fallback.plain": "What it says is: {bit}",
    "lib.about_no_model": "Ollama did not answer, so Skald divided the text into {chapters} chapters by itself and listened for who is speaking. Analyze again once the model is running if you would like a picture of the story.",
    "lib.about_plain": "Skald divided the text into {chapters} chapters and listened for dialogue. Turn on Ollama in Settings if you would like a model to say what the text is about.",
    "phone.failed": "The computer could not do that. {detail}",
    "phone.port_busy": "The phone port is busy. {detail}",
    "piper.fetch_failed": "Could not fetch the voice. {detail}",
    "piper.unknown_ids": "Unknown voice: {names}",
    "piper.read_failed": "Piper could not read the sentence. {detail}",
    "split.part": "Part {index}",
    "mcp.install": "Install Skald's MCP with: pip install -e \".[mcp]\"",
    "app.name": "Grandma's Reading Room",
    "app.short_name": "Reading Room",
    "figure.name": "Grandma",
    "voice.tag.sv_narrator": "Swedish narrator",
    "voice.tag.sv": "Swedish",
    "voice.tag.en_backup": "English backup",
    "voice.tag.en": "English",
    "voice.tag.own": "own",
    "emotion.calm": "calm",
    "emotion.tense": "tense",
    "emotion.whisper": "whisper",
    "emotion.joy": "joy",
    "emotion.grief": "grief",
    "emotion.anger": "anger",
    "emotion.fear": "fear",
    "emotion.wonder": "wonder",
    "difficulty.easy": "Easy",
    "difficulty.medium": "Medium",
    "difficulty.demanding": "Demanding",
    "difficulty.hard": "Hard",
    "mark.title.note": "Note",
    "ai.answer_in": "Answer in English.",
    "mcp.instructions": "Skald is the engine in Grandma's Reading Room, a local read-aloud app. It reads text that is already on this computer, divides it into chapters, works out what the text is about and gives every speaker a voice. Whole chapters are played in the app. Here you prepare, and can read one short line aloud. Do not send the text anywhere else. Do not publish it.",
    "mcp.tool.status": "Where the books are kept, whether Ollama answers, and that the app is Skald.",
    "mcp.tool.list_voices": "Voices that can read text aloud on this computer.",
    "mcp.tool.list_books": "Books already added to Skald.",
    "mcp.tool.import_text": "Add text, divide it into chapters and work out what it is about.",
    "mcp.tool.import_file": "Read a local file (pdf, epub, docx, txt, md, html) into Skald.",
    "mcp.tool.analyze": "Analyze the book again: story, chapters, characters and mood.",
    "mcp.tool.get_book": "Get the story, chapters and characters of a book.",
    "mcp.tool.set_voice": "Choose which installed voice a character should have.",
    "mcp.tool.prepare": "Prepare the lines of a chapter: speaker, mood, voice, tempo. Does not read aloud.",
    "mcp.tool.download": "Download the Piper voices to this computer.",
    "mcp.tool.speak": "Read one short line aloud. A Piper voice if voice_name starts with piper:, otherwise a Windows voice. 500 characters at most.",
}


_CATALOG = {"sv": _SV, "en": _EN}
