// Brücke nur für die beiden Hilfsfenster (Einstellungen, Handy verbinden).
const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("w3app", {
  info: () => ipcRenderer.invoke("w3:info"),
  save: s => ipcRenderer.invoke("w3:save", s),
  readEnv: () => ipcRenderer.invoke("w3:readEnv"),
  close: () => ipcRenderer.invoke("w3:close"),
});
