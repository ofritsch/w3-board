const $ = id => document.getElementById(id);
async function load() {
  const i = await window.w3app.info();
  const db = $("db");
  db.textContent = (i.db.ok ? "✓ " : "✕ ") + i.db.msg;
  db.className = "st " + (i.db.ok ? "ok" : "no");
  const L = $("links");
  L.innerHTML = "";
  if (!i.links.length) {
    L.innerHTML = '<div class="box">Dieser Mac hat gerade keine Adresse im WLAN. Bitte WLAN bzw. Netzwerkkabel prüfen.</div>';
    return;
  }
  for (const l of i.links) {
    const box = document.createElement("div");
    box.className = "box ln";
    const img = document.createElement("img");
    img.src = l.img; img.alt = "QR-Code";
    const t = document.createElement("div");
    const c = document.createElement("code"); c.textContent = l.url;
    const p = document.createElement("p"); p.className = "mu"; p.textContent = "Adresse fürs Handy";
    t.append(p, c);
    box.append(img, t);
    L.append(box);
  }
}
$("re").onclick = load;
$("cl").onclick = () => window.w3app.close();
load();
