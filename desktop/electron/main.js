const { app, BrowserWindow, dialog, ipcMain, net, protocol, screen, session, shell } = require("electron");
const { pathToFileURL } = require("url");

protocol.registerSchemesAsPrivileged([
  { scheme: "skald", privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

app.commandLine.appendSwitch("autoplay-policy", "no-user-gesture-required");

const ROOT = path.join(__dirname, "..", "..");

/*
 * Språk. Fönstret (renderer/i18n.js) bestämmer och säger till med setLang. Innan dess gäller valet i
 * settings.json, och annars systemets språk: svenska för ett svenskt system, engelska för alla andra.
 */
const TEXT = {
  en: {
    "app.name": "Grandma's Reading Room",
    "python.missing": "Python was not found. {detail}",
    "engine.closed": "The reading engine closed.",
    "speaker.closed": "The reader's voice closed.",
    "file.none": "No file.",
    "open.title": "Open a book",
    "open.filter": "Book",
    "sound.no_file": "The voice gave no sound file.",
    "pdf.none": "No PDF is saved for this book.",
    "pdf.save_failed": "The PDF could not be saved. {detail}",
    "backdrop.no_video": "The background is the room. A video is not used.",
    "backdrop.pick_image": "Choose a picture, for example a jpg or png.",
  },
  sv: {
    "app.name": "Mormors Läsesal",
    "python.missing": "Python hittades inte. {detail}",
    "engine.closed": "Läsmotorn stängdes.",
    "speaker.closed": "Uppläsaren stängdes.",
    "file.none": "Ingen fil.",
    "open.title": "Öppna en bok",
    "open.filter": "Bok",
    "sound.no_file": "Rösten gav ingen ljudfil.",
    "pdf.none": "Ingen pdf är sparad för den här boken.",
    "pdf.save_failed": "Pdf:en gick inte att spara. {detail}",
    "backdrop.no_video": "Bakgrunden är rummet. En video används inte.",
    "backdrop.pick_image": "Välj en bild, till exempel jpg eller png.",
  },
};
let windowLang = "";

function langCode(value) {
  const low = String(value || "").trim().toLowerCase();
  if (low.startsWith("sv")) return "sv";
  if (low.startsWith("en")) return "en";
  return "";
}

function systemLocale() {
  try {
    return typeof app.getLocale === "function" ? String(app.getLocale() || "") : "";
  } catch {
    return "";
  }
}

function savedLang() {
  try {
    const home = process.env.SKALD_HOME
      ? path.resolve(process.env.SKALD_HOME)
      : path.join(process.env.USERPROFILE || process.env.HOME || "", ".skald");
    return langCode(JSON.parse(fs.readFileSync(path.join(home, "settings.json"), "utf8").replace(/^\uFEFF/, "")).lang);
  } catch {
    return "";
  }
}

function uiLang() {
  return windowLang || process.env.SKALD_LANG && langCode(process.env.SKALD_LANG) || savedLang() || (systemLocale().toLowerCase().startsWith("sv") ? "sv" : "en");
}

function tr(key, vars) {
  const text = TEXT[uiLang()][key] || TEXT.sv[key] || key;
  return text.replace(/\{(\w+)\}/g, (whole, name) => (vars && vars[name] !== undefined ? String(vars[name]) : whole));
}

app.setName(tr("app.name"));

app.setAppUserModelId("se.iwab.grandmasreadingroom");
app.userAgentFallback = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Hoglasaren/0.1.0";
app.setPath("userData", path.join(app.getPath("appData"), "Skald"));

let mainWindow = null;
let slipBounds = null;
let windowMode = "full";

function currentDisplay() {
  if (!mainWindow || mainWindow.isDestroyed()) return screen.getPrimaryDisplay();
  return screen.getDisplayMatching(mainWindow.getBounds());
}

function applyWindow(mode, display) {
  const win = mainWindow;
  if (!win || win.isDestroyed()) return;
  const next = mode === "half" || mode === "small" ? mode : "full";
  const target = display || currentDisplay();
  const same = !display || display.id === currentDisplay().id;
  if (next === "full" && win.isMaximized() && !win.isFullScreen() && same && windowMode === "full") return;
  windowMode = next;
  const area = target.workArea;
  const place = () => {
    if (win.isDestroyed()) return;
    win.setAlwaysOnTop(false);
    win.setMinimumSize(420, 480);
    if (win.isMaximized() && windowMode !== "full") {
      win.once("unmaximize", () => setTimeout(place, 40));
      win.unmaximize();
      return;
    }
    if (win.isMaximized()) win.unmaximize();
    if (windowMode === "full") {
      win.setBounds({
        x: area.x + 40,
        y: area.y + 40,
        width: Math.min(900, Math.max(420, area.width - 80)),
        height: Math.min(600, Math.max(480, area.height - 80)),
      });
      win.maximize();
      return;
    }
    if (windowMode === "half") {
      win.setBounds({
        x: area.x,
        y: area.y,
        width: Math.max(420, Math.floor(area.width / 2)),
        height: area.height,
      });
      return;
    }
    const width = Math.max(420, Math.min(560, area.width));
    const height = Math.max(480, Math.min(720, area.height));
    win.setBounds({
      x: area.x + Math.max(16, Math.round((area.width - width) / 2)),
      y: area.y + Math.max(16, Math.round((area.height - height) / 2)),
      width,
      height,
    });
  };
  if (win.isFullScreen()) {
    win.once("leave-full-screen", () => setTimeout(place, 80));
    win.setFullScreen(false);
  } else {
    place();
  }
}
let speaker = null;
let speakerBuffer = "";
let speakerSeq = 0;
const speakerWait = new Map();
let worker = null;
let workerBuffer = "";
let workerSeq = 0;
const workerWait = new Map();

function pythonSpec() {
  if (process.env.SKALD_PYTHON) return { cmd: process.env.SKALD_PYTHON, prefix: [] };
  const windows = process.platform === "win32";
  const venv = windows
    ? path.join(ROOT, ".venv", "Scripts", "python.exe")
    : path.join(ROOT, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return { cmd: venv, prefix: [] };
  return windows ? { cmd: "py", prefix: ["-3"] } : { cmd: "python3", prefix: [] };
}

/* Stänger en hjälpprocess och det den själv har startat. */
function endProcess(child) {
  if (!child || !child.pid) return;
  if (process.platform === "win32") {
    spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], { windowsHide: true }).on("error", () => {});
    return;
  }
  try {
    child.kill();
  } catch {
    /* redan stängd */
  }
}

function failWorker(message) {
  for (const [id, resolve] of workerWait) {
    workerWait.delete(id);
    resolve({ ok: false, id, error: message });
  }
}

function ensureWorker() {
  if (worker && worker.exitCode == null && !worker.killed) return worker;
  const spec = pythonSpec();
  workerBuffer = "";
  const child = spawn(spec.cmd, [...spec.prefix, "-m", "skald.cli", "serve"], {
    cwd: ROOT,
    env: pythonEnv(),
    windowsHide: true,
  });
  worker = child;
  worker.stdout.setEncoding("utf8");
  worker.stderr.setEncoding("utf8");
  worker.stderr.on("data", () => {});
  worker.stdin.on("error", () => {});
  worker.stdout.on("data", (chunk) => {
    workerBuffer += chunk;
    let newline = workerBuffer.indexOf("\n");
    while (newline >= 0) {
      const line = workerBuffer.slice(0, newline).trim();
      workerBuffer = workerBuffer.slice(newline + 1);
      newline = workerBuffer.indexOf("\n");
      if (!line) continue;
      let message;
      try {
        message = JSON.parse(line);
      } catch {
        continue;
      }
      const resolve = workerWait.get(message.id);
      if (!resolve) continue;
      workerWait.delete(message.id);
      resolve(message);
    }
  });
  child.on("error", (error) => {
    if (worker === child) worker = null;
    failWorker(tr("python.missing", { detail: error.message }));
  });
  child.on("close", () => {
    if (worker !== child) return;
    worker = null;
    failWorker(tr("engine.closed"));
  });
  return child;
}

function call(args, stdin) {
  let child;
  try {
    child = ensureWorker();
  } catch (error) {
    return Promise.resolve({ ok: false, error: tr("python.missing", { detail: error.message }) });
  }
  const id = ++workerSeq;
  return new Promise((resolve) => {
    workerWait.set(id, resolve);
    try {
      child.stdin.write(JSON.stringify({ id, args, stdin: stdin || "", lang: uiLang() }) + "\n");
    } catch (error) {
      workerWait.delete(id);
      resolve({ ok: false, error: error.message });
    }
  });
}

function pythonEnv() {
  return {
    ...process.env,
    PYTHONPATH: path.join(ROOT, "src"),
    PYTHONIOENCODING: "utf-8",
    PYTHONUTF8: "1",
    SKALD_LOCALE: process.env.SKALD_LOCALE || systemLocale(),
  };
}

function failSpeaker(message) {
  for (const [id, resolve] of speakerWait) {
    speakerWait.delete(id);
    resolve({ ok: false, id, error: message });
  }
}

function ensureSpeaker() {
  if (speaker && speaker.exitCode == null && !speaker.killed) return speaker;
  const spec = pythonSpec();
  speakerBuffer = "";
  const child = spawn(spec.cmd, [...spec.prefix, "-m", "skald.speaker"], {
    cwd: ROOT,
    env: pythonEnv(),
    windowsHide: true,
  });
  speaker = child;
  speaker.stdout.setEncoding("utf8");
  speaker.stderr.setEncoding("utf8");
  speaker.stderr.on("data", () => {});
  speaker.stdin.on("error", () => {});
  speaker.stdout.on("data", (chunk) => {
    speakerBuffer += chunk;
    let newline = speakerBuffer.indexOf("\n");
    while (newline >= 0) {
      const line = speakerBuffer.slice(0, newline).trim();
      speakerBuffer = speakerBuffer.slice(newline + 1);
      newline = speakerBuffer.indexOf("\n");
      if (!line) continue;
      let message;
      try {
        message = JSON.parse(line);
      } catch {
        continue;
      }
      const resolve = speakerWait.get(message.id);
      if (!resolve) continue;
      speakerWait.delete(message.id);
      resolve(message);
    }
  });
  child.on("error", (error) => {
    if (speaker === child) speaker = null;
    failSpeaker(tr("python.missing", { detail: error.message }));
  });
  child.on("close", () => {
    if (speaker !== child) return;
    speaker = null;
    failSpeaker(tr("speaker.closed"));
  });
  return child;
}

function askSpeaker(job) {
  let child;
  try {
    child = ensureSpeaker();
  } catch (error) {
    return Promise.resolve({ ok: false, error: tr("python.missing", { detail: error.message }) });
  }
  const id = ++speakerSeq;
  return new Promise((resolve) => {
    speakerWait.set(id, resolve);
    try {
      child.stdin.write(JSON.stringify({ ...job, id, ui_lang: uiLang() }) + "\n");
    } catch (error) {
      speakerWait.delete(id);
      resolve({ ok: false, error: error.message });
    }
  });
}

function closeWorker() {
  if (!worker || worker.killed) return;
  try {
    worker.stdin.write(JSON.stringify({ cmd: "quit", id: ++workerSeq }) + "\n");
  } catch {
    /* redan stängd */
  }
  const child = worker;
  worker = null;
  failWorker(tr("engine.closed"));
  endProcess(child);
}

function closeSpeaker() {
  if (!speaker || speaker.killed) return;
  try {
    speaker.stdin.write(JSON.stringify({ cmd: "quit" }) + "\n");
  } catch {
    /* redan stängd */
  }
  const child = speaker;
  speaker = null;
  failSpeaker(tr("speaker.closed"));
  endProcess(child);
}

const mediaCache = new Map();

async function mediaFile(pathname) {
  const id = decodeURIComponent(String(pathname || "")).replace(/\//g, "").trim();
  if (!/^[a-z0-9]+$/i.test(id)) return "";
  if (mediaCache.has(id)) return mediaCache.get(id);
  const info = await call(["media", id]);
  if (!info || !info.ok) return "";
  const rel = String(info.source_path || "");
  const root = path.resolve(skaldHome(), "sources");
  const resolved = path.resolve(skaldHome(), rel);
  if (!resolved.toLowerCase().startsWith(root.toLowerCase() + path.sep)) return "";
  if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) return "";
  mediaCache.set(id, resolved);
  return resolved;
}

function skaldHome() {
  if (process.env.SKALD_HOME) return path.resolve(process.env.SKALD_HOME);
  return path.join(process.env.USERPROFILE || process.env.HOME || "", ".skald");
}

function readCover(rel) {
  const root = path.resolve(skaldHome(), "covers").toLowerCase();
  const resolved = path.resolve(skaldHome(), String(rel || ""));
  const probe = resolved.toLowerCase();
  const ext = path.extname(resolved).toLowerCase();
  if (!(probe.startsWith(root + path.sep) && ext in { ".svg": 1, ".jpg": 1, ".jpeg": 1, ".png": 1 })) return null;
  if (!fs.existsSync(resolved)) return null;
  return fs.readFileSync(resolved);
}

const IMAGE_MIME = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
};

function readImage(rel) {
  const root = path.resolve(skaldHome(), "images").toLowerCase();
  const resolved = path.resolve(skaldHome(), String(rel || ""));
  const probe = resolved.toLowerCase();
  const mime = IMAGE_MIME[path.extname(resolved).toLowerCase()];
  if (!(probe.startsWith(root + path.sep) && mime)) return null;
  if (!fs.existsSync(resolved) || !fs.statSync(resolved).isFile()) return null;
  return { bytes: fs.readFileSync(resolved), mime };
}

function readClip(file) {
  const root = path.resolve(skaldHome(), "tmp").toLowerCase();
  const resolved = path.resolve(String(file || ""));
  const probe = resolved.toLowerCase();
  if (!(probe.startsWith(root + path.sep) && path.extname(resolved).toLowerCase() === ".wav")) return null;
  if (!fs.existsSync(resolved)) return null;
  const audio = fs.readFileSync(resolved);
  fs.unlink(resolved, () => {});
  return audio;
}

async function importPaths(paths) {
  const files = (Array.isArray(paths) ? paths : []).filter((item) => typeof item === "string" && item);
  if (!files.length) return { ok: false, error: tr("file.none") };
  let last = { ok: false, error: tr("file.none") };
  for (const file of files) {
    last = await call(["import-file", file]);
    if (!last.ok) return last;
  }
  return last;
}

/* Röster och guide. Inga andra adresser lämnar fönstret. */
const HELP_LINKS = [
  "https://rhasspy.github.io/piper-samples",
  "https://huggingface.co/rhasspy/piper-voices",
  "https://support.microsoft.com/en-us/accessibility/windows/narrator",
  "https://soniox.com",
  "https://github.com/hugowallsten/grandmas-reading-room",
];

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 840,
    minWidth: 420,
    minHeight: 480,
    title: tr("app.name"),
    icon: path.join(__dirname, "icon.ico"),
    fullscreen: false,
    show: false,
    backgroundColor: "#24160e",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  mainWindow.loadFile(path.join(__dirname, "..", "renderer", "index.html"));
  mainWindow.once("ready-to-show", () => {
    if (mainWindow.isDestroyed()) return;
    mainWindow.maximize();
    mainWindow.show();
  });
  /* En släppt fil eller en länk i en text får inte byta sida i fönstret eller öppna ett nytt. */
  mainWindow.webContents.on("will-navigate", (event) => event.preventDefault());
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (HELP_LINKS.some((start) => url === start || url.startsWith(`${start}/`) || url.startsWith(`${start}#`))) shell.openExternal(url);
    return { action: "deny" };
  });
  mainWindow.webContents.on("zoom-changed", () => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.setZoomFactor(1);
  });
  const rememberSlip = () => {
    if (!mainWindow || mainWindow.isDestroyed() || mainWindow.isFullScreen() || !mainWindow.isAlwaysOnTop()) return;
    slipBounds = mainWindow.getBounds();
  };
  mainWindow.on("move", rememberSlip);
  mainWindow.on("resize", rememberSlip);
  mainWindow.on("restore", () => {
    if (!mainWindow || mainWindow.isDestroyed() || !mainWindow.returnFull) return;
    mainWindow.returnFull = false;
    applyWindow(windowMode);
  });
  mainWindow.on("closed", () => {
    closeSpeaker();
    closeWorker();
    mainWindow = null;
  });
}

const BACKDROP_EXT = { ".mp4": 1, ".webm": 1, ".mov": 1, ".mkv": 1, ".ogv": 1, ".m4v": 1 };
const IMAGE_EXT = { ".jpg": 1, ".jpeg": 1, ".png": 1, ".webp": 1, ".gif": 1, ".bmp": 1 };

function backdropKind(file) {
  const ext = path.extname(String(file || "")).toLowerCase();
  if (IMAGE_EXT[ext]) return "image";
  if (BACKDROP_EXT[ext]) return "video";
  return "";
}

function backdropNote() {
  return path.join(skaldHome(), "backdrop.path");
}

function backdropFile() {
  if (!fs.existsSync(backdropNote())) return "";
  const target = fs.readFileSync(backdropNote(), "utf8").trim();
  if (!target || !fs.existsSync(target) || !fs.statSync(target).isFile()) return "";
  if (backdropKind(target) !== "image") return "";
  return target;
}

const FILE_TYPES = {
  ".mp4": "video/mp4",
  ".webm": "video/webm",
  ".mov": "video/quicktime",
  ".mkv": "video/x-matroska",
  ".ogv": "video/ogg",
  ".m4v": "video/mp4",
  ".mp3": "audio/mpeg",
  ".m4a": "audio/mp4",
  ".wav": "audio/wav",
  ".aac": "audio/aac",
  ".flac": "audio/flac",
  ".ogg": "audio/ogg",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
  ".webp": "image/webp",
  ".gif": "image/gif",
  ".bmp": "image/bmp",
};

async function resolveImage(pathname) {
  const rel = decodeURIComponent(String(pathname || "")).replace(/^\/+/, "").replace(/\\/g, "/");
  if (!rel || rel.includes("..")) return "";
  const root = path.resolve(skaldHome(), "images");
  const resolved = path.resolve(skaldHome(), rel);
  if (!resolved.toLowerCase().startsWith(root.toLowerCase() + path.sep)) return "";
  if (fs.existsSync(resolved) && fs.statSync(resolved).isFile()) return resolved;
  const match = /^images\/([a-z0-9]+)\/p(\d+)\.png$/i.exec(rel);
  if (!match) return "";
  await call(["ensure-pages", match[1], String(Number(match[2])), "6"]);
  if (fs.existsSync(resolved) && fs.statSync(resolved).isFile()) return resolved;
  return "";
}

function fileResponse(file) {
  return net.fetch(pathToFileURL(file).href);
}

app.whenReady().then(() => {
  app.setName(tr("app.name"));
  session.defaultSession.setPermissionCheckHandler((_contents, permission) => permission === "media");
  session.defaultSession.setPermissionRequestHandler((_contents, permission, callback) => {
    callback(permission === "media");
  });
  session.defaultSession.webRequest.onBeforeSendHeaders((details, callback) => {
    const headers = details.requestHeaders;
    const agent = headers["User-Agent"];
    if (agent) headers["User-Agent"] = agent.replace(/[^\u0000-\u00FF]/g, "");
    callback({ requestHeaders: headers });
  });
  protocol.handle("skald", async (request) => {
    try {
      const url = new URL(request.url);
      let file = "";
      if (url.hostname === "backdrop") file = backdropFile();
      if (url.hostname === "media") file = await mediaFile(url.pathname);
      if (url.hostname === "image") file = await resolveImage(url.pathname);
      if (!file) return new Response("missing", { status: 404 });
      return fileResponse(file);
    } catch {
      return new Response("missing", { status: 500 });
    }
  });
  ipcMain.handle("status", () => call(["status"]));
  ipcMain.handle("voices", () => call(["voices"]));
  ipcMain.handle("books", () => call(["books"]));
  ipcMain.handle("setGoal", (_event, payload) => call(["set-goal"], JSON.stringify(payload || {})));
  ipcMain.handle("finishLoop", (_event, id) => call(["finish-loop", String(id || "")]));
  ipcMain.handle("removeBook", (_event, id) => call(["delete-book", String(id || "")]));
  ipcMain.handle("windowClose", () => {
    if (mainWindow) mainWindow.close();
    return { ok: true };
  });
  ipcMain.handle("windowMinimize", () => {
    if (!mainWindow || mainWindow.isDestroyed()) return { ok: false };
    const win = mainWindow;
    const shrink = () => {
      setTimeout(() => {
        if (win.isDestroyed()) return;
        win.returnFull = true;
        win.minimize();
      }, 160);
    };
    if (win.isFullScreen()) {
      win.once("leave-full-screen", shrink);
      win.setFullScreen(false);
    } else {
      shrink();
    }
    return { ok: true };
  });
  ipcMain.handle("book", (_event, id) => call(["book", String(id || "")]));
  ipcMain.handle("media", (_event, id) => call(["media", String(id || "")]));
  ipcMain.handle("pageWords", (_event, payload) => {
    const body = typeof payload === "string" ? { id: payload } : (payload || {});
    const start = Math.max(1, Number(body.start) || 1);
    const count = Math.max(1, Math.min(6, Number(body.count) || 6));
    return call(["page-words", String(body.id || ""), String(start), String(count)]);
  });
  ipcMain.handle("slip", (_event, payload) => {
    const win = mainWindow;
    if (!win || win.isDestroyed()) return { ok: false };
    const on = Boolean(payload && payload.on);
    if (!on) {
      if (win.isAlwaysOnTop()) slipBounds = win.getBounds();
      win.setAlwaysOnTop(false);
      applyWindow(windowMode);
      return { ok: true };
    }
    const width = Math.max(280, Math.min(980, Math.round(Number(payload.width) || 460)));
    const height = Math.max(150, Math.min(760, Math.round(Number(payload.height) || 240)));
    const place = () => {
      if (win.isDestroyed()) return;
      win.setAlwaysOnTop(true, "floating");
      win.setMinimumSize(280, 150);
      const area = currentDisplay().workArea;
      const x = slipBounds ? slipBounds.x : area.x + Math.max(0, area.width - width - 28);
      const y = slipBounds ? slipBounds.y : area.y + 28;
      win.setBounds({ x, y, width, height });
    };
    if (win.isFullScreen()) {
      win.once("leave-full-screen", () => setTimeout(place, 80));
      win.setFullScreen(false);
    } else {
      place();
    }
    return { ok: true };
  });
  ipcMain.handle("slipSize", (_event, payload) => {
    const win = mainWindow;
    if (!win || win.isDestroyed() || win.isFullScreen()) return { ok: false };
    const bounds = win.getBounds();
    const width = Math.max(280, Math.min(980, Math.round(Number(payload && payload.width) || bounds.width)));
    const height = Math.max(150, Math.min(760, Math.round(Number(payload && payload.height) || bounds.height)));
    win.setBounds({ ...bounds, width, height });
    slipBounds = win.getBounds();
    return { ok: true, width, height };
  });
  ipcMain.handle("cover", (_event, rel) => {
    const bytes = readCover(rel);
    if (!bytes) return { ok: false };
    const ext = path.extname(String(rel || "")).toLowerCase();
    const mime = ext === ".svg" ? "image/svg+xml" : ext === ".png" ? "image/png" : "image/jpeg";
    return { ok: true, bytes, mime };
  });
  ipcMain.handle("image", (_event, rel) => {
    const found = readImage(rel);
    if (!found) return { ok: false };
    return { ok: true, bytes: found.bytes, mime: found.mime };
  });
  ipcMain.handle("original", (_event, payload) =>
    call(["original", String(payload?.id || ""), String(payload?.chapter || "1")])
  );
  ipcMain.handle("importText", (_event, payload) => call(["import-text"], JSON.stringify(payload || {})));
  ipcMain.handle("sample", () => call(["sample"]));
  ipcMain.handle("analyze", (_event, id) => call(["analyze", String(id || "")]));
  ipcMain.handle("setVoice", (_event, payload) => call(["set-voice"], JSON.stringify(payload || {})));
  ipcMain.handle("prepare", (_event, payload) =>
    call(["prepare", String(payload?.id || ""), String(payload?.chapter || "1")])
  );
  ipcMain.handle("setLang", (_event, lang) => {
    windowLang = langCode(lang);
    app.setName(tr("app.name"));
    if (mainWindow && !mainWindow.isDestroyed() && typeof mainWindow.setTitle === "function") mainWindow.setTitle(tr("app.name"));
    return { ok: true, lang: uiLang() };
  });
  ipcMain.handle("settingsGet", () => call(["settings-get"]));
  ipcMain.handle("settingsSet", (_event, settings) => call(["settings-set"], JSON.stringify(settings || {})));
  ipcMain.handle("downloadVoices", () => call(["download-voices"]));
  ipcMain.handle("saveSonioxKey", (_event, key) => call(["soniox-key"], JSON.stringify({ key: key || "" })));
  ipcMain.handle("saveMindKey", (_event, payload) => call(["mind-key"], JSON.stringify(payload || {})));
  ipcMain.handle("sonioxVoices", () => call(["soniox-voices"]));
  ipcMain.handle("importFile", async () => {
    const picked = await dialog.showOpenDialog(mainWindow, {
      title: tr("open.title"),
      filters: [
        { name: tr("open.filter"), extensions: ["pdf", "epub", "docx", "txt", "md", "markdown", "html", "htm", "rst"] },
      ],
      properties: ["openFile", "multiSelections"],
    });
    if (picked.canceled || !picked.filePaths.length) return { ok: false, cancelled: true };
    return importPaths(picked.filePaths);
  });
  ipcMain.handle("importPaths", (_event, paths) => importPaths(paths));
  ipcMain.handle("speak", async (_event, job) => {
    const result = await askSpeaker({ ...(job || {}), cmd: "render" });
    if (!result.ok) return result;
    const audio = readClip(result.wav);
    if (!audio || audio.length < 44) return { ok: false, error: tr("sound.no_file") };
    return { ok: true, audio };
  });
  ipcMain.handle("stop", () => askSpeaker({ cmd: "stop" }));
  ipcMain.handle("fullScreen", (_event, on) => {
    applyWindow(on ? "full" : "half");
    return { ok: true, mode: windowMode };
  });
  ipcMain.handle("windowMode", (_event, mode) => {
    applyWindow(String(mode || "full"));
    return { ok: true, mode: windowMode };
  });
  ipcMain.handle("windowScreen", () => {
    const all = screen.getAllDisplays();
    const here = currentDisplay();
    const index = Math.max(0, all.findIndex((item) => item.id === here.id));
    applyWindow(windowMode, all[(index + 1) % all.length] || here);
    return { ok: true, mode: windowMode };
  });
  ipcMain.handle("savePdf", async (_event, id) => {
    const folder = path.join(skaldHome(), "sources");
    const bookId = /^[a-z0-9]+$/i.test(String(id || "")) ? String(id) : "";
    const name = bookId && fs.existsSync(folder)
      ? fs.readdirSync(folder).find((item) => item.startsWith(bookId) && item.toLowerCase().endsWith(".pdf"))
      : "";
    if (!name) return { ok: false, error: tr("pdf.none") };
    const picked = await dialog.showSaveDialog(mainWindow, {
      defaultPath: name,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (picked.canceled || !picked.filePath) return { ok: false, cancelled: true };
    try {
      fs.copyFileSync(path.join(folder, name), picked.filePath);
    } catch (error) {
      return { ok: false, error: tr("pdf.save_failed", { detail: error.message }) };
    }
    shell.showItemInFolder(picked.filePath);
    return { ok: true };
  });
  ipcMain.handle("backdrop", () => {
    const file = backdropFile();
    return file ? { ok: true, url: "skald://backdrop", kind: backdropKind(file) } : { ok: false };
  });
  ipcMain.handle("setBackdrop", (_event, filePath) => {
    const target = String(filePath || "");
    const kind = backdropKind(target);
    if (kind === "video") {
      if (fs.existsSync(backdropNote())) fs.unlinkSync(backdropNote());
      return { ok: false, error: tr("backdrop.no_video") };
    }
    if (kind !== "image" || !fs.existsSync(target)) {
      return { ok: false, error: tr("backdrop.pick_image") };
    }
    fs.mkdirSync(skaldHome(), { recursive: true });
    fs.writeFileSync(backdropNote(), target, "utf8");
    return { ok: true, url: "skald://backdrop", kind };
  });
  ipcMain.handle("clearBackdrop", () => {
    if (fs.existsSync(backdropNote())) fs.unlinkSync(backdropNote());
    return { ok: true };
  });
  ipcMain.handle("cloneVoice", (_event, payload) => call(["clone-voice"], JSON.stringify(payload || {})));
  ipcMain.handle("artifacts", (_event, payload) =>
    call(["artifacts", String(payload?.id || ""), String(payload?.chapter || "1")])
  );
  ipcMain.handle("explainImage", (_event, payload) => call(["explain-image"], JSON.stringify(payload || {})));
  ipcMain.handle("askSection", (_event, payload) => call(["ask-section"], JSON.stringify(payload || {})));
  ipcMain.handle("marks", (_event, payload) =>
    call(["marks", String(payload?.id || ""), String(payload?.chapter || "1")])
  );
  ipcMain.handle("notes", (_event, id) => call(["notes", String(id || "")]));
  ipcMain.handle("deleteMark", (_event, payload) => call(["delete-mark"], JSON.stringify(payload || {})));
  ipcMain.handle("addMark", (_event, payload) => call(["add-mark"], JSON.stringify(payload || {})));
  ipcMain.handle("hear", async (_event, audio) => {
    const file = path.join(app.getPath("temp"), `skald-hear-${Date.now()}.wav`);
    try {
      fs.writeFileSync(file, Buffer.from(String(audio || ""), "base64"));
      return await call(["hear", file]);
    } finally {
      fs.rm(file, { force: true }, () => {});
    }
  });
  ipcMain.handle("selectionAi", (_event, payload) => call(["selection-ai"], JSON.stringify(payload || {})));
  createWindow();
});

app.on("window-all-closed", () => {
  closeSpeaker();
  closeWorker();
  app.quit();
});
