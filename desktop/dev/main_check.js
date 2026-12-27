/*
 * Provar electron/main.js utan Electron: en påhittad electron-modul, men den riktiga Python-motorn.
 * Visar att bryggan (ipcMain -> skald.cli serve, skald.speaker, skald.phone) svarar och att
 * hjälpprocesserna stängs. Biblioteket läggs i en tillfällig mapp.
 * Språket provas också: fönstret säger en eller sv med setLang, och både main.js och motorn svarar på det.
 *
 *   node desktop/dev/main_check.js          (SKALD_PYTHON pekar ut Python om .venv saknas)
 */
const fs = require("fs");
const os = require("os");
process.env.SKALD_HOME = fs.mkdtempSync(require("path").join(os.tmpdir(), "skald-main-"));
fs.writeFileSync(require("path").join(process.env.SKALD_HOME, "settings.json"), JSON.stringify({ use_ai: false }));
const Module = require("module");
const path = require("path");
const { EventEmitter } = require("events");
const handlers = {};
let win = null;
class BrowserWindow extends EventEmitter {
  constructor() { super(); win = this; this.webContents = Object.assign(new EventEmitter(), { setWindowOpenHandler() {}, setZoomFactor() {} }); }
  loadFile() {} isDestroyed() { return false; } maximize() {} show() {} close() { this.emit("closed"); }
  isFullScreen() { return false; } isAlwaysOnTop() { return false; } getBounds() { return { x: 0, y: 0, width: 800, height: 600 }; }
  isMaximized() { return false; } setAlwaysOnTop() {} setMinimumSize() {} setBounds() {} unmaximize() {} minimize() {}
}
const appEvents = new EventEmitter();
const electron = {
  app: Object.assign(appEvents, { commandLine: { appendSwitch() {} }, setName() {}, setAppUserModelId() {}, setPath() {}, getPath: () => "/tmp", getLocale: () => "en-US", whenReady: () => Promise.resolve(), quit() { console.log("quit called"); } }),
  BrowserWindow, dialog: {}, ipcMain: { handle: (name, fn) => { handlers[name] = fn; } }, net: {},
  protocol: { registerSchemesAsPrivileged() {}, handle() {} },
  screen: { getPrimaryDisplay: () => ({ id: 1, workArea: { x: 0, y: 0, width: 1920, height: 1080 } }), getDisplayMatching: () => ({ id: 1, workArea: { x: 0, y: 0, width: 1920, height: 1080 } }), getAllDisplays: () => [{ id: 1, workArea: { x: 0, y: 0, width: 1920, height: 1080 } }] },
  session: { defaultSession: { setPermissionCheckHandler() {}, setPermissionRequestHandler() {}, webRequest: { onBeforeSendHeaders() {} } } },
  shell: {},
};
const load = Module._load;
Module._load = function (request, ...rest) { return request === "electron" ? electron : load.call(this, request, ...rest); };
require(path.join(__dirname, "..", "electron", "main.js"));
(async () => {
  await new Promise((r) => setTimeout(r, 50));
  const call = (name, ...args) => handlers[name]({}, ...args);
  const show = (label, value) => console.log(label, JSON.stringify(value).slice(0, 160));
  show("status", await call("status"));
  const expect = (label, got, want) => {
    console.log(label, JSON.stringify(got));
    if (got !== want) throw new Error(`${label}: väntade ${JSON.stringify(want)}`);
  };
  expect("auto-en-main", (await call("savePdf", "")).error, "No PDF is saved for this book.");
  expect("auto-en-engine", (await call("book", "0123456789ab")).error, "That book does not exist.");
  show("setLang-sv", await call("setLang", "sv"));
  expect("sv-main", (await call("savePdf", "")).error, "Ingen pdf är sparad för den här boken.");
  expect("sv-engine", (await call("book", "0123456789ab")).error, "Boken finns inte.");
  expect("sv-sample", (await call("sample")).book.title, "Bryggan");
  show("setLang-en", await call("setLang", "en"));
  expect("en-engine", (await call("book", "0123456789ab")).error, "That book does not exist.");
  show("settingsSet-lang", (await call("settingsSet", { lang: "en" })).settings.lang);
  const sample = await call("sample");
  show("sample", { ok: sample.ok, title: sample.book && sample.book.title });
  const id = sample.book.book_id;
  expect("en-sample", sample.book.title, "The Jetty");
  show("books", (await call("books")).books.map((b) => b.title));
  const prepared = await call("prepare", { id, chapter: 1 });
  show("prepare", { ok: prepared.ok, n: prepared.segments.length });
  show("setGoal", await call("setGoal", { book_id: id, goal: 3 }));
  show("savePdf-empty-id", await call("savePdf", ""));
  show("speak", await call("speak", { text: "Hej.", voice: "", language: "sv" }));
  show("removeBook", await call("removeBook", id));
  show("windowMode", await call("windowMode", "half"));
  win.close();
  appEvents.emit("window-all-closed");
  setTimeout(() => {
    console.log("handlers:", Object.keys(handlers).length);
    fs.rmSync(process.env.SKALD_HOME, { recursive: true, force: true });
    process.exit(0);
  }, 800);
})().catch((error) => { console.error("FEL", error); process.exit(1); });
