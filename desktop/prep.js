// Kopiert das Board aus ../site nach ./board (ohne config.js und sw.js).
const fs = require("fs");
const path = require("path");
const src = path.join(__dirname, "..", "site");
const dst = path.join(__dirname, "board");
fs.rmSync(dst, { recursive: true, force: true });
fs.cpSync(src, dst, {
  recursive: true,
  filter: s => !["config.js", "sw.js", "b2"].includes(path.basename(s)) || path.dirname(s) !== src,
});
const v = /const APPV="([^"]+)"/.exec(fs.readFileSync(path.join(dst, "index.html"), "utf8"));
console.log("Board kopiert, Version", v ? v[1] : "?");
