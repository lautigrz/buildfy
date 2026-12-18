const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require("electron");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFile, spawn } = require("node:child_process");
const readline = require("node:readline");

const APP_DIR = path.resolve(__dirname, "..");
const PROJECT_ROOT = process.env.CV_AGENT_ROOT
  ? path.resolve(process.env.CV_AGENT_ROOT)
  : path.resolve(APP_DIR, "..");
const DEV_URL = "http://localhost:5173";
const PYTHON_ENV = {
  ...process.env,
  PYTHONUTF8: "1",
  PYTHONIOENCODING: "utf-8",
};

let mainWindow = null;
let currentChild = null;
let cancelRequested = false;
let pendingPdfPath = null;
let pendingJsonPath = null;
let savedPdfPath = null;

function readDotEnv(dotenvPath) {
  const values = {};
  try {
    if (!fs.existsSync(dotenvPath)) return values;
    const raw = fs.readFileSync(dotenvPath, "utf8");
    for (const rawLine of raw.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#") || !line.includes("=")) continue;
      const cleaned = line.startsWith("export ") ? line.slice(7).trim() : line;
      const eq = cleaned.indexOf("=");
      if (eq <= 0) continue;
      const key = cleaned.slice(0, eq).trim();
      let value = cleaned.slice(eq + 1).trim();
      if (
        value.length >= 2 &&
        value[0] === value[value.length - 1] &&
        (value[0] === '"' || value[0] === "'")
      ) {
        value = value.slice(1, -1);
      }
      if (key) values[key] = value;
    }
  } catch {
    /* ignore unreadable .env */
  }
  return values;
}

function resolveOutputDir() {
  const envFile = readDotEnv(path.join(PROJECT_ROOT, ".env"));
  const raw = (process.env.CV_OUTPUT_DIR || envFile.CV_OUTPUT_DIR || "").trim();
  if (!raw) {
    return path.join(PROJECT_ROOT, "output");
  }
  const expanded =
    raw.startsWith("~/") || raw.startsWith("~\\")
      ? path.join(os.homedir(), raw.slice(2))
      : raw;
  return path.isAbsolute(expanded)
    ? path.resolve(expanded)
    : path.resolve(PROJECT_ROOT, expanded);
}

function sanitizePdfFilename(rawName) {
  const base = path.basename(String(rawName || "").trim());
  const cleaned = [...base]
    .filter((char) => char.charCodeAt(0) >= 32)
    .join("")
    .replace(/[<>:"/\\|?*]+/g, "-")
    .replace(/^[.\s]+|[.\s]+$/g, "");
  if (!cleaned) return null;
  return cleaned.toLowerCase().endsWith(".pdf") ? cleaned : `${cleaned}.pdf`;
}

function cleanupPendingPreview() {
  for (const file of [pendingPdfPath, pendingJsonPath]) {
    if (!file) continue;
    try {
      fs.rmSync(file, { force: true });
    } catch {
      /* noop */
    }
  }
  pendingPdfPath = null;
  pendingJsonPath = null;
}

function activePdfPath() {
  if (savedPdfPath && fs.existsSync(savedPdfPath)) return savedPdfPath;
  if (pendingPdfPath && fs.existsSync(pendingPdfPath)) return pendingPdfPath;
  return null;
}

function pythonExecutable() {
  if (process.env.CV_AGENT_PYTHON) {
    return process.env.CV_AGENT_PYTHON;
  }
  const venvPython =
    process.platform === "win32"
      ? path.join(PROJECT_ROOT, ".venv", "Scripts", "python.exe")
      : path.join(PROJECT_ROOT, ".venv", "bin", "python");
  return fs.existsSync(venvPython) ? venvPython : "python";
}

function runPython(script, timeout = 20000, args = []) {
  return new Promise((resolve) => {
    execFile(
      pythonExecutable(),
      ["-c", script, ...args],
      {
        cwd: PROJECT_ROOT,
        env: PYTHON_ENV,
        timeout,
        windowsHide: true,
        encoding: "utf8",
      },
      (error, stdout, stderr) => {
        if (error) {
          resolve({
            ok: false,
            error: (stderr || error.message || "").trim(),
          });
          return;
        }
        resolve({ ok: true, stdout: stdout.trim(), stderr: stderr.trim() });
      },
    );
  });
}

function readConfigScript() {
  return [
    "import json",
    "from src.providers import provider_catalog",
    "print(json.dumps(provider_catalog(), ensure_ascii=False))",
  ].join("\n");
}

function listProfilesScript() {
  return [
    "import json",
    "from src.profiles import profiles_as_dicts",
    "print(json.dumps(profiles_as_dicts(), ensure_ascii=False))",
  ].join("\n");
}

function listSchemasScript() {
  return [
    "import json",
    "from src.cv_schemas import schemas_as_dicts",
    "print(json.dumps(schemas_as_dicts(), ensure_ascii=False))",
  ].join("\n");
}

function listSamplesScript() {
  return [
    "import json",
    "from src.samples import samples_as_dicts",
    "print(json.dumps(samples_as_dicts(), ensure_ascii=False))",
  ].join("\n");
}

function loadSampleScript() {
  return [
    "import sys",
    "from src.samples import load_sample_text",
    "sample_id = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None",
    "print(load_sample_text(sample_id), end='')",
  ].join("\n");
}

function importProfileScript() {
  return [
    "import json, sys",
    "from src.profiles import import_profile",
    "try:",
    "    entry = import_profile(sys.argv[1])",
    "    print(json.dumps({'ok': True, 'profile': entry.to_dict()}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

async function runPythonWithJsonFile(script, payload, timeout = 20000) {
  const tempFile = path.join(os.tmpdir(), `buildfy-ipc-${crypto.randomUUID()}.json`);
  try {
    fs.writeFileSync(tempFile, JSON.stringify(payload ?? {}), "utf8");
    return await runPython(script, timeout, [tempFile]);
  } finally {
    try {
      fs.rmSync(tempFile, { force: true });
    } catch {
      /* noop */
    }
  }
}

function getProfileScript() {
  return [
    "import json, sys",
    "from src.profiles import read_profile_data, list_profiles",
    "try:",
    "    profile_id = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None",
    "    res = read_profile_data(profile_id)",
    "    if isinstance(res, dict) and 'profile' in res:",
    "        out = {'ok': True, **res}",
    "    elif isinstance(res, tuple) and len(res) == 2:",
    "        entry, profile = res",
    "        entry_dict = entry.to_dict() if hasattr(entry, 'to_dict') else entry",
    "        profile_dict = profile.model_dump() if hasattr(profile, 'model_dump') else profile",
    "        out = {'ok': True, 'entry': entry_dict, 'profile': profile_dict}",
    "    else:",
    "        profile_dict = res.model_dump() if hasattr(res, 'model_dump') else res",
    "        entries = list_profiles()",
    "        entry = next((e.to_dict() for e in entries if e.id == profile_id), None)",
    "        out = {'ok': True, 'entry': entry, 'profile': profile_dict}",
    "    print(json.dumps(out, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

function validateProfileScript() {
  return [
    "import json, sys",
    "from pathlib import Path",
    "from src.profiles import validate_profile_data",
    "try:",
    "    raw = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))",
    "    res = validate_profile_data(raw)",
    "    if isinstance(res, dict) and 'ok' in res:",
    "        print(json.dumps(res, ensure_ascii=False))",
    "    elif isinstance(res, tuple) and len(res) == 2:",
    "        ok_or_profile, errors = res",
    "        if isinstance(ok_or_profile, bool):",
    "            print(json.dumps({'ok': ok_or_profile, 'errors': errors}, ensure_ascii=False))",
    "        else:",
    "            profile_dict = ok_or_profile.model_dump() if hasattr(ok_or_profile, 'model_dump') else ok_or_profile",
    "            print(json.dumps({'ok': len(errors) == 0, 'errors': errors, 'profile': profile_dict}, ensure_ascii=False))",
    "    else:",
    "        profile_dict = res.model_dump() if hasattr(res, 'model_dump') else res",
    "        print(json.dumps({'ok': True, 'errors': [], 'profile': profile_dict}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'errors': [{'field': '', 'message': str(exc)}]}, ensure_ascii=False))",
  ].join("\n");
}

function saveProfileScript() {
  return [
    "import json, sys",
    "from pathlib import Path",
    "from src.profiles import save_profile_data",
    "try:",
    "    payload = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))",
    "    res = save_profile_data(payload.get('profile'), profile_id=payload.get('id'), filename=payload.get('filename'))",
    "    if isinstance(res, dict) and 'profile' in res:",
    "        print(json.dumps({'ok': True, **res}, ensure_ascii=False))",
    "    elif isinstance(res, tuple) and len(res) == 2:",
    "        entry, profile = res",
    "        entry_dict = entry.to_dict() if hasattr(entry, 'to_dict') else entry",
    "        profile_dict = profile.model_dump() if hasattr(profile, 'model_dump') else profile",
    "        print(json.dumps({'ok': True, 'entry': entry_dict, 'profile': profile_dict}, ensure_ascii=False))",
    "    else:",
    "        entry_dict = res.to_dict() if hasattr(res, 'to_dict') else res",
    "        print(json.dumps({'ok': True, 'entry': entry_dict, 'profile': payload.get('profile')}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

function importProfileDraftScript() {
  return [
    "import base64, json, sys",
    "from pathlib import Path",
    "from src.profile_importer import extract_pdf_text_bytes, draft_profile_from_text",
    "try:",
    "    payload = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))",
    "    text = (payload.get('text') or '').strip()",
    "    pdf_b64 = payload.get('pdfBase64')",
    "    if pdf_b64:",
    "        if ',' in pdf_b64 and pdf_b64.startswith('data:'):",
    "            pdf_b64 = pdf_b64.split(',', 1)[1]",
    "        pdf_bytes = base64.b64decode(pdf_b64)",
    "        extracted = extract_pdf_text_bytes(pdf_bytes)",
    "        text = f'{extracted}\\n\\n{text}'.strip() if text else extracted",
    "    extracted_chars = len(text)",
    "    res = draft_profile_from_text(text, provider=payload.get('provider') or None, model=payload.get('model') or None)",
    "    if isinstance(res, dict) and 'profile' in res:",
    "        profile = res['profile']",
    "        profile_dict = profile.model_dump() if hasattr(profile, 'model_dump') else profile",
    "        print(json.dumps({'ok': True, 'profile': profile_dict, 'warnings': res.get('warnings', []), 'extracted_chars': res.get('extracted_chars', extracted_chars)}, ensure_ascii=False))",
    "    elif isinstance(res, tuple) and len(res) == 2:",
    "        profile, warnings = res",
    "        profile_dict = profile.model_dump() if hasattr(profile, 'model_dump') else profile",
    "        print(json.dumps({'ok': True, 'profile': profile_dict, 'warnings': warnings or [], 'extracted_chars': extracted_chars}, ensure_ascii=False))",
    "    else:",
    "        profile_dict = res.model_dump() if hasattr(res, 'model_dump') else res",
    "        print(json.dumps({'ok': True, 'profile': profile_dict, 'warnings': [], 'extracted_chars': extracted_chars}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'warnings': [], 'extracted_chars': 0, 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

function doctorScript() {
  return [
    "import json",
    "from src.doctor import run_doctor",
    "try:",
    "    res = run_doctor()",
    "    data = res.to_dict() if hasattr(res, 'to_dict') else (res.model_dump() if hasattr(res, 'model_dump') else res)",
    "    if isinstance(data, dict):",
    "        if 'ok' not in data:",
    "            data['ok'] = True",
    "        print(json.dumps(data, ensure_ascii=False))",
    "    else:",
    "        print(json.dumps({'ok': False, 'checks': [], 'summary': 'Respuesta inválida de doctor.'}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'checks': [], 'summary': str(exc), 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

function listJobSourcesScript() {
  return [
    "import json",
    "from src.job_sources import curated_boards_as_dicts, list_job_sources",
    "try:",
    "    sources = [item.model_dump(mode='json') for item in list_job_sources()]",
    "    print(json.dumps({'ok': True, 'sources': sources, 'curated_boards': curated_boards_as_dicts()}, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'sources': [], 'curated_boards': [], 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

function searchJobsScript() {
  return [
    "import json, sys",
    "from pathlib import Path",
    "from src.job_sources import JobSearchQuery, search_jobs",
    "try:",
    "    payload = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))",
    "    if not isinstance(payload, dict):",
    "        raise ValueError('El payload de búsqueda debe ser un objeto JSON.')",
    "    ats_boards = payload.get('atsBoards') if payload.get('atsBoards') is not None else payload.get('ats_boards')",
    "    force_refresh = payload.get('forceRefresh') if payload.get('forceRefresh') is not None else payload.get('force_refresh')",
    "    query_kwargs = {}",
    "    if payload.get('keywords') is not None:",
    "        query_kwargs['keywords'] = str(payload.get('keywords'))",
    "    if payload.get('region') is not None:",
    "        query_kwargs['region'] = str(payload.get('region'))",
    "    if payload.get('modality') is not None:",
    "        query_kwargs['modality'] = str(payload.get('modality'))",
    "    if payload.get('sources') is not None:",
    "        query_kwargs['sources'] = list(payload.get('sources'))",
    "    if ats_boards is not None:",
    "        query_kwargs['ats_boards'] = list(ats_boards)",
    "    if payload.get('limit') is not None:",
    "        query_kwargs['limit'] = int(payload.get('limit'))",
    "    if force_refresh is not None:",
    "        query_kwargs['force_refresh'] = bool(force_refresh)",
    "    query = JobSearchQuery(**query_kwargs)",
    "    result = search_jobs(query).model_dump(mode='json')",
    "    print(json.dumps(result, ensure_ascii=False))",
    "except Exception as exc:",
    "    print(json.dumps({'ok': False, 'jobs': [], 'total': 0, 'statuses': [], 'error': str(exc)}, ensure_ascii=False))",
  ].join("\n");
}

async function readProfiles() {
  const response = await runPython(listProfilesScript());
  if (!response.ok) {
    return { ok: false, profiles: [], error: response.error };
  }
  try {
    const profiles = JSON.parse(response.stdout);
    return { ok: true, profiles: Array.isArray(profiles) ? profiles : [] };
  } catch {
    return {
      ok: false,
      profiles: [],
      error: "No se pudo leer la lista de perfiles.",
    };
  }
}

function optionalString(value, maxLength) {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed ? trimmed.slice(0, maxLength) : null;
}

function createWindow() {
  const window = new BrowserWindow({
    width: 1440,
    height: 900,
    minWidth: 360,
    minHeight: 600,
    backgroundColor: "#f3efe5",
    show: false,
    title: "buildfy",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  window.once("ready-to-show", () => window.show());

  const distFile = path.join(APP_DIR, "dist", "index.html");
  if (process.env.CV_AGENT_DEV === "1" || !fs.existsSync(distFile)) {
    window.loadURL(DEV_URL);
  } else {
    window.loadFile(distFile);
  }

  window.webContents.setWindowOpenHandler(({ url }) => {
    if (typeof url === "string" && /^https?:\/\//i.test(url)) {
      shell.openExternal(url);
    }
    return { action: "deny" };
  });
  window.webContents.on("will-navigate", (event, url) => {
    const allowed =
      process.env.CV_AGENT_DEV === "1"
        ? url.startsWith(DEV_URL)
        : url.startsWith("file://");
    if (!allowed) event.preventDefault();
  });

  window.on("closed", () => {
    mainWindow = null;
  });

  return window;
}

ipcMain.handle("cv:get-config", async () => {
  const response = await runPython(readConfigScript());
  if (!response.ok) {
    return { ok: false, error: response.error, available: [], models: {} };
  }
  try {
    const data = JSON.parse(response.stdout);
    const available = data.available ?? [];
    const models = data.models ?? {};
    if (!available.length) {
      return {
        ok: false,
        error:
          "No hay ninguna API key configurada. Definí GEMINI_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY, DEEPSEEK_API_KEY u OPENROUTER_API_KEY.",
        available,
        models,
      };
    }
    return {
      ok: true,
      provider: data.provider,
      model: data.model,
      available,
      models,
    };
  } catch {
    return {
      ok: false,
      error: "No se pudo leer la configuración del modelo.",
      available: [],
      models: {},
    };
  }
});

ipcMain.handle("cv:list-profiles", async () => {
  const listing = await readProfiles();
  return listing;
});

ipcMain.handle("cv:get-profile", async (_event, profileId) => {
  const cleaned = optionalString(profileId, 400) || "";
  const response = await runPython(getProfileScript(), 20000, [cleaned]);
  if (!response.ok) {
    return { ok: false, error: response.error || "No se pudo leer el perfil." };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return { ok: false, error: "No se pudo interpretar el perfil." };
  }
});

ipcMain.handle("cv:validate-profile", async (_event, profile) => {
  const response = await runPythonWithJsonFile(
    validateProfileScript(),
    profile ?? {},
    20000,
  );
  if (!response.ok) {
    return {
      ok: false,
      errors: [{ field: "", message: response.error || "Error al validar." }],
    };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return {
      ok: false,
      errors: [{ field: "", message: "No se pudo interpretar la validación." }],
    };
  }
});

ipcMain.handle("cv:save-profile", async (_event, payload) => {
  const response = await runPythonWithJsonFile(
    saveProfileScript(),
    payload ?? {},
    20000,
  );
  if (!response.ok) {
    return { ok: false, error: response.error || "No se pudo guardar el perfil." };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return { ok: false, error: "No se pudo interpretar la respuesta al guardar." };
  }
});

ipcMain.handle("cv:import-profile-draft", async (_event, payload) => {
  const response = await runPythonWithJsonFile(
    importProfileDraftScript(),
    payload ?? {},
    120000,
  );
  if (!response.ok) {
    return {
      ok: false,
      warnings: [],
      extracted_chars: 0,
      error: response.error || "No se pudo importar el borrador de CV.",
    };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return {
      ok: false,
      warnings: [],
      extracted_chars: 0,
      error: "No se pudo interpretar el borrador importado.",
    };
  }
});

ipcMain.handle("cv:doctor", async () => {
  const response = await runPython(doctorScript(), 20000);
  if (!response.ok) {
    return {
      ok: false,
      checks: [],
      summary: response.error || "No se pudo ejecutar el diagnóstico.",
      error: response.error,
    };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return {
      ok: false,
      checks: [],
      summary: "No se pudo interpretar el diagnóstico.",
      error: "No se pudo interpretar el diagnóstico.",
    };
  }
});

ipcMain.handle("cv:list-schemas", async () => {
  const response = await runPython(listSchemasScript());
  if (!response.ok) {
    return { ok: false, schemas: [], error: response.error };
  }
  try {
    const schemas = JSON.parse(response.stdout);
    return { ok: true, schemas: Array.isArray(schemas) ? schemas : [] };
  } catch {
    return {
      ok: false,
      schemas: [],
      error: "No se pudo leer la lista de esquemas.",
    };
  }
});

ipcMain.handle("cv:list-job-sources", async () => {
  const response = await runPython(listJobSourcesScript(), 20000);
  if (!response.ok) {
    return {
      ok: false,
      sources: [],
      curated_boards: [],
      error: response.error || "No se pudieron cargar las fuentes de ofertas.",
    };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return {
      ok: false,
      sources: [],
      curated_boards: [],
      error: "No se pudo interpretar el catálogo de fuentes.",
    };
  }
});

ipcMain.handle("cv:search-jobs", async (_event, payload) => {
  const response = await runPythonWithJsonFile(
    searchJobsScript(),
    payload ?? {},
    45000,
  );
  if (!response.ok) {
    return {
      ok: false,
      jobs: [],
      total: 0,
      statuses: [],
      error: response.error || "No se pudieron buscar ofertas.",
    };
  }
  try {
    return JSON.parse(response.stdout);
  } catch {
    return {
      ok: false,
      jobs: [],
      total: 0,
      statuses: [],
      error: "No se pudo interpretar la respuesta de búsqueda.",
    };
  }
});

ipcMain.handle("cv:import-profile", async () => {
  const picked = await dialog.showOpenDialog(mainWindow, {
    title: "Importar perfil",
    filters: [{ name: "Perfil JSON", extensions: ["json"] }],
    properties: ["openFile"],
  });
  if (picked.canceled || !picked.filePaths[0]) {
    return { ok: false, canceled: true };
  }

  const response = await runPython(importProfileScript(), 20000, [
    picked.filePaths[0],
  ]);
  if (!response.ok) {
    return { ok: false, error: response.error || "No se pudo importar el perfil." };
  }
  try {
    const data = JSON.parse(response.stdout);
    if (!data.ok) {
      return { ok: false, error: data.error || "El perfil no es válido." };
    }
    return { ok: true, profile: data.profile };
  } catch {
    return { ok: false, error: "No se pudo leer la respuesta al importar." };
  }
});

ipcMain.handle("cv:list-samples", async () => {
  const response = await runPython(listSamplesScript());
  if (!response.ok) {
    return { ok: false, samples: [], error: response.error };
  }
  try {
    const samples = JSON.parse(response.stdout);
    return { ok: true, samples: Array.isArray(samples) ? samples : [] };
  } catch {
    return {
      ok: false,
      samples: [],
      error: "No se pudo leer la lista de ejemplos.",
    };
  }
});

ipcMain.handle("cv:load-sample", async (_event, sampleId) => {
  const cleaned = optionalString(sampleId, 120) || "";
  const response = await runPython(loadSampleScript(), 10000, [cleaned]);
  if (response.ok && response.stdout) {
    return response.stdout;
  }
  if (!cleaned) {
    try {
      return fs.readFileSync(
        path.join(PROJECT_ROOT, "jobs", "ejemplo.txt"),
        "utf8",
      );
    } catch {
      return "";
    }
  }
  return "";
});

async function validateJobAndProfile(payload) {
  const jobText =
    typeof payload?.jobText === "string" ? payload.jobText.trim() : "";
  if (jobText.length < 80) {
    return {
      ok: false,
      error:
        "Pegá una descripción de puesto más completa (mínimo 80 caracteres).",
    };
  }
  if (jobText.length > 100_000) {
    return {
      ok: false,
      error: "La descripción es demasiado larga (máximo 100.000 caracteres).",
    };
  }

  const profile = optionalString(payload?.profile, 400);
  if (profile) {
    const listing = await readProfiles();
    if (!listing.ok) {
      return {
        ok: false,
        error: listing.error || "No se pudo validar el perfil elegido.",
      };
    }
    if (!listing.profiles.some((item) => item.id === profile)) {
      return { ok: false, error: "El perfil elegido ya no está disponible." };
    }
  }

  return { ok: true, jobText, profile };
}

function spawnPythonCli(args, tempFiles, onDone) {
  cancelRequested = false;

  return new Promise((resolve) => {
    let settled = false;

    const cleanup = () => {
      for (const file of tempFiles) {
        try {
          fs.rmSync(file, { force: true });
        } catch {
          /* noop */
        }
      }
    };

    const finish = (value) => {
      if (settled) return;
      settled = true;
      currentChild = null;
      cancelRequested = false;
      cleanup();
      resolve(value);
    };

    let child;
    try {
      child = spawn(pythonExecutable(), args, {
        cwd: PROJECT_ROOT,
        env: PYTHON_ENV,
        windowsHide: true,
      });
    } catch (error) {
      finish({
        ok: false,
        error: `No se pudo ejecutar Python: ${error.message}`,
      });
      return;
    }

    currentChild = child;
    const stderrLines = [];
    const stdoutLines = [];

    const lineReader = readline.createInterface({ input: child.stderr });
    lineReader.on("line", (line) => {
      if (line.startsWith("@@PROGRESS ")) {
        try {
          const progress = JSON.parse(line.slice(11));
          mainWindow?.webContents.send("cv:progress", progress);
        } catch {
          /* ignore malformed progress */
        }
      } else {
        stderrLines.push(line);
      }
    });

    child.stdout.on("data", (chunk) => {
      stdoutLines.push(chunk.toString("utf8"));
    });

    child.on("error", (error) => {
      finish({
        ok: false,
        error: `No se pudo ejecutar Python: ${error.message}. Revisá el entorno virtual.`,
      });
    });

    child.on("close", (code) => {
      lineReader.close();
      const stdout = stdoutLines.join("");
      const stderr = stderrLines.join("\n").trim();

      if (cancelRequested) {
        finish({ ok: false, canceled: true, code, stdout, stderr });
        return;
      }

      onDone({ code, stdout, stderr, finish });
    });
  });
}

ipcMain.handle("cv:analyze", async (_event, payload) => {
  if (currentChild) {
    return { ok: false, error: "Ya hay una operación en curso." };
  }

  const validated = await validateJobAndProfile(payload);
  if (!validated.ok) {
    return { ok: false, error: validated.error };
  }

  const provider = optionalString(payload?.provider, 32);
  const model = optionalString(payload?.model, 120);
  const { jobText, profile } = validated;

  const stamp = new Date()
    .toISOString()
    .replace(/[-:]/g, "")
    .replace(/\..+/, "");

  const jobPath = path.join(os.tmpdir(), `cv-atelier-analyze-job-${stamp}.txt`);
  const resultPath = path.join(
    os.tmpdir(),
    `cv-atelier-analyze-result-${stamp}.json`,
  );
  fs.writeFileSync(jobPath, jobText, "utf8");

  const args = [
    "-m",
    "src.main",
    "--analyze-only",
    "--job",
    jobPath,
    "--progress",
    "--result-json",
    resultPath,
  ];
  if (profile) args.push("--profile", profile);
  if (provider) args.push("--provider", provider);
  if (model) args.push("--model", model);

  return spawnPythonCli(
    args,
    [jobPath, resultPath],
    ({ code, stdout, stderr, finish }) => {
      let analysis = null;
      try {
        analysis = JSON.parse(fs.readFileSync(resultPath, "utf8"));
      } catch {
        analysis = null;
      }

      if (code !== 0 || !analysis) {
        finish({
          ok: false,
          code,
          error:
            stderr ||
            stdout.trim() ||
            "No se pudo completar el análisis de compatibilidad.",
        });
        return;
      }

      finish({
        ok: true,
        code,
        analysis,
        stdout,
        stderr,
      });
    },
  );
});

function parseRenderOptions(payload) {
  const schema = optionalString(payload?.schema, 32);
  const sections = Array.isArray(payload?.sections)
    ? payload.sections
        .filter((item) => typeof item === "string")
        .map((item) => item.trim().toLowerCase())
        .filter((item) => /^[a-z_]+$/.test(item))
    : [];
  const includeTechLinks =
    typeof payload?.includeTechLinks === "boolean"
      ? payload.includeTechLinks
      : null;
  return { schema, sections, includeTechLinks };
}

function removeFilesQuietly(files) {
  for (const file of files) {
    if (!file) continue;
    try {
      fs.rmSync(file, { force: true });
    } catch {
      /* noop */
    }
  }
}

ipcMain.handle("cv:generate", async (_event, payload) => {
  if (currentChild) {
    return { ok: false, error: "Ya hay una generación en curso." };
  }

  const validated = await validateJobAndProfile(payload);
  if (!validated.ok) {
    return { ok: false, error: validated.error };
  }

  const provider = optionalString(payload?.provider, 32);
  const model = optionalString(payload?.model, 120);
  const { jobText, profile } = validated;
  const company = optionalString(payload?.company, 160);
  const companyUrl = optionalString(payload?.companyUrl, 500);
  const lang = optionalString(payload?.lang, 2);
  const { schema, sections, includeTechLinks } = parseRenderOptions(payload);
  const useJudge =
    typeof payload?.useJudge === "boolean" ? payload.useJudge : true;
  const autoRepair =
    typeof payload?.autoRepair === "boolean" ? payload.autoRepair : true;

  const stamp = new Date()
    .toISOString()
    .replace(/[-:]/g, "")
    .replace(/\..+/, "");

  cleanupPendingPreview();
  savedPdfPath = null;

  const pdfPath = path.join(os.tmpdir(), `cv-atelier-preview-${stamp}.pdf`);
  const sidecarJsonPath = pdfPath.replace(/\.pdf$/i, ".json");
  const jobPath = path.join(os.tmpdir(), `cv-atelier-job-${stamp}.txt`);
  const resultPath = path.join(os.tmpdir(), `cv-atelier-result-${stamp}.json`);
  fs.writeFileSync(jobPath, jobText, "utf8");

  const args = [
    "-m",
    "src.main",
    "--job",
    jobPath,
    "--out",
    pdfPath,
    "--keep-json",
    "--progress",
    "--result-json",
    resultPath,
  ];
  if (profile) args.push("--profile", profile);
  if (provider) args.push("--provider", provider);
  if (model) args.push("--model", model);
  if (company) args.push("--company", company);
  if (companyUrl) args.push("--company-url", companyUrl);
  if (lang === "es" || lang === "en") args.push("--lang", lang);
  if (schema === "it" || schema === "general") args.push("--schema", schema);
  if (sections.length > 0) args.push("--sections", sections.join(","));
  if (includeTechLinks === true) args.push("--tech-links");
  if (includeTechLinks === false) args.push("--no-tech-links");
  args.push(useJudge ? "--judge" : "--no-judge");
  args.push(autoRepair ? "--auto-repair" : "--no-auto-repair");

  const outcome = await spawnPythonCli(
    args,
    [jobPath, resultPath],
    ({ code, stdout, stderr, finish }) => {
      if (code === 2 || !fs.existsSync(pdfPath)) {
        removeFilesQuietly([pdfPath, sidecarJsonPath]);
        finish({
          ok: false,
          code,
          error:
            stderr ||
            stdout.trim() ||
            "La generación falló antes de producir un PDF.",
        });
        return;
      }

      let result = null;
      try {
        result = JSON.parse(fs.readFileSync(resultPath, "utf8"));
      } catch {
        result = null;
      }

      let pdfBase64;
      try {
        pdfBase64 = fs.readFileSync(pdfPath).toString("base64");
      } catch (error) {
        removeFilesQuietly([pdfPath, sidecarJsonPath]);
        finish({
          ok: false,
          code,
          error: `El PDF se generó pero no se pudo leer: ${error.message}`,
        });
        return;
      }

      pendingPdfPath = pdfPath;
      pendingJsonPath = fs.existsSync(sidecarJsonPath) ? sidecarJsonPath : null;
      finish({
        ok: true,
        code,
        pdfBase64,
        fileName: `cv-${stamp}.pdf`,
        result,
        stdout,
        stderr,
      });
    },
  );

  if (outcome?.canceled) {
    removeFilesQuietly([pdfPath, sidecarJsonPath]);
    return { ok: false, canceled: true };
  }
  return outcome;
});

ipcMain.handle("cv:rerender", async (_event, payload) => {
  if (currentChild) {
    return { ok: false, error: "Ya hay una operación en curso." };
  }

  const cvData = payload?.cv;
  if (
    typeof cvData !== "object" ||
    cvData === null ||
    Array.isArray(cvData)
  ) {
    return { ok: false, error: "El contenido del CV editado no es válido." };
  }

  let serializedCv;
  try {
    serializedCv = JSON.stringify(cvData);
  } catch {
    return { ok: false, error: "No se pudo serializar el CV editado." };
  }
  if (serializedCv.length > 500_000) {
    return {
      ok: false,
      error: "El contenido del CV editado supera el límite permitido.",
    };
  }

  const validated = await validateJobAndProfile(payload);
  if (!validated.ok) {
    return { ok: false, error: validated.error };
  }

  const { jobText, profile } = validated;
  const { schema, sections, includeTechLinks } = parseRenderOptions(payload);

  const stamp = new Date()
    .toISOString()
    .replace(/[-:]/g, "")
    .replace(/\..+/, "");
  const uuid8 = crypto.randomUUID().slice(0, 8);

  const cvPath = path.join(
    os.tmpdir(),
    `cv-atelier-cv-${stamp}-${crypto.randomUUID()}.json`,
  );
  const jobPath = path.join(
    os.tmpdir(),
    `cv-atelier-job-${stamp}-${crypto.randomUUID()}.txt`,
  );
  const resultPath = path.join(
    os.tmpdir(),
    `cv-atelier-result-${stamp}-${crypto.randomUUID()}.json`,
  );
  const pdfPath = path.join(
    os.tmpdir(),
    `cv-atelier-preview-${stamp}-${uuid8}.pdf`,
  );
  const sidecarJsonPath = pdfPath.replace(/\.pdf$/i, ".json");

  const tempFilesToDelete = [cvPath, jobPath, resultPath];
  let companyPath = null;
  let baseResultPath = null;

  try {
    fs.writeFileSync(cvPath, serializedCv, "utf8");
    fs.writeFileSync(jobPath, jobText, "utf8");

    if (
      payload?.company &&
      typeof payload.company === "object" &&
      !Array.isArray(payload.company)
    ) {
      companyPath = path.join(
        os.tmpdir(),
        `cv-atelier-company-${stamp}-${crypto.randomUUID()}.json`,
      );
      fs.writeFileSync(companyPath, JSON.stringify(payload.company), "utf8");
      tempFilesToDelete.push(companyPath);
    }

    if (
      payload?.baseResult &&
      typeof payload.baseResult === "object" &&
      !Array.isArray(payload.baseResult)
    ) {
      baseResultPath = path.join(
        os.tmpdir(),
        `cv-atelier-base-result-${stamp}-${crypto.randomUUID()}.json`,
      );
      fs.writeFileSync(
        baseResultPath,
        JSON.stringify(payload.baseResult),
        "utf8",
      );
      tempFilesToDelete.push(baseResultPath);
    }
  } catch (error) {
    removeFilesQuietly(tempFilesToDelete);
    return {
      ok: false,
      error: `No se pudieron preparar los archivos temporales: ${error.message}`,
    };
  }

  const args = [
    "-m",
    "src.main",
    "rerender",
    "--cv",
    cvPath,
    "--job",
    jobPath,
    "--out",
    pdfPath,
    "--keep-json",
    "--progress",
    "--result-json",
    resultPath,
  ];
  if (profile) args.push("--profile", profile);
  if (schema === "it" || schema === "general") args.push("--schema", schema);
  if (sections.length > 0) args.push("--sections", sections.join(","));
  if (includeTechLinks === true) args.push("--tech-links");
  if (includeTechLinks === false) args.push("--no-tech-links");
  if (companyPath) args.push("--company-json", companyPath);
  if (baseResultPath) args.push("--base-result", baseResultPath);

  const outcome = await spawnPythonCli(
    args,
    tempFilesToDelete,
    ({ code, stdout, stderr, finish }) => {
      if (code === 2 || !fs.existsSync(pdfPath)) {
        removeFilesQuietly([pdfPath, sidecarJsonPath]);
        finish({
          ok: false,
          code,
          error:
            stderr ||
            stdout.trim() ||
            "No se pudo recompilar el CV editado.",
        });
        return;
      }

      let result = null;
      try {
        result = JSON.parse(fs.readFileSync(resultPath, "utf8"));
      } catch {
        result = null;
      }

      let pdfBase64;
      try {
        pdfBase64 = fs.readFileSync(pdfPath).toString("base64");
      } catch (error) {
        removeFilesQuietly([pdfPath, sidecarJsonPath]);
        finish({
          ok: false,
          code,
          error: `El PDF recompilado no se pudo leer: ${error.message}`,
        });
        return;
      }

      cleanupPendingPreview();
      pendingPdfPath = pdfPath;
      pendingJsonPath = fs.existsSync(sidecarJsonPath) ? sidecarJsonPath : null;
      savedPdfPath = null;

      finish({
        ok: true,
        code,
        pdfBase64,
        fileName: `cv-${stamp}.pdf`,
        result,
        stdout,
        stderr,
      });
    },
  );

  if (outcome?.canceled) {
    removeFilesQuietly([pdfPath, sidecarJsonPath]);
    return { ok: false, canceled: true };
  }
  return outcome;
});

ipcMain.handle("cv:cancel", async () => {
  if (!currentChild) return { ok: false };
  cancelRequested = true;
  currentChild.kill();
  return { ok: true };
});

ipcMain.handle("cv:save-pdf", async (_event, options) => {
  const sourcePath = activePdfPath();
  if (!sourcePath) {
    return { ok: false, error: "Todavía no hay un PDF generado." };
  }
  const safeName = sanitizePdfFilename(options?.fileName || "cv.pdf");
  if (!safeName) {
    return { ok: false, error: "Ingresá un nombre válido para el archivo PDF." };
  }
  const overwrite = Boolean(options?.overwrite);
  const targetDir = resolveOutputDir();
  const targetPath = path.join(targetDir, safeName);

  if (fs.existsSync(targetPath) && !overwrite) {
    return {
      ok: false,
      exists: true,
      fileName: safeName,
      path: targetPath,
    };
  }

  try {
    fs.mkdirSync(targetDir, { recursive: true });
    if (path.resolve(sourcePath) !== path.resolve(targetPath)) {
      fs.copyFileSync(sourcePath, targetPath);
    }
    savedPdfPath = targetPath;
    cleanupPendingPreview();
    return { ok: true, fileName: safeName, path: targetPath };
  } catch (error) {
    return {
      ok: false,
      error: `No se pudo guardar el PDF: ${error.message}`,
    };
  }
});

ipcMain.handle("cv:discard-pdf", async () => {
  cleanupPendingPreview();
  return { ok: true };
});

ipcMain.handle("cv:open-pdf", async () => {
  const target = activePdfPath();
  if (!target) {
    return { ok: false, error: "Todavía no hay un PDF generado." };
  }
  const error = await shell.openPath(target);
  return error ? { ok: false, error } : { ok: true };
});

ipcMain.handle("cv:reveal-pdf", async () => {
  const target = activePdfPath();
  if (!target) {
    return { ok: false, error: "Todavía no hay un PDF generado." };
  }
  shell.showItemInFolder(target);
  return { ok: true };
});

app.whenReady().then(() => {
  Menu.setApplicationMenu(null);
  mainWindow = createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      mainWindow = createWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (currentChild) currentChild.kill();
  cleanupPendingPreview();
});
