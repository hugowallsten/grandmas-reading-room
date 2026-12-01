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

function say(message) {
  statusEl.textContent = message || "";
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
  return [{ id: "hyllan", name: "Hyllan" }];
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
    .map((shelf) => `<button type="button" data-shelf="${esc(shelf.id)}" aria-pressed="${shelf.id === state.shelf ? "true" : "false"}">${esc(shelf.name)}</button>`)
    .join("") + `<button type="button" data-shelf-new="1">Ny hylla</button>`;
}

function renderBooks() {
  const shown = booksHere();
  const rows = [];
  for (let index = 0; index < shown.length; index += 16) rows.push(shown.slice(index, index + 16));
  booksEl.innerHTML = rows
    .map((row) => `<li class="shelf-row">${row.map((book) => {
      const cloth = spineCloth(book.book_id);
      return `<button type="button" class="volume" data-book="${esc(book.book_id)}" style="--cloth:${cloth};color:${contrastInk(cloth)}" aria-label="${esc(book.title)}"><span class="tome"><span class="spine-edge" aria-hidden="true"></span><span class="spine-title">${esc(book.title)}</span></span><span class="page-edge" aria-hidden="true"></span><span class="plank" aria-hidden="true"></span></button>`;
    }).join("")}</li>`)
    .join("");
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
  card.querySelector(".card-meta").textContent = [book.work_date, book.author].filter(Boolean).join(" · ");
  card.querySelector(".card-blurb").textContent = book.blurb || book.about || "";
  card.querySelector(".card-level").textContent = book.difficulty ? `Svårighet ${book.difficulty}` : "";
  const paper = "#f7f1e4";
  card.style.background = paper;
  card.style.color = contrastInk(paper);
  const rect = button.getBoundingClientRect();
  const width = Math.min(560, window.innerWidth - 48);
  let left = rect.right + 18;
  if (left + width > window.innerWidth - 72) left = Math.max(16, rect.left - width - 18);
  const top = Math.max(16, Math.min(rect.top, window.innerHeight - 460));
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
  paintReadDrawer();
}

function openReadMenu(tab) {
  const drawer = document.querySelector("#read-drawer");
  const button = document.querySelector("#read-menu");
  if (!drawer || !button) return;
  const show = tab ? true : drawer.hidden;
  drawer.hidden = !show;
  button.setAttribute("aria-expanded", String(show));
  if (show) setDrawerTab(tab || (document.querySelector("#drawer-pages").getAttribute("aria-pressed") === "true" ? "pages" : "index"));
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
  const list = document.querySelector("#drawer-index-list");
  const pages = document.querySelector("#drawer-page-list");
  if (!list || !pages) return;
  const chapterKey = state.chapters.map((chapter) => `${chapter.position}:${chapter.title}`).join("|");
  if (list.dataset.key !== chapterKey) {
    list.dataset.key = chapterKey;
    list.innerHTML = state.chapters.map((chapter) => (
      `<li><button type="button" data-chapter="${chapter.position}"><span class="idx-no">${chapter.position}</span>${esc(chapter.title)}</button></li>`
    )).join("") || "<li><button type=\"button\" disabled>Inget index</button></li>";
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
        return `<button type="button" data-preview="${position}"><span class="preview-no">Sida ${position}</span></button>`;
      }).join("");
    } else {
      pages.innerHTML = (state.textPages || []).map((page, index) => (
        `<button type="button" data-preview="${index + 1}"><span class="preview-sheet">${page.html || ""}</span><span class="preview-no">${index + 1}</span></button>`
      )).join("") || "<p class=\"preview-no\">Inga sidor ännu.</p>";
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
    ["Svenska, på datorn", state.voices.filter((voice) => voice.engine === "piper" && String(voice.culture || "").toLowerCase().startsWith("sv"))],
    ["Reserv, på datorn", state.voices.filter((voice) => voice.engine === "piper" && !String(voice.culture || "").toLowerCase().startsWith("sv"))],
    ["Windows", state.voices.filter((voice) => voice.engine === "sapi")],
  ];
  return groups
    .filter(([, voices]) => voices.length)
    .map(([label, voices]) => {
      const options = voices.map((voice) => {
        const ready = voice.downloaded === false ? " · hämtas" : "";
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
  narrator.innerHTML = `<option value="">Standard</option>${state.voices.map((voice) => `<option value="${esc(voice.name)}">${esc(voice.label || voice.name)}</option>`).join("")}`;
  narrator.value = [...narrator.options].some((option) => option.value === picked) ? picked : "";
  pool.innerHTML = state.voices.map((voice) => `<label class="check"><input type="checkbox" value="${esc(voice.name)}" ${open || allowed.has(voice.name) ? "checked" : ""} /> ${esc(voice.label || voice.name)}</label>`).join("");
}

function renderCast() {
  peopleEl.innerHTML = state.cast
    .map((person) => {
      const role = person.role === "narrator" ? "berättare" : (person.trait || "talar");
      return `<li class="person"><strong>${esc(person.name)}</strong><small>${esc(role)}</small><label class="chrome" for="voice-${esc(person.name)}">Röst</label><select id="voice-${esc(person.name)}" data-person="${esc(person.name)}" aria-label="Röst för ${esc(person.name)}">${voiceOptions(person.voice_name)}</select></li>`;
    })
    .join("");
  const piper = state.voices.filter((voice) => voice.engine === "piper" && voice.downloaded);
  const soniox = state.voices.filter((voice) => voice.engine === "soniox");
  voiceNote.textContent = soniox.length
    ? `Soniox läser. ${piper.length} reservröster finns på datorn.`
    : `Piper läser. ${piper.length} röster finns på datorn.`;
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
  view.scrollTo({ top: Math.max(0, view.scrollTop + seen.top - frame.top - frame.height * 0.28), behavior: reducedMotion.matches ? "auto" : "smooth" });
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
  line.hidden = false;
  line.style.left = `${rect.left - pad}px`;
  line.style.width = `${Math.max(18, rect.width + pad * 2)}px`;
  line.style.top = `${rect.top - pad}px`;
  line.style.height = `${Math.max(16, rect.height + pad * 2)}px`;
}

function setWord(at) {
  if (at === follow.at) return;
  follow.words.forEach((word, index) => {
    word.classList.toggle("now-word", index === at);
    word.classList.toggle("said", index < at);
  });
  follow.at = at;
  const live = [...document.querySelectorAll("#pdf-view .pdf-word.live")];
  live.forEach((span, index) => span.classList.toggle("now-word", index === at));
  placeSpeakLine();
}

function stopFollow() {
  if (follow.frame) cancelAnimationFrame(follow.frame);
  follow.frame = 0;
  follow.audio = null;
  follow.words = [];
  follow.ends = [];
  follow.at = -1;
}

function startFollow(audio) {
  stopFollow();
  const sentence = document.querySelector(document.body.classList.contains("slip") ? "#slip-paper .sentence.now" : "#book .sentence.now");
  const words = sentence ? [...sentence.querySelectorAll(".word")] : [];
  if (!words.length) return;
  follow.audio = audio;
  follow.words = words;
  follow.ends = wordEnds(words);
  const update = () => {
    if (follow.audio !== audio) return;
    if (audio.ended) {
      setWord(words.length);
      return;
    }
    const duration = audio.duration;
    if (!Number.isFinite(duration) || duration <= 0) return;
    const share = Math.min(0.9999, Math.max(0, audio.currentTime / duration));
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
  paper.innerHTML = parts.join("") || "<p>Öppna en bok och spela, så skrivs meningen här.</p>";
  document.querySelectorAll(".slip-lines button").forEach((button) => {
    button.setAttribute("aria-pressed", String(Number(button.dataset.lines) === state.slipLines));
  });
}

async function setSlip(on) {
  if (on && (!state.book || !state.segments.length)) {
    say("Öppna en bok först. Den lilla vyn visar meningarna som sägs.");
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
  el.src = `skald://media/${encodeURIComponent(state.book.book_id)}`;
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
  toggleContentsEl.textContent = state.contentsHidden ? "Visa innehåll" : "Dölj innehåll";
  toggleContentsEl.setAttribute("aria-expanded", String(!state.contentsHidden));
}

function renderMode() {
  const filmButton = document.querySelector("#mode-film");
  const originalButton = document.querySelector("#mode-original");
  if (filmButton) {
    filmButton.hidden = !hasFilm();
    filmButton.textContent = state.book && state.book.media_kind === "audio" ? "Ljud" : "Video";
  }
  if (originalButton) originalButton.hidden = hasFilm();
  for (const button of document.querySelectorAll(".mode [data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === state.mode));
  }
  const pictures = showsPictures();
  sentencesEl.hidden = true;
  originalEl.hidden = true;
  document.querySelector("#book").classList.toggle("scan", pictures && state.original.kind === "pages");
  pageEl.classList.toggle("as-pages", pictures && state.original.kind === "pages");
  let note = "";
  if (state.mode === "original" && state.book) {
    if (!hasOriginal()) {
      note = state.book.source_path
        ? "Boken har inga bilder, så originalet är samma text."
        : "Originalfilen är inte sparad för den här boken. Här är texten.";
    } else if (!state.original) {
      note = "Hämtar originalet…";
    } else if (state.original.kind === "pages") {
      note = `${state.original.pages.length} sidor ur originalet.`;
    } else if (state.original.kind === "flow" && !state.original.figures) {
      note = "Inga bilder i det här kapitlet.";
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
  img.src = `skald://image/${rel.split("/").map(encodeURIComponent).join("/")}`;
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
        ? `<figure class="original-figure"><img alt="Bild ur boken" data-image="${esc(block.path)}"${sizeAttrs(block)} /></figure>`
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
  const byPage = new Map((pack.pages || []).map((page) => [Number(page.position), page.words || []]));
  for (const layer of document.querySelectorAll("#pdf-view .pdf-text")) {
    const words = byPage.get(Number(layer.dataset.page)) || [];
    layer.innerHTML = words.map((word) => {
      const token = tokens(word.t)[0] || "";
      return `<span class="pdf-word" data-t="${esc(token)}" style="left:${Number(word.x) * 100}%;top:${Number(word.y) * 100}%;width:${Number(word.w) * 100}%;height:${Number(word.h) * 100}%">${esc(word.t)}</span>`;
    }).join("");
  }
  followPdf();
}

const READ_AHEAD = 5;

async function loadPageWords(start) {
  if (!state.book || state.book.original_kind !== "pages" || !window.skald.pageWords) return;
  const from = Math.max(1, Number(start) || state.pdfAt || 1);
  const token = `${state.book.book_id}:${from}`;
  if (loadPageWords.token === token) {
    paintPageWords();
    return;
  }
  loadPageWords.token = token;
  const payload = await window.skald.pageWords(state.book.book_id, from, READ_AHEAD + 1);
  if (!state.book || loadPageWords.token !== token || !payload || !payload.ok) return;
  state.pageWords = { book: state.book.book_id, pages: payload.pages || [] };
  paintPageWords();
}

function followPdf() {
  if (!document.body.classList.contains("original-mode")) return;
  const segment = state.segments[state.index];
  const want = segment ? tokens(segment.text).slice(0, 12) : [];
  const spans = [...document.querySelectorAll("#pdf-view .pdf-word")];
  spans.forEach((span) => span.classList.remove("live"));
  if (!want.length || !spans.length) return;
  const words = spans.map((span) => span.dataset.t || "");
  for (let i = 0; i <= words.length - want.length; i += 1) {
    let same = true;
    for (let j = 0; j < want.length; j += 1) {
      if (words[i + j] !== want[j]) {
        same = false;
        break;
      }
    }
    if (!same) continue;
    for (let j = 0; j < want.length; j += 1) spans[i + j].classList.add("live");
    placePdfRegion();
    const host = spans[i].closest(".pdf-page");
    const pos = host ? Number(host.id.replace("pdf-page-", "")) : 0;
    if (pos && pos >= state.pdfAt + READ_AHEAD - 1) {
      state.pdfAt = pos;
      const scroll = document.querySelector("#pdf-scroll");
      if (scroll && !String(scroll.dataset.key || "").endsWith(`:${pos}`)) {
        scroll.dataset.key = "";
        paintOriginal();
      }
    }
    return;
  }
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
  if (!pictures) return;
  const pages = state.original.pages || [];
  const scroll = document.querySelector("#pdf-scroll");
  const count = document.querySelector("#pdf-page-count");
  if (count) count.textContent = `/ ${pages.length || 1}`;
  const start = Math.max(1, Number(state.original.start_page) || 1);
  const land = `${state.book && state.book.book_id}:${start}`;
  if (view.dataset.landed !== land) {
    view.dataset.landed = land;
    state.pdfAt = start;
  }
  if (!state.pdfAt) state.pdfAt = start;
  const from = Math.min(Math.max(1, state.pdfAt), pages.length || 1);
  const slice = pages.slice(from - 1, from + READ_AHEAD);
  const windowKey = `${state.book && state.book.book_id}:${from}`;
  if (scroll && scroll.dataset.key !== windowKey) {
    if (scroll._watch) scroll._watch.disconnect();
    for (const img of scroll.querySelectorAll("img")) {
      if (img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
    }
    scroll.dataset.key = windowKey;
    scroll.innerHTML = slice.map((page) => {
      const position = Number(page.position);
      return `<figure class="pdf-page" id="pdf-page-${position}" data-turn="${state.pdfTurn}"><div class="pdf-sheet"><img alt="Sida ${position}" data-image="${esc(page.path)}"${sizeAttrs(page)} /><div class="pdf-text" data-page="${position}"></div></div><p class="leaf-no">${position}</p></figure>`;
    }).join("");
    for (const img of scroll.querySelectorAll("img[data-image]")) loadImage(img);
    applyPdfZoom();
  }
  const target = view.querySelector(`#pdf-page-${start}`);
  if (target && scroll && scroll.dataset.scrolled !== land) {
    scroll.dataset.scrolled = land;
    scroll.scrollTo({ top: target.offsetTop, behavior: "auto" });
  }
  loadPageWords(from);
  paintReadDrawer();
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
    say((payload && payload.error) || "Originalet gick inte att visa.");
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

function rememberPlace() {
  if (!state.book) return;
  localStorage.setItem("hogl.place", JSON.stringify({
    book: state.book.book_id,
    chapter: state.chapter,
    index: state.index,
    spread: state.spread,
  }));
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
      html: `<figure class="original-page"><img alt="Sida ${Number(page.position)}" data-image="${esc(page.path)}"${sizeAttrs(page)} /></figure>`,
    }));
  }
  if (state.original.kind === "flow") {
    const blocks = state.original.blocks || [];
    if (!blocks.length) return null;
    return blocks.map((block) => ({
      indices: [],
      html: block.kind === "figure"
        ? `<figure class="original-figure"><img alt="Bild ur boken" data-image="${esc(block.path)}"${sizeAttrs(block)} /></figure>`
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
  document.querySelector("#turn-back").disabled = state.spread <= 0;
  document.querySelector("#turn-forward").disabled = state.spread + step >= pages.length;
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
    const segment = state.segments[state.index];
    const place = Math.max(1, state.index);
    nowEl.textContent = segment ? `${segment.speaker} · ${segment.emotion_label} · ${voiceLabel(segment.voice_name)}` : "";
    progressEl.textContent = state.segments.length ? `Mening ${place} av ${state.segments.length}` : "";
    rememberPlace();
    followPdf();
    paintSlip();
    paintReadDrawer();
    return;
  }
  document.querySelector("#kicker").textContent = book.language === "en" ? "Engelska" : "Svenska";
  document.querySelector("#book-title").textContent = book.title;
  document.querySelector("#about").textContent = book.about || "";
  document.querySelector("#chapter-title").textContent = chapter ? chapter.title : "";
  const title = chapter ? chapter.title : "";
  if (quiet) {
    renderPage.key = laid;
    state.textPages = [];
    const segment = state.segments[state.index];
    const place = Math.max(1, state.index);
    nowEl.textContent = segment ? `${segment.speaker} · ${segment.emotion_label} · ${voiceLabel(segment.voice_name)}` : "";
    progressEl.textContent = state.segments.length ? `Mening ${place} av ${state.segments.length}` : "";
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
  const segment = state.segments[state.index];
  const shown = state.segments.filter((item, index) => !(index === 0 && item.text === title));
  const place = Math.max(1, state.index);
  nowEl.textContent = segment
    ? `${segment.speaker} · ${segment.emotion_label} · ${voiceLabel(segment.voice_name)}`
    : "";
  progressEl.textContent = state.segments.length ? `Mening ${place} av ${state.segments.length}` : "";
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

async function loadChapter() {
  if (!state.book) return;
  say("Läser kapitlet…");
  const left = document.querySelector("#leaf-left");
  if (left && !left.querySelector(".sentence")) {
    left.innerHTML = `<div class="sentences"><p>Läser kapitlet…</p></div>`;
  }
  const prepared = await window.skald.prepare(state.book.book_id, state.chapter);
  if (!prepared.ok) {
    say(prepared.error || "Kapitlet gick inte att läsa.");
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
  say("");
  loadOriginal();
  await loadArtifacts();
  await loadMarks();
}

async function openBook(id, preferred) {
  const payload = await window.skald.book(id);
  if (!payload.ok) {
    say(payload.error || "Boken gick inte att öppna.");
    return;
  }
  if (!state.book || state.book.book_id !== payload.book.book_id) {
    resetOriginal();
    state.pageWords = null;
  }
  state.book = payload.book;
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
  const place = savedPlace();
  if (place && place.book === payload.book.book_id) {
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
  await loadChapter();
}

async function refreshBooks() {
  const payload = await window.skald.books();
  if (!payload.ok) {
    say(payload.error || "Biblioteket gick inte att läsa.");
    return;
  }
  state.books = arrangeShelf(payload.books || []);
  renderShelfTabs();
  renderBooks();
}

async function takeIn(payload) {
  if (!payload || payload.cancelled) return;
  if (!payload.ok) {
    say(payload.error || "Texten gick inte att läsa.");
    return;
  }
  say(payload.book.analysis === "ai" ? "Handlingen är läst." : "Kapitlen är delade.");
  await refreshBooks();
  await openBook(payload.book.book_id);
}

function setPlaying(on) {
  state.playing = on;
  playEl.textContent = on ? "Pausa" : "Spela kapitlet";
  const slipPlay = document.querySelector("#slip-play");
  if (slipPlay) slipPlay.textContent = on ? "Pausa" : "Spela";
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
  const saved = Number(localStorage.getItem("hogl.gain"));
  if (!Number.isFinite(saved)) return 0.85;
  return Math.min(1, Math.max(0, saved));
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
  const saved = Number(localStorage.getItem("hogl.zoom"));
  if (!Number.isFinite(saved)) return 1;
  return Math.min(2, Math.max(0.7, Math.round(saved * 10) / 10));
}

function applyZoom(next) {
  const zoom = Math.min(2, Math.max(0.7, Math.round(Number(next) * 10) / 10));
  document.documentElement.style.setProperty("--text-zoom", String(zoom));
  localStorage.setItem("hogl.zoom", String(zoom));
  const label = document.querySelector("#zoom-label");
  if (label) label.textContent = `${Math.round(zoom * 100)}%`;
  if (state.book && state.segments.length && document.body.classList.contains("reader") && !document.body.classList.contains("original-mode") && !document.body.classList.contains("film-mode")) {
    renderPage.height = 0;
    renderPage.width = 0;
    renderPage.key = "";
    renderPage();
  }
}

function readSpeed() {
  const saved = Number(localStorage.getItem("hogl.speed"));
  if (!Number.isFinite(saved)) return 1;
  return Math.min(2, Math.max(0.5, Math.round(saved * 20) / 20));
}

function speedLabel(value) {
  return `${value.toFixed(2).replace(".", ",")}×`;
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
  button.textContent = on ? "Avsluta läsläge" : "Läsläge";
  button.setAttribute("aria-pressed", on ? "true" : "false");
}

function playBytes(bytes, token, onAudio) {
  return new Promise((resolve, reject) => {
    const data = bytes && bytes.byteLength ? bytes : null;
    if (!data) {
      reject(new Error("Rösten gav ingen ljudfil."));
      return;
    }
    const url = URL.createObjectURL(new Blob([data], { type: "audio/wav" }));
    const audio = new Audio(url);
    audio.preservesPitch = true;
    audio.playbackRate = 1;
    audio.volume = state.gain;
    state.audio = audio;
    if (onAudio) onAudio(audio);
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
    audio.onerror = () => done(new Error("Ljudet gick inte att spela."));
    audio.play().catch((error) => done(new Error(error && error.message ? error.message : "Ljudet blockerades.")));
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
  clipAhead.clear();
  state.token += 1;
  if (window.speechSynthesis) speechSynthesis.cancel();
  stopAudio();
  if (cancelWait) cancelWait();
  await window.skald.stop();
  setPlaying(false);
}

function sectionText() {
  const segment = state.segments[state.index];
  return segment ? segment.text : "";
}

function renderArtifacts(rows) {
  const host = document.querySelector("#artifacts");
  state.artifacts = rows || [];
  host.innerHTML = state.artifacts.map((row) => `<details class="artifact" open><summary>${esc(row.title)}</summary><p>${esc(row.body)}</p><button type="button" data-download="${esc(row.artifact_id)}">Ladda ner</button></details>`).join("");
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
  node.innerHTML = `<p><span class="chrome">${who === "ai" ? "AI" : "Du"}</span></p>${table || `<p>${esc(text)}</p>`}`;
  log.appendChild(node);
  log.scrollTop = log.scrollHeight;
}

function openCopilot(quote) {
  state.quote = quote;
  document.querySelector("#copilot-quote").textContent = quote;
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
    const title = mark.kind === "note" ? "Note" : mark.kind === "highlight" ? "Markering" : mark.kind === "table" ? "Tabell" : mark.kind === "search" ? "Från nätet" : "Omskrivning";
    item.innerHTML = `<summary>${esc(title)}</summary><p>${esc(mark.comment || mark.quote)}</p>${mark.body ? `<p>${esc(mark.body)}</p>` : ""}`;
    host.appendChild(item);
  });
}

async function saveMark(kind) {
  if (!state.book || !state.quote) return;
  const payload = await window.skald.addMark({
    book_id: state.book.book_id,
    chapter: state.chapter,
    kind,
    quote: state.quote,
    comment: document.querySelector("#mark-comment").value,
  });
  document.querySelector("#mark-menu").hidden = true;
  document.querySelector("#mark-comment").value = "";
  if (!payload.ok) {
    say(payload.error || "Markeringen sparades inte.");
    return;
  }
  state.marks = [...(state.marks || []), payload.mark];
  paintMarks();
  say(kind === "note" ? "Noten är sparad." : "Markeringen är sparad.");
}

async function askSelection(task) {
  if (!state.book || !state.quote) return;
  const prompt = document.querySelector("#copilot-prompt").value;
  copilotSay(prompt || (task === "search" ? "Sök på nätet" : task === "table" ? "Gör en tabell" : "Skriv om"), "you");
  say("AI tänker…");
  const payload = await window.skald.selectionAi({
    book_id: state.book.book_id,
    chapter: state.chapter,
    quote: state.quote,
    task,
    prompt,
  });
  if (!payload.ok) {
    say(payload.error || "AI svarade inte.");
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
  say("Tittar på bilden…");
  const payload = await window.skald.explainImage({
    book_id: state.book.book_id,
    chapter: state.chapter,
    path: img.dataset.image,
  });
  if (!payload.ok) {
    say(payload.error || "Bilden gick inte att förklara.");
    return;
  }
  renderArtifacts([...(state.artifacts || []), payload.artifact]);
  await speakNote(payload.artifact.body);
  say("Bilden är förklarad. Tryck på spela för att fortsätta.");
}

async function askAbout(kind) {
  if (!state.book) return;
  say("Berättaren tänker…");
  const payload = await window.skald.askSection({
    book_id: state.book.book_id,
    chapter: state.chapter,
    text: sectionText(),
    kind,
    question: document.querySelector("#ask-text").value,
  });
  if (!payload.ok) {
    say(payload.error || "Frågan gick inte fram.");
    return;
  }
  renderArtifacts([...(state.artifacts || []), payload.artifact]);
  await speakNote(payload.artifact.body);
  say("");
}

async function play() {
  if (!state.book) return;
  if (state.playing) {
    await stop();
    return;
  }
  if (!state.segments.length) await loadChapter();
  if (!state.segments.length) return;
  if (state.index >= state.segments.length) state.index = 0;
  const token = ++state.token;
  setPlaying(true);
  for (let index = state.index; index < state.segments.length; index += 1) {
    if (token !== state.token) return;
    state.index = index;
    renderPage();
    const picture = document.querySelector("#book img[data-image]:not([data-explained])");
    if (picture) {
      setPlaying(false);
      await explainPicture(picture);
      return;
    }
    const segment = state.segments[index];
    const pending = clipAhead.get(index);
    clipAhead.delete(index);
    const said = pending ? await pending : await window.skald.speak(speakJob(segment));
    prefetchClips(index + 1, token);
    if (token !== state.token) return;
    if (!said.ok) {
      setPlaying(false);
      say(said.error || "Rösten tystnade.");
      return;
    }
    try {
      if (said.web) await speakInBrowser(said.job, token);
      else await playBytes(said.audio, token, startFollow);
    } catch (error) {
      if (token !== state.token) return;
      setPlaying(false);
      say(error.message || "Ljudet gick inte att spela.");
      return;
    }
    if (token !== state.token) return;
    await wait(segment.pause_ms || 140);
  }
  if (token === state.token) {
    state.index = 0;
    renderPage();
    setPlaying(false);
    say("Kapitlet är läst.");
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
  sheetEl.hidden = true;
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
  document.querySelectorAll(".volume.held").forEach((item) => item.classList.remove("held"));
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
    .map((shelf) => `<button type="button" data-move="${esc(shelf.id)}">Till ${esc(shelf.name)}</button>`)
    .join("") + `<button type="button" data-move-new="1">Ny hylla</button>`;
}

function addShelf() {
  const name = window.prompt("Namn på hyllan");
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

async function throwBook(id) {
  const payload = await window.skald.removeBook(id);
  if (!payload || !payload.ok) {
    say((payload && payload.error) || "Boken gick inte att slänga.");
    return;
  }
  const map = shelfMap();
  delete map[id];
  localStorage.setItem("hogl.shelfOf", JSON.stringify(map));
  try {
    const place = JSON.parse(localStorage.getItem("hogl.place") || "null");
    if (place && place.book === id) localStorage.removeItem("hogl.place");
  } catch {
    /* platsen får ligga */
  }
  hideHold();
  await refreshBooks();
}

booksEl.addEventListener("pointerdown", (event) => {
  const button = event.target.closest(".volume");
  if (!button || event.button !== 0) return;
  button.setPointerCapture(event.pointerId);
  shelfDrag = { button, x: event.clientX, y: event.clientY, moved: false, held: false, timer: 0 };
  shelfDrag.timer = window.setTimeout(() => {
    if (!shelfDrag || shelfDrag.moved || shelfDrag.button !== button) return;
    shelfDrag.held = true;
    showHold(button);
  }, 520);
});
booksEl.addEventListener("pointermove", (event) => {
  if (!shelfDrag) return;
  const shift = Math.hypot(event.clientX - shelfDrag.x, event.clientY - shelfDrag.y);
  if (!shelfDrag.moved && shift < 8) return;
  shelfDrag.moved = true;
  if (shelfDrag.timer) window.clearTimeout(shelfDrag.timer);
  hideHold();
  hideBookCard();
  const button = shelfDrag.button;
  button.classList.add("lifting");
  button.style.pointerEvents = "none";
  const well = document.querySelector("#books");
  if (well) {
    const box = well.getBoundingClientRect();
    if (event.clientY < box.top + 56) well.scrollBy({ top: -16 });
    if (event.clientY > box.bottom - 56) well.scrollBy({ top: 16 });
  }
  const under = document.elementFromPoint(event.clientX, event.clientY);
  const target = under && under.closest ? under.closest(".volume") : null;
  if (!target || target === button) return;
  const place = target.getBoundingClientRect();
  const before = event.clientY < place.top + place.height / 2;
  target.parentElement.insertBefore(button, before ? target : target.nextSibling);
});
booksEl.addEventListener("pointerup", (event) => {
  if (!shelfDrag) return;
  const button = shelfDrag.button;
  const moved = shelfDrag.moved;
  const held = shelfDrag.held;
  if (shelfDrag.timer) window.clearTimeout(shelfDrag.timer);
  button.classList.remove("lifting");
  button.style.pointerEvents = "";
  if (button.hasPointerCapture(event.pointerId)) button.releasePointerCapture(event.pointerId);
  shelfDrag = null;
  if (held) {
    suppressOpen = true;
    return;
  }
  if (!moved) return;
  suppressOpen = true;
  rememberShelf();
  renderBooks();
});
booksEl.addEventListener("pointercancel", () => {
  if (!shelfDrag) return;
  if (shelfDrag.timer) window.clearTimeout(shelfDrag.timer);
  shelfDrag.button.classList.remove("lifting");
  shelfDrag.button.style.pointerEvents = "";
  shelfDrag = null;
  hideHold();
});
booksEl.addEventListener("mouseover", (event) => {
  if (shelfDrag && (shelfDrag.moved || shelfDrag.held)) return;
  if (!document.querySelector("#hold-menu").hidden) return;
  const button = event.target.closest(".volume");
  if (button) showBookCard(button);
});
document.querySelector("#shelf-tabs").addEventListener("click", (event) => {
  if (event.target.closest("[data-shelf-new]")) {
    const shelf = addShelf();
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
    await throwBook(id);
    return;
  }
  const move = event.target.closest("[data-move]");
  if (move) {
    moveBook(id, move.dataset.move);
    return;
  }
  if (event.target.closest("[data-move-new]")) {
    const shelf = addShelf();
    if (shelf) moveBook(id, shelf.id);
  }
});
document.addEventListener("pointerdown", (event) => {
  const menu = document.querySelector("#hold-menu");
  if (!menu || menu.hidden) return;
  if (event.target.closest("#hold-menu") || event.target.closest(".volume.held")) return;
  hideHold();
}, true);
document.querySelector("#win-min").addEventListener("click", () => window.skald.windowMinimize());
document.querySelector("#win-close").addEventListener("click", () => window.skald.windowClose());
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
  if (onPdf && document.body.classList.contains("original-mode") && !event.target.closest(".pdf-bar")) {
    event.preventDefault();
    const now = Date.now();
    if (event.shiftKey) {
      if (now - pdfWheelAt < 240) return;
      pdfWheelAt = now;
      scrollPdfBy(event.deltaY > 0 ? 1 : -1);
      return;
    }
    if (now - pdfWheelAt < 50) return;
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

chaptersEl.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-chapter]");
  if (!button) return;
  const was = state.playing;
  await stop();
  state.chapter = Number(button.dataset.chapter);
  renderChapters();
  await loadChapter();
  if (was) await play();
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
    say(payload.error || "Rösten gick inte att byta.");
    return;
  }
  if (payload.local) {
    const person = state.cast.find((item) => item.name === select.dataset.person);
    if (person) person.voice_name = select.value;
    say(`${select.dataset.person} har en ny röst på telefonen.`);
    return;
  }
  state.cast = payload.cast || state.cast;
  renderCast();
  if (state.segments.length) await loadChapter();
  say(`${select.dataset.person} har en ny röst.`);
});

async function leaveBook() {
  if (state.slip) await setSlip(false);
  rememberPlace();
  await stop();
  stopFilm();
  showSpread(false);
  say("");
}

document.querySelector("#back").addEventListener("click", () => leaveBook());
document.querySelector("#close-read").addEventListener("click", () => leaveBook());
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && document.body.classList.contains("reader")) leaveBook();
  if (!event.ctrlKey && !event.metaKey) return;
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
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeSheet();
});

document.querySelector("#sheet").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = document.querySelector("#paste").value;
  if (!text.trim()) {
    document.querySelector("#sheet-error").hidden = false;
    return;
  }
  closeSheet();
  say("Delar upp texten…");
  await takeIn(await window.skald.importText(document.querySelector("#title").value, text));
  document.querySelector("#paste").value = "";
  document.querySelector("#title").value = "";
});

document.querySelector("#open").addEventListener("click", async () => {
  say("Välj en fil.");
  await takeIn(await window.skald.importFile());
});

document.querySelector("#sample").addEventListener("click", async () => {
  say("Lägger in Bryggan.");
  await takeIn(await window.skald.sample());
});

document.querySelector("#again").addEventListener("click", async () => {
  if (!state.book) return;
  say("Läser texten igen…");
  const payload = await window.skald.analyze(state.book.book_id);
  if (!payload.ok) {
    say(payload.error || "Analysen gick inte.");
    return;
  }
  resetOriginal();
  await refreshBooks();
  await openBook(state.book.book_id, state.chapter);
});

document.querySelector("#fetch-voices").addEventListener("click", async () => {
  say("Hämtar reservrösterna…");
  const payload = await window.skald.downloadVoices();
  if (!payload.ok) {
    say(payload.error || "Rösterna gick inte att hämta.");
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say("Reservrösterna är hämtade.");
});

document.querySelector("#save-soniox").addEventListener("click", async () => {
  const key = document.querySelector("#soniox-key").value;
  const payload = await window.skald.saveSonioxKey(key);
  document.querySelector("#soniox-key").value = "";
  say(payload.ok ? "Nyckeln är sparad lokalt." : (payload.error || "Nyckeln sparades inte."));
});

document.querySelector("#soniox-voices").addEventListener("click", async () => {
  say("Hämtar Soniox-röster…");
  const payload = await window.skald.sonioxVoices();
  if (!payload.ok) {
    say(payload.error || "Soniox svarade inte.");
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say("Soniox-rösterna är inne.");
});

function selectionHost(node) {
  if (!node) return false;
  const book = document.querySelector("#book");
  const film = document.querySelector("#pdf-view");
  return (book && book.contains(node)) || (film && film.contains(node));
}

document.querySelector("#pdf-view").addEventListener("click", async (event) => {
  const word = event.target.closest(".pdf-word");
  if (!word) return;
  const picked = window.getSelection();
  if (picked && String(picked).trim().length > 1) return;
  const token = word.dataset.t || "";
  const index = state.segments.findIndex((segment) => tokens(segment.text).includes(token));
  if (index < 0) return;
  const was = state.playing;
  if (was) await stop();
  state.index = index;
  renderPage();
  if (was) await play();
});
document.querySelector("#pdf-view").addEventListener("mouseup", () => {
  document.querySelector("#book").dispatchEvent(new Event("mouseup"));
});
document.querySelector("#book").addEventListener("mouseup", () => {
  const picked = window.getSelection();
  const text = picked ? String(picked).trim() : "";
  const menu = document.querySelector("#mark-menu");
  if (text.length < 2 || !picked.anchorNode || !selectionHost(picked.anchorNode)) {
    return;
  }
  state.quote = text;
  const rect = picked.getRangeAt(0).getBoundingClientRect();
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
    field.placeholder = button.dataset.mark === "note" ? "Noten" : "Kommentar";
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
  askSelection("rewrite");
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
  link.download = `${row.title || "anteckning"}.txt`;
  link.click();
  URL.revokeObjectURL(link.href);
});
document.querySelector("#ask-send").addEventListener("click", () => askAbout("question"));
document.querySelector("#ask-listen").addEventListener("click", () => {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) {
    say("Skriv frågan. Mikrofonen finns inte i det här fönstret.");
    document.querySelector("#ask-text").focus();
    return;
  }
  const heard = new Recognition();
  heard.lang = (state.book && state.book.language) === "en" ? "en-US" : "sv-SE";
  heard.onresult = (event) => {
    document.querySelector("#ask-text").value = event.results[0][0].transcript;
    askAbout("question");
  };
  heard.onerror = () => say("Jag hörde inte. Skriv frågan i stället.");
  say("Lyssnar…");
  heard.start();
});
document.querySelector("#ask").addEventListener("click", (event) => {
  const button = event.target.closest("[data-ask]");
  if (button) askAbout(button.dataset.ask);
});

document.querySelector("#clone-voice").addEventListener("click", async () => {
  const file = document.querySelector("#clone-file").files[0];
  if (!file) {
    say("Välj en ljud- eller videofil.");
    return;
  }
  if (!window.skald.cloneVoice || !window.skald.pathForFile) {
    say("En egen röst skapas på datorn.");
    return;
  }
  say("Skapar rösten…");
  const payload = await window.skald.cloneVoice({
    path: window.skald.pathForFile(file),
    name: document.querySelector("#clone-name").value,
    rights: document.querySelector("#clone-rights").checked === true,
  });
  if (!payload.ok) {
    say(payload.error || "Rösten skapades inte.");
    return;
  }
  const voices = await window.skald.voices();
  state.voices = voices.ok ? voices.voices || [] : state.voices;
  fillVoiceDesk();
  renderCast();
  say(`${payload.label || "Rösten"} finns nu bland rösterna.`);
});

document.querySelector("#mind").addEventListener("change", showMind);
document.querySelector("#save-mind").addEventListener("click", async () => {
  const kind = document.querySelector("#mind").value;
  if (!window.skald.saveMindKey || kind === "ollama") {
    say("Nyckeln sparas bara på datorn.");
    return;
  }
  const payload = await window.skald.saveMindKey(kind, document.querySelector("#mind-key").value);
  document.querySelector("#mind-key").value = "";
  if (payload.ok) document.querySelector("#mind-key-note").textContent = "Nyckeln är sparad på den här datorn.";
  say(payload.ok ? "Nyckeln är sparad lokalt." : (payload.error || "Nyckeln sparades inte."));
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
  });
  if (payload.ok && payload.settings) {
    state.narratorVoice = payload.settings.narrator_voice || "";
    state.voicePool = payload.settings.voice_pool || [];
    document.querySelector("#mind-key-note").textContent = payload.settings.mind_key ? "Nyckeln är sparad på den här datorn." : "";
  }
  state.rewrite = document.querySelector("#rewrite").checked;
  say(payload.ok ? "Inställningen är sparad." : (payload.error || "Inställningen sparades inte."));
  if (payload.ok && state.book) loadChapter();
});

for (const id of ["#film", "#film-audio"]) {
  const el = document.querySelector(id);
  if (!el) continue;
  el.addEventListener("timeupdate", (event) => {
    const line = document.querySelector("#film-cue");
    paintCue((event.target.currentTime || 0) * 1000);
  });
}
playEl.addEventListener("click", () => play());
document.querySelector("#prev").addEventListener("click", () => moveSentence(-1));
document.querySelector("#next").addEventListener("click", () => moveSentence(1));

window.addEventListener("scroll", placeSpeakLine, true);
window.addEventListener("resize", placeSpeakLine);
window.addEventListener("dragenter", (event) => {
  event.preventDefault();
});
window.addEventListener("dragover", (event) => {
  event.preventDefault();
  if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
  dropEl.hidden = false;
});
window.addEventListener("dragleave", (event) => {
  if (event.target === document.documentElement || event.target === document.body) dropEl.hidden = true;
});
window.addEventListener("drop", async (event) => {
  event.preventDefault();
  dropEl.hidden = true;
  const files = [...(event.dataTransfer ? event.dataTransfer.files : [])];
  const paths = files.map((file) => window.skald.pathForFile(file)).filter(Boolean);
  if (!paths.length) {
    say("Filen gick inte att läsa.");
    return;
  }
  await stop();
  const heard = paths.some((item) => /\.(mp4|mov|webm|mkv|m4v|mp3|m4a|wav|aac|flac|ogg)$/i.test(item));
  say(heard ? "Lyssnar av filen. Det kan ta en stund." : "Gör en bok av filen…");
  await takeIn(await window.skald.importPaths(paths));
});

function logoVoice() {
  const ready = state.voices.filter((voice) => voice.downloaded !== false);
  return ready.find((voice) => String(voice.name || "").includes("nst"))
    || ready.find((voice) => voice.engine === "piper" && String(voice.culture || "").toLowerCase().startsWith("sv"))
    || ready.find((voice) => voice.engine === "sapi")
    || null;
}

async function speakLogo() {
  const button = document.querySelector("#logo");
  const voice = logoVoice();
  if (!button || !voice || state.playing) return;
  const token = state.token;
  button.classList.add("speaking");
  const said = await window.skald.speak({
    text: "Högläsaren.",
    voice: voice.name,
    rate: 0,
    volume: 85,
    emotion: "calm",
    language: "sv",
    tempo: state.speed || 1,
  });
  if (token !== state.token) {
    button.classList.remove("speaking");
    return;
  }
  if (!said.ok) {
    button.classList.remove("speaking");
    say(said.error || "Rösten tystnade.");
    return;
  }
  try {
    await playBytes(said.audio, token);
  } catch (error) {
    if (token === state.token) say(error.message || "Ljudet gick inte att spela.");
  }
  button.classList.remove("speaking");
}

function setGear(open) {
  const gear = document.querySelector("#gear");
  const button = document.querySelector("#open-settings");
  if (!gear || !button) return;
  gear.hidden = !open;
  button.setAttribute("aria-expanded", open ? "true" : "false");
  document.body.classList.toggle("gear-open", open);
  localStorage.setItem("hogl.gear", open ? "1" : "0");
}

document.querySelector("#open-settings").addEventListener("click", () => {
  setGear(document.querySelector("#gear").hidden);
});
document.querySelector("#close-settings").addEventListener("click", () => setGear(false));
setGear(false);

function applyPdfZoom() {
  const scroll = document.querySelector("#pdf-scroll");
  if (!scroll) return;
  scroll.classList.toggle("two", state.pdfTwo);
  const pages = [...scroll.querySelectorAll(".pdf-page")];
  const room = Math.max(180, scroll.clientWidth - (state.pdfTwo ? 36 : 28));
  const lane = state.pdfTwo ? room / 2 : room;
  const tall = Math.max(180, scroll.clientHeight - 36);
  for (const page of pages) {
    page.dataset.turn = String(state.pdfTurn || 0);
    const img = page.querySelector("img");
    const natural = img && img.naturalWidth ? img.naturalWidth : lane;
    const ratio = img && img.naturalWidth ? img.naturalHeight / img.naturalWidth : 1.414;
    let width = lane;
    if (state.pdfZoom === "page") width = Math.min(lane, tall / ratio);
    else if (typeof state.pdfZoom === "number") width = natural * state.pdfZoom;
    page.style.width = `${Math.max(140, Math.round(width))}px`;
  }
  const label = document.querySelector("#pdf-zoom-label");
  if (label) {
    label.textContent = state.pdfZoom === "width" ? "Bredd" : state.pdfZoom === "page" ? "Sida" : `${Math.round(state.pdfZoom * 100)}%`;
  }
}

function currentPdfScale() {
  const page = document.querySelector("#pdf-scroll .pdf-page");
  const img = page && page.querySelector("img");
  const natural = img && img.naturalWidth ? img.naturalWidth : 0;
  if (!page || !natural) return 0.55;
  return page.getBoundingClientRect().width / natural;
}

function stepPdfZoom(direction) {
  const current = currentPdfScale();
  state.pdfZoom = Math.min(2.2, Math.max(0.22, Math.round((current + direction * 0.06) * 100) / 100));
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

async function boot() {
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
    say(status.error || "Skalds motor svarade inte. Python 3 behövs.");
    return;
  }
  state.voices = voices.ok ? voices.voices || [] : [];
  if (settings.ok && settings.settings) {
    document.querySelector("#use-ai").checked = Boolean(settings.settings.use_ai);
    document.querySelector("#ollama").value = settings.settings.ollama_base || "";
    document.querySelector("#model").value = settings.settings.ollama_model || "";
    document.querySelector("#mind").value = settings.settings.mind || "ollama";
    document.querySelector("#mind-base").value = settings.settings.mind_base || "";
    document.querySelector("#mind-model").value = settings.settings.mind_model || "";
    document.querySelector("#mind-key-note").textContent = settings.settings.mind_key ? "Nyckeln är sparad på den här datorn." : "";
    state.narratorVoice = settings.settings.narrator_voice || "";
    state.voicePool = settings.settings.voice_pool || [];
    document.querySelector("#improvise").checked = settings.settings.improvise !== false;
    document.querySelector("#rewrite").checked = settings.settings.rewrite === true;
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
  say(state.books.length ? "Släpp en pdf, epub, docx eller text på hyllan." : "Hyllan är tom. Släpp en fil eller prova Bryggan.");
  speakLogo();
}

document.querySelector("#logo").addEventListener("click", () => speakLogo());

document.querySelector("#speed").addEventListener("click", () => {
  const panel = document.querySelector("#speed-panel");
  const open = panel.hidden;
  panel.hidden = !open;
  document.querySelector("#speed").setAttribute("aria-expanded", open ? "true" : "false");
});
document.querySelector("#speed-range").addEventListener("input", (event) => applySpeed(event.target.value));
document.querySelector("#speed-panel").addEventListener("click", (event) => {
  const pick = event.target.closest("[data-speed]");
  if (!pick) return;
  applySpeed(pick.dataset.speed);
});
function applyTheme(name) {
  const theme = ["white", "aged", "digital", "script", "sepia", "dim", "dusk", "night", "color"].includes(name) ? name : "white";
  const sheets = {
    white: "#ffffff",
    aged: "#f7f1e4",
    digital: "#ffffff",
    script: "#fffdf8",
    sepia: "#f4e7c8",
    dim: "#e7e1d6",
    dusk: "#3c3228",
    night: "#1a140f",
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
}

function showBackdrop(kind, url) {
  const video = document.querySelector("#backdrop");
  const image = document.querySelector("#backdrop-image");
  const stamp = `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`;
  if (kind === "image") {
    video.pause();
    video.removeAttribute("src");
    video.hidden = true;
    image.src = stamp;
    image.hidden = false;
    document.body.classList.remove("has-video");
    document.body.classList.add("has-image");
  } else {
    image.removeAttribute("src");
    image.hidden = true;
    video.src = stamp;
    video.hidden = false;
    video.play().catch(() => {});
    document.body.classList.remove("has-image");
    document.body.classList.add("has-video");
  }
  document.querySelector("#backdrop-clear").hidden = false;
}

function hideBackdrop() {
  const video = document.querySelector("#backdrop");
  const image = document.querySelector("#backdrop-image");
  video.pause();
  video.removeAttribute("src");
  video.hidden = true;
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
  const button = event.target.closest("[data-chapter]");
  const target = button && chaptersEl.querySelector(`[data-chapter="${button.dataset.chapter}"]`);
  if (target) target.click();
});
document.querySelector("#drawer-page-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-preview]");
  if (!button) return;
  const position = Number(button.dataset.preview) || 1;
  if (!document.body.classList.contains("original-mode") && state.book && state.book.original_kind === "pages") {
    state.pdfAt = position;
    await setMode("original");
  } else if (document.body.classList.contains("original-mode")) {
    state.pdfAt = position;
    const scroll = document.querySelector("#pdf-scroll");
    if (scroll) scroll.dataset.key = "";
    paintOriginal();
  }
  if (document.body.classList.contains("original-mode")) {
    const page = document.querySelector(`#pdf-page-${position}`);
    if (page) page.scrollIntoView({ block: "start", behavior: reducedMotion.matches ? "auto" : "smooth" });
    const input = document.querySelector("#pdf-page-no");
    if (input) input.value = String(position);
    paintReadDrawer();
    return;
  }
  const step = pagesPerView();
  const next = Math.max(0, position - 1);
  state.pinned = true;
  state.spread = next - (next % step);
  paintBook();
});
document.querySelector("#pdf-side").addEventListener("click", () => openReadMenu("pages"));
document.querySelector("#pdf-thumbs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-pdf-page]");
  if (!button) return;
  const page = document.querySelector(`#pdf-page-${button.dataset.pdfPage}`);
  if (page) page.scrollIntoView({ block: "start", behavior: reducedMotion.matches ? "auto" : "smooth" });
});
document.querySelector("#pdf-scroll").addEventListener("scroll", () => {
  const scroll = document.querySelector("#pdf-scroll");
  const input = document.querySelector("#pdf-page-no");
  if (!scroll || !input || document.activeElement === input) return;
  const mark = scroll.scrollTop + 80;
  let current = 1;
  for (const page of scroll.querySelectorAll(".pdf-page")) {
    if (page.offsetTop <= mark) current = Number(page.id.replace("pdf-page-", "")) || current;
  }
  input.value = String(current);
  if (paintOriginal.sliding || !state.original || !state.original.pages) return;
  const pages = state.original.pages;
  const last = scroll.querySelector(".pdf-page:last-child");
  const nearEnd = last && scroll.scrollTop + scroll.clientHeight > last.offsetTop + last.offsetHeight * 0.72;
  if (nearEnd && state.pdfAt + READ_AHEAD < pages.length) {
    paintOriginal.sliding = true;
    state.pdfAt += READ_AHEAD;
    const scrollBox = document.querySelector("#pdf-scroll");
    if (scrollBox) scrollBox.dataset.key = "";
    paintOriginal();
    paintOriginal.sliding = false;
  }
});
document.querySelector("#pdf-scroll").addEventListener("load", (event) => {
  if (event.target && event.target.tagName === "IMG") applyPdfZoom();
}, true);
document.querySelector("#pdf-page-no").addEventListener("change", () => {
  const position = Number(document.querySelector("#pdf-page-no").value) || 1;
  state.pdfAt = position;
  const scroll = document.querySelector("#pdf-scroll");
  if (scroll) scroll.dataset.key = "";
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
    if (saved && !saved.ok && !saved.cancelled) say(saved.error || "Pdf:en gick inte att spara.");
  }
  if (action === "print") window.print();
});
document.querySelector("#pdf-download").addEventListener("click", async () => {
  if (!state.book || !window.skald.savePdf) return;
  const saved = await window.skald.savePdf(state.book.book_id);
  if (saved && !saved.ok && !saved.cancelled) say(saved.error || "Pdf:en gick inte att spara.");
});
document.querySelector("#pdf-print").addEventListener("click", () => window.print());
document.querySelector("#paper").addEventListener("click", () => {
  const panel = document.querySelector("#paper-panel");
  const open = panel.hidden;
  panel.hidden = !open;
  document.querySelector("#paper").setAttribute("aria-expanded", String(open));
});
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
  const kind = file.type.startsWith("image/") ? "image" : "video";
  if (window.skald.setBackdrop && window.skald.pathForFile) {
    const saved = await window.skald.setBackdrop(window.skald.pathForFile(file));
    if (!saved.ok) {
      say(saved.error || "Bakgrunden gick inte att lägga in.");
      return;
    }
    showBackdrop(saved.kind || kind, saved.url);
    return;
  }
  showBackdrop(kind, URL.createObjectURL(file));
}
document.querySelector("#image-pick").addEventListener("click", () => document.querySelector("#image-file").click());
document.querySelector("#backdrop-pick").addEventListener("click", () => document.querySelector("#backdrop-file").click());
document.querySelector("#image-file").addEventListener("change", (event) => pickBackdrop(event.target));
document.querySelector("#backdrop-file").addEventListener("change", (event) => pickBackdrop(event.target));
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
applySpeed(state.speed);
applyGain(state.gain * 100);
document.querySelector("#voice-gain").addEventListener("input", (event) => applyGain(event.target.value));

function installWeb() {
  if (window.skald) return;
  const api = async (path, options) => {
    const response = await fetch(path, options);
    return response.json();
  };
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
    saveMindKey: () => Promise.resolve({ ok: false, error: "Nyckeln sparas bara på datorn." }),
    cloneVoice: () => Promise.resolve({ ok: false, error: "En egen röst skapas på datorn." }),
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
    importFile: () => Promise.resolve({ ok: false, error: "Klistra in texten, eller öppna filen på datorn." }),
    importPaths: () => Promise.resolve({ ok: false, error: "Klistra in texten, eller öppna filen på datorn." }),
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
    media: () => Promise.resolve({ ok: false, cues: [] }),
    pageWords: () => Promise.resolve({ ok: true, pages: [] }),
    downloadVoices: () => Promise.resolve({ ok: false, error: "Telefonen använder rösterna i Chrome." }),
    saveSonioxKey: () => Promise.resolve({ ok: false, error: "Nyckeln sparas bara på datorn." }),
    sonioxVoices: () => Promise.resolve({ ok: false, error: "Soniox hämtas på datorn." }),
  };
}

installWeb();
if (!window.skald.phone) document.querySelector("#phone").hidden = true;
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

document.querySelector("#phone").addEventListener("click", async () => {
  if (!window.skald.phone) return;
  const card = document.querySelector("#phone-card");
  say("Startar telefonlänken…");
  const payload = await window.skald.phone();
  if (!payload.ok) {
    say(payload.error || "Telefonlänken gick inte att öppna.");
    return;
  }
  document.querySelector("#qr").innerHTML = payload.svg || "";
  document.querySelector("#phone-url").textContent = payload.url || "";
  card.hidden = false;
  say("Skanna koden med telefonen.");
});

boot();
