const state = {
  books: [],
  book: null,
  chapters: [],
  cast: [],
  voices: [],
  chapter: 1,
  segments: [],
  index: 0,
  playing: false,
  token: 0,
  audio: null,
  speed: readSpeed(),
  gain: readGain(),
  mode: sessionStorage.getItem("skald.mode") === "original" ? "original" : "karaoke",
  contentsHidden: sessionStorage.getItem("skald.contents") === "hidden",
  original: null,
  originalKey: "",
  narratorVoice: "",
  voicePool: [],
  spread: 0,
  textPages: [],
  pinned: false,
  shelf: localStorage.getItem("hogl.shelfNow") || "hyllan",
  cues: [],
  rewrite: false,
  pageWords: null,
  slip: false,
  slipLines: Math.min(3, Math.max(1, Number(localStorage.getItem("hogl.slipLines")) || 2)),
  slipScale: Math.min(1.8, Math.max(0.8, Number(localStorage.getItem("hogl.slipScale")) || 1)),
  pdfZoom: "page",
  pdfTurn: 0,
  pdfTwo: false,
};

let cancelWait = null;
let webMode = false;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const follow = { audio: null, words: [], ends: [], at: -1, frame: 0 };
const imageUrls = [];
let imageWatch = null;

const shelfEl = document.querySelector("#shelf");
const spreadEl = document.querySelector("#spread");
const booksEl = document.querySelector("#books");
const chaptersEl = document.querySelector("#chapters");
const peopleEl = document.querySelector("#people");
const sentencesEl = document.querySelector("#sentences");
const statusEl = document.querySelector("#status");
const playEl = document.querySelector("#play");
const nowEl = document.querySelector("#now");
const progressEl = document.querySelector("#progress");
const voiceNote = document.querySelector("#voice-note");
const sheetEl = document.querySelector("#sheet");
const dropEl = document.querySelector("#drop");
const contentsEl = document.querySelector("#contents");
const toggleContentsEl = document.querySelector("#toggle-contents");
const pageEl = document.querySelector("#page");
const originalEl = document.querySelector("#original");
const originalNote = document.querySelector("#original-note");

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

let sayTimer = 0;
let sayRaw = "";
let mormorNote = null;

/*
 * Ett meddelande ligger kvar en stund. Slutar det med … pågår något, då ligger det kvar tills nästa.
 * Mormor säger det: i sin bubbla på hyllan eller bredvid boken, annars i en liten bubbla längst ner.
 * #status har alltid samma text, för skärmläsare.
 */
function say(message, options) {
  const raw = message || "";
  const waits = /…$/.test(raw);
  const mood = (options && options.mood) || (waits ? "working" : "idle");
  const text = Mormor.voice(raw, mood);
  sayRaw = raw;
  statusEl.textContent = text;
  mormorNote = text ? { text, mood } : null;
  window.clearTimeout(sayTimer);
  paintMormor();
  if (!text || waits || (options && options.stay)) return;
  sayTimer = window.setTimeout(() => {
    if (statusEl.textContent !== text) return;
    statusEl.textContent = "";
    sayRaw = "";
    mormorNote = null;
    paintMormor();
  }, Math.max(5000, text.length * 90));
}

/* Något gick fel. Mormor ser förvirrad ut och förklarar. */
function oops(message) {
  say(message, { mood: "confused" });
}

function savedNumber(key, fallback) {
  const raw = localStorage.getItem(key);
  if (raw === null || raw === "") return fallback;
  const value = Number(raw);
  return Number.isFinite(value) ? value : fallback;
}

/* Electron ger bilder och film över skald://. Telefonen och förhandsvisningen ger egna adresser. */
function imageSrc(rel) {
  if (window.skald.imageUrl) return window.skald.imageUrl(rel);
  return `skald://image/${String(rel || "").split("/").map(encodeURIComponent).join("/")}`;
}

function mediaSrc(bookId) {
  if (window.skald.mediaUrl) return window.skald.mediaUrl(bookId);
  return `skald://media/${encodeURIComponent(bookId)}`;
}

function wait(ms) {
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      cancelWait = null;
      resolve();
    }, ms);
    cancelWait = () => {
      clearTimeout(timer);
      cancelWait = null;
      resolve();
    };
  });
}

function voiceLabel(name) {
  const found = state.voices.find((voice) => voice.name === name);
  return (found && found.label) || name || "";
}

function showSpread(open) {
  shelfEl.hidden = open;
  spreadEl.hidden = !open;
  document.body.classList.toggle("reader", open);
  document.querySelector("#close-read").hidden = !open;
  if (!open) {
    setDrawerOpen(false);
    closePopovers();
    document.querySelector("#copilot").hidden = true;
    document.querySelector("#mark-menu").hidden = true;
    document.querySelector("#speak-line").hidden = true;
    paintShelfScroll();
  } else {
    hideBookCard();
    hideHold();
    document.querySelector("#phone-card").hidden = true;
    document.querySelector("#phone").setAttribute("aria-expanded", "false");
  }
  paintTopTitle();
  showTalkButton(open);
  paintMormor();
}

/* Bokens språk styr avstavningen på sidan. Fönstrets språk gäller allt annat. */
function bookLang() {
  return (state.book && state.book.language) || I18n.lang();
}

function paintTopTitle() {
  const host = document.querySelector("#top-title");
  pageEl.lang = bookLang();
  const slipPaper = document.querySelector("#slip-paper");
  if (slipPaper) slipPaper.lang = bookLang();
  if (!host) return;
  if (!state.book || !document.body.classList.contains("reader")) {
    host.textContent = "";
    return;
  }
  const chapter = chapterTitle();
  host.innerHTML = `<em>${esc(state.book.title)}</em>${chapter && chapter !== state.book.title ? `<span>${esc(chapter)}</span>` : ""}`;
}

function spineCloth(id) {
  const cloth = ["#7a2e2a", "#1e4d3c", "#1d3f66", "#6d4b22", "#3c2a4e", "#8a4630", "#245056", "#5a3030", "#2f3d2a", "#6a3048"];
  let n = 0;
  for (const ch of String(id || "")) n += ch.charCodeAt(0);
  return cloth[n % cloth.length];
}

function loadShelves() {
  try {
    const saved = JSON.parse(localStorage.getItem("hogl.shelves") || "[]");
    if (Array.isArray(saved) && saved.length) return saved;
  } catch {
    /* en hylla räcker */
  }
  return [{ id: "hyllan", name: "" }];
}

/* Den första hyllan har inget eget namn. Den heter Hyllan eller The shelf efter språket. */
function shelfName(shelf) {
  const own = String((shelf && shelf.name) || "").trim();
  if (shelf && shelf.id === "hyllan" && (!own || own === "Hyllan" || own === "The shelf")) return t("shelf.default");
  return own;
}

/* Det motorn sparar på svenska visas på språket som är valt: berättaren, känslan och svårighetsgraden. */
const EMOTION_KEYS = { lugnt: "calm", spänt: "tense", viskning: "whisper", glädje: "joy", sorg: "grief", ilska: "anger", rädsla: "fear", undran: "wonder" };

function speakerName(name) {
  return name === "Berättare" || name === "Narrator" ? t("role.narrator") : String(name || "");
}

function emotionLabel(segment) {
  const label = String((segment && segment.emotion_label) || "");
  const key = EMOTION_KEYS[label] || (I18n.has(`emotion.${label}`) ? label : "");
  return key ? t(`emotion.${key}`) : label;
}

function difficultyLabel(book) {
  const stored = String((book && book.difficulty) || "");
  return I18n.has(`difficulty.${stored}`) ? t(`difficulty.${stored}`) : stored;
}

function authorOf(book) {
  const author = String((book && book.author) || "").trim();
  return author && author !== "Okänd" && author !== "Unknown" ? author : "";
}

function speakerLine(segment) {
  return [speakerName(segment.speaker), emotionLabel(segment)].filter(Boolean).join(", ");
}

function saveShelves(shelves) {
  localStorage.setItem("hogl.shelves", JSON.stringify(shelves));
}

function shelfMap() {
  try {
    const saved = JSON.parse(localStorage.getItem("hogl.shelfOf") || "{}");
    return saved && typeof saved === "object" ? saved : {};
  } catch {
    return {};
  }
}

function bookShelf(id) {
  return shelfMap()[id] || "hyllan";
}

function booksHere() {
  return arrangeShelf(state.books.filter((book) => bookShelf(book.book_id) === state.shelf));
}

function renderShelfTabs() {
  const tabs = document.querySelector("#shelf-tabs");
  if (!tabs) return;
  const shelves = loadShelves();
  if (!shelves.some((shelf) => shelf.id === state.shelf)) state.shelf = shelves[0].id;
  tabs.innerHTML = shelves
    .map((shelf) => `<button type="button" data-shelf="${esc(shelf.id)}" aria-pressed="${shelf.id === state.shelf ? "true" : "false"}">${esc(shelfName(shelf))}</button>`)
    .join("") + `<button type="button" data-shelf-new="1">${esc(t("shelf.new"))}</button>`;
}

function renderBooks() {
  const shown = booksHere();
  const rows = [];
  for (let index = 0; index < shown.length; index += 8) rows.push(shown.slice(index, index + 8));
  booksEl.innerHTML = rows
    .map((row) => `<li class="shelf-row">${row.map((book) => {
      const level = Number(book.level) || 0;
      const badge = book.read
        ? `<span class="lvl read">${esc(t("book.read_level", { level }))}</span>`
        : (level ? `<span class="lvl">${esc(t("book.level", { level }))}</span>` : "");
      const named = authorOf(book);
      const author = named ? `<span class="spine-meta">${esc(named)}</span>` : "";
      const day = book.last_read ? Mormor.stamp(book.last_read) : "";
      const stamped = day ? `<span class="stamp">${esc(day)}</span>` : "";
      const label = [
        book.title,
        named,
        level ? t("book.aria.level", { level }) : "",
        book.read ? t("book.aria.read") : "",
        book.last_read ? t("book.aria.last_read", { date: book.last_read }) : "",
      ].filter(Boolean).join(", ");
      return `<button type="button" class="volume" data-book="${esc(book.book_id)}" style="--cloth:${spineCloth(book.book_id)}" aria-label="${esc(label)}" aria-haspopup="menu"><span class="tome"><span class="drawer-label"><span class="spine-title">${esc(book.title)}</span>${author}</span>${stamped || badge ? `<span class="tome-marks">${stamped}${badge}</span>` : ""}<span class="drawer-pull" aria-hidden="true"></span></span></button>`;
    }).join("")}</li>`)
    .join("");
  paintShelfEmpty(shown.length);
  paintShelfScroll();
}

/* Tom hylla: mormor tar emot i katalogen i stället för uppe vid namnet. */
function paintShelfEmpty(count) {
  const empty = document.querySelector("#shelf-empty");
  if (!empty || empty.dataset.locked === "1") return;
  empty.hidden = count > 0;
  shelfEl.classList.toggle("is-empty", count === 0);
  if (count > 0) {
    empty.dataset.case = "";
    paintMormor();
    return;
  }
  const elsewhere = state.books.length > 0;
  const kind = elsewhere ? "elsewhere" : (webMode ? "web" : "desk");
  if (empty.dataset.case !== kind) {
    empty.dataset.case = kind;
    const how = t(`shelf.empty.${kind}`);
    document.querySelector("#shelf-empty-title").textContent = elsewhere ? t("shelf.empty.title_this") : t("shelf.empty.title");
    document.querySelector("#shelf-empty-text").textContent = `${Mormor.line("empty")} ${how}`;
  }
  paintMormor();
}

function paintShelfScroll() {
  const up = document.querySelector("#shelf-up");
  const down = document.querySelector("#shelf-down");
  if (!up || !down) return;
  const more = booksEl.scrollHeight > booksEl.clientHeight + 2;
  up.disabled = !more || booksEl.scrollTop <= 1;
  down.disabled = !more || booksEl.scrollTop + booksEl.clientHeight >= booksEl.scrollHeight - 2;
}

function shelfOrder() {
  try {
    const saved = JSON.parse(localStorage.getItem("hogl.shelf") || "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

function arrangeShelf(books) {
  const rank = new Map(shelfOrder().map((id, index) => [id, index]));
  return [...books].sort((left, right) => {
    const a = rank.has(left.book_id) ? rank.get(left.book_id) : 100000;
    const b = rank.has(right.book_id) ? rank.get(right.book_id) : 100000;
    return a - b;
  });
}

function rememberShelf() {
  const ids = [...booksEl.querySelectorAll(".volume")].map((item) => item.dataset.book);
  const onShelf = new Set(ids);
  const ordered = ids.map((id) => state.books.find((book) => book.book_id === id)).filter(Boolean);
  const rest = state.books.filter((book) => !onShelf.has(book.book_id));
  state.books = [...ordered, ...rest];
  localStorage.setItem("hogl.shelf", JSON.stringify(state.books.map((book) => book.book_id)));
}

function scrollShelf(direction) {
  const well = document.querySelector("#books");
  if (!well) return;
  const motion = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
  well.scrollBy({ top: direction * 260, behavior: motion });
}

function contrastInk(color) {
  const match = /^#?([0-9a-fA-F]{6})$/.exec(String(color || "").trim());
  const hex = match ? match[1] : "ffffff";
  const channel = (pair) => {
    const value = parseInt(pair, 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  const light = 0.2126 * channel(hex.slice(0, 2)) + 0.7152 * channel(hex.slice(2, 4)) + 0.0722 * channel(hex.slice(4, 6));
  const onWhite = 1.05 / (light + 0.05);
  const onBlack = (light + 0.05) / 0.05;
  return onWhite > onBlack ? "#ffffff" : "#111111";
}

function lockInk(sheet) {
  const ink = contrastInk(sheet);
  document.documentElement.style.setProperty("--ink", ink);
  document.documentElement.style.setProperty("--mute", ink === "#ffffff" ? "#d5d5d5" : "#5c564e");
  document.documentElement.style.setProperty("--seal", ink);
}

function showBookCard(button) {
  const card = document.querySelector("#book-card");
  const book = state.books.find((item) => item.book_id === button.dataset.book);
  if (!card || !book) return;
  if (!card.hidden && card.dataset.book === book.book_id) return;
  card.dataset.book = book.book_id;
  card.querySelector(".card-title").textContent = book.title || "";
  card.querySelector(".card-meta").textContent = [authorOf(book), book.work_date].filter(Boolean).join(", ");
  card.querySelector(".card-blurb").textContent = book.blurb || book.about || "";
  const level = Number(book.level) || 0;
  card.querySelector(".card-level").textContent = [
    book.difficulty ? t("card.difficulty", { level: difficultyLabel(book) }) : "",
    t("card.level", { level, goal: Number(book.goal_loops) || 10 }),
  ].filter(Boolean).join(". ");
  const stamps = (book.stamps || []).map((day) => Mormor.stamp(day)).filter(Boolean);
  card.querySelector(".card-stamps").innerHTML = stamps.length
    ? stamps.map((day, index) => `<span class="stamp" style="--tilt:${((index * 37) % 9) - 4}deg">${esc(day)}</span>`).join("")
    : `<span class="card-unread">${esc(t("card.unread"))}</span>`;
  const rect = button.getBoundingClientRect();
  const width = Math.min(384, window.innerWidth - 32);
  const left = Math.max(16, Math.min(rect.left + 52, window.innerWidth - width - 72));
  const top = rect.bottom + 400 < window.innerHeight ? rect.bottom + 8 : Math.max(16, rect.top - 398);
  card.style.width = `${width}px`;
  card.style.left = `${left}px`;
  card.style.top = `${top}px`;
  card.hidden = false;
  card.classList.remove("open");
  void card.offsetWidth;
  card.classList.add("open");
}

function hideBookCard() {
  const card = document.querySelector("#book-card");
  if (!card) return;
  card.classList.remove("open");
  card.hidden = true;
  card.dataset.book = "";
}

function showCover(img, rel) {
  if (!img || !rel || !window.skald.cover) return;
  window.skald.cover(rel).then((payload) => {
    if (!payload || !payload.ok || !payload.bytes) return;
    const url = URL.createObjectURL(new Blob([payload.bytes], { type: payload.mime || "image/svg+xml" }));
    if (img.dataset.url) URL.revokeObjectURL(img.dataset.url);
    img.dataset.url = url;
    img.src = url;
    img.hidden = false;
  });
}

function renderChapters() {
  chaptersEl.innerHTML = state.chapters
    .map((chapter) => {
      const active = chapter.position === state.chapter ? " active" : "";
      const current = chapter.position === state.chapter ? ' aria-current="true"' : "";
      return `<li><button type="button" class="chapter${active}" data-chapter="${chapter.position}"${current}>${esc(chapter.title)}</button></li>`;
    })
    .join("");
  paintTopTitle();
  paintReadDrawer();
}

function setDrawerOpen(show) {
  const drawer = document.querySelector("#read-drawer");
  const button = document.querySelector("#read-menu");
  if (!drawer) return;
  const was = !drawer.hidden;
  drawer.hidden = !show;
  if (button) button.setAttribute("aria-expanded", String(show));
  document.body.classList.toggle("drawer-open", show);
  if (was !== show && document.body.classList.contains("original-mode")) keepPdfAnchor(applyPdfZoom);
}

function openReadMenu(tab) {
  const drawer = document.querySelector("#read-drawer");
  if (!drawer) return;
  const onIndex = document.querySelector("#drawer-index").getAttribute("aria-pressed") === "true";
  if (tab || drawer.hidden || !onIndex) {
    drawer.dataset.userClosed = "";
    drawer.dataset.picked = "1";
    setDrawerOpen(true);
    setDrawerTab(tab || "index");
    return;
  }
  drawer.dataset.userClosed = "1";
  drawer.dataset.picked = "";
  setDrawerOpen(false);
}

function setDrawerTab(tab) {
  const pages = tab === "pages";
  document.querySelector("#drawer-index").setAttribute("aria-pressed", String(!pages));
  document.querySelector("#drawer-pages").setAttribute("aria-pressed", String(pages));
  document.querySelector("#drawer-index-list").hidden = pages;
  document.querySelector("#drawer-page-list").hidden = !pages;
  paintReadDrawer();
}

function scrollInside(scroller, child) {
  if (!scroller || !child) return;
  const top = child.offsetTop - scroller.clientHeight / 2 + child.offsetHeight / 2;
  scroller.scrollTo({ top: Math.max(0, top), behavior: "auto" });
}

function paintReadDrawer() {
  const drawer = document.querySelector("#read-drawer");
  const list = document.querySelector("#drawer-index-list");
  const pages = document.querySelector("#drawer-page-list");
  if (!drawer || drawer.hidden || !document.body.classList.contains("reader") || !list || !pages) return;
  const noteKey = (state.notes || []).map((note) => note.mark_id).join(",");
  const chapterKey = state.chapters.map((chapter) => `${chapter.position}:${chapter.title}`).join("|") + "|" + noteKey;
  if (list.dataset.key !== chapterKey) {
    list.dataset.key = chapterKey;
    list.innerHTML = state.chapters.map((chapter) => {
      const notes = (state.notes || []).filter((note) => Number(note.chapter_position) === Number(chapter.position));
      const subs = notes.map((note) => (
        `<li><button type="button" class="idx-note" data-note="${esc(note.mark_id)}" data-page="${Number(note.page_number) || 0}">${esc(noteLabel(note))}</button></li>`
      )).join("");
      return `<li><button type="button" data-chapter="${chapter.position}"><span class="idx-no">${chapter.position}</span>${esc(chapter.title)}</button>${subs ? `<ul class="idx-notes">${subs}</ul>` : ""}</li>`;
    }).join("") || `<li><button type="button" disabled>${esc(t("read.no_index"))}</button></li>`;
  }
  list.querySelectorAll("button[data-chapter]").forEach((button) => {
    button.classList.toggle("active", Number(button.dataset.chapter) === state.chapter);
  });
  const active = list.querySelector("button.active");
  if (active && list.dataset.here !== String(state.chapter)) {
    list.dataset.here = String(state.chapter);
    scrollInside(list, active);
  }
  const sheets = state.original && state.original.kind === "pages" ? state.original.pages || [] : [];
  const here = document.body.classList.contains("original-mode")
    ? Number(document.querySelector("#pdf-page-no") && document.querySelector("#pdf-page-no").value) || 1
    : state.spread + 1;
  const pageKey = sheets.length
    ? `pdf:${sheets.length}:${sheets[0] && sheets[0].path}`
    : `text:${state.chapter}:${(state.textPages || []).length}`;
  if (pages.dataset.key !== pageKey) {
    pages.dataset.key = pageKey;
    pages.dataset.here = "";
    if (sheets.length) {
      pages.innerHTML = sheets.map((page) => {
        const position = Number(page.position);
        return `<button type="button" data-preview="${position}"><span class="preview-no">${esc(t("read.page_n", { n: position }))}</span></button>`;
      }).join("");
    } else {
      pages.innerHTML = (state.textPages || []).map((page, index) => (
        `<button type="button" data-preview="${index + 1}"><span class="preview-no">${esc(t("read.page_n", { n: index + 1 }))}</span></button>`
      )).join("") || `<p class="preview-no">${esc(t("read.no_pages"))}</p>`;
    }
  }
  pages.querySelectorAll("[data-preview]").forEach((button) => {
    button.classList.toggle("here", Number(button.dataset.preview) === here);
  });
  const current = pages.querySelector("button.here");
  if (current && pages.dataset.here !== String(here)) {
    pages.dataset.here = String(here);
    scrollInside(pages, current);
  }
}

function voiceOptions(selected) {
  const groups = [
    ["Soniox", state.voices.filter((voice) => voice.engine === "soniox")],
    [t("voices.group.sv"), state.voices.filter((voice) => voice.engine === "piper" && String(voice.culture || "").toLowerCase().startsWith("sv"))],
    [t("voices.group.backup"), state.voices.filter((voice) => voice.engine === "piper" && !String(voice.culture || "").toLowerCase().startsWith("sv"))],
    ["Windows", state.voices.filter((voice) => voice.engine === "sapi")],
  ];
  return groups
    .filter(([, voices]) => voices.length)
    .map(([label, voices]) => {
      const options = voices.map((voice) => {
        const ready = voice.downloaded === false ? t("voices.downloading") : "";
        const chosen = voice.name === selected ? " selected" : "";
        return `<option value="${esc(voice.name)}"${chosen}>${esc(voice.label || voice.name)}${esc(ready)}</option>`;
      }).join("");
      return `<optgroup label="${esc(label)}">${options}</optgroup>`;
    })
    .join("");
}

function showMind() {
  const mind = document.querySelector("#mind").value;
  document.querySelector("#mind-key-row").hidden = mind === "ollama";
  document.querySelector("#mind-own").hidden = mind !== "own" && mind !== "opus";
  document.querySelectorAll(".own-only").forEach((item) => {
    item.hidden = mind !== "own";
  });
  document.querySelector("#ollama-row").hidden = mind !== "ollama";
}

function fillVoiceDesk() {
  const narrator = document.querySelector("#narrator-voice");
  const pool = document.querySelector("#voice-pool");
  const picked = state.narratorVoice || "";
  const allowed = new Set(state.voicePool || []);
  const open = allowed.size === 0;
  narrator.innerHTML = `<option value="">${esc(t("common.default"))}</option>${state.voices.map((voice) => `<option value="${esc(voice.name)}">${esc(voice.label || voice.name)}</option>`).join("")}`;
  narrator.value = [...narrator.options].some((option) => option.value === picked) ? picked : "";
  pool.innerHTML = state.voices.map((voice) => `<label class="check"><input type="checkbox" value="${esc(voice.name)}" ${open || allowed.has(voice.name) ? "checked" : ""} /> ${esc(voice.label || voice.name)}</label>`).join("");
}

function renderCast() {
  peopleEl.innerHTML = state.cast
    .map((person, index) => {
      const role = person.role === "narrator" ? t("voices.role.narrator") : (person.trait || t("voices.role.speaks"));
      const shown = speakerName(person.name);
      return `<li class="person"><strong>${esc(shown)}</strong><small>${esc(role)}</small><label for="voice-of-${index}">${esc(t("voices.voice_for", { name: shown }))}</label><select id="voice-of-${index}" data-person="${esc(person.name)}">${voiceOptions(person.voice_name)}</select></li>`;
    })
    .join("");
  const noCast = document.querySelector("#people-empty");
  if (noCast) noCast.hidden = state.cast.length > 0;
  document.querySelector("#again").disabled = !state.book;
  const piper = state.voices.filter((voice) => voice.engine === "piper" && voice.downloaded);
  const soniox = state.voices.filter((voice) => voice.engine === "soniox");
  voiceNote.textContent = soniox.length
    ? t("voices.note.soniox", { count: piper.length })
    : t("voices.note.piper", { count: piper.length });
}

function readable(text) {
  return esc(text)
    .replace(/\s+•\s+/g, "<br>• ")
    .replace(/\s+(Figure\s+\d)/g, "<br>$1")
    .replace(/\s+(Chapter\s+\d)/g, "<br>$1");
}

function chapterTitle() {
  const chapter = state.chapters.find((item) => item.position === state.chapter);
  return chapter ? String(chapter.title || "").trim() : "";
}

function isSourceHeading(segment) {
  const text = String(segment && segment.text || "").trim();
  const title = chapterTitle();
  if (!text) return false;
  if (title && text === title) return true;
  return text.length < 100 && /^(kapitel|chapter|del|part)\b/i.test(text);
}

function sentenceHtml(segment, index, now) {
  const words = String(segment.text || "").split(/\s+/).filter(Boolean);
  if (isSourceHeading(segment)) {
    const inner = words.map((word) => `<span class="word">${esc(word)}</span>`).join(" ");
    return `<h2 class="book-chapter sentence${now ? " now" : ""}" data-index="${index}"${now ? ' aria-current="true"' : ""}>${inner}</h2> `;
  }
  if (!now) return `<span class="sentence" data-index="${index}">${readable(segment.text)}</span> `;
  const inner = words.map((word) => {
    const piece = `<span class="word">${esc(word)}</span>`;
    return word === "•" || word === "Chapter" || word === "Figure" ? `<br>${piece}` : piece;
  }).join(" ");
  return `<span class="sentence now" data-index="${index}" aria-current="true">${inner}</span> `;
}

function appendSegment(html, open, segment, index) {
  if (isSourceHeading(segment)) {
    return [html + (open ? "</p>" : "") + sentenceHtml(segment, index, index === state.index), false];
  }
  let next = html;
  let isOpen = open;
  if (isOpen && segment.paragraph) {
    next += "</p>";
    isOpen = false;
  }
  if (!isOpen) {
    next += "<p>";
    isOpen = true;
  }
  next += sentenceHtml(segment, index, index === state.index);
  return [next, isOpen];
}

/* Var i talet ljudet är, från 0 till 1. Tystnaden före, mellan och efter fraserna räknas inte,
   så markeringen står still när rösten gör paus i stället för att springa före eller halka efter. */
function speechClock(bytes) {
  const raw = bytes instanceof ArrayBuffer ? new Uint8Array(bytes) : bytes;
  const view = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
  const tag = (at) => String.fromCharCode(view.getUint8(at), view.getUint8(at + 1), view.getUint8(at + 2), view.getUint8(at + 3));
  let rate = 0;
  let channels = 1;
  let at = 12;
  while (at + 8 <= view.byteLength) {
    const size = view.getUint32(at + 4, true);
    if (tag(at) === "fmt ") {
      channels = view.getUint16(at + 10, true);
      rate = view.getUint32(at + 12, true);
      if (view.getUint16(at + 22, true) !== 16) return null;
    } else if (tag(at) === "data") {
      const step = Math.round(rate * 0.02) * channels;
      const count = Math.floor(Math.min(size, view.byteLength - at - 8) / 2);
      if (!step || !count) return null;
      const levels = [];
      for (let start = 0; start < count; start += step) {
        let loudest = 0;
        for (let i = start; i < Math.min(count, start + step); i += 4) loudest = Math.max(loudest, Math.abs(view.getInt16(at + 8 + i * 2, true)));
        levels.push(loudest);
      }
      const floor = Math.max(200, levels.reduce((top, level) => Math.max(top, level), 0) * 0.04);
      const spoken = [0];
      for (const level of levels) spoken.push(spoken[spoken.length - 1] + (level > floor ? 1 : 0));
      const total = spoken[spoken.length - 1];
      if (!total) return null;
      return (seconds) => {
        const frame = Math.max(0, Math.min(levels.length - 1, seconds / 0.02));
        const whole = Math.floor(frame);
        return (spoken[whole] + (spoken[whole + 1] - spoken[whole]) * (frame - whole)) / total;
      };
    }
    at += 8 + size + (size % 2);
  }
  return null;
}

function wordEnds(words) {
  const weights = words.map((word) => {
    const letters = word.textContent.replace(/[^\p{L}\p{N}]/gu, "").length;
    const pause = /[.!?…:;,—–]$/.test(word.textContent) ? 2 : 0;
    return letters + 1 + pause;
  });
  const total = weights.reduce((sum, value) => sum + value, 0) || 1;
  let run = 0;
  return weights.map((value) => {
    run += value;
    return run / total;
  });
}

function speakRoot() {
  if (document.body.classList.contains("slip")) return "#slip-paper";
  if (document.body.classList.contains("film-mode")) return "#film-cue";
  if (document.body.classList.contains("original-mode")) return "#pdf-view";
  return "#book";
}

function pdfParagraph(anchor) {
  const page = anchor.closest(".pdf-page");
  const host = page && page.querySelector(".pdf-text");
  if (!host) return [anchor];
  const sorted = [...host.querySelectorAll(".pdf-word")].sort((a, b) => a.offsetTop - b.offsetTop || a.offsetLeft - b.offsetLeft);
  const lines = [];
  for (const word of sorted) {
    const mid = word.offsetTop + word.offsetHeight / 2;
    const line = lines.find((row) => Math.abs(row.mid - mid) < Math.max(6, word.offsetHeight * 0.65));
    if (line) {
      line.words.push(word);
      line.top = Math.min(line.top, word.offsetTop);
      line.bottom = Math.max(line.bottom, word.offsetTop + word.offsetHeight);
      line.mid = (line.top + line.bottom) / 2;
    } else {
      lines.push({ words: [word], top: word.offsetTop, bottom: word.offsetTop + word.offsetHeight, mid });
    }
  }
  lines.sort((a, b) => a.top - b.top);
  const gaps = [];
  for (let i = 1; i < lines.length; i += 1) gaps.push(lines[i].top - lines[i - 1].bottom);
  const packed = gaps.filter((gap) => gap >= 0).sort((a, b) => a - b);
  const typical = packed.length ? packed[Math.floor(packed.length / 2)] : 8;
  const breakGap = Math.max(typical * 1.75, typical + 8);
  const blocks = [];
  let start = 0;
  for (let i = 1; i <= lines.length; i += 1) {
    const gap = i < lines.length ? lines[i].top - lines[i - 1].bottom : Infinity;
    if (gap > breakGap) {
      blocks.push(lines.slice(start, i).flatMap((line) => line.words));
      start = i;
    }
  }
  return blocks.find((block) => block.includes(anchor)) || [anchor];
}

function placePdfRegion() {
  const live = [...document.querySelectorAll("#pdf-view .pdf-word.live")];
  let box = document.querySelector("#pdf-view .pdf-region");
  if (!live.length) {
    if (box) box.remove();
    return;
  }
  const anchor = live[0];
  const page = anchor.closest(".pdf-page");
  const host = page && page.querySelector(".pdf-text");
  if (!host) return;
  const used = pdfParagraph(anchor).filter((word) => word.closest(".pdf-page") === page);
  let left = Infinity;
  let top = Infinity;
  let right = 0;
  let bottom = 0;
  for (const word of used) {
    left = Math.min(left, word.offsetLeft);
    top = Math.min(top, word.offsetTop);
    right = Math.max(right, word.offsetLeft + word.offsetWidth);
    bottom = Math.max(bottom, word.offsetTop + word.offsetHeight);
  }
  if (!Number.isFinite(left)) return;
  if (!box || box.parentElement !== host) {
    if (box) box.remove();
    box = document.createElement("div");
    box.className = "pdf-region";
    host.appendChild(box);
  }
  const pad = 6;
  box.style.left = `${left - pad}px`;
  box.style.top = `${top - pad}px`;
  box.style.width = `${Math.max(18, right - left + pad * 2)}px`;
  box.style.height = `${Math.max(14, bottom - top + pad * 2)}px`;
  const view = document.querySelector("#pdf-scroll");
  if (!view) return;
  const key = `${page && page.id}:${Math.round(top)}:${Math.round(bottom)}`;
  if (placePdfRegion.section === key) return;
  placePdfRegion.section = key;
  const seen = box.getBoundingClientRect();
  const frame = view.getBoundingClientRect();
  const above = seen.top < frame.top + frame.height * 0.12;
  const below = seen.bottom > frame.top + frame.height * 0.88;
  if (!above && !below) return;
  const goal = Math.max(0, view.scrollTop + seen.top - frame.top - frame.height * 0.28);
  view.scrollTo({ top: goal, behavior: reducedMotion.matches ? "auto" : "smooth" });
}

function placeSpeakLine() {
  const line = document.querySelector("#speak-line");
  if (!line) return;
  if (document.body.classList.contains("original-mode")) {
    line.hidden = true;
    placePdfRegion();
    return;
  }
  const root = speakRoot();
  const current = document.querySelector(`${root} .sentence.now`)
    || document.querySelector(`${root} .film-cue`)
    || document.querySelector(`${root} .word`);
  const section = current && (current.closest("p") || current.closest(".film-cue") || current.closest(".sentence") || current);
  if (!section) {
    line.hidden = true;
    return;
  }
  const rect = section.getBoundingClientRect();
  if (rect.width < 1 || rect.bottom < 0 || rect.top > window.innerHeight) {
    line.hidden = true;
    return;
  }
  const pad = 6;
  const wasTop = parseFloat(line.style.top) || 0;
  const wasLeft = parseFloat(line.style.left) || 0;
  const far = line.hidden
    || Math.abs(rect.top - pad - wasTop) > window.innerHeight * 0.3
    || Math.abs(rect.left - pad - wasLeft) > window.innerWidth * 0.2;
  line.classList.toggle("snap", far);
  line.hidden = false;
  line.style.left = `${rect.left - pad}px`;
  line.style.width = `${Math.max(18, rect.width + pad * 2)}px`;
  line.style.top = `${rect.top - pad}px`;
  line.style.height = `${Math.max(16, rect.height + pad * 2)}px`;
}

/* Ett långt stycke ryms inte i fönstret: då följer sidan ordet, inte stycket. */
function keepWordInView(word) {
  const view = document.querySelector("#pdf-scroll");
  if (!word || !view) return;
  const seen = word.getBoundingClientRect();
  const frame = view.getBoundingClientRect();
  if (seen.top >= frame.top + 8 && seen.bottom <= frame.bottom - frame.height * 0.08) return;
  view.scrollTo({ top: Math.max(0, view.scrollTop + seen.top - frame.top - frame.height * 0.28), behavior: reducedMotion.matches ? "auto" : "smooth" });
}

function setWord(at) {
  if (at === follow.at) return;
  follow.words.forEach((word, index) => {
    word.classList.toggle("now-word", index === at);
    word.classList.toggle("said", index < at);
  });
  follow.at = at;
  const live = [...document.querySelectorAll("#pdf-view .pdf-word.live")];
  const onPage = live.length && follow.words.length ? Math.floor((at * live.length) / follow.words.length) : at;
  live.forEach((span, index) => span.classList.toggle("now-word", index === Math.min(onPage, live.length - 1)));
  keepWordInView(live[Math.min(onPage, live.length - 1)]);
  placeSpeakLine();
  followMormor(at, follow.words.length || live.length);
}

function stopFollow() {
  if (follow.frame) cancelAnimationFrame(follow.frame);
  follow.frame = 0;
  follow.audio = null;
  follow.words = [];
  follow.ends = [];
  follow.at = -1;
}

function startFollow(audio, bytes) {
  stopFollow();
  const sentence = document.querySelector(document.body.classList.contains("slip") ? "#slip-paper .sentence.now" : "#book .sentence.now");
  let words = sentence ? [...sentence.querySelectorAll(".word")] : [];
  /* I pdf-läget finns meningen bara i ljudet: räkna orden ur texten, så att markeringen på sidan går med. */
  if (!words.length && document.body.classList.contains("original-mode") && state.segments[state.index]) {
    words = String(state.segments[state.index].text || "").split(/\s+/).filter(Boolean)
      .map((textContent) => ({ textContent, classList: { toggle() {} } }));
  }
  if (!words.length) return;
  follow.audio = audio;
  follow.words = words;
  follow.ends = wordEnds(words);
  const clock = bytes ? speechClock(bytes) : null;
  const update = () => {
    if (follow.audio !== audio) return;
    if (audio.ended) {
      setWord(words.length);
      return;
    }
    const duration = audio.duration;
    if (!Number.isFinite(duration) || duration <= 0) return;
    const spoken = clock ? clock(audio.currentTime + 0.05) : audio.currentTime / duration;
    const share = Math.min(0.9999, Math.max(0, spoken));
    const at = follow.ends.findIndex((end) => share < end);
    setWord(at < 0 ? words.length - 1 : at);
  };
  const loop = () => {
    if (follow.audio !== audio) return;
    update();
    follow.frame = audio.ended ? 0 : requestAnimationFrame(loop);
  };
  audio.addEventListener("timeupdate", update);
  audio.addEventListener("ended", update);
  follow.frame = requestAnimationFrame(loop);
}

function slipBox() {
  const scale = state.slipScale || 1;
  return {
    width: Math.round(320 + scale * 200),
    height: Math.round(108 + state.slipLines * 52 * scale),
  };
}

function paintSlip() {
  const paper = document.querySelector("#slip-paper");
  if (!paper || !state.slip) return;
  const key = `${state.index}:${state.slipLines}:${state.segments.length}`;
  if (paintSlip.key === key) return;
  paintSlip.key = key;
  const parts = [];
  for (let step = 0; step < state.slipLines; step += 1) {
    const segment = state.segments[state.index + step];
    if (!segment) break;
    parts.push(sentenceHtml(segment, state.index + step, step === 0));
  }
  paper.innerHTML = parts.join("") || `<p>${esc(t("slip.empty"))}</p>`;
  document.querySelectorAll(".slip-lines button").forEach((button) => {
    button.setAttribute("aria-pressed", String(Number(button.dataset.lines) === state.slipLines));
  });
}

async function setSlip(on) {
  if (on && (!state.book || !state.segments.length)) {
    say(t("slip.need_book"));
    return;
  }
  state.slip = on;
  document.body.classList.toggle("slip", on);
  const panel = document.querySelector("#slip");
  if (panel) panel.hidden = !on;
  document.documentElement.style.setProperty("--slip-scale", String(state.slipScale || 1));
  if (on) {
    paintSlip.key = "";
    paintSlip();
  }
  paintMormor();
  if (window.skald.slip) {
    const box = slipBox();
    await window.skald.slip({ on, width: box.width, height: box.height });
  }
}

async function resizeSlip(direction) {
  state.slipScale = Math.min(1.8, Math.max(0.8, Math.round((state.slipScale + direction * 0.12) * 100) / 100));
  localStorage.setItem("hogl.slipScale", String(state.slipScale));
  document.documentElement.style.setProperty("--slip-scale", String(state.slipScale));
  const box = slipBox();
  if (window.skald.slipSize) await window.skald.slipSize(box);
}

function keepInView() {
  paintBook();
}

function hasOriginal() {
  return Boolean(state.book) && ["pages", "flow"].includes(state.book.original_kind);
}

function hasFilm() {
  if (webMode) return false;
  return Boolean(state.book) && (state.book.media_kind === "video" || state.book.media_kind === "audio");
}

function activeCue(ms) {
  let shown = null;
  for (const cue of state.cues || []) {
    if (ms + 40 >= cue.start_ms && ms < cue.end_ms + 80) return cue;
    if (cue.start_ms <= ms) shown = cue;
  }
  return shown;
}

function paintCue(ms) {
  const line = document.querySelector("#film-cue");
  if (!line) return;
  const cue = activeCue(ms);
  if (!cue || !cue.text) {
    line.textContent = "";
    line.dataset.key = "";
    placeSpeakLine();
    return;
  }
  const words = String(cue.text).split(/\s+/).filter(Boolean);
  const key = `${cue.start_ms}:${words.length}`;
  if (line.dataset.key !== key) {
    line.dataset.key = key;
    line.innerHTML = words.map((word) => `<span class="word">${esc(word)}</span>`).join(" ");
  }
  const span = Math.max(1, Number(cue.end_ms) - Number(cue.start_ms));
  const share = Math.min(0.999, Math.max(0, (ms - cue.start_ms) / span));
  const at = words.length ? Math.min(words.length - 1, Math.floor(share * words.length)) : -1;
  [...line.querySelectorAll(".word")].forEach((word, index) => {
    word.classList.toggle("now-word", index === at);
    word.classList.toggle("said", index < at);
  });
  placeSpeakLine();
}

function paintFilm() {
  const view = document.querySelector("#film-view");
  const video = document.querySelector("#film");
  const audio = document.querySelector("#film-audio");
  const on = state.mode === "film" && hasFilm();
  document.body.classList.toggle("film-mode", on);
  if (view) view.hidden = !on;
  if (!video || !audio) return;
  if (!on) {
    video.pause();
    audio.pause();
    return;
  }
  const spoken = state.book.media_kind === "audio";
  video.hidden = spoken;
  audio.hidden = !spoken;
  const el = spoken ? audio : video;
  const other = spoken ? video : audio;
  other.pause();
  if (el.dataset.book === state.book.book_id && el.src) return;
  el.dataset.book = state.book.book_id;
  el.src = mediaSrc(state.book.book_id);
  el.addEventListener("loadeddata", () => {
    if (el.currentTime < 0.05) {
      try { el.currentTime = 0.08; } catch { /* första rutan får vänta */ }
    }
  }, { once: true });
}

function stopFilm() {
  for (const id of ["#film", "#film-audio"]) {
    const el = document.querySelector(id);
    if (!el) continue;
    el.pause();
    el.removeAttribute("src");
    el.dataset.book = "";
    el.load();
  }
  const line = document.querySelector("#film-cue");
  if (line) line.textContent = "";
  document.body.classList.remove("film-mode");
  const view = document.querySelector("#film-view");
  if (view) view.hidden = true;
}

function showsPictures() {
  return state.mode === "original" && hasOriginal() && Boolean(state.original) && state.original.kind !== "text";
}

function renderContents() {
  contentsEl.hidden = state.contentsHidden;
  spreadEl.classList.toggle("no-contents", state.contentsHidden);
  toggleContentsEl.textContent = state.contentsHidden ? t("read.show_contents") : t("read.hide_contents");
  toggleContentsEl.setAttribute("aria-expanded", String(!state.contentsHidden));
}

function renderMode() {
  const filmButton = document.querySelector("#mode-film");
  const originalButton = document.querySelector("#mode-original");
  if (filmButton) {
    filmButton.hidden = !hasFilm();
    filmButton.textContent = state.book && state.book.media_kind === "audio" ? t("common.audio") : t("common.video");
  }
  if (originalButton) originalButton.hidden = hasFilm();
  for (const button of document.querySelectorAll(".mode [data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === state.mode));
  }
  paintPlayLabels();
  const pictures = showsPictures();
  sentencesEl.hidden = true;
  originalEl.hidden = true;
  document.querySelector("#book").classList.toggle("scan", pictures && state.original.kind === "pages");
  pageEl.classList.toggle("as-pages", pictures && state.original.kind === "pages");
  let note = "";
  if (state.mode === "original" && state.book) {
    if (!hasOriginal()) {
      note = state.book.source_path
        ? t("orig.same_text")
        : t("orig.not_saved");
    } else if (!state.original) {
      note = t("orig.loading");
    } else if (state.original.kind === "pages") {
      note = t("orig.pages", { count: state.original.pages.length });
    } else if (state.original.kind === "flow" && !state.original.figures) {
      note = t("orig.no_pictures");
    }
  }
  originalNote.textContent = note;
  originalNote.hidden = !note;
  paintOriginal();
  paintFilm();
}

function clearImages() {
  if (imageWatch) imageWatch.disconnect();
  imageWatch = null;
  for (const url of imageUrls.splice(0)) URL.revokeObjectURL(url);
  originalEl.innerHTML = "";
  originalEl.dataset.book = "";
  originalEl.dataset.kind = "";
}

let thumbWatch = null;

function watchThumbs(root) {
  if (thumbWatch) thumbWatch.disconnect();
  if (!root || !("IntersectionObserver" in window)) return;
  thumbWatch = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      thumbWatch.unobserve(entry.target);
      loadImage(entry.target);
    }
  }, { root, rootMargin: "120px 0px" });
  for (const img of root.querySelectorAll("img[data-image]")) thumbWatch.observe(img);
}

function loadImage(img) {
  const rel = img.dataset.image;
  if (!rel || img.dataset.loading) return;
  img.dataset.loading = "1";
  img.src = imageSrc(rel);
}

function watchImages() {
  const images = [...originalEl.querySelectorAll("img[data-image]")];
  if (!("IntersectionObserver" in window)) {
    images.forEach(loadImage);
    return;
  }
  imageWatch = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      imageWatch.unobserve(entry.target);
      loadImage(entry.target);
    }
  }, { rootMargin: "1200px 0px" });
  images.forEach((img) => imageWatch.observe(img));
}

function sizeAttrs(picture) {
  return picture.width && picture.height ? ` width="${Number(picture.width)}" height="${Number(picture.height)}"` : "";
}

function renderOriginal(payload, bookId) {
  if (payload.kind === "pages" && originalEl.dataset.book === bookId && originalEl.dataset.kind === "pages") return;
  clearImages();
  if (payload.kind === "pages") {
    originalEl.className = "original original-pages";
    originalEl.innerHTML = "";
  } else {
    originalEl.className = "original original-flow";
    originalEl.innerHTML = (payload.blocks || [])
      .map((block) => block.kind === "figure"
        ? `<figure class="original-figure"><img alt="${esc(t("read.picture_alt"))}" data-image="${esc(block.path)}"${sizeAttrs(block)} /></figure>`
        : `<p>${esc(block.text)}</p>`)
      .join("");
  }
  originalEl.dataset.book = bookId;
  originalEl.dataset.kind = payload.kind;
  watchImages();
}

function tokens(text) {
  return String(text || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(/\s+/).filter(Boolean);
}

function paintPageWords() {
  const pack = state.pageWords;
  if (!pack || !state.book || pack.book !== state.book.book_id) return;
  for (const layer of document.querySelectorAll("#pdf-view .pdf-text")) {
    if (layer.dataset.painted === "1") continue;
    const words = pack.pages.get(Number(layer.dataset.page));
    if (!words) continue;
    layer.dataset.painted = "1";
    layer.innerHTML = words.map((word) => {
      const token = tokens(word.t).join(" ");
      return `<span class="pdf-word" data-t="${esc(token)}" style="left:${Number(word.x) * 100}%;top:${Number(word.y) * 100}%;width:${Number(word.w) * 100}%;height:${Number(word.h) * 100}%">${esc(word.t)}</span>`;
    }).join("");
  }
  followPdf();
}

const READ_AHEAD = 5;

async function loadPageWords(start) {
  if (!state.book || state.book.original_kind !== "pages" || !window.skald.pageWords) return;
  const from = Math.max(1, Number(start) || state.pdfAt || 1);
  const book = state.book.book_id;
  if (!state.pageWords || state.pageWords.book !== book) state.pageWords = { book, pages: new Map() };
  const token = `${book}:${from}`;
  if (loadPageWords.token === token) {
    paintPageWords();
    return;
  }
  loadPageWords.token = token;
  const payload = await window.skald.pageWords(book, from, READ_AHEAD + 1);
  if (!state.book || state.book.book_id !== book || !payload || !payload.ok) return;
  if (!state.pageWords || state.pageWords.book !== book) state.pageWords = { book, pages: new Map() };
  for (const page of payload.pages || []) state.pageWords.pages.set(Number(page.position), page.words || []);
  paintPageWords();
}

function pdfTokens(spans) {
  const flat = [];
  const owner = [];
  spans.forEach((span, at) => {
    for (const token of String(span.dataset.t || "").split(" ")) {
      if (!token) continue;
      flat.push(token);
      owner.push(at);
    }
  });
  return { flat, owner };
}

function followPdf() {
  if (!document.body.classList.contains("original-mode")) return;
  const segment = state.segments[state.index];
  const whole = segment ? tokens(segment.text) : [];
  let want = whole.slice(0, 12);
  const spans = [...document.querySelectorAll("#pdf-view .pdf-word")];
  if (!want.length || !spans.length) return;
  const prefer = state.clickPageId;
  if (prefer) state.clickPageId = "";
  const pool = prefer
    ? spans.filter((span) => span.closest(".pdf-page") && span.closest(".pdf-page").id === prefer)
    : spans;
  const used = pool.length ? pool : spans;
  const { flat, owner } = pdfTokens(used);
  let start = 0;
  const previous = followPdf.last;
  if (state.index > 0 && previous !== undefined && state.index >= previous) {
    let liveAt = spans.findIndex((span) => span.classList.contains("live"));
    if (liveAt < 0 && followPdf.anchor) {
      liveAt = spans.findIndex((span) => span.dataset.t === followPdf.anchor && span.closest(".pdf-page") && span.closest(".pdf-page").id === followPdf.page);
    }
    if (liveAt >= 0 && !prefer) {
      let tokenAt = 0;
      while (tokenAt < owner.length && owner[tokenAt] <= liveAt) tokenAt += 1;
      start = tokenAt;
    }
  }
  followPdf.last = state.index;
  const find = (needle) => {
    for (let i = start; i <= flat.length - needle.length; i += 1) {
      if (needle.every((token, j) => flat[i + j] === token)) return i;
    }
    return -1;
  };
  let hit = find(want);
  /* Avstavning och sidnummer kan bryta en lång träff. En kortare början räcker för att inte tappa bort sig. */
  for (const length of [6, 4]) {
    if (hit >= 0 || whole.length <= length) break;
    want = whole.slice(0, length);
    hit = find(want);
  }
  if (hit < 0) {
    spans.forEach((span) => span.classList.remove("live"));
    const box = document.querySelector("#pdf-view .pdf-region");
    if (box) box.remove();
    return;
  }
  const live = new Set();
  /* Följ sedan meningen till slutet, och hoppa över upp till tre främmande ord. */
  let end = hit + want.length - 1;
  for (let i = end + 1, j = want.length; i < flat.length && j < whole.length; i += 1) {
    if (flat[i] === whole[j]) {
      end = i;
      j += 1;
    } else if (i - end > 3) {
      j += 1;
      i = end;
    }
  }
  for (let i = hit; i <= end; i += 1) live.add(used[owner[i]]);
  spans.forEach((span) => span.classList.toggle("live", live.has(span)));
  const last = used[owner[end]];
  followPdf.anchor = last ? last.dataset.t : "";
  followPdf.page = last && last.closest(".pdf-page") ? last.closest(".pdf-page").id : "";
  const host = used[owner[hit]].closest(".pdf-page");
  const pos = host ? pdfPageNo(host) : 0;
  if (pos && pos >= state.pdfAt + READ_AHEAD - 2) {
    state.pdfAt = pos;
    extendPdfOnly();
  }
  placePdfRegion();
}

function extendPdfOnly() {
  const scroll = document.querySelector("#pdf-scroll");
  if (!scroll || !state.original || state.original.kind !== "pages") return;
  const pages = state.original.pages || [];
  const from = Math.min(Math.max(1, state.pdfAt), pages.length || 1);
  extendPdf(scroll, pages, from);
  loadPageWords(from);
}

function showStartPage() {
  paintOriginal();
}

function paintOriginal() {
  const view = document.querySelector("#pdf-view");
  const pictures = showsPictures() && state.original && state.original.kind === "pages";
  document.body.classList.toggle("original-mode", Boolean(pictures));
  if (!view) return;
  view.hidden = !pictures;
  if (!pictures) {
    const drawer = document.querySelector("#read-drawer");
    if (drawer && !drawer.hidden && drawer.dataset.picked !== "1") setDrawerOpen(false);
    return;
  }
  const pages = state.original.pages || [];
  const scroll = document.querySelector("#pdf-scroll");
  const count = document.querySelector("#pdf-page-count");
  if (count) count.textContent = `/ ${pages.length || 1}`;
  const start = Math.max(1, Number(state.original.start_page) || 1);
  const land = `${state.book && state.book.book_id}:${start}`;
  if (state.pdfJump) {
    state.pdfAt = state.pdfJump;
    state.pdfJumpPage = state.pdfJump;
    state.pdfJump = 0;
    view.dataset.landed = land;
  } else if (view.dataset.landed !== land) {
    view.dataset.landed = land;
    state.pdfAt = start;
  }
  if (!state.pdfAt) state.pdfAt = start;
  const from = Math.min(Math.max(1, state.pdfAt), pages.length || 1);
  if (scroll) extendPdf(scroll, pages, from);
  const jump = state.pdfJumpPage || 0;
  state.pdfJumpPage = 0;
  const landAt = jump || (scroll && scroll.dataset.scrolled !== land ? start : 0);
  const target = landAt ? view.querySelector(`#pdf-page-${landAt}`) : null;
  if (target && scroll) {
    scroll.dataset.scrolled = land;
    if (!pdfPageInView(scroll, target)) scroll.scrollTop = target.offsetTop;
  }
  loadPageWords(from);
  ensureIndex();
}

function pdfPageNo(node) {
  return Number(String((node && node.id) || "").replace("pdf-page-", "")) || 0;
}

function pdfPageInView(scroll, page) {
  const top = page.offsetTop - scroll.scrollTop;
  const bottom = top + page.offsetHeight;
  return bottom > scroll.clientHeight * 0.25 && top < scroll.clientHeight * 0.75;
}

function keepPdfAnchor(change) {
  const scroll = document.querySelector("#pdf-scroll");
  const anchor = scroll
    ? [...scroll.querySelectorAll(".pdf-page")].find((node) => node.offsetTop + node.offsetHeight > scroll.scrollTop)
    : null;
  if (!anchor) {
    change();
    return;
  }
  const share = (scroll.scrollTop - anchor.offsetTop) / Math.max(1, anchor.offsetHeight);
  change();
  if (!anchor.isConnected) return;
  const next = Math.round(anchor.offsetTop + share * anchor.offsetHeight);
  if (Math.abs(next - scroll.scrollTop) > 1) scroll.scrollTop = next;
}

function pageFigure(page) {
  const position = Number(page.position);
  return `<figure class="pdf-page" id="pdf-page-${position}" data-turn="${state.pdfTurn}"><div class="pdf-sheet"><img alt="${esc(t("read.page_n", { n: position }))}" data-image="${esc(page.path)}"${sizeAttrs(page)} /><div class="pdf-text" data-page="${position}"></div></div><p class="leaf-no">${position}</p></figure>`;
}

function extendPdf(scroll, pages, from) {
  const wantStart = Math.max(1, from - 1);
  const wantEnd = Math.min(pages.length, from + READ_AHEAD);
  const have = [...scroll.querySelectorAll(".pdf-page")];
  const first = have.length ? pdfPageNo(have[0]) : 0;
  const last = have.length ? pdfPageNo(have[have.length - 1]) : 0;
  const book = state.book && state.book.book_id;
  if (!have.length || scroll.dataset.book !== book || wantStart > last + 1 || wantEnd < first - 1) {
    scroll.dataset.book = book || "";
    scroll.innerHTML = pages.slice(wantStart - 1, wantEnd).map(pageFigure).join("");
    for (const img of scroll.querySelectorAll("img[data-image]")) loadImage(img);
    applyPdfZoom();
    paintPostIts();
    return;
  }
  const figures = (from, to) => {
    const out = [];
    for (let number = from; number <= to; number += 1) {
      if (pages[number - 1]) out.push(pageFigure(pages[number - 1]));
    }
    return out.join("");
  };
  const view = scroll.clientHeight;
  keepPdfAnchor(() => {
    if (wantStart < first) scroll.insertAdjacentHTML("afterbegin", figures(wantStart, first - 1));
    if (wantEnd > last) scroll.insertAdjacentHTML("beforeend", figures(last + 1, wantEnd));
    for (const node of [...scroll.querySelectorAll(".pdf-page")]) {
      if (pdfPageNo(node) >= wantStart - READ_AHEAD) break;
      if (node.offsetTop + node.offsetHeight >= scroll.scrollTop - view) break;
      node.remove();
    }
    const kept = [...scroll.querySelectorAll(".pdf-page")];
    for (let at = kept.length - 1; at >= 0; at -= 1) {
      const node = kept[at];
      if (pdfPageNo(node) <= wantEnd + READ_AHEAD) break;
      if (node.offsetTop <= scroll.scrollTop + view * 2) break;
      node.remove();
    }
    for (const img of scroll.querySelectorAll("img[data-image]:not([src])")) loadImage(img);
    applyPdfZoom();
    paintPostIts();
  });
}

function ensureIndex() {
  if (!document.body.classList.contains("reader")) return;
  const drawer = document.querySelector("#read-drawer");
  if (!drawer || drawer.dataset.userClosed === "1") {
    paintReadDrawer();
    return;
  }
  const was = drawer.hidden;
  setDrawerOpen(true);
  if (was) setDrawerTab("index");
  else paintReadDrawer();
}

async function loadOriginal() {
  if (state.mode !== "original" || !hasOriginal()) {
    renderMode();
    return;
  }
  const bookId = state.book.book_id;
  const chapter = state.chapter;
  const key = `${bookId}:${chapter}`;
  if (state.original && state.originalKey === key) {
    renderMode();
    return;
  }
  const samePages = state.original && state.original.kind === "pages" && state.originalKey.startsWith(`${bookId}:`);
  if (!samePages) state.original = null;
  renderMode();
  const payload = await window.skald.original(bookId, chapter);
  if (!state.book || state.book.book_id !== bookId || state.chapter !== chapter || state.mode !== "original") return;
  if (!payload || !payload.ok) {
    state.original = { kind: "text" };
    oops((payload && payload.error) || t("orig.failed"));
    renderMode();
    return;
  }
  state.original = payload;
  state.originalKey = key;
  if (payload.kind !== "text") renderOriginal(payload, bookId);
  renderMode();
  showStartPage();
}

function resetOriginal() {
  clearImages();
  state.original = null;
  state.originalKey = "";
}

async function setMode(mode) {
  if (mode === state.mode) return;
  state.mode = mode;
  if (mode !== "film") sessionStorage.setItem("skald.mode", mode);
  if (mode === "film" || mode === "karaoke") {
    renderMode();
    if (mode === "karaoke") paintBook();
    return;
  }
  if (state.original && state.originalKey === `${state.book && state.book.book_id}:${state.chapter}`) {
    renderMode();
    showStartPage();
    return;
  }
  await loadOriginal();
}

function pagesPerView() {
  if (document.body.classList.contains("reader") && window.innerWidth >= 720) return 2;
  return window.matchMedia("(max-width: 980px)").matches ? 1 : 2;
}

function savedPlace() {
  try {
    const place = JSON.parse(localStorage.getItem("hogl.place") || "null");
    if (!place || !place.book) return null;
    return place;
  } catch {
    return null;
  }
}

function readMarks() {
  try {
    const marks = JSON.parse(localStorage.getItem("hogl.marks") || "{}");
    return marks && typeof marks === "object" ? marks : {};
  } catch {
    return {};
  }
}

function placeFor(bookId) {
  const marks = readMarks();
  const own = marks[bookId];
  if (own && Number.isFinite(Number(own.chapter))) return own;
  const last = savedPlace();
  if (last && last.book === bookId) return last;
  return null;
}

function rememberPlace() {
  if (!state.book) return;
  const place = {
    book: state.book.book_id,
    chapter: state.chapter,
    index: state.index,
    spread: state.spread,
  };
  localStorage.setItem("hogl.place", JSON.stringify(place));
  const marks = readMarks();
  marks[state.book.book_id] = place;
  localStorage.setItem("hogl.marks", JSON.stringify(marks));
  state.resume = place;
}

function paginate(html) {
  const measure = document.querySelector("#leaf-measure");
  const leaf = document.querySelector("#leaf-left");
  const box = getComputedStyle(leaf);
  const width = Math.max(280, (leaf.clientWidth || 360) - parseFloat(box.paddingLeft) - parseFloat(box.paddingRight));
  measure.style.width = `${width}px`;
  measure.innerHTML = `<div class="sentences">${html}</div>`;
  const style = getComputedStyle(leaf);
  const limit = Math.max(160, leaf.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - 28);
  const nodes = [...measure.querySelectorAll(".sentence")];
  if (!nodes.length) {
    measure.innerHTML = "";
    return [{ indices: [], html }];
  }
  const groups = [];
  let start = 0;
  let origin = nodes[0].offsetTop;
  nodes.forEach((node, index) => {
    const bottom = node.offsetTop + node.offsetHeight - origin;
    if (index > start && bottom > limit) {
      groups.push(nodes.slice(start, index));
      start = index;
      origin = node.offsetTop;
    }
  });
  groups.push(nodes.slice(start));
  measure.innerHTML = "";
  return groups.map((group) => {
    const indices = group.map((node) => Number(node.dataset.index));
    return { indices, html: htmlFor(indices) };
  });
}

function htmlFor(indices) {
  let html = "";
  let open = false;
  indices.forEach((index) => {
    const segment = state.segments[index];
    if (!segment) return;
    [html, open] = appendSegment(html, open, segment, index);
  });
  if (open) html += "</p>";
  return html;
}

function scanPages() {
  if (!showsPictures()) return null;
  if (state.original.kind === "pages") {
    return (state.original.pages || []).map((page) => ({
      indices: [],
      html: `<figure class="original-page"><img alt="${esc(t("read.page_n", { n: Number(page.position) }))}" data-image="${esc(page.path)}"${sizeAttrs(page)} /></figure>`,
    }));
  }
  if (state.original.kind === "flow") {
    const blocks = state.original.blocks || [];
    if (!blocks.length) return null;
    return blocks.map((block) => ({
      indices: [],
      html: block.kind === "figure"
        ? `<figure class="original-figure"><img alt="${esc(t("read.picture_alt"))}" data-image="${esc(block.path)}"${sizeAttrs(block)} /></figure>`
        : `<p>${esc(block.text)}</p>`,
    }));
  }
  return null;
}

function pageOfSentence(index) {
  return state.textPages.findIndex((page) => page.indices.includes(index));
}

function paintBook(direction) {
  if (document.body.classList.contains("original-mode") || document.body.classList.contains("film-mode")) return;
  const scanned = scanPages();
  const pages = scanned || state.textPages;
  if (!pages.length) pages.push({ indices: [], html: "" });
  const step = pagesPerView();
  const at = scanned ? -1 : pageOfSentence(state.index);
  if (at >= 0) {
    const seen = at >= state.spread && at < state.spread + step;
    if (state.pinned && seen) state.pinned = false;
    if (!state.pinned && at >= state.spread + step) {
      direction = direction || "turn-next";
      state.spread = at - (at % step);
    }
  }
  const max = Math.max(0, pages.length - step);
  state.spread = Math.max(0, Math.min(max, state.spread - (state.spread % step)));
  const left = pages[state.spread];
  const right = step === 2 ? pages[state.spread + 1] : null;
  const leaf = (page, number) => {
    if (!page) return `<p class="leaf-no">${number}</p>`;
    return `<div class="sentences">${page.html}</div><p class="leaf-no">${number}</p>`;
  };
  document.querySelector("#leaf-left").innerHTML = leaf(left, state.spread + 1);
  document.querySelector("#leaf-right").innerHTML = leaf(right, state.spread + 2);
  const firstPage = pages[0];
  const lastPage = pages[pages.length - 1];
  const moreBefore = !scanned && firstPage.indices.length && Math.min(...firstPage.indices) > 0;
  const moreAfter = !scanned && lastPage.indices.length && Math.max(...lastPage.indices) < state.segments.length - 1;
  document.querySelector("#turn-back").disabled = state.spread <= 0 && !moreBefore;
  document.querySelector("#turn-forward").disabled = state.spread + step >= pages.length && !moreAfter;
  for (const img of document.querySelectorAll("#book img[data-image]")) loadImage(img);
  paintMarks();
  const quire = document.querySelector("#quire");
  if (direction && !reducedMotion.matches) {
    quire.classList.remove("turn-next", "turn-back");
    void quire.offsetWidth;
    quire.classList.add(direction);
    window.setTimeout(() => quire.classList.remove(direction), 460);
  }
}

function turnPage(delta) {
  const pages = scanPages() || state.textPages;
  const step = pagesPerView();
  const max = Math.max(0, pages.length - step);
  const next = Math.max(0, Math.min(max, state.spread + delta));
  if (next === state.spread) {
    if (delta > 0) {
      const last = pages[pages.length - 1];
      const lastIndex = last && last.indices.length ? Math.max(...last.indices) : -1;
      if (lastIndex >= 0 && lastIndex < state.segments.length - 1) {
        state.index = lastIndex + 1;
        state.pinned = false;
        renderPage.key = "";
        renderPage();
      }
    } else if (delta < 0) {
      const first = pages[0];
      const firstIndex = first && first.indices.length ? Math.min(...first.indices) : 0;
      if (firstIndex > 0) {
        state.index = firstIndex - 1;
        state.pinned = false;
        renderPage.key = "";
        renderPage();
      }
    }
    return;
  }
  state.pinned = true;
  const direction = next > state.spread ? "turn-next" : "turn-back";
  state.spread = next;
  paintBook(direction);
}

function pointAtSentence() {
  const nodes = document.querySelectorAll("#book .sentence");
  if (!nodes.length) return false;
  let found = false;
  nodes.forEach((node) => {
    const on = Number(node.dataset.index) === state.index;
    if (on) found = true;
    node.classList.toggle("now", on);
    if (on) node.setAttribute("aria-current", "true");
    else node.removeAttribute("aria-current");
  });
  const current = document.querySelector("#book .sentence.now");
  const segment = state.segments[state.index];
  if (current && segment && !current.querySelector(".word")) {
    const words = String(segment.text || "").split(/\s+/).filter(Boolean);
    current.innerHTML = words.map((word) => `<span class="word">${esc(word)}</span>`).join(" ");
  }
  placeSpeakLine();
  return found;
}

/* Vem som läser, och var i kapitlet. Rubriken räknas inte som en mening. */
function paintPlace() {
  const segment = state.segments[state.index];
  const voice = segment ? voiceLabel(segment.voice_name) : "";
  nowEl.textContent = segment
    ? `${speakerLine(segment)}${voice ? t("read.voice", { voice }) : ""}`
    : "";
  const counted = (item) => !(item.heading || isSourceHeading(item));
  const total = state.segments.filter(counted).length;
  const at = state.segments.slice(0, state.index + 1).filter(counted).length;
  if (!total) progressEl.textContent = "";
  else progressEl.textContent = at ? t("read.sentence_of", { at, total }) : t("read.heading_count", { count: total });
  state.place = total ? { at, total } : null;
  paintMormor();
}

function renderPage() {
  const book = state.book;
  if (!book) return;
  const chapter = state.chapters.find((item) => item.position === state.chapter);
  const quiet = document.body.classList.contains("original-mode") || document.body.classList.contains("film-mode");
  const rangeStart = Math.max(0, state.index - 6);
  const rangeEnd = Math.min(state.segments.length, rangeStart + 36);
  const laid = quiet
    ? `quiet:${book.book_id}:${state.chapter}`
    : `${book.book_id}:${state.chapter}:${rangeStart}:${rangeEnd}:${readZoom()}`;
  const holding = renderPage.key === laid && state.textPages.length;
  const at = holding ? pageOfSentence(state.index) : -1;
  const step = pagesPerView();
  if (holding && at >= 0) {
    const seen = at >= state.spread && at < state.spread + step;
    if (!seen) {
      state.spread = at - (at % step);
      paintBook();
    }
    pointAtSentence();
    paintPlace();
    rememberPlace();
    followPdf();
    paintSlip();
    paintReadDrawer();
    return;
  }
  document.querySelector("#kicker").textContent = book.language === "en" ? t("read.lang.en") : t("read.lang.sv");
  document.querySelector("#book-title").textContent = book.title;
  document.querySelector("#about").textContent = book.about || "";
  document.querySelector("#chapter-title").textContent = chapter ? chapter.title : "";
  const title = chapter ? chapter.title : "";
  if (quiet) {
    renderPage.key = laid;
    state.textPages = [];
    paintPlace();
    playEl.disabled = !state.segments.length;
    const positions = state.chapters.map((item) => item.position);
    const chapterAt = positions.indexOf(state.chapter);
    document.querySelector("#prev").disabled = state.index <= 0 && chapterAt <= 0;
    document.querySelector("#next").disabled = (!state.segments.length || state.index >= state.segments.length - 1) && chapterAt >= positions.length - 1;
    rememberPlace();
    followPdf();
    paintSlip();
    paintReadDrawer();
    return;
  }
  let html = "";
  let open = false;
  for (let index = rangeStart; index < rangeEnd; index += 1) {
    [html, open] = appendSegment(html, open, state.segments[index], index);
  }
  if (open) html += "</p>";
  stopFollow();
  renderPage.key = laid;
  state.textPages = paginate(html);
  paintBook();
  placeSpeakLine();
  const shown = state.segments.filter((item, index) => !(index === 0 && item.text === title));
  paintPlace();
  playEl.disabled = !state.segments.length;
  const positions = state.chapters.map((item) => item.position);
  const chapterAt = positions.indexOf(state.chapter);
  document.querySelector("#prev").disabled = state.index <= 0 && chapterAt <= 0;
  document.querySelector("#next").disabled = (!state.segments.length || state.index >= state.segments.length - 1) && chapterAt >= positions.length - 1;
  const readingTitle = shown.length && state.index === 0 && state.segments[0] && state.segments[0].text === title;
  document.querySelector("#chapter-title").classList.toggle("now-title", Boolean(readingTitle && state.playing));
  rememberPlace();
  followPdf();
  paintSlip();
  paintReadDrawer();
  if (!renderPage.pending) {
    renderPage.pending = true;
    requestAnimationFrame(() => {
      renderPage.pending = false;
      const leaf = document.querySelector("#leaf-left");
      const height = leaf ? leaf.clientHeight : 0;
      const width = leaf ? leaf.clientWidth : 0;
      if (state.segments.length && ((height && height !== renderPage.height) || (width && width !== renderPage.width))) {
        renderPage.height = height;
        renderPage.width = width;
        renderPage.key = "";
        renderPage();
      }
    });
  }
}

let chapterLoad = 0;

async function loadChapter() {
  if (!state.book) return;
  const load = ++chapterLoad;
  const loading = t("read.loading_chapter");
  say(loading);
  const left = document.querySelector("#leaf-left");
  if (left && !left.querySelector(".sentence")) {
    left.innerHTML = `<div class="sentences"><p>${esc(loading)}</p></div>`;
  }
  const prepared = await window.skald.prepare(state.book.book_id, state.chapter);
  if (load !== chapterLoad) return;
  if (!prepared.ok) {
    oops(prepared.error || t("read.chapter_failed"));
    state.segments = [];
    renderPage();
    return;
  }
  state.segments = prepared.segments || [];
  state.index = 0;
  state.spread = 0;
  state.pinned = false;
  const place = state.resume;
  if (place && place.book === state.book.book_id && Number(place.chapter) === Number(state.chapter)) {
    const last = Math.max(0, state.segments.length - 1);
    state.index = Math.min(Math.max(0, Number(place.index) || 0), last);
    state.spread = Math.max(0, Number(place.spread) || 0);
    state.resume = null;
  }
  if (prepared.cast) state.cast = prepared.cast;
  renderCast();
  renderPage();
  window.setTimeout(() => {
    renderPage.height = 0;
    renderPage.width = 0;
    renderPage.key = "";
    if (state.segments.length) renderPage();
  }, 240);
  if (sayRaw === loading) say("");
  loadOriginal();
  await loadArtifacts();
  await loadMarks();
}

async function openBook(id, preferred) {
  const payload = await window.skald.book(id);
  if (!payload.ok) {
    oops(payload.error || t("read.book_failed"));
    return;
  }
  if (!state.book || state.book.book_id !== payload.book.book_id) {
    resetOriginal();
    state.pageWords = null;
    const drawer = document.querySelector("#read-drawer");
    if (drawer) {
      drawer.dataset.userClosed = "";
      drawer.dataset.picked = "";
    }
  }
  state.book = payload.book;
  deskSay("ready");
  paintRank(payload.book);
  state.cues = [];
  if (payload.book.media_kind === "video" || payload.book.media_kind === "audio") {
    state.mode = "film";
    if (window.skald.media) {
      const media = await window.skald.media(payload.book.book_id);
      if (media && media.ok) state.cues = media.cues || [];
    }
  } else if (payload.book.original_kind === "pages" && document.querySelector("#pdf-chrome").checked) {
    state.mode = "original";
  } else if (payload.book.original_kind === "pages") {
    state.mode = "karaoke";
  } else if (state.mode === "film" || state.mode === "original") {
    state.mode = sessionStorage.getItem("skald.mode") === "original" ? "original" : "karaoke";
  }
  state.chapters = payload.chapters || [];
  state.cast = payload.cast || [];
  const positions = state.chapters.map((chapter) => chapter.position);
  const place = placeFor(payload.book.book_id);
  if (place) {
    state.resume = place;
    preferred = Number(place.chapter) || preferred;
  }
  state.chapter = positions.includes(preferred) ? preferred : payload.book.suggested_position || positions[0] || 1;
  showSpread(true);
  renderContents();
  renderMode();
  showCover(document.querySelector("#cover"), payload.book.cover_path);
  renderChapters();
  renderCast();
  await loadNotes();
  await loadChapter();
}

async function refreshBooks() {
  const payload = await window.skald.books();
  if (!payload.ok) {
    oops(payload.error || t("read.library_failed"));
    return;
  }
  state.books = arrangeShelf(payload.books || []);
  renderShelfTabs();
  renderBooks();
}

async function takeIn(payload) {
  if (!payload || payload.cancelled) return;
  if (!payload.ok) {
    oops(payload.error || t("read.text_failed"));
    return;
  }
  say(payload.book.analysis === "ai" ? t("read.analysis.ai") : t("read.analysis.split"));
  await refreshBooks();
  await openBook(payload.book.book_id);
}

/* Spela eller Pausa, i boken och i den lilla läsaren. */
function paintPlayLabels() {
  const whole = state.mode === "original" || document.body.classList.contains("original-mode");
  playEl.textContent = state.playing ? t("common.pause") : (whole ? t("common.play") : t("common.play_chapter"));
  const slipPlay = document.querySelector("#slip-play");
  if (slipPlay) slipPlay.textContent = state.playing ? t("common.pause") : t("common.play");
}

function setPlaying(on) {
  state.playing = on;
  paintPlayLabels();
  if (on) deskSay("");
  paintMormor();
}

let releaseAudio = null;

function stopAudio() {
  stopFollow();
  const audio = state.audio;
  const release = releaseAudio;
  releaseAudio = null;
  if (audio) {
    audio.onended = null;
    audio.pause();
    state.audio = null;
  }
  if (release) release();
}

function readGain() {
  return Math.min(1, Math.max(0, savedNumber("hogl.gain", 0.85)));
}

function applyGain(value) {
  const gain = Math.min(1, Math.max(0, Math.round(Number(value)) / 100));
  state.gain = gain;
  localStorage.setItem("hogl.gain", String(gain));
  if (state.audio) state.audio.volume = gain;
  const slider = document.querySelector("#voice-gain");
  const label = document.querySelector("#voice-gain-label");
  if (slider) slider.value = String(Math.round(gain * 100));
  if (label) label.textContent = String(Math.round(gain * 100));
}

function readZoom() {
  return Math.min(3, Math.max(0.5, Math.round(savedNumber("hogl.zoom", 1) * 10) / 10));
}

function applyZoom(next) {
  const zoom = Math.min(3, Math.max(0.5, Math.round(Number(next) * 10) / 10));
  document.documentElement.style.setProperty("--text-zoom", String(zoom));
  localStorage.setItem("hogl.zoom", String(zoom));
  const label = document.querySelector("#zoom-label");
  if (label) label.textContent = t("percent", { n: Math.round(zoom * 100) });
  relayPages();
}

/* Lägger om sidorna när textens mått har ändrats: storlek, typsnitt eller papper. */
function relayPages() {
  const body = document.body.classList;
  if (state.book && state.segments.length && body.contains("reader") && !body.contains("original-mode") && !body.contains("film-mode")) {
    renderPage.height = 0;
    renderPage.width = 0;
    renderPage.key = "";
    renderPage();
    return;
  }
  placeSpeakLine();
}

function readSpeed() {
  return Math.min(2, Math.max(0.5, Math.round(savedNumber("hogl.speed", 1) * 20) / 20));
}

function speedLabel(value) {
  return `${I18n.num(value, 2)}×`;
}

let tempoWait = 0;
let tempoGen = 0;

function scheduleTempo() {
  const gen = ++tempoGen;
  window.clearTimeout(tempoWait);
  tempoWait = window.setTimeout(async () => {
    if (gen !== tempoGen || !state.playing) return;
    const index = state.index;
    await stop();
    if (gen !== tempoGen) return;
    state.index = index;
    await play();
  }, 280);
}

function applySpeed(value) {
  const speed = Math.min(2, Math.max(0.5, Math.round(Number(value) * 20) / 20));
  const changed = speed !== state.speed;
  state.speed = speed;
  localStorage.setItem("hogl.speed", String(speed));
  if (changed && state.playing) scheduleTempo();
  const button = document.querySelector("#speed");
  const range = document.querySelector("#speed-range");
  if (button) button.textContent = speedLabel(speed);
  if (range) range.value = String(speed);
  for (const pick of document.querySelectorAll("[data-speed]")) {
    pick.setAttribute("aria-pressed", Number(pick.dataset.speed) === speed ? "true" : "false");
  }
}

function setReading(on) {
  state.reading = on;
  document.body.classList.toggle("reading", on);
  const button = document.querySelector("#reading-mode");
  if (!button) return;
  button.textContent = on ? t("read.reading_mode_off") : t("read.reading_mode");
  button.setAttribute("aria-pressed", on ? "true" : "false");
}

function playBytes(bytes, token, onAudio) {
  return new Promise((resolve, reject) => {
    const data = bytes && bytes.byteLength ? bytes : null;
    if (!data) {
      reject(new Error(t("sound.no_file")));
      return;
    }
    const url = URL.createObjectURL(new Blob([data], { type: "audio/wav" }));
    const audio = new Audio(url);
    audio.preservesPitch = true;
    audio.playbackRate = 1;
    audio.volume = state.gain;
    state.audio = audio;
    if (onAudio) onAudio(audio, data);
    let settled = false;
    const done = (failed) => {
      if (settled) return;
      settled = true;
      if (releaseAudio === done) releaseAudio = null;
      URL.revokeObjectURL(url);
      if (state.audio === audio) state.audio = null;
      if (failed) reject(failed);
      else resolve();
    };
    releaseAudio = done;
    audio.onended = () => done();
    audio.onerror = () => done(new Error(t("sound.play_failed")));
    audio.play().catch((error) => done(new Error(error && error.message ? error.message : t("sound.blocked"))));
    if (token !== state.token) done();
  });
}

function speakInBrowser(job, token) {
  const sentence = document.querySelector(document.body.classList.contains("slip") ? "#slip-paper .sentence.now" : "#book .sentence.now");
  const words = sentence ? [...sentence.querySelectorAll(".word")] : [];
  const estimate = Math.max(900, (words.length || 1) * 420 / (state.speed || 1));
  const ends = words.length ? wordEnds(words) : [];
  const started = performance.now();
  let timer = 0;
  const tick = () => {
    if (token !== state.token || !words.length) return;
    const share = Math.min(0.999, (performance.now() - started) / estimate);
    const at = ends.findIndex((end) => share < end);
    setWord(at < 0 ? words.length - 1 : at);
    follow.words = words;
  };
  return new Promise((resolve) => {
    const utter = new SpeechSynthesisUtterance(String(job.text || ""));
    const lang = String(job.language || "sv").startsWith("en") ? "en" : "sv";
    const browserVoices = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    const chosen = browserVoices.find((voice) => voice.name === job.voice)
      || browserVoices.find((voice) => String(voice.lang || "").toLowerCase().startsWith(lang))
      || null;
    if (chosen) utter.voice = chosen;
    utter.lang = chosen ? chosen.lang : (lang === "en" ? "en-US" : "sv-SE");
    utter.rate = state.speed || 1;
    utter.volume = state.gain;
    timer = window.setInterval(tick, 80);
    const finish = () => {
      window.clearInterval(timer);
      resolve();
    };
    utter.onend = finish;
    utter.onerror = finish;
    if (!window.speechSynthesis) {
      finish();
      return;
    }
    speechSynthesis.speak(utter);
  });
}

const clipAhead = new Map();

function speakJob(segment) {
  return {
    text: segment.text,
    voice: segment.voice_name,
    rate: segment.rate,
    volume: segment.volume,
    emotion: segment.emotion,
    language: state.book.language || "sv",
    tempo: state.speed || 1,
  };
}

function prefetchClips(from, token) {
  const end = Math.min(state.segments.length, from + READ_AHEAD);
  for (let index = from; index < end; index += 1) {
    if (clipAhead.has(index)) continue;
    clipAhead.set(index, window.skald.speak(speakJob(state.segments[index])));
  }
  for (const key of [...clipAhead.keys()]) {
    if (key < from - 1 || key >= end) clipAhead.delete(key);
  }
  return token;
}

async function stop() {
  rememberPlace();
  chapterLoad += 1;
  clipAhead.clear();
  state.token += 1;
  if (window.speechSynthesis) speechSynthesis.cancel();
  stopAudio();
  if (cancelWait) cancelWait();
  await window.skald.stop();
  const was = state.playing;
  setPlaying(false);
  if (was) deskSay("paused");
}

function sectionText() {
  const segment = state.segments[state.index];
  return segment ? segment.text : "";
}

function renderArtifacts(rows) {
  const host = document.querySelector("#artifacts");
  state.artifacts = rows || [];
  host.innerHTML = state.artifacts.map((row) => `<details class="artifact" open><summary>${esc(row.title)}</summary><p>${esc(row.body)}</p><button type="button" data-download="${esc(row.artifact_id)}">${esc(t("ask.download"))}</button></details>`).join("");
}

function paintMarks() {
  const quotes = (state.marks || []).filter((mark) => mark.kind === "highlight").map((mark) => mark.quote);
  const root = document.querySelector("#book");
  if (!root || !quotes.length) return;
  for (const quote of quotes) wrapQuote(root, quote);
}

function wrapQuote(root, quote) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  const starts = [];
  let text = "";
  while (walker.nextNode()) {
    if (walker.currentNode.parentElement && walker.currentNode.parentElement.closest("mark")) continue;
    starts.push(text.length);
    text += walker.currentNode.nodeValue;
    nodes.push(walker.currentNode);
  }
  const at = text.indexOf(quote);
  if (at < 0) return;
  const end = at + quote.length;
  nodes.forEach((node, index) => {
    const from = starts[index];
    const to = from + node.nodeValue.length;
    if (to <= at || from >= end) return;
    const range = document.createRange();
    range.setStart(node, Math.max(0, at - from));
    range.setEnd(node, Math.min(node.nodeValue.length, end - from));
    const mark = document.createElement("mark");
    mark.className = "ink";
    try { range.surroundContents(mark); } catch { /* nästa textnod */ }
  });
}

function tableHtml(markdown) {
  const rows = String(markdown || "").split("\n").map((line) => line.trim()).filter((line) => line.startsWith("|"));
  const body = rows.filter((line) => !/^\|\s*-+/.test(line));
  if (body.length < 2) return "";
  const cells = (line) => line.split("|").slice(1, -1).map((cell) => `<td>${esc(cell.trim())}</td>`).join("");
  return `<table><thead><tr>${cells(body[0]).replaceAll("<td>", "<th>").replaceAll("</td>", "</th>")}</tr></thead><tbody>${body.slice(1).map((line) => `<tr>${cells(line)}</tr>`).join("")}</tbody></table>`;
}

function copilotSay(text, who) {
  const log = document.querySelector("#copilot-log");
  const table = who === "ai" ? tableHtml(text) : "";
  const node = document.createElement("div");
  node.className = who === "ai" ? "said-ai" : "said-you";
  node.innerHTML = `<p class="who">${who === "ai" ? "AI" : esc(t("common.you"))}</p>${table || `<p>${esc(text)}</p>`}`;
  log.appendChild(node);
  log.scrollTop = log.scrollHeight;
}

function openCopilot(quote) {
  const words = selectedPdfWords();
  const page = (words[0] && words[0].closest(".pdf-page")) || pageInView();
  markPicked(words);
  state.pageText = page ? pageReading(page) : "";
  const marked = words.length ? words.map((word) => word.textContent).join(" ").replace(/\s+/g, " ").trim() : quote;
  state.quote = marked || state.pageText.slice(0, 800);
  const shown = state.pageText ? t("ai.page_included", { quote: state.quote }) : state.quote;
  document.querySelector("#copilot-quote").textContent = shown.slice(0, 280);
  document.querySelector("#copilot").hidden = false;
  document.querySelector("#mark-menu").hidden = true;
  document.querySelector("#copilot-prompt").focus();
}

async function loadMarks() {
  if (!state.book || !window.skald.marks) return;
  const payload = await window.skald.marks(state.book.book_id, state.chapter);
  state.marks = payload.ok ? payload.marks || [] : [];
  paintMarks();
  const notes = state.marks.filter((mark) => mark.kind !== "highlight" || mark.comment || mark.body);
  if (!notes.length) return;
  const host = document.querySelector("#artifacts");
  notes.forEach((mark) => {
    const item = document.createElement("details");
    item.className = "artifact";
    item.open = true;
    const title = mark.kind === "note" ? t("common.note") : mark.kind === "highlight" ? t("common.highlight") : mark.kind === "table" ? t("mark.kind.table") : mark.kind === "search" ? t("mark.kind.search") : t("mark.kind.rewrite");
    item.innerHTML = `<summary>${esc(title)}</summary><p>${esc(mark.comment || mark.quote)}</p>${mark.body ? `<p>${esc(mark.body)}</p>` : ""}`;
    host.appendChild(item);
  });
}

function noteLabel(note) {
  const text = String(note.comment || note.quote || "").trim();
  return text.length > 72 ? `${text.slice(0, 69)}…` : text || t("common.note");
}

async function loadNotes() {
  if (!state.book || !window.skald.notes) return;
  const payload = await window.skald.notes(state.book.book_id);
  state.notes = payload.ok ? payload.notes || [] : [];
  const list = document.querySelector("#drawer-index-list");
  if (list) list.dataset.key = "";
  paintReadDrawer();
  paintPostIts();
}

function paintPostIts() {
  document.querySelectorAll(".post-it").forEach((node) => node.remove());
  for (const note of state.notes || []) {
    const page = Number(note.page_number) || 0;
    if (!page) continue;
    const host = document.querySelector(`#pdf-page-${page} .pdf-sheet`);
    if (!host) continue;
    const slip = document.createElement("aside");
    slip.className = "post-it";
    slip.dataset.note = note.mark_id;
    slip.style.top = `${Math.round((Number(note.anchor_y) || 0.12) * 100)}%`;
    slip.innerHTML = `<button type="button" class="post-it-x" aria-label="${esc(t("mark.remove"))}">×</button><p>${esc(note.comment || note.quote)}</p>`;
    host.appendChild(slip);
  }
}

async function savePostIt(page, comment, quote, anchorY) {
  if (!state.book || comment.trim().length < 2) return;
  const chapter = chapterForPage(page);
  const payload = await window.skald.addMark({
    book_id: state.book.book_id,
    chapter,
    kind: "note",
    quote: quote || t("read.page_n", { n: page }),
    comment,
    page,
    anchor_y: anchorY,
  });
  if (!payload.ok) {
    oops(payload.error || t("mark.note_failed"));
    return;
  }
  state.notes = [...(state.notes || []), payload.mark];
  const list = document.querySelector("#drawer-index-list");
  if (list) list.dataset.key = "";
  paintReadDrawer();
  paintPostIts();
  say(t("mark.note_saved"));
}

function draftPostIt(page) {
  const host = document.querySelector(`#pdf-page-${page} .pdf-sheet`);
  if (!host || host.querySelector(".post-it.drafting")) return;
  const slip = document.createElement("aside");
  slip.className = "post-it drafting";
  slip.style.top = "12%";
  slip.innerHTML = `<textarea maxlength="500" placeholder="${esc(t("common.comment"))}" aria-label="${esc(t("common.comment"))}"></textarea>`;
  host.appendChild(slip);
  const field = slip.querySelector("textarea");
  field.focus();
  let sent = false;
  const save = () => {
    if (sent) return;
    sent = true;
    const comment = field.value.trim();
    slip.remove();
    if (comment.length < 2) return;
    savePostIt(page, comment, t("read.page_n", { n: page }), 0.12);
  };
  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      field.blur();
    }
  });
  field.addEventListener("blur", save);
}

async function saveMark(kind) {
  if (!state.book || !state.quote) return;
  const place = state.notePlace || {};
  const payload = await window.skald.addMark({
    book_id: state.book.book_id,
    chapter: place.chapter || state.chapter,
    kind,
    quote: state.quote,
    comment: document.querySelector("#mark-comment").value,
    page: place.page || 0,
    anchor_y: place.y || 0,
  });
  document.querySelector("#mark-menu").hidden = true;
  document.querySelector("#mark-comment").value = "";
  if (!payload.ok) {
    oops(payload.error || t("mark.failed"));
    return;
  }
  state.marks = [...(state.marks || []), payload.mark];
  if (kind === "note") {
    state.notes = [...(state.notes || []), payload.mark];
    const list = document.querySelector("#drawer-index-list");
    if (list) list.dataset.key = "";
    paintReadDrawer();
    paintPostIts();
  }
  paintMarks();
  say(kind === "note" ? t("mark.note_saved") : t("mark.saved"));
}

async function askSelection(task) {
  if (!state.book || !state.quote) return;
  const prompt = document.querySelector("#copilot-prompt").value;
  if (task === "search") {
    const page = pageInView();
    const want = tokens(prompt || state.quote);
    const words = page ? wordsOnPage(page) : [];
    const got = words.map((word) => (tokens(word.textContent)[0] || ""));
    for (let index = 0; page && index <= got.length - want.length; index += 1) {
      if (want.length && want.every((part, step) => tokenClose(got[index + step], part))) {
        markPicked(words.slice(index, index + want.length));
        break;
      }
    }
  }
  copilotSay(prompt || (task === "search" ? t("ai.search") : task === "rewrite" ? t("ai.simplify") : t("common.ask")), "you");
  say(t("ai.thinking"));
  const payload = await window.skald.selectionAi({
    book_id: state.book.book_id,
    chapter: (state.notePlace && state.notePlace.chapter) || state.chapter,
    quote: state.quote,
    task,
    prompt,
    page_text: state.pageText || "",
  });
  if (!payload.ok) {
    oops(payload.error || t("ai.failed"));
    return;
  }
  copilotSay(payload.mark.body, "ai");
  state.marks = [...(state.marks || []), payload.mark];
  say("");
}

async function loadArtifacts() {
  if (!state.book || !window.skald.artifacts) return;
  const payload = await window.skald.artifacts(state.book.book_id, state.chapter);
  renderArtifacts(payload.ok ? payload.artifacts || [] : []);
}

async function speakNote(text) {
  const narrator = state.cast.find((person) => person.role === "narrator");
  const token = state.token;
  const said = await window.skald.speak({
    text,
    voice: narrator ? narrator.voice_name : "",
    rate: 0,
    volume: 85,
    emotion: "calm",
    language: (state.book && state.book.language) || "sv",
    tempo: state.speed || 1,
  });
  if (!said.ok || token !== state.token) return;
  if (said.web) await speakInBrowser(said.job, token);
  else await playBytes(said.audio, token);
}

async function explainPicture(img) {
  img.dataset.explained = "1";
  say(t("ask.looking"));
  const payload = await window.skald.explainImage({
    book_id: state.book.book_id,
    chapter: state.chapter,
    path: img.dataset.image,
  });
  if (!payload.ok) {
    oops(payload.error || t("ask.picture_failed"));
    return;
  }
  renderArtifacts([...(state.artifacts || []), payload.artifact]);
  await speakNote(payload.artifact.body);
  say(t("ask.picture_done"));
}

async function askAbout(kind) {
  if (!state.book) return;
  say(t("ask.thinking"));
  const payload = await window.skald.askSection({
    book_id: state.book.book_id,
    chapter: state.chapter,
    text: sectionText(),
    kind,
    question: document.querySelector("#ask-text").value,
  });
  if (!payload.ok) {
    oops(payload.error || t("ask.failed"));
    return;
  }
  renderArtifacts([...(state.artifacts || []), payload.artifact]);
  await speakNote(payload.artifact.body);
  say("");
}

let queuedChapter = null;

function queueNextChapter() {
  if (!state.book) return;
  const positions = state.chapters.map((chapter) => Number(chapter.position));
  const at = positions.indexOf(Number(state.chapter));
  const next = at >= 0 && at + 1 < positions.length ? positions[at + 1] : positions[0];
  if (!next || (queuedChapter && queuedChapter.chapter === next)) return;
  queuedChapter = { chapter: next, pending: window.skald.prepare(state.book.book_id, next) };
}

function paintRank(book) {
  const rank = document.querySelector("#rank");
  const goal = document.querySelector("#goal");
  if (!rank) return;
  if (!book) {
    rank.textContent = "";
    return;
  }
  const level = Number(book.level) || 0;
  const target = Number(book.goal_loops) || 10;
  rank.textContent = book.read ? t("rank.read", { level }) : t("rank.progress", { level, goal: target });
  if (goal && document.activeElement !== goal) goal.value = String(target);
}

function applyRank(ranked) {
  if (!state.book || !ranked) return;
  const fields = {
    goal_loops: ranked.goal_loops,
    listen_count: ranked.listen_count,
    level: ranked.level,
    read: Boolean(ranked.read),
    stamps: ranked.stamps || [],
    last_read: ranked.last_read || "",
  };
  Object.assign(state.book, fields);
  const shelf = state.books.find((item) => item.book_id === state.book.book_id);
  if (shelf) Object.assign(shelf, fields);
  paintRank(state.book);
  renderBooks();
}

async function play() {
  if (!state.book) return;
  if (state.playing) {
    await stop();
    return;
  }
  const held = state.resume;
  if (held && held.book === state.book.book_id && Number(held.chapter) === Number(state.chapter) && state.segments.length) {
    const last = Math.max(0, state.segments.length - 1);
    state.index = Math.min(Math.max(0, Number(held.index) || 0), last);
    state.spread = Math.max(0, Number(held.spread) || 0);
  }
  if (!state.segments.length) await loadChapter();
  if (!state.segments.length) return;
  if (state.index >= state.segments.length) state.index = 0;
  const token = ++state.token;
  setPlaying(true);
  /* Går rösten sönder ska boken inte bläddras igenom tyst och räknas som hörd. */
  let silent = 0;
  const failed = (message) => {
    silent += 1;
    if (silent < Math.min(3, state.segments.length)) return false;
    setPlaying(false);
    oops(message || t("sound.play_failed"));
    return true;
  };
  while (token === state.token) {
    for (let index = state.index; index < state.segments.length; index += 1) {
      if (token !== state.token) return;
      state.index = index;
      rememberPlace();
      renderPage();
      const segment = state.segments[index];
      if (index >= state.segments.length - 2) queueNextChapter();
      const pending = clipAhead.get(index);
      clipAhead.delete(index);
      const said = pending ? await pending : await window.skald.speak(speakJob(segment));
      prefetchClips(index + 1, token);
      if (token !== state.token) return;
      if (!said.ok) {
        if (failed(said.error)) return;
        continue;
      }
      try {
        if (said.web) await speakInBrowser(said.job, token);
        else await playBytes(said.audio, token, startFollow);
      } catch (error) {
        if (token !== state.token) return;
        if (failed(error && error.message)) return;
        continue;
      }
      if (token !== state.token) return;
      silent = 0;
      await wait(80);
    }
    if (token !== state.token) return;
    const positions = state.chapters.map((chapter) => Number(chapter.position));
    const at = positions.indexOf(Number(state.chapter));
    const here = {
      chapter: state.chapter,
      index: state.index,
      spread: state.spread,
    };
    let nextChapter = at >= 0 && at + 1 < positions.length ? positions[at + 1] : 0;
    if (!nextChapter) {
      const ranked = await window.skald.finishLoop(state.book.book_id);
      if (token !== state.token) {
        state.chapter = here.chapter;
        state.resume = { book: state.book.book_id, ...here };
        rememberPlace();
        return;
      }
      if (!ranked || !ranked.ok) {
        setPlaying(false);
        oops((ranked && ranked.error) || t("rank.lap_failed"));
        return;
      }
      applyRank(ranked);
      const goal = Number(ranked.goal_loops) || 10;
      const level = Number(ranked.level) || 0;
      if (level >= goal) {
        setPlaying(false);
        deskSay("done");
        say(t(ranked.just_read ? "rank.done_read" : "rank.done", { level }), { mood: "happy" });
        return;
      }
      say(`${Mormor.line("lap")} ${t("rank.lap", { level, goal })}`, { mood: "happy" });
      nextChapter = positions[0];
    }
    clipAhead.clear();
    const ready = queuedChapter && queuedChapter.chapter === nextChapter ? queuedChapter : null;
    queuedChapter = null;
    const prepared = ready ? await ready.pending : null;
    if (token !== state.token) {
      state.chapter = here.chapter;
      state.resume = { book: state.book.book_id, ...here };
      await loadChapter();
      rememberPlace();
      return;
    }
    state.chapter = nextChapter;
    state.index = 0;
    state.spread = 0;
    state.pinned = false;
    state.resume = null;
    renderChapters();
    if (prepared && prepared.ok && prepared.segments && prepared.segments.length) {
      state.segments = prepared.segments;
      if (prepared.cast) state.cast = prepared.cast;
      renderCast();
      renderPage();
      loadOriginal();
    } else {
      await loadChapter();
      if (token !== state.token) return;
      state.index = 0;
      state.resume = null;
    }
    if (!state.segments.length) {
      setPlaying(false);
      oops(t("read.chapter_failed"));
      return;
    }
  }
}

async function moveChapter(delta) {
  const positions = state.chapters.map((chapter) => chapter.position);
  const at = positions.indexOf(state.chapter);
  const nextAt = at + delta;
  if (nextAt < 0 || nextAt >= positions.length) return false;
  const was = state.playing;
  await stop();
  state.chapter = positions[nextAt];
  renderChapters();
  await loadChapter();
  if (was) await play();
  return true;
}

async function moveSentence(delta) {
  if (!state.segments.length) return;
  if (delta > 0 && state.index >= state.segments.length - 1) {
    await moveChapter(1);
    return;
  }
  if (delta < 0 && state.index <= 0) {
    await moveChapter(-1);
    return;
  }
  const next = Math.max(0, Math.min(state.segments.length - 1, state.index + delta));
  const was = state.playing;
  if (was) await stop();
  state.index = next;
  renderPage();
  if (was) await play();
}

function openSheet() {
  sheetEl.hidden = false;
  document.querySelector("#sheet-error").hidden = true;
  document.querySelector("#paste").focus();
}

function closeSheet() {
  if (sheetEl.hidden) return;
  const inside = sheetEl.contains(document.activeElement);
  sheetEl.hidden = true;
  if (inside) document.querySelector("#add").focus();
}

/* En fråga i ett eget kort. Electron har ingen window.prompt, så namn och bekräftelser ställs här. */
function askDialog({ title, text, label, value, ok, danger }) {
  const dialog = document.querySelector("#dialog");
  const input = document.querySelector("#dialog-input");
  const okButton = document.querySelector("#dialog-ok");
  if (!dialog || typeof dialog.showModal !== "function") {
    if (label) {
      let typed = null;
      try { typed = window.prompt(title, value || ""); } catch { typed = null; }
      return Promise.resolve(typed && typed.trim() ? typed.trim() : null);
    }
    return Promise.resolve(window.confirm(`${title}\n\n${text || ""}`) ? true : null);
  }
  if (dialog.open) dialog.close("");
  document.querySelector("#dialog-title").textContent = title || "";
  document.querySelector("#dialog-text").textContent = text || "";
  const labelEl = document.querySelector("#dialog-label");
  labelEl.hidden = !label;
  labelEl.textContent = label || "";
  input.hidden = !label;
  input.required = Boolean(label);
  input.value = value || "";
  okButton.textContent = ok || t("common.ok");
  okButton.value = "ok";
  okButton.classList.toggle("danger", Boolean(danger));
  dialog.returnValue = "";
  const back = document.activeElement;
  const turn = (askDialog.turn = (askDialog.turn || 0) + 1);
  return new Promise((resolve) => {
    /* close-händelsen kommer en stund efter att dialogen stängts. En sen händelse från förra frågan får inte svara på den här. */
    const closed = () => {
      if (askDialog.turn === turn && dialog.open) return;
      dialog.removeEventListener("close", closed);
      const yes = askDialog.turn === turn && dialog.returnValue === "ok";
      if (back && back.isConnected && back.focus) back.focus();
      if (!yes) resolve(null);
      else resolve(label ? (input.value.trim() || null) : true);
    };
    dialog.addEventListener("close", closed);
    dialog.showModal();
    if (label) input.focus();
    else document.querySelector("#dialog-cancel").focus();
  });
}

document.querySelector("#dialog-cancel").addEventListener("click", () => document.querySelector("#dialog").close(""));

function closePopovers(except) {
  for (const [buttonId, panelId] of [["#speed", "#speed-panel"], ["#paper", "#paper-panel"]]) {
    if (panelId === except) continue;
    const panel = document.querySelector(panelId);
    if (!panel || panel.hidden) continue;
    panel.hidden = true;
    document.querySelector(buttonId).setAttribute("aria-expanded", "false");
  }
}

function togglePopover(buttonId, panelId) {
  const panel = document.querySelector(panelId);
  const open = panel.hidden;
  closePopovers(panelId);
  panel.hidden = !open;
  document.querySelector(buttonId).setAttribute("aria-expanded", String(open));
  if (open) {
    const first = panel.querySelector("input, button");
    if (first) first.focus({ preventScroll: true });
  }
}

function setPhoneCard(open) {
  document.querySelector("#phone-card").hidden = !open;
  document.querySelector("#phone").setAttribute("aria-expanded", String(open));
}

/* Stänger det som ligger överst. Svarar sant om något stängdes. */
function closeTopLayer() {
  if (!sheetEl.hidden) {
    closeSheet();
    return true;
  }
  const hold = document.querySelector("#hold-menu");
  if (!hold.hidden) {
    const held = document.querySelector(".volume.held");
    hideHold();
    if (held) held.focus();
    return true;
  }
  for (const [buttonId, panelId] of [["#speed", "#speed-panel"], ["#paper", "#paper-panel"]]) {
    if (document.querySelector(panelId).hidden) continue;
    closePopovers();
    document.querySelector(buttonId).focus();
    return true;
  }
  if (!document.querySelector("#pdf-zoom-menu").hidden || !document.querySelector("#pdf-menu-panel").hidden) {
    closePdfMenus();
    return true;
  }
  if (!document.querySelector("#mark-menu").hidden) {
    clearPicked();
    return true;
  }
  if (!document.querySelector("#copilot").hidden) {
    document.querySelector("#copilot").hidden = true;
    return true;
  }
  if (!document.querySelector("#phone-card").hidden) {
    setPhoneCard(false);
    document.querySelector("#phone").focus();
    return true;
  }
  if (!document.querySelector("#gear").hidden) {
    setGear(false);
    return true;
  }
  return false;
}

let shelfDrag = null;
let suppressOpen = false;

booksEl.addEventListener("click", async (event) => {
  if (suppressOpen) {
    suppressOpen = false;
    return;
  }
  const button = event.target.closest("[data-book]");
  if (!button) return;
  hideBookCard();
  await stop();
  await openBook(button.dataset.book);
});
function hideHold() {
  const menu = document.querySelector("#hold-menu");
  if (menu) menu.hidden = true;
  const bin = document.querySelector("#shelf-bin");
  if (bin) {
    bin.hidden = true;
    bin.classList.remove("over");
  }
  document.querySelectorAll(".volume.held").forEach((item) => item.classList.remove("held"));
}

function showBin() {
  const bin = document.querySelector("#shelf-bin");
  if (!bin) return;
  bin.hidden = false;
  bin.classList.remove("over");
}

function showHold(button) {
  hideBookCard();
  document.querySelectorAll(".volume.held").forEach((item) => item.classList.remove("held"));
  button.classList.add("held");
  const menu = document.querySelector("#hold-menu");
  const box = button.getBoundingClientRect();
  menu.hidden = false;
  menu.dataset.book = button.dataset.book;
  menu.style.left = `${Math.max(12, Math.min(box.left, window.innerWidth - 360))}px`;
  menu.style.top = `${Math.max(12, Math.min(box.bottom + 10, window.innerHeight - 72))}px`;
  const shelves = loadShelves().filter((shelf) => shelf.id !== bookShelf(button.dataset.book));
  document.querySelector("#hold-shelves").innerHTML = shelves
    .map((shelf) => `<button type="button" data-move="${esc(shelf.id)}">${esc(t("hold.move_to", { shelf: shelfName(shelf) }))}</button>`)
    .join("") + `<button type="button" data-move-new="1">${esc(t("hold.move_new"))}</button>`;
}

/* Samma meny som när boken hålls in, för högerklick och tangentbord. */
function openHoldFor(button) {
  showHold(button);
  const first = document.querySelector("#hold-menu button");
  if (first) first.focus();
}

async function addShelf() {
  const name = await askDialog({ title: t("shelf.new"), label: t("shelf.new.label"), ok: t("shelf.new.ok") });
  if (!name || !name.trim()) return null;
  const shelves = loadShelves();
  const shelf = { id: `h${Date.now().toString(36)}`, name: name.trim().slice(0, 40) };
  shelves.push(shelf);
  saveShelves(shelves);
  renderShelfTabs();
  return shelf;
}

function moveBook(id, shelfId) {
  const map = shelfMap();
  map[id] = shelfId;
  localStorage.setItem("hogl.shelfOf", JSON.stringify(map));
  hideHold();
  renderBooks();
}

async function askThrow(id) {
  const book = state.books.find((item) => item.book_id === id);
  hideHold();
  const yes = await askDialog({
    title: t("trash.title"),
    text: t("trash.text", { title: book ? book.title : t("common.the_book") }),
    ok: t("hold.trash"),
    danger: true,
  });
  if (!yes) {
    renderBooks();
    return;
  }
  await throwBook(id);
}

async function throwBook(id) {
  const payload = await window.skald.removeBook(id);
  if (!payload || !payload.ok) {
    oops((payload && payload.error) || t("trash.failed"));
    return;
  }
  const map = shelfMap();
  delete map[id];
  localStorage.setItem("hogl.shelfOf", JSON.stringify(map));
  try {
    const place = JSON.parse(localStorage.getItem("hogl.place") || "null");
    if (place && place.book === id) localStorage.removeItem("hogl.place");
    const marks = readMarks();
    if (marks[id]) {
      delete marks[id];
      localStorage.setItem("hogl.marks", JSON.stringify(marks));
    }
  } catch {
    /* platsen får ligga */
  }
  hideHold();
  await refreshBooks();
  say(t("trash.done"));
}

function liftBook(button, x, y) {
  const box = button.getBoundingClientRect();
  const gap = document.createElement("div");
  gap.className = "volume-gap";
  gap.style.height = `${box.height}px`;
  button.parentElement.insertBefore(gap, button);
  button.classList.add("lifting");
  button.style.position = "fixed";
  button.style.left = `${box.left}px`;
  button.style.top = `${box.top}px`;
  button.style.width = `${box.width}px`;
  button.style.margin = "0";
  button.style.pointerEvents = "none";
  shelfDrag.gap = gap;
  shelfDrag.width = box.width;
  shelfDrag.height = box.height;
  shelfDrag.lifted = true;
  moveLifted(x, y);
}

function moveLifted(x, y) {
  const button = shelfDrag.button;
  button.style.left = `${x - shelfDrag.width / 2}px`;
  button.style.top = `${y - Math.min(36, shelfDrag.height / 3)}px`;
  const under = document.elementFromPoint(x, y);
  const bin = document.querySelector("#shelf-bin");
  const overBin = Boolean(under && under.closest && under.closest("#shelf-bin"));
  if (bin) bin.classList.toggle("over", overBin);
  shelfDrag.overBin = overBin;
  const well = document.querySelector("#books");
  if (well) {
    const frame = well.getBoundingClientRect();
    if (y < frame.top + 56) well.scrollBy({ top: -18 });
    if (y > frame.bottom - 56) well.scrollBy({ top: 18 });
  }
  const target = under && under.closest ? under.closest(".volume") : null;
  if (!target || target === button || !shelfDrag.gap) return;
  const place = target.getBoundingClientRect();
  const before = y < place.top + place.height / 2;
  target.parentElement.insertBefore(shelfDrag.gap, before ? target : target.nextSibling);
}

function settleBook(button) {
  button.classList.remove("lifting");
  button.style.position = "";
  button.style.left = "";
  button.style.top = "";
  button.style.width = "";
  button.style.margin = "";
  button.style.pointerEvents = "";
  if (shelfDrag && shelfDrag.gap && shelfDrag.gap.parentElement) {
    shelfDrag.gap.replaceWith(button);
  }
}

function endShelfDrag(event) {
  if (!shelfDrag) return;
  const button = shelfDrag.button;
  const moved = shelfDrag.moved;
  const held = shelfDrag.held;
  const overBin = shelfDrag.overBin;
  const id = button.dataset.book;
  if (shelfDrag.timer) window.clearTimeout(shelfDrag.timer);
  if (event && button.hasPointerCapture && button.hasPointerCapture(event.pointerId)) {
    button.releasePointerCapture(event.pointerId);
  }
  if (overBin && id) {
    if (shelfDrag.lifted) settleBook(button);
    shelfDrag = null;
    suppressOpen = true;
    askThrow(id);
    return;
  }
  const lifted = shelfDrag.lifted;
  if (lifted) settleBook(button);
  else {
    button.classList.remove("lifting");
    button.style.pointerEvents = "";
  }
  shelfDrag = null;
  if (held || moved) suppressOpen = true;
  if (held && !lifted) return;
  hideHold();
  if (lifted) {
    rememberShelf();
    renderBooks();
  }
}

booksEl.addEventListener("pointerdown", (event) => {
  const button = event.target.closest(".volume");
  suppressOpen = false;
  if (!button || event.button !== 0) return;
  hideHold();
  button.setPointerCapture(event.pointerId);
  shelfDrag = {
    button,
    originX: event.clientX,
    originY: event.clientY,
    x: event.clientX,
    y: event.clientY,
    moved: false,
    held: false,
    lifted: false,
    overBin: false,
    timer: 0,
  };
  shelfDrag.timer = window.setTimeout(() => {
    if (!shelfDrag || shelfDrag.button !== button) return;
    shelfDrag.held = true;
    hideBookCard();
    showBin();
    showHold(button);
    if (shelfDrag.moved) liftBook(button, shelfDrag.x, shelfDrag.y);
  }, 420);
});
booksEl.addEventListener("pointermove", (event) => {
  if (!shelfDrag) return;
  shelfDrag.x = event.clientX;
  shelfDrag.y = event.clientY;
  const gone = Math.hypot(event.clientX - shelfDrag.originX, event.clientY - shelfDrag.originY);
  if (!shelfDrag.moved && gone < 8) return;
  shelfDrag.moved = true;
  if (!shelfDrag.held) return;
  hideBookCard();
  const menu = document.querySelector("#hold-menu");
  if (menu) menu.hidden = true;
  if (!shelfDrag.lifted) liftBook(shelfDrag.button, event.clientX, event.clientY);
  else moveLifted(event.clientX, event.clientY);
});
booksEl.addEventListener("contextmenu", (event) => {
  const button = event.target.closest(".volume");
  if (!button) return;
  event.preventDefault();
  openHoldFor(button);
});
booksEl.addEventListener("keydown", (event) => {
  const button = event.target.closest(".volume");
  if (!button) return;
  if (event.key === "Delete") {
    event.preventDefault();
    askThrow(button.dataset.book);
  } else if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
    event.preventDefault();
    openHoldFor(button);
  } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    const all = [...booksEl.querySelectorAll(".volume")];
    const next = all[all.indexOf(button) + (event.key === "ArrowDown" ? 1 : -1)];
    if (!next) return;
    event.preventDefault();
    next.focus();
  }
});
booksEl.addEventListener("scroll", paintShelfScroll, { passive: true });
booksEl.addEventListener("pointerup", (event) => endShelfDrag(event));
booksEl.addEventListener("pointercancel", () => endShelfDrag(null));
booksEl.addEventListener("mouseover", (event) => {
  if (shelfDrag && (shelfDrag.moved || shelfDrag.held)) return;
  if (!document.querySelector("#hold-menu").hidden) return;
  const button = event.target.closest(".volume");
  if (button) showBookCard(button);
});
document.querySelector("#shelf-tabs").addEventListener("click", async (event) => {
  if (event.target.closest("[data-shelf-new]")) {
    const shelf = await addShelf();
    if (!shelf) return;
    state.shelf = shelf.id;
    localStorage.setItem("hogl.shelfNow", state.shelf);
    hideHold();
    renderShelfTabs();
    renderBooks();
    return;
  }
  const tab = event.target.closest("[data-shelf]");
  if (!tab) return;
  state.shelf = tab.dataset.shelf;
  localStorage.setItem("hogl.shelfNow", state.shelf);
  hideHold();
  renderShelfTabs();
  renderBooks();
});
document.querySelector("#hold-menu").addEventListener("click", async (event) => {
  const id = document.querySelector("#hold-menu").dataset.book;
  if (!id) return;
  if (event.target.closest("#hold-trash")) {
    await askThrow(id);
    return;
  }
  const move = event.target.closest("[data-move]");
  if (move) {
    moveBook(id, move.dataset.move);
    return;
  }
  if (event.target.closest("[data-move-new]")) {
    const shelf = await addShelf();
    if (shelf) moveBook(id, shelf.id);
  }
});
document.addEventListener("pointerdown", (event) => {
  const menu = document.querySelector("#hold-menu");
  if (!menu || menu.hidden) return;
  if (event.target.closest("#hold-menu") || event.target.closest(".volume.held") || event.target.closest("#shelf-bin")) return;
  hideHold();
}, true);
document.querySelector("#shelf-bin").addEventListener("click", async () => {
  const menu = document.querySelector("#hold-menu");
  const id = menu && !menu.hidden ? menu.dataset.book : "";
  if (!id || shelfDrag) return;
  await askThrow(id);
});
function markWindowMode(mode) {
  document.querySelectorAll("[data-win]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.win === mode));
  });
}

async function setWindowMode(mode) {
  if (state.slip) await setSlip(false);
  if (window.skald.windowMode) await window.skald.windowMode(mode);
  markWindowMode(mode);
}

document.querySelector("#win-full").addEventListener("click", () => setWindowMode("full"));
document.querySelector("#win-half").addEventListener("click", () => setWindowMode("half"));
document.querySelector("#win-small").addEventListener("click", () => setWindowMode("small"));
document.querySelector("#win-screen").addEventListener("click", async () => {
  if (state.slip) await setSlip(false);
  if (window.skald.windowScreen) await window.skald.windowScreen();
});
document.querySelector("#win-min").addEventListener("click", () => {
  if (window.skald.windowMinimize) window.skald.windowMinimize();
});
document.querySelector("#win-close").addEventListener("click", () => {
  if (!window.skald.windowClose) return;
  say(Mormor.line("bye"), { stay: true });
  window.setTimeout(() => window.skald.windowClose(), reducedMotion.matches ? 0 : 700);
});
document.querySelector("#slip-open").addEventListener("click", () => setSlip(true));
document.querySelector("#slip-close").addEventListener("click", () => setSlip(false));
document.querySelector("#slip-play").addEventListener("click", () => play());
document.querySelector("#slip-smaller").addEventListener("click", () => resizeSlip(-1));
document.querySelector("#slip-bigger").addEventListener("click", () => resizeSlip(1));
document.querySelector(".slip-lines").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-lines]");
  if (!button) return;
  state.slipLines = Math.min(3, Math.max(1, Number(button.dataset.lines) || 2));
  localStorage.setItem("hogl.slipLines", String(state.slipLines));
  paintSlip.key = "";
  paintSlip();
  if (state.slip && window.skald.slipSize) await window.skald.slipSize(slipBox());
});
document.querySelector("#zoom-out").addEventListener("click", () => applyZoom(readZoom() - 0.1));
document.querySelector("#zoom-in").addEventListener("click", () => applyZoom(readZoom() + 0.1));
document.querySelector("#zoom-label").addEventListener("click", () => applyZoom(1));
window.addEventListener("wheel", (event) => {
  const onPdf = event.target.closest && event.target.closest("#pdf-view");
  if (onPdf && document.body.classList.contains("original-mode") && event.ctrlKey && !event.target.closest(".pdf-bar")) {
    event.preventDefault();
    const now = Date.now();
    if (now - pdfWheelAt < 80) return;
    pdfWheelAt = now;
    stepPdfZoom(event.deltaY < 0 ? 1 : -1);
    return;
  }
  if (!event.ctrlKey) return;
  event.preventDefault();
  applyZoom(readZoom() + (event.deltaY < 0 ? 0.1 : -0.1));
}, { passive: false });
document.querySelector("#shelf-up").addEventListener("click", () => scrollShelf(-1));
document.querySelector("#shelf-down").addEventListener("click", () => scrollShelf(1));
booksEl.addEventListener("mouseout", (event) => {
  const button = event.target.closest(".volume");
  if (!button) return;
  const next = event.relatedTarget && event.relatedTarget.closest ? event.relatedTarget.closest(".volume") : null;
  if (next !== button) hideBookCard();
});
booksEl.addEventListener("focusin", (event) => {
  const button = event.target.closest(".volume");
  if (button) showBookCard(button);
});
booksEl.addEventListener("focusout", (event) => {
  const button = event.target.closest(".volume");
  if (!button) return;
  const next = event.relatedTarget && event.relatedTarget.closest ? event.relatedTarget.closest(".volume") : null;
  if (next !== button) hideBookCard();
});

function chapterForPage(page) {
  const rows = (state.original && state.original.chapter_pages) || [];
  let chosen = state.chapter;
  for (const row of rows) {
    if (Number(row.page) <= page) chosen = Number(row.position);
  }
  return chosen || state.chapter;
}

function chapterStartPage(chapter) {
  const rows = (state.original && state.original.chapter_pages) || [];
  const row = rows.find((item) => Number(item.position) === Number(chapter));
  return row ? Number(row.page) || 0 : 0;
}

function holdPdfLand(chapter) {
  const start = chapterStartPage(chapter);
  const view = document.querySelector("#pdf-view");
  const scroll = document.querySelector("#pdf-scroll");
  if (!start || !view || !scroll || !state.book) return;
  const land = `${state.book.book_id}:${start}`;
  view.dataset.landed = land;
  scroll.dataset.scrolled = land;
}

function showPdfPage(page) {
  if (!page || !state.original || state.original.kind !== "pages") return;
  state.pdfJump = page;
  paintOriginal();
}

function wordTokens(words) {
  return words.flatMap((word) => tokens(word.dataset.t || word.textContent)).slice(0, 12);
}

function segmentAt(want) {
  if (!want.length || !state.segments.length) return -1;
  const lists = state.segments.map((segment) => tokens(segment.text));
  let best = -1;
  let bestScore = 0;
  for (let skip = 0; skip < Math.min(3, want.length); skip += 1) {
    const probe = want.slice(skip);
    lists.forEach((have, index) => {
      const joined = have.concat(lists[index + 1] || [], lists[index + 2] || []);
      for (let at = 0; at < have.length; at += 1) {
        if (have[at] !== probe[0]) continue;
        let score = 1;
        let pos = at + 1;
        let miss = 0;
        for (let k = 1; k < probe.length && miss < 3; k += 1) {
          const found = joined.indexOf(probe[k], pos);
          if (found >= 0 && found - pos <= 2) {
            score += 1;
            pos = found + 1;
            miss = 0;
          } else {
            miss += 1;
          }
        }
        if (score > bestScore) {
          bestScore = score;
          best = index;
        }
      }
    });
    if (bestScore >= Math.min(4, probe.length)) break;
  }
  return bestScore >= Math.min(3, want.length) ? best : -1;
}

function sectionWord(event) {
  const direct = event.target.closest && event.target.closest(".pdf-word");
  const page = (direct && direct.closest(".pdf-page")) || (event.target.closest && event.target.closest(".pdf-page"));
  if (direct) return direct;
  if (!page) return null;
  const words = [...page.querySelectorAll(".pdf-word")];
  const line = words.filter((word) => {
    const box = word.getBoundingClientRect();
    return event.clientY >= box.top - 10 && event.clientY <= box.bottom + 10;
  });
  const pool = line.length ? line : words;
  let best = null;
  let bestDist = Infinity;
  for (const word of pool) {
    const box = word.getBoundingClientRect();
    const dist = Math.abs(event.clientX - (box.left + box.width / 2)) + Math.abs(event.clientY - (box.top + box.height / 2));
    if (dist < bestDist) {
      bestDist = dist;
      best = word;
    }
  }
  return bestDist <= 48 ? best : null;
}

async function readHere(chapter, index, want) {
  if (!state.book) return;
  const ticket = (readHere.ticket || 0) + 1;
  readHere.ticket = ticket;
  await stop();
  if (readHere.ticket !== ticket) return;
  state.resume = null;
  const next = Number(chapter) || state.chapter;
  if (next !== Number(state.chapter) || !state.segments.length) {
    state.chapter = next;
    renderChapters();
    await loadChapter();
    if (readHere.ticket !== ticket) return;
  }
  let at = Number(index) || 0;
  if (want && want.length) {
    const found = segmentAt(want);
    if (found >= 0) at = found;
  }
  const last = Math.max(0, state.segments.length - 1);
  state.index = Math.min(Math.max(0, at), last);
  followPdf.last = undefined;
  followPdf.anchor = "";
  rememberPlace();
  renderPage();
  play();
}

chaptersEl.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-chapter]");
  if (!button) return;
  await readHere(Number(button.dataset.chapter), 0);
});

document.querySelector("#book").addEventListener("click", async (event) => {
  const sentence = event.target.closest("[data-index]");
  if (!sentence) return;
  const was = state.playing;
  if (was) await stop();
  state.index = Number(sentence.dataset.index);
  renderPage();
  if (was) await play();
});

peopleEl.addEventListener("change", async (event) => {
  const select = event.target.closest("select");
  if (!select || !state.book) return;
  const payload = await window.skald.setVoice(state.book.book_id, select.dataset.person, select.value);
  if (!payload.ok) {
    oops(payload.error || t("voices.change_failed"));
    return;
  }
  if (payload.local) {
    const person = state.cast.find((item) => item.name === select.dataset.person);
    if (person) person.voice_name = select.value;
    say(t("voices.changed_phone", { name: speakerName(select.dataset.person) }));
    return;
  }
  state.cast = payload.cast || state.cast;
  renderCast();
  if (state.segments.length) await loadChapter();
  say(t("voices.changed", { name: speakerName(select.dataset.person) }));
});

async function leaveBook() {
  if (state.slip) await setSlip(false);
  rememberPlace();
  await stop();
  stopFilm();
  greeterLine = Mormor.line("back");
  showSpread(false);
  say("");
}

document.querySelector("#back").addEventListener("click", () => leaveBook());
document.querySelector("#close-read").addEventListener("click", () => leaveBook());
function readerKey(event) {
  if (!document.body.classList.contains("reader") || event.altKey) return false;
  const target = event.target && event.target.closest ? event.target : document.body;
  if (target.closest("input, textarea, select, .card, dialog, video, audio")) return false;
  if (event.key === " " || event.code === "Space") {
    if (target.closest("button, a, summary")) return false;
    play();
    return true;
  }
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    moveSentence(event.key === "ArrowRight" ? 1 : -1);
    return true;
  }
  if (event.key === "PageUp" || event.key === "PageDown") {
    if (document.body.classList.contains("original-mode") || document.body.classList.contains("film-mode")) return false;
    turnPage(event.key === "PageDown" ? pagesPerView() : -pagesPerView());
    return true;
  }
  return false;
}

window.addEventListener("keydown", (event) => {
  const dialog = document.querySelector("#dialog");
  if (dialog && dialog.open) return;
  if (event.key === "Escape") {
    if (closeTopLayer()) {
      event.preventDefault();
      return;
    }
    const field = event.target && event.target.closest ? event.target.closest("input, textarea, select") : null;
    if (field) {
      field.blur();
      return;
    }
    if (state.slip) setSlip(false);
    else if (document.body.classList.contains("reader")) leaveBook();
    return;
  }
  if (!event.ctrlKey && !event.metaKey) {
    if (readerKey(event)) event.preventDefault();
    return;
  }
  const field = event.target && event.target.closest ? event.target.closest("input, textarea") : null;
  if (field) return;
  if (event.key === "0") applyZoom(1);
  else if (event.key === "+" || event.key === "=") applyZoom(readZoom() + 0.1);
  else if (event.key === "-" || event.key === "_") applyZoom(readZoom() - 0.1);
  else return;
  event.preventDefault();
});

toggleContentsEl.addEventListener("click", () => {
  state.contentsHidden = !state.contentsHidden;
  sessionStorage.setItem("skald.contents", state.contentsHidden ? "hidden" : "shown");
  renderContents();
});

document.querySelector(".mode").addEventListener("click", (event) => {
  const button = event.target.closest("[data-mode]");
  if (button) setMode(button.dataset.mode);
});

document.querySelector("#add").addEventListener("click", openSheet);
document.querySelector("#close-sheet").addEventListener("click", closeSheet);
sheetEl.addEventListener("click", (event) => {
  if (event.target === sheetEl) closeSheet();
});
document.addEventListener("pointerdown", (event) => {
  const target = event.target;
  if (!target.closest) return;
  if (!target.closest(".speed")) closePopovers("#paper-panel");
  if (!target.closest(".paper-set")) closePopovers("#speed-panel");
  if (!target.closest(".pdf-bar")) closePdfMenus();
  if (!target.closest("#phone-card, #phone")) setPhoneCard(false);
});

document.querySelector("#sheet").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = document.querySelector("#paste").value;
  if (!text.trim()) {
    document.querySelector("#sheet-error").hidden = false;
    return;
  }
  closeSheet();
  say(t("import.splitting"));
  await takeIn(await window.skald.importText(document.querySelector("#title").value, text));
  document.querySelector("#paste").value = "";
  document.querySelector("#title").value = "";
});

document.querySelector("#open").addEventListener("click", async () => {
  say(t("import.pick_file"));
  const picked = await window.skald.importFile();
  if (!picked || picked.cancelled) say("");
  await takeIn(picked);
});

document.querySelector("#sample").addEventListener("click", async () => {
  say(t("import.sample"));
  await takeIn(await window.skald.sample());
});

document.querySelector("#again").addEventListener("click", async () => {
  if (!state.book) return;
  say(t("voices.rereading"));
  const payload = await window.skald.analyze(state.book.book_id);
  if (!payload.ok) {
    oops(payload.error || t("voices.analysis_failed"));
    return;
  }
  resetOriginal();
  await refreshBooks();
  await openBook(state.book.book_id, state.chapter);
});

document.querySelector("#fetch-voices").addEventListener("click", async () => {
  say(t("voices.fetching"));
  const payload = await window.skald.downloadVoices();
  if (!payload.ok) {
    oops(payload.error || t("voices.fetch_failed"));
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say(t("voices.fetched"));
});

document.querySelector("#save-soniox").addEventListener("click", async () => {
  const key = document.querySelector("#soniox-key").value;
  const payload = await window.skald.saveSonioxKey(key);
  document.querySelector("#soniox-key").value = "";
  say(payload.ok ? t("voices.key_saved") : (payload.error || t("voices.key_failed")), { mood: payload.ok ? "idle" : "confused" });
});

document.querySelector("#soniox-voices").addEventListener("click", async () => {
  say(t("voices.soniox_fetching"));
  const payload = await window.skald.sonioxVoices();
  if (!payload.ok) {
    oops(payload.error || t("voices.soniox_failed"));
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say(t("voices.soniox_done"));
});

function selectionHost(node) {
  if (!node) return false;
  const book = document.querySelector("#book");
  const film = document.querySelector("#pdf-view");
  return (book && book.contains(node)) || (film && film.contains(node));
}

function wordsOnPage(page) {
  if (!page) return [];
  return [...page.querySelectorAll(".pdf-word")].sort((a, b) => a.offsetTop - b.offsetTop || a.offsetLeft - b.offsetLeft);
}

function pageReading(page) {
  return wordsOnPage(page).map((word) => word.textContent).join(" ").replace(/\s+/g, " ").trim();
}

function pageInView() {
  const view = document.querySelector("#pdf-scroll");
  const pages = [...document.querySelectorAll("#pdf-view .pdf-page")];
  if (!view || !pages.length) return null;
  const frame = view.getBoundingClientRect();
  let best = null;
  let seen = 0;
  for (const page of pages) {
    const box = page.getBoundingClientRect();
    const overlap = Math.max(0, Math.min(box.bottom, frame.bottom) - Math.max(box.top, frame.top));
    if (overlap > seen) {
      seen = overlap;
      best = page;
    }
  }
  return best;
}

function tokenClose(left, right) {
  if (!left || !right) return false;
  if (left === right) return true;
  if (left.length >= 4 && (left.startsWith(right) || right.startsWith(left))) return true;
  if (Math.abs(left.length - right.length) > 2 || Math.max(left.length, right.length) < 4) return false;
  let miss = 0;
  const length = Math.max(left.length, right.length);
  for (let index = 0; index < length; index += 1) if (left[index] !== right[index]) miss += 1;
  return miss <= 2;
}

function wordsInGesture(page, x0, y0, x1, y1) {
  const left = Math.min(x0, x1) - 18;
  const right = Math.max(x0, x1) + 18;
  const top = Math.min(y0, y1) - 14;
  const bottom = Math.max(y0, y1) + 14;
  const words = wordsOnPage(page);
  const hit = words.filter((word) => {
    const box = word.getBoundingClientRect();
    return box.width > 0 && box.right >= left && box.left <= right && box.bottom >= top && box.top <= bottom;
  });
  if (hit.length) return hit;
  const midY = (y0 + y1) / 2;
  const lines = [];
  for (const word of words) {
    const box = word.getBoundingClientRect();
    const mid = box.top + box.height / 2;
    let line = lines.find((row) => Math.abs(row.mid - mid) < 10);
    if (!line) {
      line = { mid, words: [] };
      lines.push(line);
    }
    line.words.push(word);
  }
  let best = [];
  let bestDist = 36;
  for (const line of lines) {
    const dist = Math.abs(line.mid - midY);
    if (dist >= bestDist) continue;
    const row = line.words.filter((word) => {
      const box = word.getBoundingClientRect();
      return box.right >= left - 36 && box.left <= right + 36;
    });
    if (row.length) {
      best = row;
      bestDist = dist;
    }
  }
  return best;
}

function selectedPdfWords() {
  const picked = window.getSelection();
  if (!picked || !picked.rangeCount) return [];
  const range = picked.getRangeAt(0);
  const node = picked.anchorNode && (picked.anchorNode.parentElement || picked.anchorNode);
  const page = node && node.closest && node.closest(".pdf-page");
  if (!page) return [];
  const rects = [...range.getClientRects()];
  const words = wordsOnPage(page).filter((word) => {
    const box = word.getBoundingClientRect();
    if (box.width < 1 || box.height < 1) return false;
    return rects.some((rect) => {
      const wide = Math.min(rect.right, box.right) - Math.max(rect.left, box.left);
      const high = Math.min(rect.bottom, box.bottom) - Math.max(rect.top, box.top);
      return wide > 1 && high > box.height * 0.2;
    });
  });
  if (words.length) return words;
  if (!rects.length) return [];
  const rect = rects[0];
  return wordsInGesture(page, rect.left, rect.top, rect.right, rect.bottom);
}

function clearPicked() {
  document.querySelectorAll(".pdf-word.picked").forEach((word) => word.classList.remove("picked"));
  const menu = document.querySelector("#mark-menu");
  if (menu) menu.hidden = true;
  const picked = window.getSelection();
  if (picked) picked.removeAllRanges();
}

function markPicked(words) {
  clearPicked();
  words.forEach((word) => word.classList.add("picked"));
}

function segmentForClick(page, word) {
  const words = wordsOnPage(page);
  const from = Math.max(0, words.indexOf(word));
  const want = wordTokens(words.slice(from, from + 14));
  const pageTokens = new Set(words.flatMap((item) => tokens(item.dataset.t || item.textContent)));
  let best = -1;
  let bestScore = 0;
  state.segments.forEach((segment, index) => {
    const have = tokens(segment.text);
    const rare = have.filter((token) => token.length > 3);
    const onPage = rare.filter((token) => pageTokens.has(token)).length;
    if (rare.length >= 3 && onPage / rare.length < 0.35) return;
    let score = 0;
    let pos = 0;
    for (const token of want) {
      const at = have.indexOf(token, pos);
      if (at < 0 || at - pos > 3) continue;
      score += token.length > 3 ? 2 : 1;
      pos = at + 1;
    }
    if (score > bestScore) {
      bestScore = score;
      best = index;
    }
  });
  return bestScore >= 4 ? best : -1;
}

document.querySelector("#pdf-view").addEventListener("click", async (event) => {
  const closer = event.target.closest && event.target.closest(".post-it-x");
  if (closer) {
    const slip = closer.closest(".post-it");
    const id = slip && slip.dataset.note;
    if (!id || !state.book) return;
    const payload = await window.skald.deleteMark({ book_id: state.book.book_id, mark_id: id });
    if (!payload.ok) {
      oops(payload.error || t("mark.remove_failed"));
      return;
    }
    state.notes = (state.notes || []).filter((note) => note.mark_id !== id);
    const list = document.querySelector("#drawer-index-list");
    if (list) list.dataset.key = "";
    paintReadDrawer();
    paintPostIts();
    return;
  }
  if (event.target.closest && event.target.closest(".post-it")) return;
  if (pdfPicked) {
    pdfPicked = false;
    return;
  }
  const pageEl = event.target.closest && event.target.closest(".pdf-page");
  if (!pageEl) return;
  clearPicked();
  const word = sectionWord(event);
  if (!word) return;
  const page = pdfPageNo(pageEl) || 1;
  const chapter = chapterForPage(page);
  const at = segmentForClick(pageEl, word);
  state.clickPageId = pageEl.id;
  holdPdfLand(chapter);
  readHere(chapter, at >= 0 ? at : 0, at >= 0 ? [] : wordTokens(pdfParagraph(word).slice(Math.max(0, pdfParagraph(word).indexOf(word)))));
});
let pdfDrag = null;
let pdfPicked = false;

function showMarkMenu(words) {
  const text = words.map((word) => word.textContent).join(" ").replace(/\s+/g, " ").trim();
  if (text.length < 2) return;
  markPicked(words);
  state.quote = text;
  const page = words[0].closest(".pdf-page");
  const sheet = page && page.querySelector(".pdf-sheet");
  const rect = words[0].getBoundingClientRect();
  if (page && sheet) {
    const box = sheet.getBoundingClientRect();
    state.notePlace = {
      page: pdfPageNo(page) || 0,
      chapter: chapterForPage(pdfPageNo(page) || 1),
      y: box.height ? Math.max(0, Math.min(0.86, (rect.top - box.top) / box.height)) : 0.12,
    };
  }
  const menu = document.querySelector("#mark-menu");
  menu.hidden = false;
  menu.style.left = `${Math.min(rect.left, window.innerWidth - 280)}px`;
  menu.style.top = `${Math.max(8, rect.top - 48)}px`;
  document.querySelector("#mark-comment").hidden = true;
  pdfPicked = true;
}

document.querySelector("#pdf-view").addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  if (event.target.closest && event.target.closest(".post-it, button, input, textarea")) return;
  const page = event.target.closest && event.target.closest(".pdf-page");
  if (!page) return;
  pdfDrag = { x: event.clientX, y: event.clientY, page, moved: false };
});
document.querySelector("#pdf-view").addEventListener("pointermove", (event) => {
  if (!pdfDrag) return;
  if (Math.hypot(event.clientX - pdfDrag.x, event.clientY - pdfDrag.y) > 6) pdfDrag.moved = true;
});
document.querySelector("#pdf-view").addEventListener("pointerup", (event) => {
  const drag = pdfDrag;
  pdfDrag = null;
  if (!drag || !drag.moved) return;
  const words = wordsInGesture(drag.page, drag.x, drag.y, event.clientX, event.clientY);
  if (!words.length) {
    say(t("pdf.no_text_there"));
    return;
  }
  showMarkMenu(words);
});
document.querySelector("#book").addEventListener("mouseup", () => {
  const picked = window.getSelection();
  const words = selectedPdfWords();
  const text = words.length
    ? words.map((word) => word.textContent).join(" ").replace(/\s+/g, " ").trim()
    : (picked ? String(picked).trim() : "");
  const menu = document.querySelector("#mark-menu");
  if (text.length < 2 || !picked || !picked.anchorNode || !selectionHost(picked.anchorNode)) {
    return;
  }
  state.quote = text;
  if (words.length) markPicked(words);
  const page = picked.anchorNode.parentElement && picked.anchorNode.parentElement.closest(".pdf-page");
  const sheet = page && page.querySelector(".pdf-sheet");
  const rect = picked.getRangeAt(0).getBoundingClientRect();
  if (page && sheet) {
    const box = sheet.getBoundingClientRect();
    state.notePlace = {
      page: Number(String(page.id).replace("pdf-page-", "")) || 0,
      chapter: chapterForPage(Number(String(page.id).replace("pdf-page-", "")) || 1),
      y: box.height ? Math.max(0, Math.min(0.86, (rect.top - box.top) / box.height)) : 0.12,
    };
  }
  menu.hidden = false;
  menu.style.left = `${Math.min(rect.left, window.innerWidth - 280)}px`;
  menu.style.top = `${Math.max(8, rect.top - 48)}px`;
  document.querySelector("#mark-comment").hidden = true;
});
document.querySelector("#mark-menu").addEventListener("mousedown", (event) => event.preventDefault());
document.querySelector("#mark-menu").addEventListener("click", (event) => {
  const button = event.target.closest("[data-mark]");
  if (!button) return;
  if (button.dataset.mark === "ai") {
    openCopilot(state.quote);
    return;
  }
  const field = document.querySelector("#mark-comment");
  if (field.hidden) {
    field.hidden = false;
    field.placeholder = t("common.comment");
    field.focus();
    field.dataset.kind = button.dataset.mark;
    return;
  }
  saveMark(field.dataset.kind || button.dataset.mark);
});
document.querySelector("#mark-comment").addEventListener("keydown", (event) => {
  if (event.key === "Enter") saveMark(event.target.dataset.kind || "note");
});
document.querySelector("#copilot-close").addEventListener("click", () => {
  document.querySelector("#copilot").hidden = true;
});
document.querySelector("#copilot-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const prompt = document.querySelector("#copilot-prompt").value;
  askSelection(/sök/i.test(prompt) ? "search" : "question");
});
document.querySelector("#copilot").addEventListener("click", (event) => {
  const button = event.target.closest("[data-ai]");
  if (button) askSelection(button.dataset.ai);
});

document.querySelector("#artifacts").addEventListener("click", (event) => {
  const button = event.target.closest("[data-download]");
  if (!button) return;
  const row = (state.artifacts || []).find((item) => item.artifact_id === button.dataset.download);
  if (!row) return;
  const blob = new Blob([`${row.title}\n\n${row.body}\n`], { type: "text/plain;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = `${row.title || t("ask.file_name")}.txt`;
  link.click();
  URL.revokeObjectURL(link.href);
});
document.querySelector("#ask-send").addEventListener("click", () => askAbout("question"));
document.querySelector("#ask-listen").addEventListener("click", () => {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    oops(t("ask.type_it"));
    document.querySelector("#ask-text").focus();
    return;
  }
  const heard = new Recognition();
  heard.lang = (state.book && state.book.language) === "en" ? "en-US" : "sv-SE";
  heard.onresult = (event) => {
    document.querySelector("#ask-text").value = event.results[0][0].transcript;
    askAbout("question");
  };
  heard.onerror = () => oops(t("ask.not_heard"));
  say(t("ask.listening"));
  heard.start();
});
document.querySelector("#ask").addEventListener("click", (event) => {
  const button = event.target.closest("[data-ask]");
  if (button) askAbout(button.dataset.ask);
});

document.querySelector("#clone-voice").addEventListener("click", async () => {
  const file = document.querySelector("#clone-file").files[0];
  if (!file) {
    say(t("clone.pick_file"));
    return;
  }
  if (!window.skald.cloneVoice || !window.skald.pathForFile) {
    say(t("clone.on_computer"));
    return;
  }
  say(t("clone.making"));
  const payload = await window.skald.cloneVoice({
    path: window.skald.pathForFile(file),
    name: document.querySelector("#clone-name").value,
    rights: document.querySelector("#clone-rights").checked === true,
  });
  if (!payload.ok) {
    oops(payload.error || t("clone.failed"));
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say(t("clone.done", { name: payload.label || t("clone.fallback_name") }));
});

document.querySelector("#mind").addEventListener("change", showMind);
document.querySelector("#save-mind").addEventListener("click", async () => {
  const kind = document.querySelector("#mind").value;
  if (!window.skald.saveMindKey || kind === "ollama") {
    say(t("voices.key_computer_only"));
    return;
  }
  const payload = await window.skald.saveMindKey(kind, document.querySelector("#mind-key").value);
  document.querySelector("#mind-key").value = "";
  if (payload.ok) document.querySelector("#mind-key-note").textContent = t("voices.key_here");
  say(payload.ok ? t("voices.key_saved") : (payload.error || t("voices.key_failed")), { mood: payload.ok ? "idle" : "confused" });
});

/* Kommandon på båda språken, vilket språk som än visas. Längre fraser står före kortare som börjar likadant. */
const TALK_COMMANDS = [
  ["restart the paragraph", "paragraph"],
  ["restart paragraph", "paragraph"],
  ["start the paragraph over", "paragraph"],
  ["start the paragraph again", "paragraph"],
  ["read the paragraph again", "paragraph"],
  ["restart the page", "page"],
  ["restart page", "page"],
  ["start the page over", "page"],
  ["start the page again", "page"],
  ["read the page again", "page"],
  ["rewind", "rewind"],
  ["go back", "rewind"],
  ["skip back", "rewind"],
  ["highlight", "mark"],
  ["mark", "mark"],
  ["task", "task"],
  ["idea", "idea"],
  ["pause", "pause"],
  ["stop", "pause"],
  ["hold on", "pause"],
  ["wait", "pause"],
  ["keep reading", "resume"],
  ["continue", "resume"],
  ["carry on", "resume"],
  ["go on", "resume"],
  ["resume", "resume"],
  ["play", "resume"],
  ["spola tillbaka", "rewind"],
  ["hoppa tillbaka", "rewind"],
  ["backa", "rewind"],
  ["starta om stycket", "paragraph"],
  ["las om stycket", "paragraph"],
  ["borja om stycket", "paragraph"],
  ["starta om sidan", "page"],
  ["las om sidan", "page"],
  ["borja om sidan", "page"],
  ["markera", "mark"],
  ["markering", "mark"],
  ["uppgift", "task"],
  ["ide", "idea"],
  ["pausa", "pause"],
  ["paus", "pause"],
  ["stopp", "pause"],
  ["stanna", "pause"],
  ["fortsatt lasa", "resume"],
  ["fortsatt", "resume"],
  ["kor igang", "resume"],
  ["starta", "resume"],
  ["start", "resume"],
];
const TALK_FILLER = new Set(["eh", "oh", "ok", "okej", "hej", "nu", "tack", "igen", "snalla", "mormor", "uh", "um", "okay", "hello", "hi", "now", "please", "thanks", "grandma", "dear"]);
let talkLive = null;
let talkBusy = false;
let talkPending = null;
let talkWait = null;
let talkHeardOnce = false;

function normTalk(text) {
  return String(text || "").toLowerCase().replace(/[.,!?;:]/g, " ").replace(/\s+/g, " ").trim();
}

function foldTalk(text) {
  return normTalk(text).replace(/å/g, "a").replace(/ä/g, "a").replace(/ö/g, "o").replace(/é/g, "e");
}

function parseCommand(text) {
  let words = foldTalk(text).split(" ").filter(Boolean);
  while (words.length && TALK_FILLER.has(words[0])) words = words.slice(1);
  if (!words.length || words.length > 16) return null;
  for (const [phrase, kind] of TALK_COMMANDS) {
    const parts = phrase.split(" ");
    if (words.length < parts.length) continue;
    if (!parts.every((part, index) => words[index] === part)) continue;
    const rest = words.slice(parts.length).filter((word) => !TALK_FILLER.has(word));
    if ((kind === "pause" || kind === "resume" || kind === "paragraph" || kind === "page") && rest.length) return null;
    if (kind === "rewind" && rest.length && !secondsOf(rest.join(" "))) return null;
    return { kind, rest: rest.join(" ") };
  }
  return null;
}

const TALK_NUMBERS = {
  en: 1, ett: 1, tva: 2, tre: 3, fyra: 4, fem: 5, sex: 6, sju: 7, atta: 8, nio: 9, tio: 10,
  elva: 11, tolv: 12, tretton: 13, fjorton: 14, femton: 15, tjugo: 20, trettio: 30, fyrtio: 40, femtio: 50, sextio: 60,
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
  eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60,
};

function secondsOf(text) {
  const words = normTalk(text).replace(/å/g, "a").replace(/ä/g, "a").replace(/ö/g, "o").split(" ").filter(Boolean);
  let seconds = 0;
  const digit = words.map((word) => Number(word)).find((value) => Number.isFinite(value) && value > 0);
  if (digit) seconds = digit;
  else {
    const named = words.map((word) => TALK_NUMBERS[word]).find((value) => value);
    if (named) seconds = named;
  }
  if (!seconds) return 0;
  if (words.some((word) => word.startsWith("minut"))) seconds *= 60;
  return Math.max(1, Math.min(600, seconds));
}

function segmentSeconds(segment) {
  const words = String((segment && segment.text) || "").trim().split(/\s+/).filter(Boolean).length || 1;
  const pace = 2.4 * (state.speed || 1);
  return words / pace + (Number(segment && segment.pause_ms) || 0) / 1000;
}

async function rewindSeconds(seconds) {
  if (!state.book || !state.segments.length) return;
  let left = seconds;
  let chapter = Number(state.chapter);
  let segments = state.segments;
  let index = Math.min(Math.max(0, state.index), segments.length - 1);
  let first = true;
  const positions = state.chapters.map((item) => Number(item.position));
  while (left > 0) {
    const used = (segmentSeconds(segments[index]) || 2) * (first ? 0.5 : 1);
    first = false;
    if (used >= left) break;
    left -= used;
    if (index > 0) {
      index -= 1;
      continue;
    }
    const at = positions.indexOf(chapter);
    if (at <= 0) break;
    chapter = positions[at - 1];
    const prepared = await window.skald.prepare(state.book.book_id, chapter);
    segments = prepared && prepared.ok ? prepared.segments || [] : [];
    if (!segments.length) break;
    index = segments.length - 1;
  }
  say(t("talk.rewinding", { count: seconds }));
  await readHere(chapter, index);
}

function paragraphStart() {
  let index = Math.min(Math.max(0, state.index), Math.max(0, state.segments.length - 1));
  while (index > 0 && !(state.segments[index] && state.segments[index].paragraph)) index -= 1;
  return index;
}

function pageStart() {
  if (document.body.classList.contains("original-mode")) {
    const live = document.querySelector("#pdf-view .pdf-word.live");
    const page = (live && live.closest(".pdf-page")) || document.querySelector(`#pdf-page-${Number(document.querySelector("#pdf-page-no").value) || 1}`);
    const words = wordsOnPage(page).slice(0, 10);
    const found = segmentAt(wordTokens(words));
    if (found >= 0) return found;
  }
  const here = pageOfSentence(state.index);
  if (here >= 0 && state.textPages[here] && state.textPages[here].indices.length) return state.textPages[here].indices[0];
  return paragraphStart();
}

function narratorEcho(text) {
  const heard = foldTalk(text).split(" ").filter((word) => word.length > 2);
  const nearby = [sectionText()];
  if (state.segments[state.index - 1]) nearby.push(state.segments[state.index - 1].text);
  if (state.segments[state.index + 1]) nearby.push(state.segments[state.index + 1].text);
  const line = foldTalk(nearby.join(" ")).split(" ").filter((word) => word.length > 2);
  if (heard.length < 4 || line.length < 4) return false;
  const bag = new Set(line);
  const same = heard.filter((word) => bag.has(word)).length;
  return same / heard.length > 0.6;
}

function placeNow() {
  const segment = state.segments[state.index];
  const page = document.body.classList.contains("original-mode")
    ? Number(document.querySelector("#pdf-page-no").value) || 1
    : 0;
  return {
    chapter: state.chapter || 1,
    page,
    quote: segment ? String(segment.text || "").slice(0, 240) : "",
    y: 0.18,
  };
}

async function saveTalkNote(kind, text, place) {
  if (!state.book) return;
  const body = String(text || "").trim();
  if (body.length < 2) return;
  const comment = kind === "idea" ? t("talk.idea_prefix", { text: body }) : kind === "task" ? t("talk.task_prefix", { text: body }) : body;
  const quote = String(place.quote || "").trim();
  const payload = await window.skald.addMark({
    book_id: state.book.book_id,
    chapter: place.chapter || state.chapter || 1,
    kind: "note",
    quote: quote.length >= 2 ? quote : t("read.page_n", { n: place.page || 1 }),
    comment,
    page: place.page || 0,
    anchor_y: place.y || 0.18,
  });
  if (!payload.ok) {
    oops(payload.error || t("mark.note_failed"));
    return;
  }
  state.notes = [...(state.notes || []), payload.mark];
  const list = document.querySelector("#drawer-index-list");
  if (list) list.dataset.key = "";
  paintReadDrawer();
  paintPostIts();
  say(kind === "idea" ? t("talk.idea_saved") : kind === "task" ? t("talk.task_saved") : t("mark.saved"));
}

async function takeHeard(text) {
  const clean = normTalk(text);
  if (clean.length < 2) return;
  const command = parseCommand(clean);
  const echoed = narratorEcho(clean);
  if (!command) {
    if (echoed && !talkWait) return;
    if (!talkWait) return;
    const waiting = talkWait;
    talkWait = null;
    if (waiting.kind === "rewind") {
      const seconds = secondsOf(clean);
      if (!seconds) {
        say(t("talk.say_seconds"));
        talkWait = waiting;
        return;
      }
      await rewindSeconds(seconds);
      return;
    }
    if (echoed) return;
    youSay(clean);
    await saveTalkNote(waiting.kind, clean, waiting.place);
    return;
  }
  if (echoed && (command.kind === "mark" || command.kind === "idea" || command.kind === "task")) return;
  youSay(clean);
  if (command.kind === "rewind") {
    const seconds = secondsOf(command.rest);
    if (!seconds) {
      talkWait = { kind: "rewind", place: placeNow() };
      say(t("talk.how_many"));
      return;
    }
    await rewindSeconds(seconds);
    return;
  }
  if (command.kind === "paragraph") {
    say(t("talk.paragraph"));
    await readHere(state.chapter, paragraphStart());
    return;
  }
  if (command.kind === "page") {
    say(t("talk.page"));
    await readHere(state.chapter, pageStart());
    return;
  }
  if (command.kind === "pause") {
    if (state.playing) await stop();
    say(t("talk.paused"));
    return;
  }
  if (command.kind === "resume") {
    if (!state.playing) play();
    say(t("talk.resumed"));
    return;
  }
  const place = placeNow();
  if (command.rest.length >= 2) {
    talkWait = null;
    await saveTalkNote(command.kind, command.rest, place);
    return;
  }
  talkWait = { kind: command.kind, place };
  say(command.kind === "idea" ? t("talk.say_idea") : command.kind === "task" ? t("talk.say_task") : t("talk.say_comment"));
}

function wavBase64(samples, rate) {
  const count = samples.length;
  const buffer = new ArrayBuffer(44 + count * 2);
  const view = new DataView(buffer);
  const write = (offset, value) => {
    for (let index = 0; index < value.length; index += 1) view.setUint8(offset + index, value.charCodeAt(index));
  };
  write(0, "RIFF");
  view.setUint32(4, 36 + count * 2, true);
  write(8, "WAVE");
  write(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  write(36, "data");
  view.setUint32(40, count * 2, true);
  let offset = 44;
  for (let index = 0; index < count; index += 1) {
    const sample = Math.max(-1, Math.min(1, samples[index]));
    view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    offset += 2;
  }
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let index = 0; index < bytes.length; index += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
  }
  return btoa(binary);
}

async function sendHear(samples, rate) {
  if (!window.skald.hear) return;
  if (talkBusy) {
    talkPending = { samples, rate };
    return;
  }
  talkBusy = true;
  try {
    if (!talkHeardOnce) say(t("talk.first_phrase"));
    const payload = await window.skald.hear(wavBase64(samples, rate || 16000));
    talkHeardOnce = true;
    if (payload && payload.ok) await takeHeard(payload.text || "");
    else if (payload && payload.error) oops(payload.error);
  } finally {
    talkBusy = false;
    if (talkPending && talkLive) {
      const next = talkPending;
      talkPending = null;
      sendHear(next.samples, next.rate);
    }
  }
}

function stopTalk() {
  talkWait = null;
  talkPending = null;
  if (talkLive) {
    talkLive.processor.onaudioprocess = null;
    talkLive.source.disconnect();
    talkLive.processor.disconnect();
    talkLive.context.close();
    talkLive.stream.getTracks().forEach((track) => track.stop());
    talkLive = null;
  }
  const button = document.querySelector("#talk");
  if (button) {
    button.setAttribute("aria-pressed", "false");
    button.textContent = t("common.talk");
  }
  const mark = document.querySelector("#hear-mark");
  if (mark) mark.hidden = true;
  paintMormor();
}

function paintHear(level) {
  const mark = document.querySelector("#hear-mark");
  if (!mark) return;
  mark.hidden = false;
  const bars = [...mark.querySelectorAll("i")];
  bars.forEach((bar, index) => {
    const lift = Math.max(0, level - index * 0.08);
    bar.style.height = `${Math.max(4, Math.min(22, 4 + lift * 48))}px`;
  });
}

function seatHear() {
  const mark = document.querySelector("#hear-mark");
  if (!mark || !talkLive) return;
  const page = pageInView();
  const host = (page && page.querySelector(".pdf-sheet")) || document.querySelector("#page");
  if (host && mark.parentElement !== host) host.appendChild(mark);
  mark.hidden = false;
}

async function startTalk() {
  if (talkLive || !navigator.mediaDevices) return;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
    });
  } catch (error) {
    oops(error && error.message ? t("talk.mic_failed_detail", { detail: error.message }) : t("talk.mic_failed"));
    return;
  }
  const context = new AudioContext();
  if (context.state === "suspended") await context.resume();
  const rate = context.sampleRate || 16000;
  const source = context.createMediaStreamSource(stream);
  const processor = context.createScriptProcessor(4096, 1, 1);
  const mute = context.createGain();
  mute.gain.value = 0.00001;
  const pieces = [];
  let count = 0;
  processor.onaudioprocess = (event) => {
    if (!talkLive) return;
    const data = event.inputBuffer.getChannelData(0);
    let energy = 0;
    for (let index = 0; index < data.length; index += 16) energy += data[index] * data[index];
    paintHear(Math.min(1, Math.sqrt(energy / (data.length / 16)) * 8));
    pieces.push(new Float32Array(data));
    count += data.length;
    if (count < rate * 1.7) return;
    const merged = new Float32Array(count);
    let at = 0;
    pieces.forEach((piece) => {
      merged.set(piece, at);
      at += piece.length;
    });
    pieces.length = 0;
    count = 0;
    let loud = 0;
    for (let index = 0; index < merged.length; index += 32) loud += merged[index] * merged[index];
    if (loud / (merged.length / 32) < 0.00008) return;
    sendHear(merged, rate);
  };
  source.connect(processor);
  processor.connect(mute);
  mute.connect(context.destination);
  talkLive = { stream, context, source, processor, rate };
  seatHear();
  const button = document.querySelector("#talk");
  button.setAttribute("aria-pressed", "true");
  button.textContent = t("common.listening");
  say(`${Mormor.line("listening")} ${t("talk.also")}`, { mood: "listening" });
}

function showTalkButton(on) {
  const button = document.querySelector("#talk");
  if (!button) return;
  const reading = document.body.classList.contains("reader");
  button.hidden = !reading;
  if (!reading || on === false) stopTalk();
  else if (!talkLive) button.textContent = t("common.talk");
}

document.querySelector("#talk").addEventListener("click", () => {
  if (talkLive) {
    youSay(t("talk.stop"));
    stopTalk();
  } else {
    youSay(t("common.talk"));
    startTalk();
  }
});

document.querySelector("#settings").addEventListener("submit", async (event) => {
  event.preventDefault();
  const boxes = [...document.querySelectorAll("#voice-pool input")];
  const checked = boxes.filter((box) => box.checked).map((box) => box.value);
  const payload = await window.skald.settingsSet({
    use_ai: document.querySelector("#use-ai").checked,
    ollama_base: document.querySelector("#ollama").value,
    ollama_model: document.querySelector("#model").value,
    mind: document.querySelector("#mind").value,
    mind_base: document.querySelector("#mind-base").value,
    mind_model: document.querySelector("#mind-model").value,
    narrator_voice: document.querySelector("#narrator-voice").value,
    voice_pool: boxes.length && checked.length === boxes.length ? [] : checked,
    improvise: document.querySelector("#improvise").checked,
    rewrite: document.querySelector("#rewrite").checked,
    talk: document.querySelector("#talk-mode").checked,
  });
  showTalkButton(document.querySelector("#talk-mode").checked);
  if (payload.ok && payload.settings) {
    state.narratorVoice = payload.settings.narrator_voice || "";
    state.voicePool = payload.settings.voice_pool || [];
    document.querySelector("#mind-key-note").textContent = payload.settings.mind_key ? t("voices.key_here") : "";
  }
  state.rewrite = document.querySelector("#rewrite").checked;
  say(payload.ok ? t("set.saved") : (payload.error || t("set.save_failed")), { mood: payload.ok ? "idle" : "confused" });
  if (payload.ok && state.book && document.body.classList.contains("reader")) loadChapter();
});

for (const id of ["#film", "#film-audio"]) {
  const el = document.querySelector(id);
  if (!el) continue;
  el.addEventListener("timeupdate", (event) => {
    paintCue((event.target.currentTime || 0) * 1000);
  });
}
playEl.addEventListener("click", () => play());
document.querySelector("#goal").addEventListener("change", async () => {
  if (!state.book) return;
  const goal = Math.max(1, Math.min(99, Number(document.querySelector("#goal").value) || 10));
  const ranked = await window.skald.setGoal(state.book.book_id, goal);
  if (!ranked || !ranked.ok) {
    oops((ranked && ranked.error) || t("rank.goal_failed"));
    return;
  }
  applyRank(ranked);
});
document.querySelector("#prev").addEventListener("click", () => moveSentence(-1));
document.querySelector("#next").addEventListener("click", () => moveSentence(1));

window.addEventListener("scroll", placeSpeakLine, true);
window.addEventListener("resize", placeSpeakLine);
let dragDepth = 0;

function dragsFiles(event) {
  return Boolean(event.dataTransfer) && [...event.dataTransfer.types].includes("Files");
}

window.addEventListener("dragenter", (event) => {
  if (!dragsFiles(event)) return;
  event.preventDefault();
  dragDepth += 1;
  dropEl.hidden = false;
});
window.addEventListener("dragover", (event) => {
  if (!dragsFiles(event)) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = "copy";
});
window.addEventListener("dragleave", (event) => {
  if (!dragsFiles(event)) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) dropEl.hidden = true;
});
window.addEventListener("drop", async (event) => {
  const withFiles = dragsFiles(event);
  dragDepth = 0;
  dropEl.hidden = true;
  if (!withFiles) return;
  event.preventDefault();
  const files = [...(event.dataTransfer ? event.dataTransfer.files : [])];
  const paths = files.map((file) => window.skald.pathForFile(file)).filter(Boolean);
  if (!paths.length) {
    oops(t("import.file_failed"));
    return;
  }
  await stop();
  const heard = paths.some((item) => /\.(mp4|mov|webm|mkv|m4v|mp3|m4a|wav|aac|flac|ogg)$/i.test(item));
  say(heard ? t("import.hearing") : t("import.making"));
  await takeIn(await window.skald.importPaths(paths));
});

/* Rösten som säger namnet: en svensk för Mormors Läsesal, en engelsk för Grandma's Reading Room. */
function logoVoice() {
  const ready = state.voices.filter((voice) => voice.downloaded !== false);
  const lang = I18n.lang();
  const speaks = (voice) => String(voice.culture || "").toLowerCase().startsWith(lang);
  return (lang === "sv" ? ready.find((voice) => String(voice.name || "").includes("nst")) : null)
    || ready.find((voice) => voice.engine === "piper" && speaks(voice))
    || ready.find((voice) => voice.engine === "sapi" && speaks(voice))
    || null;
}

async function speakLogo() {
  const button = document.querySelector("#logo");
  const voice = logoVoice();
  if (!button || !voice || state.playing) return;
  const token = state.token;
  button.classList.add("speaking");
  paintMormor();
  const said = await window.skald.speak({
    text: t("logo.spoken"),
    voice: voice.name,
    rate: 0,
    volume: 85,
    emotion: "calm",
    language: I18n.lang(),
    tempo: state.speed || 1,
  });
  if (token !== state.token) {
    button.classList.remove("speaking");
    paintMormor();
    return;
  }
  if (!said.ok) {
    button.classList.remove("speaking");
    oops(said.error || t("sound.silent"));
    return;
  }
  try {
    await playBytes(said.audio, token);
  } catch (error) {
    if (token === state.token) oops(error.message || t("sound.play_failed"));
  }
  button.classList.remove("speaking");
  paintMormor();
}

function setGear(open) {
  const gear = document.querySelector("#gear");
  const button = document.querySelector("#open-settings");
  if (!gear || !button) return;
  const inside = gear.contains(document.activeElement);
  gear.hidden = !open;
  button.setAttribute("aria-expanded", open ? "true" : "false");
  document.body.classList.toggle("gear-open", open);
  if (open) document.querySelector("#close-settings").focus({ preventScroll: true });
  else if (inside) button.focus();
}

document.querySelector("#open-settings").addEventListener("click", () => {
  setGear(document.querySelector("#gear").hidden);
});
document.querySelector("#close-settings").addEventListener("click", () => setGear(false));
setGear(false);

function pdfScale() {
  if (state.pdfZoom === "page") return "page";
  if (state.pdfZoom === "width" || state.pdfZoom == null) return 1;
  const n = Number(state.pdfZoom);
  return Number.isFinite(n) ? Math.min(4, Math.max(0.4, n)) : 1;
}

function applyPdfZoom() {
  const scroll = document.querySelector("#pdf-scroll");
  if (!scroll) return;
  scroll.classList.toggle("two", state.pdfTwo);
  const pages = [...scroll.querySelectorAll(".pdf-page")];
  const room = Math.max(180, scroll.clientWidth - (state.pdfTwo ? 36 : 28));
  const lane = state.pdfTwo ? room / 2 : room;
  const tall = Math.max(180, scroll.clientHeight - 36);
  const scale = pdfScale();
  for (const page of pages) {
    page.dataset.turn = String(state.pdfTurn || 0);
    const img = page.querySelector("img");
    const wide = img ? Number(img.naturalWidth || img.getAttribute("width")) : 0;
    const high = img ? Number(img.naturalHeight || img.getAttribute("height")) : 0;
    const ratio = wide && high ? high / wide : 1.414;
    const width = scale === "page" ? Math.min(lane, tall / ratio) : lane * scale;
    page.style.width = `${Math.max(120, Math.round(width))}px`;
    page.style.maxWidth = "none";
  }
  const label = document.querySelector("#pdf-zoom-label");
  if (label) {
    if (state.pdfZoom === "width") label.textContent = t("common.width");
    else if (scale === "page") label.textContent = t("common.page");
    else label.textContent = t("percent", { n: Math.round(scale * 100) });
  }
}

function stepPdfZoom(direction) {
  let scale = pdfScale();
  if (scale === "page") scale = 1;
  const next = scale * (direction > 0 ? 1.25 : 0.8);
  state.pdfZoom = Math.min(4, Math.max(0.4, Math.round(next * 100) / 100));
  applyPdfZoom();
}

let pdfWheelAt = 0;
function scrollPdfBy(direction) {
  const scroll = document.querySelector("#pdf-scroll");
  if (!scroll) return;
  const pages = [...scroll.querySelectorAll(".pdf-page")];
  if (!pages.length) return;
  const mark = scroll.scrollTop + 40;
  let index = 0;
  pages.forEach((page, at) => {
    if (page.offsetTop <= mark) index = at;
  });
  const next = Math.min(pages.length - 1, Math.max(0, index + direction));
  scroll.scrollTo({ top: pages[next].offsetTop, behavior: reducedMotion.matches ? "auto" : "smooth" });
  const input = document.querySelector("#pdf-page-no");
  if (input) input.value = String(next + 1);
}

function closePdfMenus() {
  for (const id of ["#pdf-zoom-menu", "#pdf-menu-panel"]) {
    const panel = document.querySelector(id);
    if (panel) panel.hidden = true;
  }
  const zoom = document.querySelector("#pdf-zoom-label");
  const menu = document.querySelector("#pdf-menu");
  if (zoom) zoom.setAttribute("aria-expanded", "false");
  if (menu) menu.setAttribute("aria-expanded", "false");
}

/* ---------- Mormor ---------- */

let mormorOn = localStorage.getItem("hogl.mormor") !== "0";
let greeterLine = "";
let deskKind = "";
let deskLine = "";
let hearLine = "";
let youTimer = 0;
let pauseTimer = 0;

/* Det mormor säger bredvid boken när hon inte läser: redo, pausad eller klar. Tomt när hon läser. */
function deskSay(kind) {
  window.clearTimeout(pauseTimer);
  if (kind === "paused") {
    /* Ett hopp mellan meningar stannar och startar direkt. Då hinner hon inte säga något. */
    pauseTimer = window.setTimeout(() => {
      if (state.playing) return;
      deskKind = "paused";
      deskLine = Mormor.line("paused");
      paintMormor();
    }, 160);
    return;
  }
  deskKind = kind;
  deskLine = kind ? Mormor.line(kind) : "";
}

/* Det du själv valde eller sa, som en bubbla mitt emot mormors. */
function youSay(text) {
  const bubble = document.querySelector("#you-bubble");
  const words = String(text || "").trim();
  if (!bubble || !words) return;
  bubble.textContent = words;
  bubble.hidden = false;
  window.clearTimeout(youTimer);
  youTimer = window.setTimeout(() => { bubble.hidden = true; }, 6000);
}

function mormorPlace() {
  if (state.slip) return "toast";
  if (document.body.classList.contains("reader")) return mormorOn ? "desk" : "toast";
  return shelfEl.classList.contains("is-empty") ? "toast" : "greeter";
}

function paintGreeter(note) {
  const host = document.querySelector("#greeter");
  if (!greeterLine) greeterLine = Mormor.line("welcome");
  const logo = document.querySelector("#logo");
  const naming = logo.classList.contains("speaking");
  document.querySelector("#greeter-line").textContent = note ? note.text : greeterLine;
  document.querySelector("#greeter-stamp").textContent = Mormor.stamp();
  Mormor.setMood(host, note ? note.mood : (naming ? "reading" : "idle"));
}

function paintDesk(note) {
  const host = document.querySelector("#mormor-say");
  const who = document.querySelector("#mormor-who");
  const line = document.querySelector("#mormor-line");
  const stamp = document.querySelector("#mormor-stamp");
  const segment = state.segments[state.index];
  const listening = Boolean(talkLive);
  host.classList.toggle("hears", listening);
  const waiting = note && note.mood === "working";
  stamp.textContent = waiting ? t("desk.stamping") : (state.place && state.place.at ? `${state.place.at} / ${state.place.total}` : "");
  if (!listening) hearLine = "";
  else if (!hearLine) hearLine = Mormor.line("listening");
  const hearing = listening && deskKind !== "done";
  let key;
  let mood;
  if (note) {
    key = `note:${note.text}`;
    mood = note.mood;
  } else if (state.playing && segment) {
    key = `read:${state.chapter}:${state.index}`;
    mood = "reading";
  } else {
    key = `desk:${deskKind}:${deskLine}:${listening}`;
    mood = deskKind === "done" ? "happy" : hearing ? "listening" : deskKind === "paused" ? "paused" : "idle";
  }
  Mormor.setMood(host, mood);
  if (line.dataset.key === key) return;
  line.dataset.key = key;
  line.lang = mood === "reading" && !note ? bookLang() : I18n.lang();
  if (mood === "reading" && !note) {
    who.textContent = speakerLine(segment);
    line.innerHTML = String(segment.text || "").split(/\s+/).filter(Boolean).map((word) => `<span class="word">${esc(word)}</span>`).join(" ");
    Mormor.look(host, 0);
  } else {
    who.textContent = note ? "" : (deskKind === "paused" && !hearing && state.place ? (state.place.at ? t("desk.paused_at", { at: state.place.at }) : t("desk.paused_heading")) : "");
    line.textContent = note ? note.text : (hearing ? hearLine : (deskLine || Mormor.line("ready")));
  }
  line.scrollTop = 0;
  const card = line.closest(".loan-card");
  card.classList.remove("swap");
  void card.offsetWidth;
  card.classList.add("swap");
}

/* Orden i mormors bubbla följer rösten: munnen rör sig, blicken går längs raden och långa meningar rullar. */
function followMormor(at, count) {
  const host = document.querySelector("#mormor-say");
  if (!host || host.dataset.mood !== "reading") return;
  Mormor.beat(host);
  Mormor.beat(document.querySelector("#slip-mormor"));
  Mormor.look(host, count > 1 ? at / (count - 1) : 0);
  const words = document.querySelectorAll("#mormor-line .word");
  words.forEach((word, index) => {
    word.classList.toggle("now-word", index === at);
    word.classList.toggle("said", index < at);
  });
  const now = words[at];
  const line = document.querySelector("#mormor-line");
  if (now && line.scrollHeight > line.clientHeight + 2) {
    /* Hela rader, så att ingen rad klipps mitt i. Raden före den som läses får synas. */
    const row = parseFloat(getComputedStyle(line).lineHeight) || 24;
    const top = Math.max(0, (Math.round((now.offsetTop - line.offsetTop) / row) - 1) * row);
    if (Math.abs(top - line.scrollTop) > 1) line.scrollTo({ top, behavior: reducedMotion.matches ? "auto" : "smooth" });
  }
}

function paintMormor() {
  const place = mormorPlace();
  const reader = document.body.classList.contains("reader");
  const desk = document.querySelector("#mormor-desk");
  const toast = document.querySelector("#toast");
  const showDesk = place === "desk";
  document.body.classList.toggle("mormor-on", showDesk);
  if (desk.hidden === showDesk) desk.hidden = !showDesk;
  if (showDesk) paintDesk(mormorNote);
  if (!reader) paintGreeter(place === "greeter" ? mormorNote : null);
  const inToast = place === "toast" && mormorNote;
  toast.hidden = !inToast;
  if (inToast) {
    document.querySelector("#toast-line").textContent = mormorNote.text;
    Mormor.setMood(toast, mormorNote.mood);
  }
  Mormor.setMood(document.querySelector("#slip-mormor"), state.playing ? "reading" : "idle");
  const toggle = document.querySelector("#mormor-toggle");
  toggle.setAttribute("aria-pressed", String(mormorOn));
}

document.querySelector("#mormor-toggle").addEventListener("click", () => {
  mormorOn = !mormorOn;
  localStorage.setItem("hogl.mormor", mormorOn ? "1" : "0");
  paintMormor();
});

Mormor.dress();

/* ---------- Språk ---------- */

/* Det som inte står i index.html med data-i18n: siffror, listor och det mormor just säger. */
function relabel() {
  for (const pick of document.querySelectorAll("#speed-panel [data-speed]")) {
    pick.textContent = `${I18n.num(Number(pick.dataset.speed), 2).replace(/[.,]?0+$/, "")}×`;
  }
  for (const pick of document.querySelectorAll("#pdf-zoom-menu [data-zoom]")) {
    const scale = Number(pick.dataset.zoom);
    if (Number.isFinite(scale)) pick.textContent = t("percent", { n: Math.round(scale * 100) });
  }
  const picker = document.querySelector("#lang-pick");
  if (picker) picker.value = I18n.choice();
  applySpeed(state.speed);
  applyZoom(readZoom());
  renderShelfTabs();
  renderBooks();
  const empty = document.querySelector("#shelf-empty");
  if (empty && empty.dataset.locked !== "1") {
    empty.dataset.case = "";
    paintShelfEmpty(booksHere().length);
  }
  if (state.voices.length) fillVoiceDesk();
  renderCast();
  renderContents();
  for (const id of ["#drawer-index-list", "#drawer-page-list"]) {
    const list = document.querySelector(id);
    if (list) list.dataset.key = "";
  }
  if (document.body.classList.contains("reader")) {
    renderMode();
    paintPlace();
    paintRank(state.book);
    paintReadDrawer();
    paintPostIts();
    if (document.body.classList.contains("original-mode")) applyPdfZoom();
  }
  paintPlayLabels();
  const talk = document.querySelector("#talk");
  if (talk) talk.textContent = talkLive ? t("common.listening") : t("common.talk");
  greeterLine = "";
  if (deskKind) deskLine = Mormor.line(deskKind);
  hearLine = "";
  const line = document.querySelector("#mormor-line");
  if (line) line.dataset.key = "";
  paintSlip.key = "";
  paintSlip();
  paintMormor();
}

/* Fönstret, motorn och uppläsaren ska prata samma språk. Valet sparas också i settings.json. */
function tellEngineLang(save) {
  if (window.skald.setLang) window.skald.setLang(I18n.lang());
  if (save && window.skald.settingsSet) return window.skald.settingsSet({ lang: I18n.choice() });
  return Promise.resolve(null);
}

document.querySelector("#lang-pick").addEventListener("change", async (event) => {
  I18n.setChoice(event.target.value);
  relabel();
  await tellEngineLang(true);
  say(t("set.lang_saved"));
});

async function boot() {
  relabel();
  tellEngineLang(false);
  applyZoom(readZoom());
  const pdfBox = document.querySelector("#pdf-chrome");
  if (pdfBox) pdfBox.checked = localStorage.getItem("hogl.pdfChrome") !== "0";
  const savedTheme = localStorage.getItem("hogl.theme") || "white";
  if (savedTheme === "color") applyPaperColor(localStorage.getItem("hogl.paper") || "#ffffff");
  else applyTheme(savedTheme);
  if (window.skald.backdrop) {
    const back = await window.skald.backdrop();
    if (back.ok && back.url) showBackdrop(back.kind, back.url);
  }
  const [status, settings, voices] = await Promise.all([
    window.skald.status(),
    window.skald.settingsGet(),
    window.skald.voices(),
  ]);
  if (!status.ok) {
    const empty = document.querySelector("#shelf-empty");
    empty.dataset.locked = "1";
    empty.hidden = false;
    document.querySelector("#shelf-empty-title").textContent = t("engine.down.title");
    empty.dataset.mood = "confused";
    shelfEl.classList.add("is-empty");
    document.querySelector("#shelf-empty-text").textContent = `${Mormor.line("error")} ${status.error || t("engine.no_answer")} ${t("engine.check_python")}`;
    renderShelfTabs();
    paintShelfScroll();
    for (const id of ["#add", "#open", "#sample", "#phone"]) document.querySelector(id).disabled = true;
    statusEl.textContent = t("engine.down.status");
    return;
  }
  state.voices = voices.ok ? voices.voices || [] : [];
  if (settings.ok && settings.settings) {
    /* Ett val som redan står i settings.json gäller om fönstret inte har något eget än. */
    const kept = String(settings.settings.lang || "auto");
    if (localStorage.getItem("hogl.lang") === null && (kept === "en" || kept === "sv")) {
      I18n.setChoice(kept);
      relabel();
      tellEngineLang(false);
    } else if (kept !== I18n.choice()) {
      tellEngineLang(true);
    }
    document.querySelector("#use-ai").checked = Boolean(settings.settings.use_ai);
    document.querySelector("#ollama").value = settings.settings.ollama_base || "";
    document.querySelector("#model").value = settings.settings.ollama_model || "";
    document.querySelector("#mind").value = settings.settings.mind || "ollama";
    document.querySelector("#mind-base").value = settings.settings.mind_base || "";
    document.querySelector("#mind-model").value = settings.settings.mind_model || "";
    document.querySelector("#mind-key-note").textContent = settings.settings.mind_key ? t("voices.key_here") : "";
    state.narratorVoice = settings.settings.narrator_voice || "";
    state.voicePool = settings.settings.voice_pool || [];
    document.querySelector("#improvise").checked = settings.settings.improvise !== false;
    document.querySelector("#rewrite").checked = settings.settings.rewrite === true;
    document.querySelector("#talk-mode").checked = settings.settings.talk === true;
    showTalkButton(settings.settings.talk === true);
    state.rewrite = settings.settings.rewrite === true;
  }
  showMind();
  fillVoiceDesk();
  renderCast();
  await refreshBooks();
  const place = savedPlace();
  if (place && state.books.some((book) => book.book_id === place.book)) {
    await openBook(place.book);
    return;
  }
  speakLogo();
}

document.querySelector("#logo").addEventListener("click", () => speakLogo());

document.querySelector("#speed").addEventListener("click", () => togglePopover("#speed", "#speed-panel"));
document.querySelector("#speed-range").addEventListener("input", (event) => applySpeed(event.target.value));
document.querySelector("#speed-panel").addEventListener("click", (event) => {
  const pick = event.target.closest("[data-speed]");
  if (!pick) return;
  applySpeed(pick.dataset.speed);
});
function applyTheme(name) {
  const theme = ["white", "aged", "digital", "script", "sepia", "dim", "dusk", "night", "color"].includes(name) ? name : "white";
  const sheets = {
    white: "#f7f4ee",
    aged: "#f1ddb8",
    digital: "#eef2f5",
    script: "#fff6ea",
    sepia: "#f6e2c4",
    dim: "#f3e6d4",
    dusk: "#2a3344",
    night: "#14161c",
  };
  document.body.dataset.theme = theme;
  localStorage.setItem("hogl.theme", theme);
  if (sheets[theme]) {
    document.documentElement.style.setProperty("--sheet-paper", sheets[theme]);
    lockInk(sheets[theme]);
  }
  document.querySelectorAll("[data-theme]").forEach((button) => {
    if (!button.dataset || button.tagName !== "BUTTON") return;
    button.setAttribute("aria-pressed", String(button.dataset.theme === theme));
  });
  relayPages();
}

function applyPaperColor(value) {
  const color = /^#[0-9a-fA-F]{6}$/.test(value || "") ? value : "#ffffff";
  document.documentElement.style.setProperty("--sheet-paper", color);
  document.documentElement.style.setProperty("--paper", color);
  document.body.dataset.theme = "color";
  localStorage.setItem("hogl.theme", "color");
  localStorage.setItem("hogl.paper", color);
  document.querySelector("#paper-color").value = color;
  lockInk(color);
  document.querySelectorAll("#paper-panel [data-theme]").forEach((button) => button.setAttribute("aria-pressed", "false"));
  relayPages();
}

function showBackdrop(kind, url) {
  const image = document.querySelector("#backdrop-image");
  if (kind !== "image" || !url) {
    hideBackdrop();
    return;
  }
  image.src = `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`;
  image.hidden = false;
  document.body.classList.remove("has-video");
  document.body.classList.add("has-image");
  document.querySelector("#backdrop-clear").hidden = false;
}

function hideBackdrop() {
  const image = document.querySelector("#backdrop-image");
  image.removeAttribute("src");
  image.hidden = true;
  document.body.classList.remove("has-video", "has-image");
  document.querySelector("#backdrop-clear").hidden = true;
}

document.querySelector("#pdf-chrome").addEventListener("change", () => {
  const on = document.querySelector("#pdf-chrome").checked;
  localStorage.setItem("hogl.pdfChrome", on ? "1" : "0");
  if (state.book && state.book.original_kind === "pages") setMode(on ? "original" : "karaoke");
});
document.querySelector("#read-menu").addEventListener("click", () => openReadMenu());
document.querySelector("#drawer-index").addEventListener("click", () => setDrawerTab("index"));
document.querySelector("#drawer-pages").addEventListener("click", () => setDrawerTab("pages"));
document.querySelector("#drawer-index-list").addEventListener("click", (event) => {
  const note = event.target.closest("[data-note]");
  if (note) {
    const page = Number(note.dataset.page) || 0;
    if (page && document.body.classList.contains("original-mode")) showPdfPage(page);
    return;
  }
  const button = event.target.closest("[data-chapter]");
  if (!button) return;
  const chapter = Number(button.dataset.chapter);
  if (document.body.classList.contains("original-mode")) showPdfPage(chapterStartPage(chapter));
  readHere(chapter, 0);
});
document.querySelector("#drawer-page-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-preview]");
  if (!button) return;
  const position = Number(button.dataset.preview) || 1;
  if (state.book && state.book.original_kind === "pages") {
    const chapter = chapterForPage(position);
    if (!document.body.classList.contains("original-mode")) {
      state.pdfJump = chapterStartPage(chapter) || position;
      await setMode("original");
    } else {
      showPdfPage(chapterStartPage(chapter) || position);
    }
    readHere(chapter, 0);
    return;
  }
  const step = pagesPerView();
  const next = Math.max(0, position - 1);
  state.pinned = true;
  state.spread = next - (next % step);
  paintBook();
});
document.querySelector("#pdf-side").addEventListener("click", () => openReadMenu("pages"));
document.querySelector("#pdf-note").addEventListener("click", () => {
  const page = Number(document.querySelector("#pdf-page-no").value) || 1;
  draftPostIt(page);
});
function stepPdfPage(delta) {
  const total = state.original && state.original.pages ? state.original.pages.length : 0;
  const current = Number(document.querySelector("#pdf-page-no").value) || 1;
  const next = Math.max(1, Math.min(total || current, current + delta));
  showPdfPage(next);
}
function stepPage(delta) {
  if (document.body.classList.contains("original-mode")) stepPdfPage(delta);
  else turnPage(delta * pagesPerView());
}
document.querySelector("#page-back").addEventListener("click", () => stepPage(-1));
document.querySelector("#page-forward").addEventListener("click", () => stepPage(1));
document.querySelector("#dock-note").addEventListener("click", () => {
  const page = Number(document.querySelector("#pdf-page-no").value) || 1;
  draftPostIt(page);
});
document.querySelector("#dock-index").addEventListener("click", () => openReadMenu("index"));
document.querySelector("#dock-zoom-out").addEventListener("click", () => stepPdfZoom(-1));
document.querySelector("#dock-zoom-in").addEventListener("click", () => stepPdfZoom(1));
document.querySelector("#pdf-thumbs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-pdf-page]");
  if (!button) return;
  const page = document.querySelector(`#pdf-page-${button.dataset.pdfPage}`);
  if (page) page.scrollIntoView({ block: "start", behavior: reducedMotion.matches ? "auto" : "smooth" });
});
document.querySelector("#pdf-scroll").addEventListener("scroll", () => {
  if (talkLive) seatHear();
  const scroll = document.querySelector("#pdf-scroll");
  const input = document.querySelector("#pdf-page-no");
  if (!scroll || !input || document.activeElement === input) return;
  const mark = scroll.scrollTop + 80;
  let current = 1;
  for (const page of scroll.querySelectorAll(".pdf-page")) {
    if (page.offsetTop <= mark) current = Number(page.id.replace("pdf-page-", "")) || current;
  }
  if (input.value !== String(current)) {
    input.value = String(current);
    paintReadDrawer();
  }
  if (paintOriginal.sliding || !state.original || !state.original.pages) return;
  const pages = state.original.pages;
  const head = scroll.querySelector(".pdf-page");
  const tail = scroll.querySelector(".pdf-page:last-child");
  const nearEnd = tail && pdfPageNo(tail) < pages.length
    && scroll.scrollTop + scroll.clientHeight > tail.offsetTop + tail.offsetHeight * 0.4;
  const nearStart = head && pdfPageNo(head) > 1
    && scroll.scrollTop < head.offsetTop + head.offsetHeight * 0.6;
  if (!nearEnd && !nearStart) return;
  paintOriginal.sliding = true;
  state.pdfAt = nearEnd ? Math.max(1, current) : Math.max(1, pdfPageNo(head) - READ_AHEAD + 1);
  extendPdfOnly();
  paintOriginal.sliding = false;
});
document.querySelector("#pdf-scroll").addEventListener("load", (event) => {
  if (event.target && event.target.tagName === "IMG") keepPdfAnchor(applyPdfZoom);
}, true);
document.querySelector("#pdf-page-no").addEventListener("change", () => {
  const pages = (state.original && state.original.pages) || [];
  const position = Math.min(Math.max(1, Number(document.querySelector("#pdf-page-no").value) || 1), pages.length || 1);
  state.pdfJump = position;
  paintOriginal();
});
document.querySelector("#pdf-zoom-out").addEventListener("click", () => stepPdfZoom(-1));
document.querySelector("#pdf-zoom-in").addEventListener("click", () => stepPdfZoom(1));
document.querySelector("#pdf-zoom-label").addEventListener("click", () => {
  const menu = document.querySelector("#pdf-zoom-menu");
  const open = menu.hidden;
  closePdfMenus();
  menu.hidden = !open;
  document.querySelector("#pdf-zoom-label").setAttribute("aria-expanded", String(open));
});
document.querySelector("#pdf-zoom-menu").addEventListener("click", (event) => {
  const button = event.target.closest("[data-zoom]");
  if (!button) return;
  state.pdfZoom = button.dataset.zoom === "width" || button.dataset.zoom === "page" ? button.dataset.zoom : Number(button.dataset.zoom);
  closePdfMenus();
  applyPdfZoom();
});
document.querySelector("#pdf-rotate").addEventListener("click", () => {
  state.pdfTurn = (state.pdfTurn + 90) % 360;
  applyPdfZoom();
});
document.querySelector("#pdf-menu").addEventListener("click", () => {
  const menu = document.querySelector("#pdf-menu-panel");
  const open = menu.hidden;
  closePdfMenus();
  menu.hidden = !open;
  document.querySelector("#pdf-menu").setAttribute("aria-expanded", String(open));
});
document.querySelector("#pdf-menu-panel").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-pdf]");
  if (!button) return;
  closePdfMenus();
  const action = button.dataset.pdf;
  if (action === "side") document.querySelector("#pdf-side").click();
  if (action === "width" || action === "page") {
    state.pdfZoom = action;
    applyPdfZoom();
  }
  if (action === "two") {
    state.pdfTwo = !state.pdfTwo;
    applyPdfZoom();
  }
  if (action === "rotate") document.querySelector("#pdf-rotate").click();
  if (action === "download") {
    if (!state.book || !window.skald.savePdf) return;
    const saved = await window.skald.savePdf(state.book.book_id);
    if (saved && !saved.ok && !saved.cancelled) oops(saved.error || t("pdf.save_failed"));
  }
  if (action === "print") window.print();
});
document.querySelector("#pdf-download").addEventListener("click", async () => {
  if (!state.book || !window.skald.savePdf) return;
  const saved = await window.skald.savePdf(state.book.book_id);
  if (saved && !saved.ok && !saved.cancelled) oops(saved.error || t("pdf.save_failed"));
});
document.querySelector("#pdf-print").addEventListener("click", () => window.print());
document.querySelector("#paper").addEventListener("click", () => togglePopover("#paper", "#paper-panel"));
document.querySelector("#paper-panel").addEventListener("click", (event) => {
  const button = event.target.closest("[data-theme]");
  if (!button) return;
  document.documentElement.style.removeProperty("--sheet-paper");
  document.documentElement.style.removeProperty("--paper");
  applyTheme(button.dataset.theme);
});
document.querySelector("#paper-color").addEventListener("input", (event) => applyPaperColor(event.target.value));
async function pickBackdrop(input) {
  const file = input.files && input.files[0];
  input.value = "";
  if (!file) return;
  if (!file.type.startsWith("image/")) {
    say(t("backdrop.no_video"));
    return;
  }
  if (!webMode && window.skald.setBackdrop && window.skald.pathForFile) {
    const saved = await window.skald.setBackdrop(window.skald.pathForFile(file));
    if (!saved.ok) {
      oops(saved.error || t("backdrop.failed"));
      return;
    }
    showBackdrop(saved.kind, saved.url);
    return;
  }
  showBackdrop("image", URL.createObjectURL(file));
}
document.querySelector("#image-pick").addEventListener("click", () => document.querySelector("#image-file").click());
document.querySelector("#image-file").addEventListener("change", (event) => pickBackdrop(event.target));
document.querySelector("#backdrop-clear").addEventListener("click", async () => {
  if (window.skald.clearBackdrop) await window.skald.clearBackdrop();
  hideBackdrop();
});

document.querySelector("#reading-mode").addEventListener("click", () => setReading(!state.reading));
document.querySelector("#turn-back").addEventListener("click", () => turnPage(-pagesPerView()));
document.querySelector("#turn-forward").addEventListener("click", () => turnPage(pagesPerView()));
window.addEventListener("resize", () => {
  if (document.body.classList.contains("original-mode")) applyPdfZoom();
  if (!state.book || state.playing || !state.segments.length) return;
  renderPage();
});
window.addEventListener("resize", paintShelfScroll);

/* Spelaren kan bli två rader i ett smalt fönster. Sidan rättar sig efter den höjd som blev. */
if ("ResizeObserver" in window) {
  const player = document.querySelector("#player");
  new ResizeObserver(() => {
    if (player.offsetHeight) document.documentElement.style.setProperty("--dock-h", `${player.offsetHeight}px`);
  }).observe(player);
  let relay = 0;
  new ResizeObserver(() => {
    window.clearTimeout(relay);
    relay = window.setTimeout(() => {
      if (!state.book || !state.segments.length) return;
      if (document.body.classList.contains("original-mode") || document.body.classList.contains("film-mode")) return;
      const leaf = document.querySelector("#leaf-left");
      if (!leaf.clientHeight || (leaf.clientHeight === renderPage.height && leaf.clientWidth === renderPage.width)) return;
      renderPage.height = leaf.clientHeight;
      renderPage.width = leaf.clientWidth;
      renderPage.key = "";
      renderPage();
    }, 120);
  }).observe(document.querySelector("#quire"));
}

applySpeed(state.speed);
applyGain(state.gain * 100);
document.querySelector("#voice-gain").addEventListener("input", (event) => applyGain(event.target.value));

function installWeb() {
  if (window.skald) return;
  webMode = true;
  document.body.classList.add("web");
  const api = async (path, options) => {
    try {
      const asked = options || {};
      const response = await fetch(path, { ...asked, headers: { ...(asked.headers || {}), "X-Skald-Lang": I18n.lang() } });
      return await response.json();
    } catch {
      return { ok: false, error: t("web.no_computer") };
    }
  };
  const post = (path, payload) => api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
  const onComputer = (key) => () => Promise.resolve({ ok: false, error: t(key) });
  const media = async (rel) => {
    const response = await fetch("/media/" + String(rel || "").split("/").map(encodeURIComponent).join("/"));
    if (!response.ok) return { ok: false };
    return {
      ok: true,
      bytes: new Uint8Array(await response.arrayBuffer()),
      mime: response.headers.get("content-type") || "image/png",
    };
  };
  window.skald = {
    status: () => api("/api/status"),
    books: () => api("/api/books"),
    book: (id) => api("/api/book?id=" + encodeURIComponent(id)),
    prepare: (id, chapter) => api("/api/prepare?id=" + encodeURIComponent(id) + "&chapter=" + encodeURIComponent(chapter)),
    original: (id, chapter) => api("/api/original?id=" + encodeURIComponent(id) + "&chapter=" + encodeURIComponent(chapter)),
    settingsGet: () => api("/api/settings"),
    settingsSet: (settings) => api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings || {}),
    }),
    saveMindKey: () => Promise.resolve({ ok: false, error: t("voices.key_computer_only") }),
    cloneVoice: () => Promise.resolve({ ok: false, error: t("clone.on_computer") }),
    artifacts: (id, chapter) => api("/api/artifacts?id=" + encodeURIComponent(id) + "&chapter=" + encodeURIComponent(chapter)),
    explainImage: (payload) => api("/api/explain", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }),
    askSection: (payload) => api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }),
    marks: (id, chapter) => api("/api/marks?id=" + encodeURIComponent(id) + "&chapter=" + encodeURIComponent(chapter)),
    addMark: (payload) => api("/api/mark", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }),
    selectionAi: (payload) => api("/api/selection", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    }),
    sample: () => api("/api/sample", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }),
    importText: (title, text) => api("/api/import-text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, text }),
    }),
    importFile: () => Promise.resolve({ ok: false, error: t("web.paste_or_computer") }),
    importPaths: () => Promise.resolve({ ok: false, error: t("web.paste_or_computer") }),
    pathForFile: () => "",
    analyze: (id) => api("/api/book?id=" + encodeURIComponent(id)),
    setVoice: () => Promise.resolve({ ok: true, local: true }),
    voices: () => {
      const list = window.speechSynthesis ? speechSynthesis.getVoices() : [];
      return Promise.resolve({
        ok: true,
        voices: list.map((voice) => ({
          name: voice.name,
          label: voice.name,
          culture: voice.lang,
          engine: "phone",
          downloaded: true,
        })),
      });
    },
    speak: (job) => Promise.resolve({ ok: true, web: true, job }),
    stop: () => {
      if (window.speechSynthesis) speechSynthesis.cancel();
      return Promise.resolve({ ok: true });
    },
    cover: media,
    image: media,
    imageUrl: (rel) => "/media/" + String(rel || "").split("/").map(encodeURIComponent).join("/"),
    media: () => Promise.resolve({ ok: false, cues: [] }),
    pageWords: () => Promise.resolve({ ok: true, pages: [] }),
    notes: (id) => api("/api/notes?id=" + encodeURIComponent(id)),
    deleteMark: (payload) => post("/api/delete-mark", payload),
    setGoal: (bookId, goal) => post("/api/set-goal", { book_id: bookId, goal }),
    finishLoop: (id) => post("/api/finish-loop", { book_id: id }),
    removeBook: onComputer("web.trash"),
    setBackdrop: onComputer("web.backdrop"),
    savePdf: onComputer("web.pdf"),
    downloadVoices: onComputer("web.voices"),
    saveSonioxKey: onComputer("voices.key_computer_only"),
    sonioxVoices: onComputer("web.soniox"),
  };
}

installWeb();
if (!window.skald.phone) document.querySelector("#phone").hidden = true;
if (webMode && "serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

document.querySelector("#phone").addEventListener("click", async () => {
  if (!window.skald.phone) return;
  if (!document.querySelector("#phone-card").hidden) {
    setPhoneCard(false);
    return;
  }
  say(t("phone.starting"));
  const payload = await window.skald.phone();
  if (!payload.ok) {
    oops(payload.error || t("phone.failed"));
    return;
  }
  document.querySelector("#qr").innerHTML = payload.svg || "";
  document.querySelector("#phone-url").textContent = payload.url || "";
  setPhoneCard(true);
  say("");
  document.querySelector("#phone-close").focus();
});
document.querySelector("#phone-close").addEventListener("click", () => {
  setPhoneCard(false);
  document.querySelector("#phone").focus();
});

boot();
