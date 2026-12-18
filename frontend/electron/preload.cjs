const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("cvAgent", {
  getConfig: () => ipcRenderer.invoke("cv:get-config"),
  listProfiles: () => ipcRenderer.invoke("cv:list-profiles"),
  getProfile: (id) => ipcRenderer.invoke("cv:get-profile", id),
  validateProfile: (profile) => ipcRenderer.invoke("cv:validate-profile", profile),
  saveProfile: (payload) => ipcRenderer.invoke("cv:save-profile", payload),
  importProfileDraft: (payload) => ipcRenderer.invoke("cv:import-profile-draft", payload),
  runDoctor: () => ipcRenderer.invoke("cv:doctor"),
  listSchemas: () => ipcRenderer.invoke("cv:list-schemas"),
  listJobSources: () => ipcRenderer.invoke("cv:list-job-sources"),
  searchJobs: (payload) => ipcRenderer.invoke("cv:search-jobs", payload),
  importProfile: () => ipcRenderer.invoke("cv:import-profile"),
  analyze: (payload) => ipcRenderer.invoke("cv:analyze", payload),
  generate: (payload) => ipcRenderer.invoke("cv:generate", payload),
  rerender: (payload) => ipcRenderer.invoke("cv:rerender", payload),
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
