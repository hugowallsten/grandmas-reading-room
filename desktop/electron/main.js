const { app, BrowserWindow, dialog, ipcMain, protocol, screen, shell } = require("electron");

protocol.registerSchemesAsPrivileged([
  { scheme: "skald", privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
]);
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

app.commandLine.appendSwitch("autoplay-policy", "no-user-gesture-required");

const ROOT = path.join(__dirname, "..", "..");

app.setName("Högläsaren");
app.setPath("userData", path.join(app.getPath("appData"), "Skald"));

let mainWindow = null;
let slipBounds = null;
let phoneProc = null;
let phoneInfo = null;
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
  const venv = path.join(ROOT, ".venv", "Scripts", "python.exe");
  if (fs.existsSync(venv)) return { cmd: venv, prefix: [] };
  return { cmd: "py", prefix: ["-3"] };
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
  worker = spawn(spec.cmd, [...spec.prefix, "-m", "skald.cli", "serve"], {
    cwd: ROOT,
    env: pythonEnv(),
    windowsHide: true,
  });
  worker.stdout.setEncoding("utf8");
  worker.stderr.setEncoding("utf8");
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
  worker.on("error", (error) => failWorker(error.message));
  worker.on("close", () => {
    worker = null;
    failWorker("Skalds läsare stängdes.");
  });
  return worker;
}

function call(args, stdin) {
  let child;
  try {
    child = ensureWorker();
  } catch (error) {
    return Promise.resolve({ ok: false, error: `Python hittades inte. ${error.message}` });
  }
  const id = ++workerSeq;
  return new Promise((resolve) => {
    workerWait.set(id, resolve);
    try {
      child.stdin.write(JSON.stringify({ id, args, stdin: stdin || "" }) + "\n");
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
  speaker = spawn(spec.cmd, [...spec.prefix, "-m", "skald.speaker"], {
    cwd: ROOT,
    env: pythonEnv(),
    windowsHide: true,
  });
  speaker.stdout.setEncoding("utf8");
  speaker.stderr.setEncoding("utf8");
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
  speaker.on("error", (error) => failSpeaker(error.message));
  speaker.on("close", () => {
    speaker = null;
    failSpeaker("Uppläsaren stängdes.");
  });
  return speaker;
}

function askSpeaker(job) {
  const child = ensureSpeaker();
  const id = ++speakerSeq;
  return new Promise((resolve) => {
    speakerWait.set(id, resolve);
    child.stdin.write(JSON.stringify({ ...job, id }) + "\n");
  });
}

function ensurePhone() {
  if (phoneInfo) return Promise.resolve(phoneInfo);
  if (phoneProc) {
    return new Promise((resolve) => {
      const wait = setInterval(() => {
        if (phoneInfo) {
          clearInterval(wait);
          resolve(phoneInfo);
        }
      }, 100);
    });
  }
  const spec = pythonSpec();
  phoneProc = spawn(spec.cmd, [...spec.prefix, "-m", "skald.phone"], {
    cwd: ROOT,
    env: pythonEnv(),
    windowsHide: true,
  });
  let buffer = "";
  return new Promise((resolve) => {
    const finish = (payload) => {
      phoneInfo = payload;
      resolve(payload);
    };
    phoneProc.stdout.setEncoding("utf8");
    phoneProc.stdout.on("data", (chunk) => {
      buffer += chunk;
      const line = buffer.split("\n")[0].trim();
      if (!line.startsWith("{")) return;
      try {
        finish(JSON.parse(line));
      } catch {
        finish({ ok: false, error: "Telefonservern svarade otydligt." });
      }
    });
    phoneProc.on("error", (error) => finish({ ok: false, error: error.message }));
    phoneProc.on("close", () => {
      if (!phoneInfo) finish({ ok: false, error: "Telefonservern stängdes." });
      phoneProc = null;
    });
  });
}

function closePhone() {
  const pid = phoneProc && phoneProc.pid;
  phoneProc = null;
  phoneInfo = null;
  if (pid && process.platform === "win32") {
    spawn("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
  }
}

function closeWorker() {
  if (!worker || worker.killed) return;
  try {
    worker.stdin.write(JSON.stringify({ cmd: "quit", id: ++workerSeq }) + "\n");
  } catch {
    /* redan stängd */
  }
  const pid = worker.pid;
  worker = null;
  failWorker("Skalds läsare stängdes.");
  if (pid && process.platform === "win32") {
    spawn("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
  }
}

function closeSpeaker() {
  if (!speaker || speaker.killed) return;
  try {
    speaker.stdin.write(JSON.stringify({ cmd: "quit" }) + "\n");
  } catch {
    /* redan stängd */
  }
  const pid = speaker.pid;
  speaker = null;
  if (pid && process.platform === "win32") {
    spawn("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
  }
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
  if (!files.length) return { ok: false, error: "Ingen fil." };
  let last = { ok: false, error: "Ingen fil." };
  for (const file of files) {
    last = await call(["import-file", file]);
    if (!last.ok) return last;
  }
  return last;
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 840,
    minWidth: 960,
    minHeight: 640,
    title: "Högläsaren",
    fullscreen: true,
    backgroundColor: "#24160e",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  mainWindow.loadFile(path.join(__dirname, "..", "renderer", "index.html"));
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
    mainWindow.setFullScreen(true);
  });
  mainWindow.on("closed", () => {
    closeSpeaker();
    closeWorker();
    closePhone();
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
  if (!backdropKind(target)) return "";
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

function fileResponse(file, request) {
  const stat = fs.statSync(file);
  const type = FILE_TYPES[path.extname(file).toLowerCase()] || "application/octet-stream";
  const range = String(request.headers.get("range") || "");
  const match = /^bytes=(\d+)-(\d*)$/.exec(range);
  if (match) {
    const start = Number(match[1]);
    const end = match[2] ? Math.min(Number(match[2]), stat.size - 1) : stat.size - 1;
    if (start > end || start >= stat.size) return new Response(null, { status: 416 });
    return new Response(fs.createReadStream(file, { start, end }), {
      status: 206,
      headers: {
        "content-type": type,
        "content-length": String(end - start + 1),
        "content-range": `bytes ${start}-${end}/${stat.size}`,
        "accept-ranges": "bytes",
      },
    });
  }
  return new Response(fs.createReadStream(file), {
    headers: {
      "content-type": type,
      "content-length": String(stat.size),
      "accept-ranges": "bytes",
    },
  });
}

app.whenReady().then(() => {
  protocol.handle("skald", async (request) => {
    try {
      const url = new URL(request.url);
      let file = "";
      if (url.hostname === "backdrop") file = backdropFile();
      if (url.hostname === "media") file = await mediaFile(url.pathname);
      if (url.hostname === "image") file = await resolveImage(url.pathname);
      if (!file) return new Response("missing", { status: 404 });
      return fileResponse(file, request);
    } catch {
      return new Response("missing", { status: 500 });
    }
  });
  ipcMain.handle("status", () => call(["status"]));
  ipcMain.handle("voices", () => call(["voices"]));
  ipcMain.handle("books", () => call(["books"]));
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
      win.setMinimumSize(960, 640);
      win.setFullScreen(true);
      return { ok: true };
    }
    const width = Math.max(280, Math.min(980, Math.round(Number(payload.width) || 460)));
    const height = Math.max(150, Math.min(760, Math.round(Number(payload.height) || 240)));
    const place = () => {
      if (win.isDestroyed()) return;
      win.setAlwaysOnTop(true, "floating");
      win.setMinimumSize(280, 150);
      const area = screen.getPrimaryDisplay().workArea;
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
  ipcMain.handle("settingsGet", () => call(["settings-get"]));
  ipcMain.handle("settingsSet", (_event, settings) => call(["settings-set"], JSON.stringify(settings || {})));
  ipcMain.handle("downloadVoices", () => call(["download-voices"]));
  ipcMain.handle("saveSonioxKey", (_event, key) => call(["soniox-key"], JSON.stringify({ key: key || "" })));
  ipcMain.handle("saveMindKey", (_event, payload) => call(["mind-key"], JSON.stringify(payload || {})));
  ipcMain.handle("sonioxVoices", () => call(["soniox-voices"]));
  ipcMain.handle("importFile", async () => {
    const picked = await dialog.showOpenDialog(mainWindow, {
      title: "Öppna en bok",
      filters: [
        { name: "Bok", extensions: ["pdf", "epub", "docx", "txt", "md", "markdown", "html", "htm", "rst"] },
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
    if (!audio || audio.length < 44) return { ok: false, error: "Rösten gav ingen ljudfil." };
    return { ok: true, audio };
  });
  ipcMain.handle("stop", () => askSpeaker({ cmd: "stop" }));
  ipcMain.handle("phone", () => ensurePhone());
  ipcMain.handle("fullScreen", (_event, on) => {
    if (mainWindow) mainWindow.setFullScreen(Boolean(on));
    return { ok: true };
  });
  ipcMain.handle("savePdf", async (_event, id) => {
    const folder = path.join(skaldHome(), "sources");
    const name = fs.existsSync(folder)
      ? fs.readdirSync(folder).find((item) => item.startsWith(String(id || "")) && item.toLowerCase().endsWith(".pdf"))
      : "";
    if (!name) return { ok: false, error: "Ingen pdf är sparad för den här boken." };
    const picked = await dialog.showSaveDialog(mainWindow, {
      defaultPath: name,
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (picked.canceled || !picked.filePath) return { ok: false, cancelled: true };
    fs.copyFileSync(path.join(folder, name), picked.filePath);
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
    if (!kind || !fs.existsSync(target)) {
      return { ok: false, error: "Välj en bild, till exempel jpg eller png, eller en video." };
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
  ipcMain.handle("addMark", (_event, payload) => call(["add-mark"], JSON.stringify(payload || {})));
  ipcMain.handle("selectionAi", (_event, payload) => call(["selection-ai"], JSON.stringify(payload || {})));
  createWindow();
});

app.on("window-all-closed", () => {
  closeSpeaker();
  closePhone();
  app.quit();
});
