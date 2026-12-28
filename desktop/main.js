// w3rkraum Board · Mac-App
// Startet einen kleinen Webserver mit dem Board (Port 8780) und öffnet es im App-Fenster.
// Die Datenbank (Supabase im Docker) läuft auf demselben Rechner, Standard-Port 8000.
// Handys im selben WLAN öffnen http://<IP dieses Rechners>:8780 und bekommen die Unterwegs-Ansicht.
const { app, BrowserWindow, Menu, shell, dialog, ipcMain } = require("electron");
const fs = require("fs");
const path = require("path");
const os = require("os");
const http = require("http");
const QR = require("qrcode");
const { start, lanAddresses } = require("./server");

const BOARD = path.join(__dirname, "board");
const ENV = path.join(os.homedir(), "w3", "supabase-project", ".env");
const DEF = { port: 8780, dbPort: 8000, key: "" };
let S = { ...DEF }, server = null, win = null, helper = null;

const setFile = () => path.join(app.getPath("userData"), "einstellungen.json");
function loadSettings() {
  try { S = { ...DEF, ...JSON.parse(fs.readFileSync(setFile(), "utf8")) }; } catch { S = { ...DEF }; }
  if (!S.key) { const k = envKey(); if (k) { S.key = k; saveSettings(); } }
}
function saveSettings() {
  fs.mkdirSync(path.dirname(setFile()), { recursive: true });
  fs.writeFileSync(setFile(), JSON.stringify(S, null, 2));
}
// Liest aus der Supabase-Datei .env nur den öffentlichen Schlüssel ANON_KEY.
function envKey() {
  try {
    const m = /^ANON_KEY=(.+)$/m.exec(fs.readFileSync(ENV, "utf8"));
    return m ? m[1].trim().replace(/^["']|["']$/g, "") : "";
  } catch { return ""; }
}

function startServer() {
  return new Promise(resolve => {
    if (server) { try { server.close(); } catch {} }
    server = start(BOARD, () => S);
    server.on("error", e => {
      dialog.showErrorBox("Board-Server startet nicht",
        e.code === "EADDRINUSE"
          ? `Port ${S.port} ist schon belegt. Läuft die App zweimal? Sonst unter Einstellungen einen anderen Port wählen.`
          : String(e.message || e));
      resolve(false);
    });
    server.listen(S.port, "0.0.0.0", () => resolve(true));
  });
}

function dbCheck() {
  return new Promise(resolve => {
    const r = http.get({ host: "127.0.0.1", port: S.dbPort, path: "/auth/v1/health", headers: { apikey: S.key }, timeout: 2500 }, res => {
      res.resume();
      resolve(res.statusCode === 200 ? { ok: true, msg: "Datenbank läuft" }
        : res.statusCode === 401 ? { ok: false, msg: "Datenbank läuft, aber der Schlüssel passt nicht (Einstellungen prüfen)" }
        : { ok: false, msg: "Datenbank antwortet mit Fehler " + res.statusCode });
    });
    r.on("timeout", () => { r.destroy(); });
    r.on("error", () => resolve({ ok: false, msg: `Keine Datenbank auf Port ${S.dbPort}. Läuft Docker Desktop mit Supabase?` }));
  });
}

function boardUrl() { return `http://localhost:${S.port}/`; }

function createMain() {
  win = new BrowserWindow({
    width: 1440, height: 920, minWidth: 900, minHeight: 600,
    title: "w3rkraum Board", backgroundColor: "#ECEDEE", show: false,
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  win.once("ready-to-show", () => { win.maximize(); win.show(); });
  // Links mit target=_blank (Navigation, Dokumente in neuem Tab) im Standard-Browser öffnen
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^(https?|mailto|tel):/i.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  win.webContents.on("will-navigate", (e, url) => {
    if (!url.startsWith(boardUrl())) { e.preventDefault(); if (/^(https?|mailto|tel):/i.test(url)) shell.openExternal(url); }
  });
  win.loadURL(boardUrl());
  win.on("closed", () => { win = null; });
}

function openHelper(file, w, h) {
  if (helper) { helper.close(); helper = null; }
  helper = new BrowserWindow({
    width: w, height: h, resizable: true, minimizable: false, title: "w3rkraum Board",
    parent: win || undefined, backgroundColor: "#ECEDEE",
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true },
  });
  helper.setMenuBarVisibility(false);
  helper.loadFile(path.join(__dirname, "fenster", file));
  helper.on("closed", () => { helper = null; });
}

ipcMain.handle("w3:info", async () => {
  const addrs = lanAddresses();
  const links = await Promise.all(addrs.map(async a => {
    const url = `http://${a}:${S.port}/`;
    return { url, img: await QR.toDataURL(url, { margin: 1, width: 220 }) };
  }));
  return { settings: S, links, db: await dbCheck(), version: app.getVersion(), env: ENV, envFound: fs.existsSync(ENV) };
});
ipcMain.handle("w3:readEnv", () => envKey());
ipcMain.handle("w3:save", async (_e, n) => {
  const port = Math.round(+n.port) || DEF.port, dbPort = Math.round(+n.dbPort) || DEF.dbPort;
  const portChanged = port !== S.port;
  S = { ...S, key: String(n.key || "").trim(), port, dbPort };
  saveSettings();
  if (portChanged) await startServer();
  if (win) win.loadURL(boardUrl()); else createMain();
  return true;
});
ipcMain.handle("w3:close", () => { if (helper) helper.close(); });

function menu() {
  const tpl = [
    { label: app.name, submenu: [
      { role: "about", label: "Über w3rkraum Board" },
      { type: "separator" },
      { label: "Einstellungen …", accelerator: "Cmd+,", click: () => openHelper("einstellungen.html", 620, 560) },
      { type: "separator" },
      { role: "hide", label: "Ausblenden" }, { role: "hideOthers", label: "Andere ausblenden" },
      { type: "separator" },
      { role: "quit", label: "Beenden" },
    ] },
    { label: "Bearbeiten", submenu: [
      { role: "undo", label: "Widerrufen" }, { role: "redo", label: "Wiederholen" }, { type: "separator" },
      { role: "cut", label: "Ausschneiden" }, { role: "copy", label: "Kopieren" }, { role: "paste", label: "Einsetzen" },
      { role: "selectAll", label: "Alles auswählen" },
    ] },
    { label: "Ansicht", submenu: [
      { label: "Neu laden", accelerator: "Cmd+R", click: () => win && win.webContents.reloadIgnoringCache() },
      { role: "togglefullscreen", label: "Vollbild" },
      { type: "separator" },
      { role: "zoomIn", label: "Größer" }, { role: "zoomOut", label: "Kleiner" }, { role: "resetZoom", label: "Originalgröße" },
      { type: "separator" },
      { role: "toggleDevTools", label: "Entwicklerwerkzeuge" },
    ] },
    { label: "Handy", submenu: [
      { label: "Handy verbinden …", accelerator: "Cmd+Shift+H", click: () => openHelper("handy.html", 560, 680) },
    ] },
    { role: "windowMenu", label: "Fenster" },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(tpl));
}

if (!app.requestSingleInstanceLock()) app.quit();
app.on("second-instance", () => { if (win) { if (win.isMinimized()) win.restore(); win.focus(); } });

app.whenReady().then(async () => {
  app.setName("w3rkraum Board");
  loadSettings();
  menu();
  await startServer();
  createMain();
  if (!S.key) openHelper("einstellungen.html", 620, 560);
  app.on("activate", () => { if (!win) createMain(); });
});
app.on("window-all-closed", () => app.quit());
