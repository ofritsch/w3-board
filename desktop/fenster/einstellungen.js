const $ = id => document.getElementById(id);
async function load() {
  const i = await window.w3app.info();
  $("key").value = i.settings.key || "";
  $("db").value = i.settings.dbPort;
  $("po").value = i.settings.port;
  $("envh").textContent = i.envFound ? "Gefunden: " + i.env : "Nicht gefunden: " + i.env + " (Schlüssel dann von Hand eintragen)";
  $("env").disabled = !i.envFound;
  const st = $("st");
  st.textContent = (i.db.ok ? "✓ " : "✕ ") + i.db.msg;
  st.className = "st " + (i.db.ok ? "ok" : "no");
}
$("env").onclick = async () => {
  const k = await window.w3app.readEnv();
  if (k) $("key").value = k;
};
$("sv").onclick = async () => {
  const k = $("key").value.trim();
  if (/service_role/i.test(atobSafe(k))) {
    $("st").textContent = "✕ Das ist der SERVICE_ROLE_KEY. Bitte den ANON_KEY eintragen.";
    $("st").className = "st no";
    return;
  }
  await window.w3app.save({ key: k, dbPort: $("db").value, port: $("po").value });
  await load();
};
function atobSafe(k) { try { return atob((k.split(".")[1] || "").replace(/-/g, "+").replace(/_/g, "/")); } catch { return ""; } }
$("cl").onclick = () => window.w3app.close();
load();
