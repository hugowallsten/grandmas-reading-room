/*
 * Påhittat window.skald för att köra renderern utan Electron och utan Python.
 * Samma yta som electron/preload.js. Allt här är fiktiv data, inget sparas på disk.
 *
 * Laddas före app.js av dev/preview.py. Välj läge med ?scenario= i adressen:
 *   (inget)   fem böcker: text, engelska, pdf, ljud och en läst bok
 *   empty     tomt bibliotek
 *   offline   motorn svarar inte (status misslyckas)
 *   errors    böckerna finns men varje åtgärd misslyckas
 *
 * Språket följer renderern (i18n.js): ?lang=en eller ?lang=sv i adressen, annars valet i inställningarna,
 * annars webbläsarens språk. Böckerna, rollerna och felen finns på båda språken, med samma id:n.
 */
(function installMock() {
  const params = new URLSearchParams(location.search);
  const scenario = params.get("scenario") || "";
  const lang = () => (window.I18n ? window.I18n.lang() : (params.get("lang") === "sv" ? "sv" : "en"));
  /* Böckerna får språket som visas när sidan laddas. Felen följer språket även om det byts efteråt. */
  const sv = lang() === "sv";
  const pick = (swedish, english) => (lang() === "sv" ? swedish : english);
  const calls = [];
  const later = (value, ms = 15) => new Promise((resolve) => setTimeout(() => resolve(structuredClone(value)), ms));
  const fail = (error) => later({ ok: false, error });

  const VOICES = [
    { name: "piper:sv_SE-nst-medium", label: "Nst", culture: "sv-SE", engine: "piper", downloaded: true },
    { name: "piper:sv_SE-lisa-medium", label: "Lisa", culture: "sv-SE", engine: "piper", downloaded: true },
    { name: "piper:sv_SE-alma-medium", label: "Alma", culture: "sv-SE", engine: "piper", downloaded: false },
    { name: "piper:en_US-lessac-medium", label: "Lessac", culture: "en-US", engine: "piper", downloaded: true },
    { name: "sapi:David", label: "Microsoft David", culture: "en-US", engine: "sapi", downloaded: true },
  ];

  const settings = {
    use_ai: false,
    ollama_base: "http://127.0.0.1:11434",
    ollama_model: "",
    mind: "ollama",
    mind_model: "",
    mind_base: "",
    mind_key: false,
    narrator_voice: "",
    voice_pool: [],
    improvise: true,
    rewrite: false,
    talk: false,
    lang: "auto",
  };

  const NARRATOR = "Berättare";
  const BRYGGAN = sv ? [
    ["Kapitel 1", [
      [NARRATOR, "calm", "Natten låg tät över bryggan."],
      [NARRATOR, "calm", "Elsa stannade där lyktan hade slocknat."],
      ["Elsa", "whisper", "«Hör du vågorna?» viskade Elsa."],
      ["Aron", "calm", "«Jag hör bara att någon väntar», sa Aron."],
      [NARRATOR, "calm", "Vattnet slog mot pålarna, långsamt, som om det räknade."],
      [NARRATOR, "calm", "Längst ut låg en eka förtöjd med ett rep som ingen av dem kände igen."],
      ["Elsa", "fear", "«Den låg inte här i går», sa Elsa."],
      ["Aron", "calm", "«Nej. Men någon har öst den.»"],
    ]],
    ["Kapitel 2", [
      [NARRATOR, "calm", "De gick inte hem."],
      [NARRATOR, "calm", "Vinden tog i dörren och Aron skrattade till, kort och osäkert."],
      ["Elsa", "tense", "«Stanna», bad Elsa."],
      ["Elsa", "tense", "«Bara tills ljuset kommer tillbaka.»"],
    ]],
  ] : [
    ["Chapter 1", [
      [NARRATOR, "calm", "Night lay thick over the jetty."],
      [NARRATOR, "calm", "Elsa stopped where the lantern had gone out."],
      ["Elsa", "whisper", "“Can you hear the waves?” whispered Elsa."],
      ["Aron", "calm", "“All I can hear is that someone is waiting,” said Aron."],
      [NARRATOR, "calm", "The water knocked against the piles, slowly, as if it were counting."],
      [NARRATOR, "calm", "At the far end lay a rowing boat, tied up with a rope neither of them knew."],
      ["Elsa", "fear", "“It wasn't here yesterday,” said Elsa."],
      ["Aron", "calm", "“No. But somebody has bailed it out.”"],
    ]],
    ["Chapter 2", [
      [NARRATOR, "calm", "They did not go home."],
      [NARRATOR, "calm", "The wind caught the door and Aron laughed, short and unsure."],
      ["Elsa", "tense", "“Stay,” begged Elsa."],
      ["Elsa", "tense", "“Just until the light comes back.”"],
    ]],
  ];

  function longChapter(title, count) {
    const lines = sv ? [
      "Det hade regnat hela veckan och stigen ner mot sjön var mjuk som bröd.",
      "Hon bar lyktan lågt, så att skenet föll på rötterna och inte i ögonen.",
      "Ingen i byn talade om huset på udden, men alla visste vilka fönster som lyste om natten.",
      "«Vi går runt», sa han. «Det är längre, men vi slipper bron.»",
      "Hon svarade inte. Hon räknade stegen, som hon alltid gjorde när hon var rädd.",
      "Bortom alarna hördes årtag, jämna och utan brådska.",
    ] : [
      "It had rained all week, and the path down to the lake was as soft as bread.",
      "She carried the lantern low, so the light fell on the roots and not in her eyes.",
      "Nobody in the village spoke of the house on the point, but everyone knew which windows were lit at night.",
      "“We'll go round,” he said. “It's farther, but we needn't cross the bridge.”",
      "She did not answer. She counted her steps, as she always did when she was afraid.",
      "Beyond the alders came the sound of oars, steady and unhurried.",
    ];
    const rows = [];
    for (let index = 0; index < count; index += 1) {
      const speaker = index % 4 === 3 ? "Maj" : NARRATOR;
      rows.push([speaker, index % 4 === 3 ? "fear" : "calm", lines[index % lines.length]]);
    }
    return [title, rows];
  }

  const both = (swedish, english) => (sv ? swedish : english);
  const LIBRARY = [
    {
      book: {
        book_id: "bryggan01", title: both("Bryggan", "The Jetty"), author: "Okänd", work_date: "2024", difficulty: "Lätt",
        about: both("Två vänner väntar på en brygga en natt när lyktan har slocknat.", "Two friends wait on a jetty one night when the lantern has gone out."),
        blurb: both("Två vänner väntar på en brygga en natt när lyktan har slocknat.", "Two friends wait on a jetty one night when the lantern has gone out."),
        language: both("sv", "en"), original_kind: "text", media_kind: "", source_path: "", cover_path: "covers/bryggan01.svg",
        analysis: "heuristic", suggested_position: 1, goal_loops: 10, listen_count: 2, level: 2, read: false,
        stamps: ["2026-11-02", "2026-12-06"], last_read: "2026-12-06",
      },
      chapters: BRYGGAN,
      cast: [NARRATOR, "Elsa", "Aron"],
    },
    {
      book: {
        book_id: "udden02", title: both("Huset på udden och de som aldrig gick över bron", "The House on the Point and Those Who Never Crossed the Bridge"), author: "Maj Lind", work_date: "1987", difficulty: "Medel",
        about: both("En längre berättelse om en by, en sjö och ett hus som lyser om natten.", "A longer story about a village, a lake and a house that is lit at night."),
        blurb: both("En längre berättelse om en by, en sjö och ett hus som lyser om natten.", "A longer story about a village, a lake and a house that is lit at night."),
        language: both("sv", "en"), original_kind: "text", media_kind: "", source_path: "", cover_path: "",
        analysis: "ai", suggested_position: 1, goal_loops: 3, listen_count: 3, level: 3, read: true,
        stamps: ["2026-08-19", "2026-09-30", "2026-10-14"], last_read: "2026-10-14",
      },
      chapters: [longChapter(both("Stigen", "The Path"), 64), longChapter(both("Bron", "The Bridge"), 40), longChapter(both("Udden", "The Point"), 28)],
      cast: [NARRATOR, "Maj"],
    },
    {
      book: {
        book_id: "harbor03", title: "The Harbour Light", author: "E. Marsh", work_date: "1911", difficulty: "Svår",
        about: both("En engelsk sjöberättelse.", "An English sea story."), blurb: both("En engelsk sjöberättelse.", "An English sea story."),
        language: "en", original_kind: "text", media_kind: "", source_path: "", cover_path: "",
        analysis: "heuristic", suggested_position: 1, goal_loops: 10, listen_count: 0, level: 0, read: false,
      },
      chapters: [["Chapter 1", [
        [NARRATOR, "calm", "The light on the harbour wall had been dark for three nights."],
        [NARRATOR, "calm", "Nobody in the town would say why, and the boats stayed in."],
        ["Tom", "tense", "“Somebody ought to row out,” said Tom."],
      ]]],
      cast: [NARRATOR, "Tom"],
    },
    {
      book: {
        book_id: "rapport04", title: both("Årsrapport 2023 (pdf)", "Annual Report 2023 (pdf)"), author: "", work_date: "2023", difficulty: "Medel",
        about: both("En pdf som visas sida för sida.", "A PDF shown page by page."), blurb: both("En pdf som visas sida för sida.", "A PDF shown page by page."),
        language: both("sv", "en"), original_kind: "pages", media_kind: "", source_path: "sources/rapport04.pdf", cover_path: "",
        analysis: "heuristic", suggested_position: 1, goal_loops: 10, listen_count: 0, level: 0, read: false,
      },
      chapters: sv ? [["Inledning", [
        [NARRATOR, "calm", "Året började med en lång vinter och slutade med en tidig höst."],
        [NARRATOR, "calm", "Under tiden flyttade biblioteket till nya lokaler vid torget."],
        [NARRATOR, "calm", "Antalet lån ökade för tredje året i rad."],
      ]], ["Siffrorna", [
        [NARRATOR, "calm", "Flest lån gjordes i mars, minst i juli."],
        [NARRATOR, "calm", "Ljudböckerna stod för en fjärdedel av alla lån."],
      ]]] : [["Introduction", [
        [NARRATOR, "calm", "The year began with a long winter and ended with an early autumn."],
        [NARRATOR, "calm", "In between, the library moved to new rooms on the square."],
        [NARRATOR, "calm", "The number of loans rose for the third year running."],
      ]], ["The figures", [
        [NARRATOR, "calm", "Most loans were made in March, the fewest in July."],
        [NARRATOR, "calm", "Audiobooks made up a quarter of all loans."],
      ]]],
      cast: [NARRATOR],
      pages: 7,
    },
    {
      book: {
        book_id: "radio05", title: both("Sommarprat om fyrar", "A Summer Talk on Lighthouses"), author: "", work_date: "2022", difficulty: "Lätt",
        about: both("En ljudfil som har lyssnats av.", "A sound file that has been listened through."), blurb: both("En ljudfil som har lyssnats av.", "A sound file that has been listened through."),
        language: both("sv", "en"), original_kind: "text", media_kind: "audio", source_path: "sources/radio05.mp3", cover_path: "",
        analysis: "heuristic", suggested_position: 1, goal_loops: 10, listen_count: 0, level: 0, read: false,
      },
      chapters: [[both("Avskrift", "Transcript"), sv ? [
        [NARRATOR, "calm", "Fyren på Måseskär tändes första gången år 1865."],
        [NARRATOR, "calm", "Den syns nitton sjömil ut till havs i klart väder."],
      ] : [
        [NARRATOR, "calm", "The lighthouse on Måseskär was first lit in the year 1865."],
        [NARRATOR, "calm", "In clear weather it can be seen nineteen nautical miles out to sea."],
      ]]],
      cast: [NARRATOR],
    },
  ];
  /* En riktig QR-kod för den påhittade adressen, gjord med segno som i skald.phone. */
  const QR = '<svg viewBox="0 0 116 116" class="qr"><path transform="scale(4)" class="qrline" stroke="#000" d="M2 2.5h7m1 0h1m1 0h3m3 0h1m1 0h7m-25 1h1m5 0h1m1 0h5m1 0h1m3 0h1m5 0h1m-25 1h1m1 0h3m1 0h1m1 0h2m1 0h1m1 0h1m1 0h2m1 0h1m1 0h3m1 0h1m-25 1h1m1 0h3m1 0h1m2 0h2m1 0h3m3 0h1m1 0h3m1 0h1m-25 1h1m1 0h3m1 0h1m1 0h3m1 0h2m4 0h1m1 0h3m1 0h1m-25 1h1m5 0h1m3 0h3m5 0h1m5 0h1m-25 1h7m1 0h1m1 0h1m1 0h1m1 0h1m1 0h1m1 0h7m-16 1h1m1 0h4m-15 1h1m2 0h8m1 0h1m2 0h1m1 0h1m2 0h1m1 0h3m-25 1h1m1 0h4m5 0h1m3 0h3m2 0h4m-23 1h1m1 0h1m2 0h1m1 0h1m2 0h1m1 0h1m1 0h1m1 0h5m2 0h1m-25 1h2m1 0h1m1 0h1m1 0h1m3 0h1m2 0h2m1 0h1m2 0h5m-25 1h1m1 0h5m3 0h1m3 0h1m1 0h3m5 0h1m-25 1h2m1 0h2m4 0h2m1 0h2m1 0h1m3 0h2m2 0h1m-24 1h2m1 0h2m1 0h2m1 0h1m5 0h3m3 0h4m-25 1h1m1 0h4m2 0h1m3 0h1m2 0h2m3 0h1m1 0h1m1 0h1m-25 1h1m2 0h1m2 0h2m1 0h1m1 0h10m1 0h2m-16 1h1m1 0h2m2 0h3m3 0h1m2 0h1m-24 1h7m1 0h2m2 0h2m2 0h1m1 0h1m1 0h2m2 0h1m-25 1h1m5 0h1m1 0h4m1 0h2m1 0h1m3 0h1m2 0h1m-24 1h1m1 0h3m1 0h1m1 0h1m2 0h2m2 0h7m1 0h2m-25 1h1m1 0h3m1 0h1m1 0h3m1 0h3m3 0h2m1 0h1m1 0h2m-25 1h1m1 0h3m1 0h1m2 0h1m1 0h3m2 0h1m3 0h1m1 0h3m-25 1h1m5 0h1m4 0h2m1 0h1m2 0h4m1 0h3m-25 1h7m1 0h2m1 0h8m2 0h1m2 0h1"/></svg>';
  const CUES = sv ? [
    { start_ms: 0, end_ms: 4000, text: "Fyren på Måseskär tändes första gången år 1865." },
    { start_ms: 4000, end_ms: 9000, text: "Den syns nitton sjömil ut till havs i klart väder." },
  ] : [
    { start_ms: 0, end_ms: 4000, text: "The lighthouse on Måseskär was first lit in the year 1865." },
    { start_ms: 4000, end_ms: 9000, text: "In clear weather it can be seen nineteen nautical miles out to sea." },
  ];
  const EMOTIONS = {
    sv: { calm: "lugnt", tense: "spänt", whisper: "viskning", joy: "glädje", grief: "sorg", anger: "ilska", fear: "rädsla", wonder: "undran" },
    en: { calm: "calm", tense: "tense", whisper: "whisper", joy: "joy", grief: "grief", anger: "anger", fear: "fear", wonder: "wonder" },
  };

  let library = scenario === "empty" ? [] : structuredClone(LIBRARY);
  let marks = [
    { mark_id: "m1", book_id: "rapport04", chapter_position: 1, kind: "note", quote: pick("Sida 1", "Page 1"), comment: pick("Kolla siffran för mars.", "Check the figure for March."), page_number: 1, anchor_y: 0.2, body: "" },
  ];
  let serial = 100;

  const find = (id) => library.find((item) => item.book.book_id === id);
  const castOf = (entry) => entry.cast.map((name, index) => ({
    name,
    role: index === 0 ? "narrator" : "speaker",
    trait: index === 0 ? "" : pick("talar lågt", "speaks softly"),
    voice_hint: "",
    voice_name: VOICES[index % 2].name,
    rate_offset: 0,
  }));
  const shelfRow = (entry) => ({ ...entry.book, chapters: entry.chapters.length, word_count: 400 });

  function segmentsOf(entry, position) {
    const chapter = entry.chapters[Number(position) - 1];
    if (!chapter) return null;
    const [title, rows] = chapter;
    const head = { speaker: entry.cast[0], emotion: "calm", emotion_label: EMOTIONS[lang()].calm, text: title, voice_name: VOICES[0].name, rate: -1, volume: 84, pause_ms: 220, heading: true, position: 1, paragraph: false };
    const body = rows.map(([speaker, emotion, text], index) => ({
      speaker,
      emotion,
      emotion_label: EMOTIONS[lang()][emotion],
      text,
      voice_name: VOICES[entry.cast.indexOf(speaker) > 0 ? 1 : 0].name,
      rate: -1,
      volume: 84,
      pause_ms: 150,
      heading: false,
      position: index + 2,
      paragraph: index % 3 === 0,
    }));
    return [head, ...body];
  }

  /* En kort, nästan tyst wav så att uppspelningen går vidare mening för mening. */
  function clip(seconds) {
    const rate = 8000;
    const count = Math.round(rate * seconds);
    const buffer = new ArrayBuffer(44 + count * 2);
    const view = new DataView(buffer);
    const put = (at, text) => { for (let i = 0; i < text.length; i += 1) view.setUint8(at + i, text.charCodeAt(i)); };
    put(0, "RIFF"); view.setUint32(4, 36 + count * 2, true); put(8, "WAVE"); put(12, "fmt ");
    view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
    view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true);
    put(36, "data"); view.setUint32(40, count * 2, true);
    return new Uint8Array(buffer);
  }

  /* Pdf-sidor ritas som svg. Orden får samma rutor som texten, så att klick och markering går att prova. */
  const PAGE_W = 800;
  const PAGE_H = 1131;
  function pageWordsFor(entry, position) {
    const all = entry.chapters.flatMap(([title, rows]) => [title, ...rows.map((row) => row[2])]);
    const sentences = [all[(position - 1) % all.length], all[position % all.length], all[(position + 1) % all.length]];
    const words = [];
    let y = 150;
    for (const sentence of sentences) {
      let x = 90;
      for (const word of sentence.split(/\s+/)) {
        const w = word.length * 13 + 8;
        if (x + w > PAGE_W - 90) { x = 90; y += 38; }
        words.push({ t: word, x: x / PAGE_W, y: (y - 22) / PAGE_H, w: w / PAGE_W, h: 28 / PAGE_H, px: x, py: y });
        x += w + 8;
      }
      y += 90;
    }
    return words;
  }
  function pageImage(entry, position) {
    const words = pageWordsFor(entry, position);
    const text = words.map((word) => `<text x="${word.px}" y="${word.py}" font-family="Georgia, serif" font-size="22" fill="#222">${word.t.replace(/[<&>]/g, "")}</text>`).join("");
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${PAGE_W}" height="${PAGE_H}" viewBox="0 0 ${PAGE_W} ${PAGE_H}"><rect width="100%" height="100%" fill="#fff"/><text x="90" y="90" font-family="Georgia, serif" font-size="30" fill="#111">${entry.book.title.replace(/[<&>]/g, "")}</text>${text}<rect x="90" y="620" width="620" height="300" fill="#d9e2ec"/><text x="400" y="1080" text-anchor="middle" font-family="Georgia, serif" font-size="18" fill="#555">${position}</text></svg>`;
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  }

  const record = (name, fn) => (...args) => {
    calls.push({ name, args });
    if (scenario === "errors" && !["status", "voices", "books", "settingsGet", "setLang", "stop", "backdrop", "pathForFile", "imageUrl", "mediaUrl"].includes(name)) {
      return fail(pick(`Påhittat fel i ${name}.`, `Made-up error in ${name}.`));
    }
    return fn(...args);
  };

  const api = {
    status: () => (scenario === "offline" ? fail(pick("Python hittades inte. Påhittat fel.", "Python was not found. Made-up error.")) : later({ ok: true, name: "Skald", books: library.length })),
    voices: () => later({ ok: true, voices: VOICES }),
    books: () => later({ ok: true, books: library.map(shelfRow) }),
    book: (id) => {
      const entry = find(id);
      if (!entry) return fail(pick("Boken finns inte.", "That book does not exist."));
      return later({
        ok: true,
        book: entry.book,
        chapters: entry.chapters.map(([title], index) => ({ position: index + 1, title, summary: "", mood: "" })),
        cast: castOf(entry),
      });
    },
    prepare: (id, chapter) => {
      const entry = find(id);
      const segments = entry && segmentsOf(entry, chapter);
      if (!segments) return fail(pick("Kapitlet finns inte.", "That chapter does not exist."));
      return later({ ok: true, position: Number(chapter), title: entry.chapters[Number(chapter) - 1][0], segments, cast: castOf(entry) });
    },
    original: (id) => {
      const entry = find(id);
      if (!entry) return fail(pick("Boken finns inte.", "That book does not exist."));
      if (entry.book.original_kind !== "pages") return later({ ok: true, kind: "text" });
      const pages = [];
      for (let position = 1; position <= entry.pages; position += 1) {
        pages.push({ position, path: `images/${id}/p${String(position).padStart(4, "0")}.png`, width: PAGE_W, height: PAGE_H });
      }
      return later({ ok: true, kind: "pages", pages, start_page: 1, chapter_pages: [{ position: 1, page: 1 }, { position: 2, page: 4 }] });
    },
    pageWords: (id, start, count) => {
      const entry = find(id);
      if (!entry || !entry.pages) return later({ ok: true, pages: [] });
      const pages = [];
      for (let position = Number(start) || 1; position < (Number(start) || 1) + (Number(count) || 6) && position <= entry.pages; position += 1) {
        pages.push({ position, words: pageWordsFor(entry, position).map(({ t, x, y, w, h }) => ({ t, x, y, w, h })) });
      }
      return later({ ok: true, pages });
    },
    imageUrl: (rel) => {
      const match = /^images\/([a-z0-9]+)\/p(\d+)\.png$/i.exec(String(rel || ""));
      const entry = match && find(match[1]);
      return entry ? pageImage(entry, Number(match[2])) : "";
    },
    mediaUrl: () => `data:audio/wav;base64,${btoa(String.fromCharCode(...clip(0.25)))}`,
    media: (id) => {
      const entry = find(id);
      if (!entry || !entry.book.media_kind) return fail(pick("Boken har ingen film eller ljudfil.", "The book has no film or sound file."));
      return later({ ok: true, media_kind: entry.book.media_kind, source_path: entry.book.source_path, cues: CUES });
    },
    cover: () => later({ ok: false }),
    image: () => later({ ok: false }),
    importText: (title, text) => {
      const id = `ny${(serial += 1)}`;
      const sentences = String(text).split(/(?<=[.!?])\s+/).filter(Boolean);
      const entry = {
        book: { ...structuredClone(LIBRARY[0].book), book_id: id, title: title || sentences[0].slice(0, 40), level: 0, listen_count: 0, about: pick("Inklistrad text.", "Pasted text."), blurb: pick("Inklistrad text.", "Pasted text."), cover_path: "", stamps: [], last_read: "" },
        chapters: [[pick("Kapitel 1", "Chapter 1"), sentences.map((sentence) => [NARRATOR, "calm", sentence])]],
        cast: [NARRATOR],
      };
      library.push(entry);
      return later({ ok: true, book: entry.book });
    },
    importFile: () => later({ ok: false, cancelled: true }),
    importPaths: () => fail(pick("Påhittad motor: filer läses inte i förhandsvisningen.", "Made-up engine: files are not read in the preview.")),
    pathForFile: (file) => (file && file.name) || "",
    sample: () => {
      if (!find("bryggan01")) library.unshift(structuredClone(LIBRARY[0]));
      return later({ ok: true, book: find("bryggan01").book });
    },
    analyze: (id) => (find(id) ? later({ ok: true, book: find(id).book }) : fail(pick("Boken finns inte.", "That book does not exist."))),
    setVoice: (id, name, voice) => {
      const entry = find(id);
      if (!entry) return fail(pick("Boken finns inte.", "That book does not exist."));
      return later({ ok: true, cast: castOf(entry).map((person) => (person.name === name ? { ...person, voice_name: voice } : person)) });
    },
    speak: () => later({ ok: true, audio: clip(0.35) }, 10),
    stop: () => later({ ok: true, stopped: true }, 1),
    downloadVoices: () => later({ ok: true }),
    saveSonioxKey: () => later({ ok: true, soniox: true }),
    saveMindKey: () => { settings.mind_key = true; return later({ ok: true, mind_key: true }); },
    sonioxVoices: () => fail(pick("Soniox svarade inte. Påhittat fel.", "Soniox did not answer. Made-up error.")),
    settingsGet: () => later({ ok: true, settings }),
    settingsSet: (patch) => { Object.assign(settings, patch || {}); return later({ ok: true, settings }); },
    phone: () => later({ ok: true, url: "http://192.0.2.10:8734/", port: 8734, svg: QR }),
    setLang: (code) => later({ ok: true, lang: code }),
    setFullScreen: () => later({ ok: true }),
    windowClose: () => later({ ok: true }),
    windowMinimize: () => later({ ok: true }),
    windowMode: (mode) => later({ ok: true, mode }),
    windowScreen: () => later({ ok: true }),
    slip: () => later({ ok: true }),
    slipSize: (box) => later({ ok: true, ...box }),
    savePdf: () => later({ ok: false, cancelled: true }),
    backdrop: () => later({ ok: false }),
    setBackdrop: () => fail(pick("Välj en bild, till exempel jpg eller png.", "Choose a picture, for example a jpg or png.")),
    clearBackdrop: () => later({ ok: true }),
    cloneVoice: () => fail(pick("Påhittad motor: ingen röst skapas i förhandsvisningen.", "Made-up engine: no voice is created in the preview.")),
    artifacts: () => later({ ok: true, artifacts: [] }),
    explainImage: () => fail(pick("Påhittad motor.", "Made-up engine.")),
    askSection: () => fail(pick("Påhittad motor.", "Made-up engine.")),
    marks: (id, chapter) => later({ ok: true, marks: marks.filter((mark) => mark.book_id === id && Number(mark.chapter_position) === Number(chapter)) }),
    notes: (id) => later({ ok: true, notes: marks.filter((mark) => mark.book_id === id && mark.kind === "note") }),
    addMark: (payload) => {
      const mark = { mark_id: `m${(serial += 1)}`, book_id: payload.book_id, chapter_position: Number(payload.chapter) || 1, kind: payload.kind, quote: payload.quote, comment: payload.comment || "", body: "", page_number: Number(payload.page) || 0, anchor_y: Number(payload.anchor_y) || 0 };
      marks.push(mark);
      return later({ ok: true, mark });
    },
    deleteMark: (payload) => { marks = marks.filter((mark) => mark.mark_id !== payload.mark_id); return later({ ok: true }); },
    hear: () => later({ ok: true, text: "" }),
    selectionAi: (payload) => later({ ok: true, mark: { mark_id: `m${(serial += 1)}`, kind: payload.task, quote: payload.quote, comment: payload.prompt || "", body: pick("Påhittat svar: det här är en förhandsvisning utan modell.", "Made-up answer: this is a preview without a model."), chapter_position: 1 } }),
    setGoal: (id, goal) => {
      const entry = find(id);
      if (!entry) return fail(pick("Boken finns inte.", "That book does not exist."));
      entry.book.goal_loops = Number(goal) || 10;
      entry.book.read = entry.book.listen_count >= entry.book.goal_loops;
      return later({ ok: true, book_id: id, goal_loops: entry.book.goal_loops, listen_count: entry.book.listen_count, level: entry.book.listen_count, read: entry.book.read });
    },
    finishLoop: (id) => {
      const entry = find(id);
      if (!entry) return fail(pick("Boken finns inte.", "That book does not exist."));
      entry.book.listen_count += 1;
      entry.book.level = entry.book.listen_count;
      entry.book.read = entry.book.listen_count >= entry.book.goal_loops;
      entry.book.last_read = new Date().toISOString().slice(0, 10);
      entry.book.stamps = [...(entry.book.stamps || []), entry.book.last_read].slice(-6);
      return later({ ok: true, book_id: id, goal_loops: entry.book.goal_loops, listen_count: entry.book.listen_count, level: entry.book.level, read: entry.book.read, stamps: entry.book.stamps, last_read: entry.book.last_read, just_read: entry.book.listen_count === entry.book.goal_loops });
    },
    removeBook: (id) => { library = library.filter((item) => item.book.book_id !== id); return later({ ok: true }); },
  };

  const skald = {};
  for (const [name, fn] of Object.entries(api)) {
    skald[name] = ["pathForFile", "imageUrl", "mediaUrl"].includes(name) ? fn : record(name, fn);
  }
  window.skald = skald;
  window.__skaldMock = { calls, scenario, lang };
})();
