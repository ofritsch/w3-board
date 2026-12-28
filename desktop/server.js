// Kleiner Webserver in der Mac-App: liefert das Board aus dem Ordner "board"
// an das App-Fenster und an Handys im selben WLAN.
// config.js wird je Anfrage erzeugt: Die Datenbank liegt auf demselben Rechner,
// also nimmt das Board die Adresse, unter der es selbst geöffnet wurde.
const http = require("http");
const fs = require("fs");
const path = require("path");
const os = require("os");

const MIME = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".png": "image/png", ".svg": "image/svg+xml",
  ".woff2": "font/woff2", ".webmanifest": "application/manifest+json; charset=utf-8",
  ".json": "application/json; charset=utf-8", ".txt": "text/plain; charset=utf-8",
};

function lanAddresses() {
  return Object.values(os.networkInterfaces()).flat()
    .filter(i => i && i.family === "IPv4" && !i.internal)
    .map(i => i.address);
}

// Nur einfache Rechnernamen bzw. IP-Adressen übernehmen
function hostOf(req) {
  const h = String(req.headers.host || "localhost").replace(/:\d+$/, "").toLowerCase();
  if (!/^[a-z0-9.-]{1,253}$/.test(h)) return "localhost";
  return h === "127.0.0.1" ? "localhost" : h;
}

function start(boardDir, getSettings) {
  const root = path.resolve(boardDir);
  const server = http.createServer((req, res) => {
    if (req.method !== "GET" && req.method !== "HEAD") { res.writeHead(405); return res.end(); }
    let u;
    try { u = decodeURIComponent((req.url || "/").split("?")[0]); } catch { res.writeHead(400); return res.end(); }
    if (u === "/") u = "/index.html";
    const S = getSettings();
    if (u === "/config.js") {
      const body = "window.W3_CONFIG=" + JSON.stringify({
        url: "http://" + hostOf(req) + ":" + S.dbPort,
        key: S.key || "",
        app: "mac",
      }) + ";\n";
      res.writeHead(200, { "Content-Type": MIME[".js"], "Cache-Control": "no-store" });
      return res.end(body);
    }
    if (u === "/sw.js") { res.writeHead(404); return res.end(); } // nur über https sinnvoll
    const f = path.resolve(path.join(root, u));
    if (f !== root && !f.startsWith(root + path.sep)) { res.writeHead(403); return res.end(); }
    fs.readFile(f, (err, data) => {
      if (err) { res.writeHead(404, { "Content-Type": MIME[".txt"] }); return res.end("Nicht gefunden"); }
      res.writeHead(200, {
        "Content-Type": MIME[path.extname(f).toLowerCase()] || "application/octet-stream",
        "Cache-Control": "no-cache",
        "X-Content-Type-Options": "nosniff",
      });
      res.end(req.method === "HEAD" ? undefined : data);
    });
  });
  return server;
}

module.exports = { start, lanAddresses };
