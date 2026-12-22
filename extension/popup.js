"use strict";

const DEFAULT_API_URL = "http://127.0.0.1:8000";
const STORAGE_KEYS = ["apiUrl", "webUrl", "token", "selectedProfile"];

const state = {
  settings: {
    apiUrl: DEFAULT_API_URL,
    webUrl: "",
    token: "",
    selectedProfile: "",
  },
  connection: "checking", // "checking" | "connected" | "auth" | "offline"
  profiles: [],
  activeProfile: "",
  job: {
    ok: false,
    portal: "web",
    portal_label: "Web",
    title: "",
    company: "",
    company_url: "",
    location: "",
    description: "",
    source_url: "",
    used_selection: false,
    extraction_method: "",
  },
  analysis: null,
  busyAnalyze: false,
  busySend: false,
};

const els = {
  connectionBadge: document.getElementById("connection-badge"),
  connectionBadgeText: document.getElementById("connection-badge-text"),
  settingsToggle: document.getElementById("settings-toggle"),
  settingsPanel: document.getElementById("settings-panel"),
  settingsForm: document.getElementById("settings-form"),
  apiUrlInput: document.getElementById("api-url-input"),
  webUrlInput: document.getElementById("web-url-input"),
  tokenInput: document.getElementById("token-input"),
  tokenVisibilityBtn: document.getElementById("token-visibility-btn"),
  saveSettingsBtn: document.getElementById("save-settings-btn"),
  settingsFeedback: document.getElementById("settings-feedback"),
  globalAlert: document.getElementById("global-alert"),

  portalPill: document.getElementById("portal-pill"),
  selectionPill: document.getElementById("selection-pill"),
  rescanBtn: document.getElementById("rescan-btn"),
  jobEmpty: document.getElementById("job-empty"),
  jobEmptyText: document.getElementById("job-empty-text"),
  jobContent: document.getElementById("job-content"),
  jobTitle: document.getElementById("job-title"),
  jobCompany: document.getElementById("job-company"),
  jobLocation: document.getElementById("job-location"),
  jobLength: document.getElementById("job-length"),
  editTitle: document.getElementById("edit-title"),
  editCompany: document.getElementById("edit-company"),
  editLocation: document.getElementById("edit-location"),
  editDescription: document.getElementById("edit-description"),

  profileSelect: document.getElementById("profile-select"),
  analyzeBtn: document.getElementById("analyze-btn"),
  analyzeSpinner: document.getElementById("analyze-spinner"),
  analyzeBtnLabel: document.getElementById("analyze-btn-label"),
  sendBtn: document.getElementById("send-btn"),
  sendSpinner: document.getElementById("send-spinner"),
  sendBtnLabel: document.getElementById("send-btn-label"),

  resultCard: document.getElementById("result-card"),
  resultScore: document.getElementById("result-score"),
  resultVerdict: document.getElementById("result-verdict"),
  resultSchemaBox: document.getElementById("result-schema-box"),
  resultSchemaName: document.getElementById("result-schema-name"),
  resultBreakdown: document.getElementById("result-breakdown"),
  coveredCount: document.getElementById("covered-count"),
  coveredList: document.getElementById("covered-list"),
  missingCount: document.getElementById("missing-count"),
  missingList: document.getElementById("missing-list"),
};

function normalizeBaseUrl(raw, fallback = "") {
  const trimmed = (raw || "").trim();
  if (!trimmed) return fallback;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return fallback;
    }
    return parsed.origin;
  } catch {
    return fallback;
  }
}

function showAlert(message, tone = "error") {
  if (!message) {
    els.globalAlert.hidden = true;
    els.globalAlert.textContent = "";
    els.globalAlert.className = "alert";
    return;
  }
  els.globalAlert.hidden = false;
  els.globalAlert.textContent = message;
  els.globalAlert.className = `alert${tone === "info" ? " alert-info" : tone === "success" ? " alert-success" : ""}`;
}

function setSettingsFeedback(message, isError = false) {
  els.settingsFeedback.textContent = message || "";
  els.settingsFeedback.classList.toggle("is-error", Boolean(isError));
}

function setSettingsOpen(open) {
  els.settingsPanel.hidden = !open;
  els.settingsToggle.setAttribute("aria-expanded", open ? "true" : "false");
}

function setConnectionStatus(status) {
  state.connection = status;
  els.connectionBadge.className = "status-badge";
  if (status === "connected") {
    els.connectionBadge.classList.add("status-connected");
    els.connectionBadgeText.textContent = "Conectado";
  } else if (status === "auth") {
    els.connectionBadge.classList.add("status-auth");
    els.connectionBadgeText.textContent = "Token requerido";
  } else if (status === "offline") {
    els.connectionBadge.classList.add("status-offline");
    els.connectionBadgeText.textContent = "Sin conexión";
  } else {
    els.connectionBadge.classList.add("status-checking");
    els.connectionBadgeText.textContent = "Verificando…";
  }
  updateActionButtons();
}

function formatCharCount(length) {
  return `${new Intl.NumberFormat("es-AR").format(length)} caracteres`;
}

function buildJobText(job) {
  const lines = [];
  if (job.title) lines.push(`Puesto: ${job.title}`);
  if (job.company) lines.push(`Empresa: ${job.company}`);
  if (job.location) lines.push(`Ubicación: ${job.location}`);
  if (lines.length && job.description) lines.push("");
  if (job.description) lines.push(job.description);
  return lines.join("\n").trim();
}

function hasUsableJob() {
  return Boolean((state.job.description || "").trim().length >= 20);
}

function updateActionButtons() {
  const connected = state.connection === "connected";
  const usableJob = hasUsableJob();
  const anyBusy = state.busyAnalyze || state.busySend;

  els.analyzeBtn.disabled = !connected || !usableJob || anyBusy;
  els.sendBtn.disabled = !connected || !usableJob || anyBusy;

  els.analyzeSpinner.hidden = !state.busyAnalyze;
  els.analyzeBtnLabel.textContent = state.busyAnalyze
    ? "Analizando compatibilidad…"
    : state.analysis
      ? "Volver a analizar"
      : "Analizar compatibilidad";

  els.sendSpinner.hidden = !state.busySend;
  els.sendBtnLabel.textContent = state.busySend
    ? "Enviando a buildfy…"
    : "Enviar a buildfy para generar CV";

  // Promote send button once analysis succeeds
  if (state.analysis) {
    els.sendBtn.classList.remove("btn-secondary");
    els.sendBtn.classList.add("btn-accent");
  } else {
    els.sendBtn.classList.remove("btn-accent");
    els.sendBtn.classList.add("btn-secondary");
  }
}

function renderJob() {
  const job = state.job;
  els.portalPill.textContent = job.portal_label || "Web";
  els.selectionPill.hidden = !(job.used_selection && job.portal_label !== "Selección");

  const hasText = hasUsableJob();
  els.jobEmpty.hidden = hasText;
  els.jobContent.hidden = false;

  els.jobTitle.textContent = job.title || "Oferta sin título";
  els.jobCompany.textContent = job.company || "";
  els.jobCompany.hidden = !job.company;
  els.jobLocation.textContent = job.location || "";
  els.jobLocation.hidden = !job.location;
  els.jobLength.textContent = formatCharCount((job.description || "").trim().length);

  if (els.editTitle.value !== (job.title || "")) {
    els.editTitle.value = job.title || "";
  }
  if (els.editCompany.value !== (job.company || "")) {
    els.editCompany.value = job.company || "";
  }
  if (els.editLocation.value !== (job.location || "")) {
    els.editLocation.value = job.location || "";
  }
  if (els.editDescription.value !== (job.description || "")) {
    els.editDescription.value = job.description || "";
  }

  updateActionButtons();
}

function renderProfiles() {
  const select = els.profileSelect;
  select.innerHTML = "";

  if (!state.profiles.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent =
      state.connection === "connected"
        ? "No se encontraron perfiles"
        : "Conectá con buildfy para cargar perfiles…";
    select.appendChild(opt);
    select.disabled = true;
    return;
  }

  const preferred =
    state.profiles.find((p) => p.id === state.settings.selectedProfile)?.id ||
    state.profiles.find((p) => p.id === state.activeProfile)?.id ||
    state.profiles[0].id;

  for (const profile of state.profiles) {
    const opt = document.createElement("option");
    opt.value = profile.id;
    opt.textContent = profile.name || profile.label || profile.id;
    if (profile.id === preferred) {
      opt.selected = true;
    }
    select.appendChild(opt);
  }

  state.settings.selectedProfile = preferred;
  select.disabled = false;
}

function normalizeVerdict(rawVerdict, score) {
  const v = String(rawVerdict || "").trim().toLowerCase();
  if (v === "alto" || v === "high") return { key: "alto", label: "Alto" };
  if (v === "medio" || v === "medium") return { key: "medio", label: "Medio" };
  if (v === "bajo" || v === "low") return { key: "bajo", label: "Bajo" };
  if (typeof score === "number") {
    if (score >= 75) return { key: "alto", label: "Alto" };
    if (score >= 50) return { key: "medio", label: "Medio" };
    return { key: "bajo", label: "Bajo" };
  }
  return { key: "medio", label: "Medio" };
}

function formatStatusLabel(status) {
  switch (status) {
    case "direct":
      return { text: "Directo", cls: "match-direct" };
    case "equivalent":
      return { text: "Equivalente", cls: "match-equivalent" };
    case "partial":
      return { text: "Parcial", cls: "match-partial" };
    default:
      return { text: "Faltante", cls: "match-missing" };
  }
}

function appendListItem(listEl, text, tagInfo = null, muted = false) {
  const li = document.createElement("li");
  li.className = muted ? "result-item result-item-muted" : "result-item";

  const span = document.createElement("span");
  span.textContent = text;
  li.appendChild(span);

  if (tagInfo) {
    const tag = document.createElement("span");
    tag.className = `match-tag ${tagInfo.cls}`;
    tag.textContent = tagInfo.text;
    li.appendChild(tag);
  }
  listEl.appendChild(li);
}

function renderAnalysis() {
  const analysis = state.analysis;
  if (!analysis || !analysis.match_report) {
    els.resultCard.hidden = true;
    updateActionButtons();
    return;
  }

  const report = analysis.match_report;
  const schemaSuggestion = analysis.schema_suggestion || null;
  const score = Math.round(Number(report.profile_fit_score || 0));
  const verdict = normalizeVerdict(report.fit_verdict, score);

  els.resultScore.textContent = `${score}%`;
  els.resultVerdict.textContent = verdict.label;
  els.resultVerdict.className = `verdict-pill verdict-${verdict.key}`;

  if (schemaSuggestion && schemaSuggestion.schema_name) {
    els.resultSchemaBox.hidden = false;
    els.resultSchemaName.textContent = schemaSuggestion.schema_name;
    els.resultSchemaName.title = schemaSuggestion.reason || "";
  } else {
    els.resultSchemaBox.hidden = true;
  }

  // Breakdown summary chips
  els.resultBreakdown.innerHTML = "";
  const bd = report.breakdown;
  if (bd && typeof bd === "object") {
    const chips = [
      bd.direct_count ? `${bd.direct_count} directos` : null,
      bd.equivalent_count ? `${bd.equivalent_count} equivalentes` : null,
      bd.partial_count ? `${bd.partial_count} parciales` : null,
      bd.missing_count ? `${bd.missing_count} faltantes` : null,
    ].filter(Boolean);

    if (chips.length) {
      for (const label of chips) {
        const chip = document.createElement("span");
        chip.className = "breakdown-chip";
        chip.textContent = label;
        els.resultBreakdown.appendChild(chip);
      }
      els.resultBreakdown.hidden = false;
    } else {
      els.resultBreakdown.hidden = true;
    }
  } else {
    els.resultBreakdown.hidden = true;
  }

  // Covered requirements: direct, equivalent, partial
  const matches = Array.isArray(report.requirement_matches) ? report.requirement_matches : [];
  const covered = matches.filter((m) =>
    m && (m.status === "direct" || m.status === "equivalent" || m.status === "partial")
  );
  els.coveredCount.textContent = String(covered.length);
  els.coveredList.innerHTML = "";

  if (covered.length) {
    for (const item of covered.slice(0, 6)) {
      const label = item.requirement_text || item.requirement || "";
      if (!label) continue;
      appendListItem(els.coveredList, label, formatStatusLabel(item.status));
    }
    if (covered.length > 6) {
      appendListItem(els.coveredList, `+${covered.length - 6} requisitos cubiertos adicionales`, null, true);
    }
  } else {
    appendListItem(els.coveredList, "Sin requisitos cubiertos detectados.", null, true);
  }

  // Missing must-haves + missing requirements + missing keywords (deduped)
  const missingItems = [];
  const seenMissing = new Set();
  const pushMissing = (text, tagText) => {
    const cleaned = String(text || "").trim();
    if (!cleaned) return;
    const key = cleaned.toLowerCase();
    if (seenMissing.has(key)) return;
    seenMissing.add(key);
    missingItems.push({ text: cleaned, tag: tagText });
  };

  if (Array.isArray(report.missing_must_haves)) {
    for (const item of report.missing_must_haves) {
      pushMissing(item, "Clave");
    }
  }
  for (const item of matches) {
    if (item && (item.status === "missing" || item.status === "related_non_equivalent")) {
      pushMissing(item.requirement_text || item.requirement, item.priority === "must_have" ? "Clave" : "Deseable");
    }
  }
  if (report.keyword_analysis && Array.isArray(report.keyword_analysis.missing)) {
    for (const kw of report.keyword_analysis.missing) {
      pushMissing(kw, "Keyword");
    }
  }

  els.missingCount.textContent = String(missingItems.length);
  els.missingList.innerHTML = "";

  if (missingItems.length) {
    for (const item of missingItems.slice(0, 6)) {
      appendListItem(els.missingList, item.text, { text: item.tag, cls: "match-missing" });
    }
    if (missingItems.length > 6) {
      appendListItem(els.missingList, `+${missingItems.length - 6} faltantes adicionales`, null, true);
    }
  } else {
    appendListItem(els.missingList, "Sin faltantes críticos detectados.", null, true);
  }

  els.resultCard.hidden = false;
  updateActionButtons();
}

async function loadSettings() {
  const stored = await chrome.storage.local.get(STORAGE_KEYS);
  state.settings.apiUrl = normalizeBaseUrl(stored.apiUrl, DEFAULT_API_URL);
  state.settings.webUrl = normalizeBaseUrl(stored.webUrl, "");
  state.settings.token = typeof stored.token === "string" ? stored.token.trim() : "";
  state.settings.selectedProfile = typeof stored.selectedProfile === "string" ? stored.selectedProfile : "";

  els.apiUrlInput.value = state.settings.apiUrl;
  els.webUrlInput.value = state.settings.webUrl;
  els.tokenInput.value = state.settings.token;
}

async function saveSettings(partial) {
  Object.assign(state.settings, partial);
  await chrome.storage.local.set({
    apiUrl: state.settings.apiUrl,
    webUrl: state.settings.webUrl,
    token: state.settings.token,
    selectedProfile: state.settings.selectedProfile,
  });
}

async function apiFetch(path, options = {}) {
  const baseUrl = normalizeBaseUrl(state.settings.apiUrl, DEFAULT_API_URL);
  const headers = new Headers(options.headers || {});
  if (state.settings.token) {
    headers.set("X-Buildfy-Token", state.settings.token);
  }
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${baseUrl}${path}`, {
    ...options,
    headers,
  });

  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  return { response, data };
}

async function refreshConnectionAndProfiles({ autoOpenSettings = false } = {}) {
  setConnectionStatus("checking");
  showAlert("");

  if (!state.settings.token) {
    state.profiles = [];
    renderProfiles();
    setConnectionStatus("auth");
    if (autoOpenSettings) {
      setSettingsOpen(true);
    }
    return false;
  }

  try {
    const { response, data } = await apiFetch("/api/extension/profiles", { method: "GET" });

    if (response.status === 401 || response.status === 403) {
      state.profiles = [];
      renderProfiles();
      setConnectionStatus("auth");
      if (autoOpenSettings) {
        setSettingsOpen(true);
      }
      return false;
    }

    if (!response.ok || (data && data.ok === false)) {
      state.profiles = [];
      renderProfiles();
      setConnectionStatus("offline");
      showAlert((data && data.error) || `Error del servidor (HTTP ${response.status}).`);
      return false;
    }

    const rawProfiles = Array.isArray(data && data.profiles) ? data.profiles : [];
    state.profiles = rawProfiles.map((item) => {
      if (typeof item === "string") {
        return { id: item, name: item };
      }
      return {
        id: String(item.id || item.slug || ""),
        name: String(item.name || item.label || item.id || ""),
      };
    }).filter((p) => p.id);

    state.activeProfile = String((data && data.active_profile) || "");
    setConnectionStatus("connected");
    renderProfiles();
    return true;
  } catch {
    state.profiles = [];
    renderProfiles();
    setConnectionStatus("offline");
    return false;
  }
}

function isRestrictedUrl(url) {
  if (!url) return true;
  return (
    url.startsWith("chrome://") ||
    url.startsWith("edge://") ||
    url.startsWith("brave://") ||
    url.startsWith("about:") ||
    url.startsWith("chrome-extension://") ||
    url.startsWith("https://chromewebstore.google.com") ||
    url.startsWith("https://chrome.google.com/webstore")
  );
}

async function scanActiveTab() {
  showAlert("");
  els.portalPill.textContent = "Escaneando…";
  els.selectionPill.hidden = true;

  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || typeof tab.id !== "number") {
      state.job = {
        ...state.job,
        ok: false,
        portal: "web",
        portal_label: "Web",
        title: "",
        company: "",
        company_url: "",
        location: "",
        description: "",
        source_url: "",
        used_selection: false,
      };
      els.jobEmptyText.textContent = "No se encontró una pestaña activa para escanear.";
      renderJob();
      return;
    }

    if (isRestrictedUrl(tab.url || "")) {
      state.job = {
        ...state.job,
        ok: false,
        portal: "web",
        portal_label: "Web",
        title: "",
        company: "",
        company_url: "",
        location: "",
        description: "",
        source_url: tab.url || "",
        used_selection: false,
      };
      els.jobEmptyText.textContent =
        "Esta es una página interna del navegador y no puede ser escaneada. Abrí una oferta laboral en una pestaña web.";
      renderJob();
      return;
    }

    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["extractors.js"],
    });

    const extracted = results && results[0] ? results[0].result : null;
    if (!extracted || typeof extracted !== "object") {
      els.jobEmptyText.textContent =
        "No se pudo extraer contenido de esta página. Seleccioná el texto de la oferta y presioná Re-escanear.";
      state.job.description = "";
      state.job.ok = false;
      renderJob();
      return;
    }

    state.job = {
      ok: Boolean(extracted.ok),
      portal: extracted.portal || "web",
      portal_label: extracted.portal_label || "Web",
      title: extracted.title || "",
      company: extracted.company || "",
      company_url: extracted.company_url || "",
      location: extracted.location || "",
      description: extracted.description || "",
      source_url: extracted.source_url || tab.url || "",
      used_selection: Boolean(extracted.used_selection),
      extraction_method: extracted.extraction_method || "",
    };

    if (!hasUsableJob()) {
      els.jobEmptyText.textContent =
        "No se encontró suficiente texto de oferta. Seleccioná la descripción del aviso con el mouse y presioná Re-escanear, o pegala en «Ver / editar oferta extraída».";
    }

    state.analysis = null;
    renderAnalysis();
    renderJob();
  } catch (error) {
    els.jobEmptyText.textContent =
      "No se pudo acceder al contenido de esta pestaña. Verificá que sea una página web normal y presioná Re-escanear.";
    state.job.ok = false;
    state.job.description = "";
    renderJob();
    if (error && error.message) {
      showAlert(`Error al escanear: ${error.message}`);
    }
  }
}

async function handleAnalyze() {
  if (!hasUsableJob() || state.connection !== "connected" || state.busyAnalyze) return;

  state.busyAnalyze = true;
  showAlert("");
  updateActionButtons();

  const payload = {
    title: state.job.title,
    company: state.job.company,
    location: state.job.location,
    description: state.job.description,
    job_text: buildJobText(state.job),
    profile: els.profileSelect.value || state.settings.selectedProfile || state.activeProfile || undefined,
  };

  try {
    const { response, data } = await apiFetch("/api/extension/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    if (response.status === 401 || response.status === 403) {
      setConnectionStatus("auth");
      setSettingsOpen(true);
      showAlert("Token inválido o vencido. Copialo desde el botón Extensión en buildfy.");
      return;
    }

    if (!response.ok || !data || data.ok === false) {
      showAlert((data && data.error) || `No se pudo analizar la oferta (HTTP ${response.status}).`);
      return;
    }

    const analysis = data.analysis || (data.match_report ? data : null);
    if (!analysis || !analysis.match_report) {
      showAlert("La respuesta del análisis llegó incompleta.");
      return;
    }

    state.analysis = analysis;
    renderAnalysis();
  } catch {
    setConnectionStatus("offline");
    showAlert("No se pudo conectar con buildfy. Verificá que el servidor local esté en ejecución.");
  } finally {
    state.busyAnalyze = false;
    updateActionButtons();
  }
}

async function handleSendToGenerator() {
  if (!hasUsableJob() || state.connection !== "connected" || state.busySend) return;

  state.busySend = true;
  showAlert("");
  updateActionButtons();

  const webUrl = state.settings.webUrl || state.settings.apiUrl;
  const payload = {
    job_text: buildJobText(state.job),
    title: state.job.title,
    company: state.job.company,
    company_url: state.job.company_url || null,
    location: state.job.location,
    description: state.job.description,
    source_url: state.job.source_url,
    source_portal: state.job.portal,
    profile: els.profileSelect.value || state.settings.selectedProfile || state.activeProfile || undefined,
    analysis: state.analysis || null,
    web_url: webUrl,
  };

  try {
    const { response, data } = await apiFetch("/api/extension/send-to-generator", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    if (response.status === 401 || response.status === 403) {
      setConnectionStatus("auth");
      setSettingsOpen(true);
      showAlert("Token inválido o vencido. Copialo desde el botón Extensión en buildfy.");
      return;
    }

    if (!response.ok || !data || data.ok === false) {
      showAlert((data && data.error) || `No se pudo enviar la oferta (HTTP ${response.status}).`);
      return;
    }

    const handoffId = data.handoff_id || data.handoffId || data.id || "";
    const appUrl = data.app_url || data.appUrl || webUrl;

    const bgResponse = await chrome.runtime.sendMessage({
      type: "OPEN_OR_FOCUS_BUILDFY",
      appUrl,
      handoffId,
    });

    if (bgResponse && bgResponse.ok === false) {
      showAlert(`Oferta enviada, pero no se pudo abrir la pestaña: ${bgResponse.error || "error desconocido"}`);
      return;
    }

    showAlert("Oferta enviada a buildfy.", "success");
  } catch {
    setConnectionStatus("offline");
    showAlert("No se pudo conectar con buildfy. Verificá que el servidor local esté en ejecución.");
  } finally {
    state.busySend = false;
    updateActionButtons();
  }
}

function bindEvents() {
  els.settingsToggle.addEventListener("click", () => {
    setSettingsOpen(els.settingsPanel.hidden);
  });

  els.tokenVisibilityBtn.addEventListener("click", () => {
    const isPassword = els.tokenInput.type === "password";
    els.tokenInput.type = isPassword ? "text" : "password";
    els.tokenVisibilityBtn.textContent = isPassword ? "Ocultar" : "Ver";
  });

  els.settingsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    setSettingsFeedback("");

    const rawApi = els.apiUrlInput.value.trim();
    const apiUrl = normalizeBaseUrl(rawApi, "");
    if (!apiUrl) {
      setSettingsFeedback("Ingresá una URL de API válida (http://127.0.0.1:8000).", true);
      return;
    }

    const rawWeb = els.webUrlInput.value.trim();
    const webUrl = rawWeb ? normalizeBaseUrl(rawWeb, "") : "";
    if (rawWeb && !webUrl) {
      setSettingsFeedback("La URL de la app web no es válida.", true);
      return;
    }

    const token = els.tokenInput.value.trim();
    await saveSettings({ apiUrl, webUrl, token });
    els.apiUrlInput.value = apiUrl;
    els.webUrlInput.value = webUrl;

    const connected = await refreshConnectionAndProfiles({ autoOpenSettings: false });
    if (connected) {
      setSettingsFeedback("Conectado correctamente.");
      setTimeout(() => setSettingsOpen(false), 450);
    } else if (state.connection === "auth") {
      setSettingsFeedback("Token inválido o faltante.", true);
    } else {
      setSettingsFeedback("No se pudo conectar con el servidor.", true);
    }
  });

  els.rescanBtn.addEventListener("click", () => {
    scanActiveTab();
  });

  const syncEditedJob = () => {
    state.job.title = els.editTitle.value.trim();
    state.job.company = els.editCompany.value.trim();
    state.job.location = els.editLocation.value.trim();
    state.job.description = els.editDescription.value;
    state.job.ok = hasUsableJob();
    state.analysis = null;
    renderAnalysis();
    renderJob();
  };

  els.editTitle.addEventListener("input", syncEditedJob);
  els.editCompany.addEventListener("input", syncEditedJob);
  els.editLocation.addEventListener("input", syncEditedJob);
  els.editDescription.addEventListener("input", syncEditedJob);

  els.profileSelect.addEventListener("change", async () => {
    await saveSettings({ selectedProfile: els.profileSelect.value });
    state.analysis = null;
    renderAnalysis();
  });

  els.analyzeBtn.addEventListener("click", handleAnalyze);
  els.sendBtn.addEventListener("click", handleSendToGenerator);
}

async function init() {
  bindEvents();
  await loadSettings();
  await Promise.all([
    refreshConnectionAndProfiles({ autoOpenSettings: true }),
    scanActiveTab(),
  ]);
}

init();
