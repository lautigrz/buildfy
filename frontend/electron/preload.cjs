const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("cvAgent", {
  getConfig: () => ipcRenderer.invoke("cv:get-config"),
  listProfiles: () => ipcRenderer.invoke("cv:list-profiles"),
  listSchemas: () => ipcRenderer.invoke("cv:list-schemas"),
  importProfile: () => ipcRenderer.invoke("cv:import-profile"),
  analyze: (payload) => ipcRenderer.invoke("cv:analyze", payload),
  generate: (payload) => ipcRenderer.invoke("cv:generate", payload),
  cancel: () => ipcRenderer.invoke("cv:cancel"),
  listSamples: () => ipcRenderer.invoke("cv:list-samples"),
  loadSample: (sampleId) => ipcRenderer.invoke("cv:load-sample", sampleId),
  savePdf: (options) => ipcRenderer.invoke("cv:save-pdf", options),
  discardPdf: () => ipcRenderer.invoke("cv:discard-pdf"),
  openPdf: () => ipcRenderer.invoke("cv:open-pdf"),
  revealPdf: () => ipcRenderer.invoke("cv:reveal-pdf"),
  onProgress: (callback) => {
    const listener = (_event, value) => callback(value);
    ipcRenderer.on("cv:progress", listener);
    return () => ipcRenderer.removeListener("cv:progress", listener);
  },
});
