const { contextBridge, ipcRenderer } = require("electron");

// Minimal, sandboxed bridge — zero raw Node/fs/child_process access exposed to renderer.
contextBridge.exposeInMainWorld("jobpilotDesktop", {
  getRuntimeInfo: () => ipcRenderer.invoke("jobpilot:get-runtime-info"),
  openExternal: (url) => ipcRenderer.invoke("jobpilot:open-external", url),
});
