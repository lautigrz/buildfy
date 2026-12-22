import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Info } from "lucide-react";
import { toast } from "sonner";

import { BriefPanel } from "@/components/brief-panel";
import { CvEditorPanel } from "@/components/cv-editor-panel";
import { JobExplorerView } from "@/components/job-explorer-view";
import { PreAnalysisPanel } from "@/components/pre-analysis-panel";
import {
  ProfileEditorModal,
  type ProfileEditorMode,
} from "@/components/profile-editor-modal";
import { ProofPanel } from "@/components/proof-panel";
import { ResultNotes } from "@/components/result-notes";
import { TemplateGalleryDialog } from "@/components/template-gallery-dialog";
import { TopBar, type AppView } from "@/components/top-bar";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Toaster } from "@/components/ui/sonner";
import { getCvAgentApi } from "@/lib/browser-api";
import {
  cloneCv,
  cvEquals,
  normalizeDraftForSubmit,
  validateCvDraft,
} from "@/lib/cv-draft";
import { TooltipProvider } from "@/components/ui/tooltip";
import { base64ToBytes, downloadPdf } from "@/lib/pdf";
import { cn } from "@/lib/utils";
import type {
  AtsJudgment,
  AuditReport,
  CompanyInfo,
  ConfigResponse,
  CvLanguageOption,
  CvResult,
  CvSchemaId,
  CvSchemaPreset,
  CvSectionKey,
  CvTemplateOption,
  ExtensionHandoffData,
  ExternalJobListing,
  JobAnalysis,
  MatchReport,
  PreAnalysisResult,
  ProfileSummary,
  ProgressEvent,
  SampleJob,
  SchemaSuggestion,
  StageRoutingConfig,
  StageRoutingPreset,
  TailoredCvData,
} from "@/types/cv-agent";
import type {
  RunMode,
  RunStage,
  RunStatus,
  StageHistory,
  StepStatus,
} from "@/types/run";

function applyProgressEvent(
  prev: StageHistory,
  event: ProgressEvent,
  now = Date.now(),
): StageHistory {
  const next: StageHistory = { ...prev };
  const target = event.stage;

  for (const key of Object.keys(next) as RunStage[]) {
    if (key === target) continue;
    const entry = next[key];
    if (entry && entry.status === "active") {
      const durationMs =
        entry.durationMs ??
        (entry.startedAt !== undefined
          ? Math.max(0, now - entry.startedAt)
          : undefined);
      next[key] = {
        ...entry,
        status: entry.cached ? "cached" : "completed",
        endedAt: now,
        durationMs,
      };
    }
  }

  if (target === "idle" || target === "done") {
    return next;
  }

  const existing = next[target];
  const startedAt = existing?.startedAt ?? now;
  const isCached = Boolean(
    event.cached ?? existing?.cached ?? event.status === "cached",
  );
  const isTerminal =
    event.status === "completed" ||
    event.status === "cached" ||
    event.status === "error" ||
    isCached;

  const resolvedStatus: StepStatus =
    event.status === "error"
      ? "error"
      : isCached
        ? "cached"
        : event.status === "completed"
          ? "completed"
          : (event.status ?? "active");

  next[target] = {
    status: resolvedStatus,
    startedAt,
    endedAt: isTerminal ? now : existing?.endedAt,
    durationMs:
      event.duration_ms ??
      existing?.durationMs ??
      (isTerminal ? Math.max(0, now - startedAt) : undefined),
    cached: isCached || undefined,
    message: event.message ?? existing?.message,
  };

  return next;
}

function finalizeStageHistory(
  prev: StageHistory,
  outcome: "success" | "error",
  activeStage: RunStage,
  now = Date.now(),
): StageHistory {
  const next: StageHistory = { ...prev };
  let hadActive = false;

  for (const key of Object.keys(next) as RunStage[]) {
    const entry = next[key];
    if (!entry || entry.status !== "active") continue;
    hadActive = true;
    next[key] = {
      ...entry,
      status:
        outcome === "error"
          ? "error"
          : entry.cached
            ? "cached"
            : "completed",
      endedAt: now,
      durationMs:
        entry.durationMs ??
        (entry.startedAt !== undefined
          ? Math.max(0, now - entry.startedAt)
          : undefined),
    };
  }

  const hasError = Object.values(next).some((entry) => entry?.status === "error");
  if (
    outcome === "error" &&
    !hadActive &&
    !hasError &&
    activeStage !== "idle" &&
    activeStage !== "done"
  ) {
    const existing = next[activeStage];
    const startedAt = existing?.startedAt ?? now;
    next[activeStage] = {
      ...existing,
      status: "error",
      startedAt,
      endedAt: now,
      durationMs: existing?.durationMs ?? Math.max(0, now - startedAt),
    };
  }

  return next;
}

const FALLBACK_SECTIONS: { key: CvSectionKey; label: string }[] = [
  { key: "summary", label: "Resumen / Perfil" },
  { key: "experience", label: "Experiencia" },
  { key: "projects", label: "Proyectos" },
  { key: "skills", label: "Habilidades" },
  { key: "education", label: "Educación" },
  { key: "certifications", label: "Certificaciones / Cursos" },
  { key: "languages", label: "Idiomas" },
  { key: "references", label: "Referencias" },
];

const FALLBACK_SCHEMAS: CvSchemaPreset[] = [
  {
    id: "it",
    name: "Tecnología / IT",
    description:
      "Enfocado en puestos técnicos: incluye proyectos, stack de habilidades técnicas, certificaciones y links a GitHub/Portfolio.",
    default_sections: [
      "summary",
      "experience",
      "projects",
      "skills",
      "education",
      "certifications",
      "languages",
    ],
    include_tech_links: true,
    include_availability: false,
    labels: { es: {}, en: {} },
    available_sections: FALLBACK_SECTIONS,
  },
  {
    id: "general",
    name: "General / Primer empleo",
    description:
      "Para puestos fuera de IT (comercio, atención al cliente, administración, oficios o primer empleo): omite proyectos y links técnicos por defecto.",
    default_sections: [
      "summary",
      "experience",
      "skills",
      "education",
      "certifications",
      "languages",
      "references",
    ],
    include_tech_links: false,
    include_availability: true,
    labels: { es: {}, en: {} },
    available_sections: FALLBACK_SECTIONS,
  },
];

const FALLBACK_TEMPLATES: CvTemplateOption[] = [
  {
    id: "silver-dev-cv",
    name: "Silver Dev (Clásica)",
    package: "@preview/silver-dev-cv:1.0.2",
    file: "templates/cv.typ",
    description:
      "Plantilla clásica de una página estilo Harvard, limpia y directa para ATS.",
    style: "Clásica / Harvard",
    default: true,
    preview_url: "/api/templates/preview?id=silver-dev-cv",
  },
  {
    id: "basic-resume",
    name: "Basic Resume (Jake's)",
    package: "@preview/basic-resume:0.2.9",
    file: "templates/basic-resume.typ",
    description:
      "Diseño minimalista estilo Jake's Resume, ideal para perfiles técnicos y de ingeniería.",
    style: "Tech / Minimalista",
    default: false,
    preview_url: "/api/templates/preview?id=basic-resume",
  },
  {
    id: "modern-cv",
    name: "Modern CV (Awesome)",
    package: "@preview/modern-cv:0.9.0",
    file: "templates/modern-cv.typ",
    description:
      "Estilo moderno con acentos tipográficos sutiles y excelente jerarquía visual.",
    style: "Moderna / Acento",
    default: false,
    preview_url: "/api/templates/preview?id=modern-cv",
  },
  {
    id: "rendercv",
    name: "RenderCV",
    package: "@preview/rendercv:0.3.0",
    file: "templates/rendercv.typ",
    description:
      "Formato profesional pensado para ingeniería, claro, denso y equilibrado.",
    style: "Profesional / Ingeniería",
    default: false,
    preview_url: "/api/templates/preview?id=rendercv",
  },
  {
    id: "cv-soft-and-hard",
    name: "Soft & Hard",
    package: "@preview/cv-soft-and-hard:0.1.0",
    file: "templates/cv-soft-and-hard.typ",
    description:
      "Estructura ordenada que destaca habilidades blandas, técnicas y experiencia.",
    style: "Estructurada / Habilidades",
    default: false,
    preview_url: "/api/templates/preview?id=cv-soft-and-hard",
  },
  {
    id: "pro-academic-cv",
    name: "Pro Academic",
    package: "@preview/pro-academic-cv:0.1.1",
    file: "templates/pro-academic-cv.typ",
    description:
      "Estética editorial y académica, sobria y legible para investigación o docencia.",
    style: "Académica / Editorial",
    default: false,
    preview_url: "/api/templates/preview?id=pro-academic-cv",
  },
  {
    id: "exp-resume",
    name: "Exp Resume",
    package: "@preview/exp-resume:0.3.0",
    file: "templates/exp-resume.typ",
    description:
      "Diseño sobrio orientado a experiencia con tipografía serif clásica y énfasis en roles.",
    style: "Experiencia / Clásica",
    default: false,
    preview_url: "/api/templates/preview?id=exp-resume",
  },
  {
    id: "acorn-resume",
    name: "Acorn Resume",
    package: "@preview/acorn-resume:0.1.0",
    file: "templates/acorn-resume.typ",
    description:
      "Plantilla limpia sans-serif con títulos en mayúsculas y estructura muy escaneable por ATS.",
    style: "Limpia / Sans-Serif",
    default: false,
    preview_url: "/api/templates/preview?id=acorn-resume",
  },
];

interface GenerationContext {
  jobText: string;
  profileId: string | null;
  schemaId: CvSchemaId;
  sections: CvSectionKey[];
  includeTechLinks: boolean;
  templateId: string;
  company: CompanyInfo | null;
  jobAnalysis: JobAnalysis | null;
  matchReport: MatchReport | null;
  audit: AuditReport | null;
  judge: AtsJudgment | null;
}

function formatListingToJobText(listing: ExternalJobListing): string {
  const modalityText =
    listing.modality === "remote"
      ? "Remoto"
      : listing.modality === "hybrid"
        ? "Híbrido"
        : listing.modality === "onsite"
          ? "Presencial"
          : null;
  const headerLines = [
    `Puesto: ${listing.title}`,
    `Empresa: ${listing.company}`,
    listing.location ? `Ubicación: ${listing.location}` : null,
    modalityText ? `Modalidad: ${modalityText}` : null,
    listing.salary ? `Salario: ${listing.salary}` : null,
    listing.tags.length > 0
      ? `Tecnologías / Etiquetas: ${listing.tags.join(", ")}`
      : null,
  ].filter(Boolean);
  const body = listing.description_text.trim();
  return `${headerLines.join("\n")}\n\n${body}`.trim();
}

export default function App() {
  const [activeView, setActiveView] = useState<AppView>("generator");
  const [jobText, setJobText] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [companyUrl, setCompanyUrl] = useState("");
  const [lang, setLang] = useState<CvLanguageOption>("auto");
  const [schemas, setSchemas] = useState<CvSchemaPreset[]>(FALLBACK_SCHEMAS);
  const [templates, setTemplates] =
    useState<CvTemplateOption[]>(FALLBACK_TEMPLATES);
  const [templateId, setTemplateId] = useState<string>("silver-dev-cv");
  const [samples, setSamples] = useState<SampleJob[]>([]);
  const [schemaId, setSchemaId] = useState<CvSchemaId>("it");
  const [selectedSections, setSelectedSections] = useState<CvSectionKey[]>(
    FALLBACK_SCHEMAS[0].default_sections,
  );
  const [includeTechLinks, setIncludeTechLinks] = useState<boolean>(
    FALLBACK_SCHEMAS[0].include_tech_links,
  );
  const [useJudge, setUseJudge] = useState<boolean>(true);
  const [status, setStatus] = useState<RunStatus>("idle");
  const [runMode, setRunMode] = useState<RunMode>("generate");
  const [stage, setStage] = useState<RunStage>("idle");
  const [stageHistory, setStageHistory] = useState<StageHistory>({});
  const [stageMessage, setStageMessage] = useState<string | null>(null);
  const stageRef = useRef<RunStage>("idle");
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [configLoading, setConfigLoading] = useState(true);
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [profilesLoading, setProfilesLoading] = useState(true);
  const [profileId, setProfileId] = useState<string | null>(null);
  const [selectedProvider, setSelectedProvider] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState<string | null>(null);
  const [stageRouting, setStageRouting] = useState<StageRoutingConfig>({
    preset: "all_external",
    analysisProvider: null,
    analysisModel: null,
    judgeProvider: null,
    judgeModel: null,
  });
  const [preAnalysis, setPreAnalysis] = useState<PreAnalysisResult | null>(null);
  const [preAnalysisSnapshot, setPreAnalysisSnapshot] = useState<{
    jobText: string;
    profileId: string | null;
  } | null>(null);
  const [rightView, setRightView] = useState<"pdf" | "analysis">("pdf");
  const [result, setResult] = useState<CvResult | null>(null);
  const [pdfBase64, setPdfBase64] = useState<string | null>(null);
  const [pdfBytes, setPdfBytes] = useState<Uint8Array | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [downloadName, setDownloadName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [profileEditorOpen, setProfileEditorOpen] = useState(false);
  const [profileEditorMode, setProfileEditorMode] =
    useState<ProfileEditorMode>("edit");
  const [templateGalleryOpen, setTemplateGalleryOpen] = useState(false);
  const [editorOpen, setEditorOpen] = useState(false);
  const [cvDraft, setCvDraft] = useState<TailoredCvData | null>(null);
  const [renderedCv, setRenderedCv] = useState<TailoredCvData | null>(null);
  const [originalCv, setOriginalCv] = useState<TailoredCvData | null>(null);
  const [generationContext, setGenerationContext] =
    useState<GenerationContext | null>(null);
  const [isRerendering, setIsRerendering] = useState(false);
  const [rerenderError, setRerenderError] = useState<string | null>(null);
  const [autoApply, setAutoApply] = useState(true);
  const rerenderingRef = useRef(false);
  const lastSubmittedJsonRef = useRef<string | null>(null);
  const draftRef = useRef<TailoredCvData | null>(null);
  const profileIdRef = useRef<string | null>(null);
  const handoffFetchInFlightRef = useRef(false);
  const appliedHandoffIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    draftRef.current = cvDraft;
  }, [cvDraft]);

  useEffect(() => {
    profileIdRef.current = profileId;
    if (!profileId) return;
    void getCvAgentApi()
      .setActiveProfile(profileId)
      .catch(() => undefined);
  }, [profileId]);

  const refreshConfig = useCallback(async () => {
    const api = getCvAgentApi();

    setConfigLoading(true);
    try {
      const data = await api.getConfig();
      setConfig(data);
      if (data.ok) {
        setSelectedProvider((current) =>
          current && data.available?.includes(current)
            ? current
            : data.provider ?? null,
        );
        setSelectedModel((current) => current ?? data.model ?? null);

        const available = data.available ?? [];
        if (available.length === 1 && available[0] === "ollama") {
          const firstOllamaModel =
            data.models?.ollama?.[0] ?? data.model ?? "qwen3:4b";
          setStageRouting((current) =>
            current.preset === "all_external"
              ? {
                  preset: "all_local",
                  analysisProvider: "ollama",
                  analysisModel: firstOllamaModel,
                  judgeProvider: null,
                  judgeModel: null,
                }
              : current,
          );
          setUseJudge(false);
        }
      }
    } catch (reason) {
      setConfig({
        ok: false,
        error:
          reason instanceof Error
            ? reason.message
            : "No se pudo leer la configuración.",
      });
    } finally {
      setConfigLoading(false);
    }
  }, []);

  const selectProvider = useCallback(
    (next: string) => {
      setSelectedProvider(next);
      const options = config?.models?.[next] ?? [];
      setSelectedModel(
        options[0] ??
          (config?.provider === next ? (config.model ?? null) : null),
      );
      setStageRouting((current) => {
        if (next === "ollama" && current.preset === "all_external") {
          return {
            ...current,
            preset:
              current.analysisProvider === "ollama" ? "all_local" : "custom",
          };
        }
        if (next === "ollama" && current.preset === "hybrid_local_analysis") {
          return {
            ...current,
            preset: "custom",
          };
        }
        if (next !== "ollama" && current.preset === "all_local") {
          return {
            ...current,
            preset: "custom",
          };
        }
        return current;
      });
    },
    [config],
  );

  const handlePresetChange = useCallback(
    (preset: StageRoutingPreset) => {
      const available = config?.available ?? [];
      const externalProviders = available.filter((p) => p !== "ollama");
      const firstOllamaModel = config?.models?.ollama?.[0] ?? "qwen3:4b";
      const firstExternal = externalProviders[0] ?? null;

      if (preset === "all_external") {
        if (selectedProvider === "ollama" && firstExternal) {
          setSelectedProvider(firstExternal);
          setSelectedModel(config?.models?.[firstExternal]?.[0] ?? null);
        }
        setStageRouting({
          preset: "all_external",
          analysisProvider: null,
          analysisModel: null,
          judgeProvider: null,
          judgeModel: null,
        });
        return;
      }

      if (preset === "hybrid_local_analysis") {
        if (selectedProvider === "ollama" && firstExternal) {
          setSelectedProvider(firstExternal);
          setSelectedModel(config?.models?.[firstExternal]?.[0] ?? null);
        }
        setStageRouting({
          preset: "hybrid_local_analysis",
          analysisProvider: "ollama",
          analysisModel: firstOllamaModel,
          judgeProvider: null,
          judgeModel: null,
        });
        return;
      }

      if (preset === "all_local") {
        setSelectedProvider("ollama");
        setSelectedModel(firstOllamaModel);
        setStageRouting({
          preset: "all_local",
          analysisProvider: "ollama",
          analysisModel: firstOllamaModel,
          judgeProvider: null,
          judgeModel: null,
        });
        setUseJudge(false);
        return;
      }

      setStageRouting((current) => ({
        ...current,
        preset: "custom",
      }));
    },
    [config, selectedProvider],
  );

  const loadProfiles = useCallback(async () => {
    const api = getCvAgentApi();
    if (!api) {
      setProfiles([]);
      setProfilesLoading(false);
      return;
    }

    setProfilesLoading(true);
    try {
      const data = await api.listProfiles();
      if (!data.ok) {
        setProfiles([]);
        toast.error(data.error ?? "No se pudieron cargar los perfiles.");
        return;
      }
      setProfiles(data.profiles);
      const defaultProfileId =
        data.profiles.find((item) => item.default)?.id ??
        data.profiles[0]?.id ??
        null;
      setProfileId((current) => {
        if (current && data.profiles.some((item) => item.id === current)) {
          return current;
        }
        return defaultProfileId;
      });
      if (defaultProfileId) {
        setPreAnalysisSnapshot((snap) =>
          snap && snap.profileId === null
            ? { ...snap, profileId: defaultProfileId }
            : snap,
        );
      }
    } catch (reason) {
      setProfiles([]);
      toast.error(
        reason instanceof Error
          ? reason.message
          : "No se pudieron cargar los perfiles.",
      );
    } finally {
      setProfilesLoading(false);
    }
  }, []);

  const importProfile = useCallback(async () => {
    const api = getCvAgentApi();
    if (!api) return;
    const response = await api.importProfile();
    if (response.canceled) return;
    if (!response.ok || !response.profile) {
      toast.error(response.error ?? "No se pudo importar el perfil.");
      return;
    }
    await loadProfiles();
    setProfileId(response.profile.id);
    toast.success(`Perfil importado: ${response.profile.name}`);
  }, [loadProfiles]);

  const applySchemaPreset = useCallback(
    (nextId: CvSchemaId, catalog?: CvSchemaPreset[]) => {
      const list = catalog ?? schemas;
      const preset = list.find((item) => item.id === nextId) ?? list[0];
      if (!preset) return;
      setSchemaId(preset.id);
      setSelectedSections([...preset.default_sections]);
      setIncludeTechLinks(preset.include_tech_links);
    },
    [schemas],
  );

  const handleApplySuggestedSchema = useCallback(
    (nextId: CvSchemaId) => {
      applySchemaPreset(nextId);
      const preset = schemas.find((item) => item.id === nextId);
      toast.success(
        preset
          ? `Esquema aplicado: ${preset.name}.`
          : `Esquema aplicado: ${nextId.toUpperCase()}.`,
      );
    },
    [applySchemaPreset, schemas],
  );

  const handleApplySchemaSuggestion = useCallback(
    (suggestion: SchemaSuggestion) => {
      const preset = schemas.find((item) => item.id === suggestion.schema_id);
      setSchemaId(suggestion.schema_id);
      setSelectedSections(
        suggestion.sections.length > 0
          ? [...suggestion.sections]
          : [...(preset?.default_sections ?? ["summary", "experience", "skills"])],
      );
      setIncludeTechLinks(suggestion.include_tech_links);
      toast.success(`Esquema y secciones aplicados: ${suggestion.schema_name}.`);
    },
    [schemas],
  );

  const toggleSection = useCallback((key: CvSectionKey) => {
    setSelectedSections((current) => {
      if (current.includes(key)) {
        if (current.length <= 1) {
          toast.info("El CV debe incluir al menos una sección.");
          return current;
        }
        return current.filter((item) => item !== key);
      }
      return [...current, key];
    });
  }, []);

  const handleProfileChange = useCallback(
    (nextId: string) => {
      setProfileId(nextId);
      const selected = profiles.find((item) => item.id === nextId);
      if (selected?.default_schema) {
        applySchemaPreset(selected.default_schema);
      }
    },
    [applySchemaPreset, profiles],
  );

  const loadSchemas = useCallback(async () => {
    const api = getCvAgentApi();
    if (!api?.listSchemas) return;
    try {
      const data = await api.listSchemas();
      if (data.ok && data.schemas.length > 0) {
        setSchemas(data.schemas);
      }
    } catch {
      /* mantener presets locales */
    }
  }, []);

  const loadTemplates = useCallback(async () => {
    const api = getCvAgentApi();
    if (!api?.listTemplates) return;
    try {
      const data = await api.listTemplates();
      if (data.ok && data.templates.length > 0) {
        setTemplates(data.templates);
        setTemplateId((current) => {
          if (current && data.templates.some((item) => item.id === current)) {
            return current;
          }
          return (
            data.templates.find((item) => item.default)?.id ??
            data.templates[0]?.id ??
            "silver-dev-cv"
          );
        });
      }
    } catch {
      /* mantener catálogo local */
    }
  }, []);

  const loadSamples = useCallback(async () => {
    const api = getCvAgentApi();
    if (!api?.listSamples) return;
    try {
      const data = await api.listSamples();
      if (data.ok && data.samples.length > 0) {
        setSamples(data.samples);
      }
    } catch {
      /* noop */
    }
  }, []);

  useEffect(() => {
    void refreshConfig();
    void loadProfiles();
    void loadSchemas();
    void loadTemplates();
    void loadSamples();
  }, [refreshConfig, loadProfiles, loadSchemas, loadTemplates, loadSamples]);

  useEffect(() => {
    const api = getCvAgentApi();
    if (!api) return;
    return api.onProgress((event: ProgressEvent) => {
      if (rerenderingRef.current) return;
      stageRef.current = event.stage;
      setStage(event.stage);
      setStageMessage(event.message ?? null);
      setStageHistory((prev) => applyProgressEvent(prev, event));
    });
  }, []);

  useEffect(() => {
    const onBeforeUnload = () => {
      if (navigator.sendBeacon) {
        navigator.sendBeacon("/api/pdf/discard");
      }
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, []);

  const analyze = useCallback(
    async (override?: { jobText?: string }) => {
      if (status === "generating" || status === "analyzing") return;

      const job = (override?.jobText ?? jobText).trim();
      if (!job) {
        document.getElementById("job-description")?.focus();
        toast.error("Pegá la descripción del puesto.");
        return;
      }

      const api = getCvAgentApi();
      if (!api?.analyze) {
        toast.error("El pre-análisis no está disponible en este entorno.");
        return;
      }

      setRunMode("analyze");
      setStatus("analyzing");
      stageRef.current = "loading";
      setStage("loading");
      setStageMessage(null);
      setStageHistory({
        loading: { status: "active", startedAt: Date.now() },
      });
      setError(null);

      try {
        const response = await api.analyze({
          jobText: job,
          provider: selectedProvider ?? undefined,
          model: selectedModel?.trim() || undefined,
          analysisProvider: stageRouting.analysisProvider ?? undefined,
          analysisModel: stageRouting.analysisModel?.trim() || undefined,
          profile: profileId ?? undefined,
        });

        if (response.canceled) {
          setStatus("idle");
          stageRef.current = "idle";
          setStage("idle");
          setStageMessage(null);
          setStageHistory({});
          toast.info("Análisis cancelado.");
          return;
        }

        if (!response.ok || !response.analysis) {
          const message =
            response.error ?? "No se pudo analizar la compatibilidad.";
          setStatus("error");
          setStageHistory((prev) =>
            finalizeStageHistory(prev, "error", stageRef.current),
          );
          setError(message);
          toast.error("No se pudo analizar la compatibilidad.");
          return;
        }

        setPreAnalysis(response.analysis);
        setPreAnalysisSnapshot({ jobText: job, profileId });
        setRightView("analysis");
        setStatus("success");
        stageRef.current = "done";
        setStage("done");
        setStageMessage(null);
        setStageHistory((prev) =>
          finalizeStageHistory(prev, "success", stageRef.current),
        );
        toast.success(
          `Compatibilidad: ${response.analysis.match_report.profile_fit_score}/100 (${response.analysis.match_report.fit_verdict}).`,
        );
      } catch (reason) {
        const message =
          reason instanceof Error ? reason.message : "Error inesperado.";
        setStatus("error");
        setStageHistory((prev) =>
          finalizeStageHistory(prev, "error", stageRef.current),
        );
        setError(message);
        toast.error(message);
      }
    },
    [
      jobText,
      profileId,
      selectedModel,
      selectedProvider,
      stageRouting.analysisModel,
      stageRouting.analysisProvider,
      status,
    ],
  );

  const generate = useCallback(async () => {
    if (status === "generating" || status === "analyzing") return;

    const job = jobText.trim();
    if (!job) {
      document.getElementById("job-description")?.focus();
      toast.error("Pegá la descripción del puesto.");
      return;
    }

    const api = getCvAgentApi();

    const requestJobText = job;
    const requestProfileId = profileId;
    const requestSchemaId = schemaId;
    const requestSections = [...selectedSections];
    const requestIncludeTechLinks = includeTechLinks;
    const requestTemplateId = templateId;

    setEditorOpen(false);
    setCvDraft(null);
    draftRef.current = null;
    setRenderedCv(null);
    setOriginalCv(null);
    setGenerationContext(null);
    setRerenderError(null);
    lastSubmittedJsonRef.current = null;

    setRunMode("generate");
    setRightView("pdf");
    setStatus("generating");
    stageRef.current = "loading";
    setStage("loading");
    setStageMessage(null);
    setStageHistory({
      loading: { status: "active", startedAt: Date.now() },
    });
    setError(null);
    setResult(null);
    setPdfBase64(null);
    setPdfBytes(null);
    setFileName(null);

    try {
      const response = await api.generate({
        jobText: requestJobText,
        provider: selectedProvider ?? undefined,
        model: selectedModel?.trim() || undefined,
        analysisProvider: stageRouting.analysisProvider ?? undefined,
        analysisModel: stageRouting.analysisModel?.trim() || undefined,
        judgeProvider: stageRouting.judgeProvider ?? undefined,
        judgeModel: stageRouting.judgeModel?.trim() || undefined,
        profile: requestProfileId ?? undefined,
        company: companyName.trim() || undefined,
        companyUrl: companyUrl.trim() || undefined,
        lang: lang === "auto" ? undefined : lang,
        schema: requestSchemaId,
        sections: requestSections,
        includeTechLinks: requestIncludeTechLinks,
        template: requestTemplateId,
        useJudge,
      });

      if (response.canceled) {
        setStatus("idle");
        stageRef.current = "idle";
        setStage("idle");
        setStageMessage(null);
        setStageHistory({});
        toast.info("Generación cancelada.");
        return;
      }

      if (!response.ok || !response.pdfBase64) {
        const message =
          response.error ?? "El pipeline no pudo producir un PDF.";
        setStatus("error");
        setStageHistory((prev) =>
          finalizeStageHistory(prev, "error", stageRef.current),
        );
        setError(message);
        toast.error("No se pudo generar el PDF.");
        return;
      }

      setPdfBase64(response.pdfBase64);
      setPdfBytes(base64ToBytes(response.pdfBase64));
      const suggested = response.result?.candidate_name
        ? `CV-${response.result.candidate_name.trim().replace(/\s+/g, "-")}`
        : (response.fileName ?? "cv.pdf").replace(/\.pdf$/i, "");
      setFileName(`${suggested}.pdf`);
      setDownloadName(suggested);
      setResult(response.result ?? null);

      const generatedCv = response.result?.cv ?? null;
      setOriginalCv(generatedCv ? cloneCv(generatedCv) : null);
      setRenderedCv(generatedCv ? cloneCv(generatedCv) : null);
      setGenerationContext({
        jobText: requestJobText,
        profileId: requestProfileId,
        schemaId: requestSchemaId,
        sections: requestSections,
        includeTechLinks: requestIncludeTechLinks,
        templateId: response.result?.template ?? requestTemplateId,
        company: response.result?.company ?? null,
        jobAnalysis: response.result?.job_analysis ?? null,
        matchReport: response.result?.match_report ?? null,
        audit: response.result?.audit ?? null,
        judge: response.result?.judge ?? null,
      });

      setStatus("success");
      stageRef.current = "done";
      setStage("done");
      setStageMessage(null);
      setStageHistory((prev) =>
        finalizeStageHistory(prev, "success", stageRef.current),
      );

      if (response.result?.ats_passed === false) {
        toast.warning("PDF generado. El ATS marcó observaciones.");
      } else {
        toast.success("PDF generado y verificado.");
      }
    } catch (reason) {
      const message =
        reason instanceof Error ? reason.message : "Error inesperado.";
      setStatus("error");
      setStageHistory((prev) =>
        finalizeStageHistory(prev, "error", stageRef.current),
      );
      setError(message);
      toast.error(message);
    }
  }, [
    companyName,
    companyUrl,
    includeTechLinks,
    jobText,
    lang,
    profileId,
    schemaId,
    selectedModel,
    selectedProvider,
    selectedSections,
    stageRouting,
    status,
    templateId,
    useJudge,
  ]);

  const editorIssues = useMemo(() => {
    if (!cvDraft || !generationContext) return [];
    return validateCvDraft(cvDraft, generationContext.sections);
  }, [cvDraft, generationContext]);

  const editorDirty = Boolean(
    cvDraft && renderedCv && !cvEquals(cvDraft, renderedCv),
  );

  const openEditor = useCallback(() => {
    if (!renderedCv) {
      toast.error(
        "Este resultado no incluye el contenido editable. Volvé a generar el CV.",
      );
      return;
    }
    setRightView("pdf");
    if (editorOpen) {
      return;
    }
    const cloned = cloneCv(renderedCv);
    setCvDraft(cloned);
    draftRef.current = cloned;
    setRerenderError(null);
    lastSubmittedJsonRef.current = null;
    setEditorOpen(true);
  }, [editorOpen, renderedCv]);

  const rerender = useCallback(
    async (overrideTemplateId?: string) => {
      const busy = status === "generating" || status === "analyzing";
      const isTemplateSwitch = overrideTemplateId !== undefined;
      const sourceCv = isTemplateSwitch ? (cvDraft ?? renderedCv) : cvDraft;
      if (
        busy ||
        rerenderingRef.current ||
        !sourceCv ||
        !generationContext ||
        (!isTemplateSwitch && editorIssues.length > 0)
      ) {
        return;
      }

      const api = getCvAgentApi();
      if (!api?.rerender) {
        toast.error(
          "La recompilación en vivo no está disponible en este entorno.",
        );
        return;
      }

      const nextTemplateId = overrideTemplateId ?? generationContext.templateId;
      const submitted = normalizeDraftForSubmit(sourceCv);
      const submittedJson = JSON.stringify(submitted);
      lastSubmittedJsonRef.current = submittedJson;
      rerenderingRef.current = true;
      setIsRerendering(true);
      setRerenderError(null);

      try {
        const response = await api.rerender({
          cv: submitted,
          jobText: generationContext.jobText,
          profile: generationContext.profileId ?? undefined,
          schema: generationContext.schemaId,
          sections: generationContext.sections,
          includeTechLinks: generationContext.includeTechLinks,
          template: nextTemplateId,
          company: generationContext.company,
          baseResult: {
            job_analysis: generationContext.jobAnalysis ?? undefined,
            match_report: generationContext.matchReport ?? undefined,
            cv: originalCv ? normalizeDraftForSubmit(originalCv) : undefined,
            audit: generationContext.audit ?? undefined,
            judge: generationContext.judge ?? undefined,
          },
        });

        if (response.canceled) {
          return;
        }

        if (!response.ok || !response.pdfBase64) {
          const message = response.error ?? "No se pudo recompilar el PDF.";
          setRerenderError(message);
          toast.error("No se pudo recompilar el PDF.");
          return;
        }

        setPdfBase64(response.pdfBase64);
        setPdfBytes(base64ToBytes(response.pdfBase64));
        if (response.result !== undefined) {
          setResult(response.result);
        }

        const resolvedTemplateId = response.result?.template ?? nextTemplateId;
        setGenerationContext((prev) =>
          prev ? { ...prev, templateId: resolvedTemplateId } : prev,
        );

        const newCv = response.result?.cv ?? submitted;
        setRenderedCv(cloneCv(newCv));

        const currentDraftNormalized = draftRef.current
          ? JSON.stringify(normalizeDraftForSubmit(draftRef.current))
          : null;
        if (
          draftRef.current &&
          (response.result?.manual_edit?.trimmed ||
            currentDraftNormalized === submittedJson)
        ) {
          const synced = cloneCv(newCv);
          setCvDraft(synced);
          draftRef.current = synced;
          lastSubmittedJsonRef.current = JSON.stringify(
            normalizeDraftForSubmit(synced),
          );
        }

        if (response.result?.manual_edit?.trimmed) {
          toast.warning(
            "PDF recompilado con ajustes automáticos para entrar en una página A4.",
          );
        } else if (response.result?.ats_passed === false) {
          toast.warning("PDF recompilado. El ATS marcó observaciones.");
        } else if (isTemplateSwitch) {
          toast.success("Plantilla actualizada sin usar el LLM.");
        } else {
          toast.success("PDF recompilado.");
        }
      } catch (reason) {
        const message =
          reason instanceof Error
            ? reason.message
            : "Error inesperado al recompilar.";
        setRerenderError(message);
        toast.error("No se pudo recompilar el PDF.");
      } finally {
        rerenderingRef.current = false;
        setIsRerendering(false);
      }
    },
    [
      cvDraft,
      editorIssues.length,
      generationContext,
      originalCv,
      renderedCv,
      status,
    ],
  );

  const handleQuickTemplateChange = useCallback(
    (nextTemplateId: string) => {
      setTemplateId(nextTemplateId);
      const busy = status === "generating" || status === "analyzing";
      if (renderedCv && generationContext && !busy && !rerenderingRef.current) {
        void rerender(nextTemplateId);
      }
    },
    [generationContext, renderedCv, rerender, status],
  );

  const handleSelectTemplateFromGallery = useCallback(
    (nextId: string) => {
      setTemplateGalleryOpen(false);
      if (renderedCv && generationContext) {
        handleQuickTemplateChange(nextId);
      } else {
        setTemplateId(nextId);
      }
    },
    [generationContext, handleQuickTemplateChange, renderedCv],
  );

  useEffect(() => {
    if (
      !autoApply ||
      !editorOpen ||
      !editorDirty ||
      editorIssues.length > 0 ||
      isRerendering ||
      !cvDraft
    ) {
      return;
    }
    if (
      JSON.stringify(normalizeDraftForSubmit(cvDraft)) ===
      lastSubmittedJsonRef.current
    ) {
      return;
    }
    const timer = window.setTimeout(() => {
      void rerender();
    }, 1200);
    return () => window.clearTimeout(timer);
  }, [
    autoApply,
    cvDraft,
    editorDirty,
    editorIssues.length,
    editorOpen,
    isRerendering,
    rerender,
  ]);

  const revertEditor = useCallback(() => {
    if (!renderedCv || isRerendering) return;
    const cloned = cloneCv(renderedCv);
    setCvDraft(cloned);
    draftRef.current = cloned;
    setRerenderError(null);
    lastSubmittedJsonRef.current = null;
  }, [isRerendering, renderedCv]);

  const closeEditor = useCallback(() => {
    if (editorDirty) {
      const confirmed = window.confirm(
        "Tenés cambios sin aplicar. ¿Cerrar el editor y descartarlos?",
      );
      if (!confirmed) return;
    }
    setEditorOpen(false);
    setRerenderError(null);
  }, [editorDirty]);

  const applyExternalListing = useCallback((listing: ExternalJobListing) => {
    const formatted = formatListingToJobText(listing);
    setJobText(formatted);
    setCompanyName(listing.company);
    setCompanyUrl(listing.company_url ?? "");
    setError(null);
    setPreAnalysis(null);
    setPreAnalysisSnapshot(null);
    setActiveView("generator");
    return formatted;
  }, []);

  const handleLoadExternalJob = useCallback(
    (listing: ExternalJobListing) => {
      applyExternalListing(listing);
      toast.success(`Oferta cargada: ${listing.title} (${listing.company}).`);
    },
    [applyExternalListing],
  );

  const handleAnalyzeExternalJob = useCallback(
    (listing: ExternalJobListing) => {
      const formatted = applyExternalListing(listing);
      toast.info(`Analizando compatibilidad para ${listing.title}...`);
      void analyze({ jobText: formatted });
    },
    [analyze, applyExternalListing],
  );

  const applyExtensionHandoff = useCallback((handoff: ExtensionHandoffData) => {
    if (appliedHandoffIdsRef.current.has(handoff.id)) {
      return;
    }
    appliedHandoffIdsRef.current.add(handoff.id);

    setActiveView("generator");
    setEditorOpen(false);
    setRerenderError(null);
    setError(null);
    setJobText(handoff.job_text);
    setCompanyName(handoff.company ?? "");
    setCompanyUrl(handoff.company_url ?? "");

    const handoffProfile = handoff.profile?.trim() || null;
    const effectiveProfileId = handoffProfile ?? profileIdRef.current;
    if (handoffProfile) {
      setProfileId(handoffProfile);
    }

    const portalSuffix = handoff.source_portal
      ? ` (${handoff.source_portal})`
      : "";

    if (handoff.analysis) {
      setPreAnalysis(handoff.analysis);
      setPreAnalysisSnapshot({
        jobText: handoff.job_text.trim(),
        profileId: effectiveProfileId,
      });
      setRightView("analysis");
      toast.success(
        `Oferta recibida desde la extensión${portalSuffix} con pre-análisis listo.`,
      );
    } else {
      setPreAnalysis(null);
      setPreAnalysisSnapshot(null);
      toast.success(`Oferta cargada desde la extensión${portalSuffix}.`);
    }
  }, []);

  const checkExtensionHandoff = useCallback(
    async (handoffId?: string) => {
      if (handoffFetchInFlightRef.current) return;
      handoffFetchInFlightRef.current = true;
      try {
        const response =
          await getCvAgentApi().getExtensionHandoff(handoffId);
        if (response.ok && response.handoff) {
          applyExtensionHandoff(response.handoff);
        }
      } catch {
        /* silencioso: el servidor puede no tener handoff pendiente */
      } finally {
        handoffFetchInFlightRef.current = false;
      }
    },
    [applyExtensionHandoff],
  );

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const handoffId = params.get("handoff")?.trim();
    if (handoffId) {
      params.delete("handoff");
      const nextSearch = params.toString();
      const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`;
      window.history.replaceState(window.history.state, "", nextUrl);
      void checkExtensionHandoff(handoffId);
    }

    const onFocus = () => {
      void checkExtensionHandoff();
    };
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        void checkExtensionHandoff();
      }
    };

    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [checkExtensionHandoff]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (editorOpen || activeView !== "generator") return;
      if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
        event.preventDefault();
        void generate();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeView, editorOpen, generate]);

  const cancel = useCallback(async () => {
    await getCvAgentApi().cancel();
  }, []);

  const clearJob = useCallback(() => {
    const previous = jobText;
    if (!previous) return;
    setJobText("");
    toast("Brief borrado.", {
      action: {
        label: "Deshacer",
        onClick: () => setJobText(previous),
      },
    });
  }, [jobText]);

  const loadSample = useCallback(
    async (sample?: SampleJob) => {
      const api = getCvAgentApi();
      const text = await api.loadSample(sample?.id);
      if (!text) {
        toast.error("No se encontró el archivo de ejemplo.");
        return;
      }
      setJobText(text);
      if (sample) {
        applySchemaPreset(sample.schema);
        const matchingProfile = profiles.find(
          (item) =>
            (sample.schema === "general" && item.default_schema === "general") ||
            (sample.schema === "it" && !item.default_schema),
        );
        if (matchingProfile) {
          setProfileId(matchingProfile.id);
        }
        toast.success(`Ejemplo cargado: ${sample.title}`);
      } else {
        toast.success("Ejemplo cargado.");
      }
    },
    [applySchemaPreset, profiles],
  );

  const download = useCallback(async () => {
    const desiredName = downloadName.trim();
    if (!desiredName) {
      document.getElementById("pdf-file-name")?.focus();
      toast.error("Ingresá un nombre para guardar el PDF.");
      return;
    }

    const api = getCvAgentApi();
    if (api?.savePdf) {
      let response = await api.savePdf({
        fileName: desiredName,
        overwrite: false,
      });
      if (response.canceled) return;

      if (response.exists) {
        const displayName = response.fileName ?? `${desiredName}.pdf`;
        const confirmed = window.confirm(
          `Ya existe un archivo llamado "${displayName}" en el directorio de salida.\n\nSi aceptás, se va a reemplazar. ¿Querés continuar?`,
        );
        if (!confirmed) {
          toast.info("Guardado cancelado. Cambiá el nombre para no reemplazarlo.");
          return;
        }
        response = await api.savePdf({
          fileName: desiredName,
          overwrite: true,
        });
      }

      if (!response.ok) {
        toast.error(response.error ?? "No se pudo guardar el PDF.");
        return;
      }
      if (response.fileName) {
        setFileName(response.fileName);
        setDownloadName(response.fileName.replace(/\.pdf$/i, ""));
      }
      toast.success(
        response.path
          ? `PDF guardado en ${response.path}`
          : "PDF guardado.",
      );
      return;
    }
    if (!pdfBase64) return;
    const finalName = desiredName.toLowerCase().endsWith(".pdf")
      ? desiredName
      : `${desiredName}.pdf`;
    downloadPdf(pdfBase64, finalName);
    toast.success("Descarga iniciada.");
  }, [downloadName, pdfBase64]);

  const openPdf = useCallback(async () => {
    const response = await getCvAgentApi().openPdf();
    if (response && !response.ok) {
      toast.error(response.error ?? "No se pudo abrir el PDF.");
    }
  }, []);

  const revealPdf = useCallback(async () => {
    const response = await getCvAgentApi().revealPdf();
    if (response && !response.ok) {
      toast.error(response.error ?? "No se pudo abrir la carpeta.");
    }
  }, []);

  const isBusy = status === "generating" || status === "analyzing";
  const isPreAnalysisStale = Boolean(
    preAnalysis &&
      preAnalysisSnapshot &&
      (preAnalysisSnapshot.jobText !== jobText.trim() ||
        preAnalysisSnapshot.profileId !== profileId),
  );
  const recommendedSchema =
    preAnalysis?.job_analysis.recommended_schema ??
    result?.job_analysis?.recommended_schema ??
    null;

  return (
    <TooltipProvider delayDuration={180}>
      <div
        className={cn(
          "relative flex min-h-svh flex-col bg-background text-foreground",
          (!result || activeView === "explorer") && "lg:h-dvh lg:overflow-hidden",
        )}
      >
        <a
          href="#job-description"
          className="sr-only focus:not-sr-only focus:absolute focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:border focus:border-border focus:bg-card focus:px-3 focus:py-2 focus:text-xs focus:font-medium focus:text-foreground focus:shadow-md"
        >
          Saltar a la descripción del puesto
        </a>

        <TopBar
          activeView={activeView}
          onViewChange={setActiveView}
          config={config}
          configLoading={configLoading}
          provider={selectedProvider}
          model={selectedModel}
          stageRouting={stageRouting}
          onProviderChange={selectProvider}
          onModelChange={setSelectedModel}
          onPresetChange={handlePresetChange}
          onStageRoutingChange={setStageRouting}
          onRefreshConfig={refreshConfig}
        />

        <div
          className={cn(
            "flex min-h-0 flex-1 flex-col",
            activeView !== "explorer" && "hidden",
          )}
        >
          <JobExplorerView
            isActive={activeView === "explorer"}
            isBusy={isBusy}
            onAnalyzeJob={handleAnalyzeExternalJob}
            onLoadJob={handleLoadExternalJob}
          />
        </div>

        <main
          className={cn(
            "mx-auto grid min-h-0 w-full max-w-[1600px] flex-1 grid-cols-1 lg:h-[calc(100dvh-3.5rem)] lg:grid-cols-[minmax(400px,44%)_1fr] lg:grid-rows-[minmax(0,1fr)] lg:overflow-hidden",
            activeView !== "generator" && "hidden",
          )}
        >
          {editorOpen && cvDraft && generationContext ? (
            <CvEditorPanel
              draft={cvDraft}
              onDraftChange={(next) => {
                draftRef.current = next;
                setCvDraft(next);
              }}
              sections={generationContext.sections}
              issues={editorIssues}
              isRendering={isRerendering}
              dirty={editorDirty}
              autoApply={autoApply}
              onAutoApplyChange={setAutoApply}
              onApply={() => void rerender()}
              onRevert={revertEditor}
              onClose={closeEditor}
              result={result}
              renderError={rerenderError}
            />
          ) : (
            <BriefPanel
              jobText={jobText}
              onJobTextChange={setJobText}
              onAnalyze={() => void analyze()}
              onGenerate={() => void generate()}
              onCancel={() => void cancel()}
              samples={samples}
              onLoadSample={(sample) => void loadSample(sample)}
              onClear={clearJob}
              status={status}
              runMode={runMode}
              stage={stage}
              stageHistory={stageHistory}
              stageMessage={stageMessage}
              config={config}
              profiles={profiles}
              profilesLoading={profilesLoading}
              profileId={profileId}
              onProfileChange={handleProfileChange}
              onImportProfile={() => void importProfile()}
              onEditProfile={() => {
                setProfileEditorMode("edit");
                setProfileEditorOpen(true);
              }}
              onCreateOrImportProfile={() => {
                setProfileEditorMode("import");
                setProfileEditorOpen(true);
              }}
              schemas={schemas}
              schemaId={schemaId}
              selectedSections={selectedSections}
              includeTechLinks={includeTechLinks}
              recommendedSchema={recommendedSchema}
              onApplyRecommendedSchema={handleApplySuggestedSchema}
              onSchemaChange={(nextId) => applySchemaPreset(nextId)}
              templates={templates}
              templateId={templateId}
              onTemplateChange={setTemplateId}
              onOpenTemplateGallery={() => setTemplateGalleryOpen(true)}
              onToggleSection={toggleSection}
              onIncludeTechLinksChange={setIncludeTechLinks}
              useJudge={useJudge}
              onUseJudgeChange={setUseJudge}
              provider={selectedProvider}
              model={selectedModel}
              companyName={companyName}
              companyUrl={companyUrl}
              onCompanyNameChange={setCompanyName}
              onCompanyUrlChange={setCompanyUrl}
              lang={lang}
              onLangChange={setLang}
              error={error}
              atsPassed={result?.ats_passed}
            />
          )}
          {rightView === "analysis" && preAnalysis ? (
            <PreAnalysisPanel
              analysis={preAnalysis}
              currentSchemaId={schemaId}
              selectedSections={selectedSections}
              schemas={schemas}
              isBusy={isBusy}
              isStale={isPreAnalysisStale}
              hasPdf={Boolean(pdfBytes && fileName)}
              onApplySuggestion={handleApplySchemaSuggestion}
              onGenerateNow={() => void generate()}
              onReAnalyze={() => void analyze()}
              onShowPdf={() => setRightView("pdf")}
            />
          ) : (
            <ProofPanel
              pdfBytes={pdfBytes}
              fileName={fileName}
              downloadName={downloadName}
              onDownloadNameChange={setDownloadName}
              isGenerating={status === "generating"}
              isAnalyzing={status === "analyzing"}
              isRerendering={isRerendering}
              canEdit={Boolean(renderedCv)}
              isEditing={editorOpen}
              onEdit={openEditor}
              templates={templates}
              templateId={templateId}
              onQuickTemplateChange={handleQuickTemplateChange}
              onOpenTemplateGallery={() => setTemplateGalleryOpen(true)}
              hasPreAnalysis={Boolean(preAnalysis)}
              onShowPreAnalysis={() => setRightView("analysis")}
              result={result}
              onDownload={() => void download()}
              onOpen={() => void openPdf()}
              onReveal={() => void revealPdf()}
            />
          )}
        </main>

        {result && activeView === "generator" && (
          <footer className="border-t border-border bg-card">
            <div className="mx-auto w-full max-w-[1600px] space-y-4 px-4 py-6 sm:px-6">
              {result.manual_edit?.edited && (
                <Alert className="border-border bg-muted/40 text-foreground">
                  <Info className="size-4 text-muted-foreground" />
                  <AlertDescription className="text-xs text-foreground">
                    CV editado manualmente · sin llamadas al LLM. La auditoría y
                    el juez ATS no se re-ejecutan; el score corresponde a la
                    verificación técnica.
                  </AlertDescription>
                </Alert>
              )}
              <ResultNotes
                result={result}
                currentSchemaId={schemaId}
                schemas={schemas}
                onApplySchema={handleApplySuggestedSchema}
              />
            </div>
          </footer>
        )}

        <ProfileEditorModal
          open={profileEditorOpen}
          onOpenChange={setProfileEditorOpen}
          mode={profileEditorMode}
          profileId={profileId}
          provider={selectedProvider}
          model={selectedModel}
          onSaved={async (entry) => {
            await loadProfiles();
            setProfileId(entry.id);
            if (entry.default_schema) {
              applySchemaPreset(entry.default_schema);
            }
          }}
        />

        <TemplateGalleryDialog
          open={templateGalleryOpen}
          onOpenChange={setTemplateGalleryOpen}
          templates={templates}
          selectedTemplateId={templateId}
          canQuickSwitch={Boolean(renderedCv && generationContext)}
          isBusy={isBusy || isRerendering}
          onSelectTemplate={handleSelectTemplateFromGallery}
        />

        <Toaster position="bottom-right" />
      </div>
    </TooltipProvider>
  );
}
