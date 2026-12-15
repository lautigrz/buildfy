const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require("electron");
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

  window.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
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
        try {
          fs.rmSync(pdfPath, { force: true });
          fs.rmSync(sidecarJsonPath, { force: true });
        } catch {
          /* noop */
        }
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
        try {
          fs.rmSync(pdfPath, { force: true });
          fs.rmSync(sidecarJsonPath, { force: true });
        } catch {
          /* noop */
        }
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
    try {
      fs.rmSync(pdfPath, { force: true });
      fs.rmSync(sidecarJsonPath, { force: true });
    } catch {
      /* noop */
    }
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
