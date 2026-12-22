import type {
  AnalyzeResponse,
  ConfigResponse,
  CvAgentApi,
  DoctorReport,
  ExtensionConfigResponse,
  ExtensionHandoffResponse,
  GenerateResponse,
  ImportDraftPayload,
  ImportDraftResponse,
  ImportProfileResponse,
  JobSearchPayload,
  JobSearchResponse,
  JobSourcesResponse,
  ProfileData,
  ProfileDetailResponse,
  ProfilesResponse,
  ProgressEvent,
  RerenderPayload,
  SamplesResponse,
  SavePdfOptions,
  SavePdfResponse,
  SaveProfilePayload,
  SaveProfileResponse,
  SchemasResponse,
  TemplatesResponse,
  ValidateProfileResponse,
} from "@/types/cv-agent";

const progressListeners = new Set<(event: ProgressEvent) => void>();
let activeController: AbortController | null = null;
let lastPdfBase64: string | null = null;
let lastFileName = "cv.pdf";

function emitProgress(event: ProgressEvent) {
  for (const listener of progressListeners) {
    listener(event);
  }
}

function parseSseChunk(
  chunk: string,
  onEvent: (eventName: string, data: string) => void,
) {
  const blocks = chunk.split("\n\n");
  const remainder = blocks.pop() ?? "";
  for (const block of blocks) {
    if (!block.trim()) continue;
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length > 0) {
      onEvent(eventName, dataLines.join("\n"));
    }
  }
  return remainder;
}

async function postSseAction<TResult extends { ok: boolean; canceled?: boolean; error?: string }>(
  url: string,
  payload: unknown,
  fallbackError: string,
): Promise<TResult> {
  activeController?.abort();
  const controller = new AbortController();
  activeController = controller;

  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!res.ok || !res.body) {
      const errPayload = (await res.json().catch(() => null)) as
        | { error?: string }
        | null;
      return {
        ok: false,
        error: errPayload?.error ?? `Error HTTP ${res.status}`,
      } as TResult;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalResult: TResult | undefined;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSseChunk(buffer, (eventName, data) => {
        const parsed = JSON.parse(data) as unknown;
        if (eventName === "progress") {
          emitProgress(parsed as ProgressEvent);
        } else if (eventName === "result") {
          finalResult = parsed as TResult;
        }
      });
    }

    return (
      finalResult ??
      ({
        ok: false,
        error: "La respuesta del servidor finalizó sin resultado.",
      } as TResult)
    );
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      return { ok: false, canceled: true } as TResult;
    }
    return {
      ok: false,
      error: error instanceof Error ? error.message : fallbackError,
    } as TResult;
  } finally {
    if (activeController === controller) {
      activeController = null;
    }
  }
}

export const browserCvAgentApi: CvAgentApi = {
  async getConfig(): Promise<ConfigResponse> {
    const res = await fetch("/api/config");
    return (await res.json()) as ConfigResponse;
  },

  async getExtensionConfig(): Promise<ExtensionConfigResponse> {
    try {
      const res = await fetch("/api/extension/config");
      const data = (await res.json()) as ExtensionConfigResponse;
      if (!res.ok) {
        return {
          ok: false,
          error: data.error ?? `Error HTTP ${res.status}`,
        };
      }
      return data;
    } catch (error) {
      return {
        ok: false,
        error:
          error instanceof Error
            ? error.message
            : "No se pudo leer la configuración de la extensión.",
      };
    }
  },

  async setActiveProfile(
    profileId: string,
  ): Promise<{ ok: boolean; active_profile?: string; error?: string }> {
    try {
      const res = await fetch("/api/extension/active-profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ profile: profileId }),
      });
      const data = (await res.json()) as {
        ok: boolean;
        active_profile?: string;
        error?: string;
      };
      if (!res.ok) {
        return {
          ok: false,
          error: data.error ?? `Error HTTP ${res.status}`,
        };
      }
      return data;
    } catch (error) {
      return {
        ok: false,
        error:
          error instanceof Error
            ? error.message
            : "No se pudo sincronizar el perfil activo.",
      };
    }
  },

  async getExtensionHandoff(
    handoffId?: string,
  ): Promise<ExtensionHandoffResponse> {
    try {
      const url = handoffId
        ? `/api/extension/handoff?id=${encodeURIComponent(handoffId)}&consume=1`
        : "/api/extension/handoff?latest=1&consume=1";
      const res = await fetch(url);
      const data = (await res.json()) as ExtensionHandoffResponse;
      if (!res.ok) {
        return {
          ok: false,
          handoff: null,
          error: data.error ?? `Error HTTP ${res.status}`,
        };
      }
      return data;
    } catch (error) {
      return {
        ok: false,
        handoff: null,
        error:
          error instanceof Error
            ? error.message
            : "No se pudo consultar el handoff de la extensión.",
      };
    }
  },

  async listProfiles(): Promise<ProfilesResponse> {
    const res = await fetch("/api/profiles");
    return (await res.json()) as ProfilesResponse;
  },

  async getProfile(id: string): Promise<ProfileDetailResponse> {
    const res = await fetch(
      `/api/profiles/detail?id=${encodeURIComponent(id)}`,
    );
    return (await res.json()) as ProfileDetailResponse;
  },

  async validateProfile(
    profile: ProfileData,
  ): Promise<ValidateProfileResponse> {
    const res = await fetch("/api/profiles/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile }),
    });
    return (await res.json()) as ValidateProfileResponse;
  },

  async saveProfile(
    payload: SaveProfilePayload,
  ): Promise<SaveProfileResponse> {
    const res = await fetch("/api/profiles/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return (await res.json()) as SaveProfileResponse;
  },

  async importProfileDraft(
    payload: ImportDraftPayload,
  ): Promise<ImportDraftResponse> {
    const res = await fetch("/api/profiles/import-draft", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return (await res.json()) as ImportDraftResponse;
  },

  async runDoctor(): Promise<DoctorReport> {
    const res = await fetch("/api/doctor");
    return (await res.json()) as DoctorReport;
  },

  async listSchemas(): Promise<SchemasResponse> {
    const res = await fetch("/api/schemas");
    return (await res.json()) as SchemasResponse;
  },

  async listTemplates(): Promise<TemplatesResponse> {
    const res = await fetch("/api/templates");
    return (await res.json()) as TemplatesResponse;
  },

  async listJobSources(): Promise<JobSourcesResponse> {
    try {
      const res = await fetch("/api/jobs/sources");
      const data = (await res.json()) as JobSourcesResponse;
      if (!res.ok) {
        return {
          ok: false,
          sources: [],
          curated_boards: [],
          error: data.error ?? `Error HTTP ${res.status}`,
        };
      }
      return data;
    } catch (error) {
      return {
        ok: false,
        sources: [],
        curated_boards: [],
        error:
          error instanceof Error
            ? error.message
            : "No se pudieron cargar las fuentes de ofertas.",
      };
    }
  },

  async searchJobs(payload: JobSearchPayload): Promise<JobSearchResponse> {
    try {
      const res = await fetch("/api/jobs/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload ?? {}),
      });
      const data = (await res.json()) as JobSearchResponse;
      if (!res.ok) {
        return {
          ok: false,
          jobs: [],
          total: 0,
          statuses: [],
          error: data.error ?? `Error HTTP ${res.status}`,
        };
      }
      return data;
    } catch (error) {
      return {
        ok: false,
        jobs: [],
        total: 0,
        statuses: [],
        error:
          error instanceof Error
            ? error.message
            : "No se pudieron buscar ofertas.",
      };
    }
  },

  async importProfile(): Promise<ImportProfileResponse> {
    return new Promise((resolve) => {
      const input = document.createElement("input");
      input.type = "file";
      input.accept = ".json,application/json";
      input.onchange = async () => {
        const file = input.files?.[0];
        if (!file) {
          resolve({ ok: false, canceled: true });
          return;
        }
        try {
          const content = await file.text();
          const res = await fetch("/api/profiles/import", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ filename: file.name, content }),
          });
          resolve((await res.json()) as ImportProfileResponse);
        } catch (error) {
          resolve({
            ok: false,
            error:
              error instanceof Error
                ? error.message
                : "No se pudo importar el perfil.",
          });
        }
      };
      input.oncancel = () => resolve({ ok: false, canceled: true });
      input.click();
    });
  },

  async analyze(payload): Promise<AnalyzeResponse> {
    return postSseAction<AnalyzeResponse>(
      "/api/analyze",
      payload,
      "Error al analizar la compatibilidad.",
    );
  },

  async generate(payload): Promise<GenerateResponse> {
    const resolved = await postSseAction<GenerateResponse>(
      "/api/generate",
      payload,
      "Error al generar el CV.",
    );
    if (resolved.ok && resolved.pdfBase64) {
      lastPdfBase64 = resolved.pdfBase64;
      lastFileName = resolved.fileName ?? "cv.pdf";
    }
    return resolved;
  },

  async rerender(payload: RerenderPayload): Promise<GenerateResponse> {
    const resolved = await postSseAction<GenerateResponse>(
      "/api/rerender",
      payload,
      "Error al recompilar el CV.",
    );
    if (resolved.ok && resolved.pdfBase64) {
      lastPdfBase64 = resolved.pdfBase64;
      lastFileName = resolved.fileName ?? "cv.pdf";
    }
    return resolved;
  },

  async cancel(): Promise<{ ok: boolean }> {
    activeController?.abort();
    activeController = null;
    return { ok: true };
  },

  async listSamples(): Promise<SamplesResponse> {
    const res = await fetch("/api/samples");
    return (await res.json()) as SamplesResponse;
  },

  async loadSample(sampleId?: string): Promise<string> {
    const url = sampleId
      ? `/api/sample?id=${encodeURIComponent(sampleId)}`
      : "/api/sample";
    const res = await fetch(url);
    const data = (await res.json()) as { text?: string };
    return data.text ?? "";
  },

  async savePdf(options: SavePdfOptions): Promise<SavePdfResponse> {
    if (!lastPdfBase64) {
      return { ok: false, error: "Todavía no hay un PDF generado." };
    }
    try {
      const res = await fetch("/api/pdf/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fileName: options.fileName || lastFileName,
          overwrite: Boolean(options.overwrite),
        }),
      });
      return (await res.json()) as SavePdfResponse;
    } catch (error) {
      return {
        ok: false,
        error:
          error instanceof Error ? error.message : "No se pudo guardar el PDF.",
      };
    }
  },

  async discardPdf() {
    try {
      await fetch("/api/pdf/discard", { method: "POST" });
      return { ok: true };
    } catch {
      return { ok: false };
    }
  },

  async openPdf() {
    window.open("/api/pdf/latest", "_blank", "noopener,noreferrer");
    return { ok: true };
  },

  async revealPdf() {
    window.open("/api/pdf/latest", "_blank", "noopener,noreferrer");
    return { ok: true };
  },

  onProgress(callback: (event: ProgressEvent) => void) {
    progressListeners.add(callback);
    return () => {
      progressListeners.delete(callback);
    };
  },
};

export function getCvAgentApi(): CvAgentApi {
  return browserCvAgentApi;
}
