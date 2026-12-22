import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronDown,
  CircleAlert,
  Eraser,
  FilePlus2,
  FileText,
  LayoutGrid,
  Loader2,
  Pencil,
  Plus,
  ScanSearch,
  SlidersHorizontal,
  Sparkles,
  Square,
} from "lucide-react";

import { GenerationStatus } from "@/components/generation-status";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type {
  ConfigResponse,
  CvLanguageOption,
  CvSchemaId,
  CvSchemaPreset,
  CvSectionKey,
  CvTemplateOption,
  ProfileSummary,
  SampleJob,
} from "@/types/cv-agent";
import type { RunMode, RunStage, RunStatus, StageHistory } from "@/types/run";

interface BriefPanelProps {
  jobText: string;
  onJobTextChange: (value: string) => void;
  onAnalyze: () => void;
  onGenerate: () => void;
  onCancel: () => void;
  samples: SampleJob[];
  onLoadSample: (sample?: SampleJob) => void;
  onClear: () => void;
  status: RunStatus;
  runMode: RunMode;
  stage: RunStage;
  stageHistory: StageHistory;
  stageMessage: string | null;
  config: ConfigResponse | null;
  profiles: ProfileSummary[];
  profilesLoading: boolean;
  profileId: string | null;
  onProfileChange: (id: string) => void;
  onImportProfile: () => void;
  onEditProfile: () => void;
  onCreateOrImportProfile: () => void;
  schemas: CvSchemaPreset[];
  schemaId: CvSchemaId;
  selectedSections: CvSectionKey[];
  includeTechLinks: boolean;
  recommendedSchema?: CvSchemaId | null;
  onApplyRecommendedSchema?: (id: CvSchemaId) => void;
  onSchemaChange: (id: CvSchemaId) => void;
  templates: CvTemplateOption[];
  templateId: string;
  onTemplateChange: (nextId: string) => void;
  onOpenTemplateGallery?: () => void;
  onToggleSection: (key: CvSectionKey) => void;
  onIncludeTechLinksChange: (value: boolean) => void;
  useJudge: boolean;
  onUseJudgeChange: (value: boolean) => void;
  provider: string | null;
  model: string | null;
  companyName: string;
  companyUrl: string;
  onCompanyNameChange: (value: string) => void;
  onCompanyUrlChange: (value: string) => void;
  lang: CvLanguageOption;
  onLangChange: (value: CvLanguageOption) => void;
  error: string | null;
  atsPassed?: boolean;
}

interface FriendlyError {
  title: string;
  summary: string;
  actionHint?: string;
  showTechnicalDetails: boolean;
}

function describePipelineError(error: string, runMode: RunMode): FriendlyError {
  const normalized = error.toLowerCase();
  const firstLine =
    error
      .split("\n")
      .map((line) => line.trim())
      .find(Boolean) ?? error.trim();
  const hasMultipleLines = error.includes("\n");

  const isRepetitionError =
    /repetici|repetitiv|bucle|duplicad|excessive repetition|degenerate/.test(
      normalized,
    );
  const isModelContentOrValidationError =
    isRepetitionError ||
    /reglas de contenido|validaci|validationerror|pydantic|esquema|schema|inventad|no figura en el perfil|no está en el perfil|summary_base|adjetivo|cursando|past tense|reintentos|respuesta del modelo|modelo devolvió|json inválido|invalid json|tailor/.test(
      normalized,
    );

  if (isModelContentOrValidationError) {
    return {
      title:
        runMode === "analyze"
          ? "El modelo devolvió una respuesta inválida"
          : "El modelo no cumplió las reglas del CV",
      summary: isRepetitionError
        ? "El modelo generó texto repetitivo o entró en bucle y la salida fue descartada para proteger la calidad del CV."
        : "La respuesta del modelo no pasó las reglas de contenido o formato (datos fuera del perfil, repeticiones o campos inválidos).",
      actionHint:
        "Podés hacer clic en «Reintentar» o elegir otro modelo desde la barra superior.",
      showTechnicalDetails: true,
    };
  }

  if (/api[_ ]?key|unauthorized|401|403|authentication|clave api/.test(normalized)) {
    return {
      title: "Error de autenticación con el proveedor",
      summary:
        "La clave API configurada no es válida o no tiene permisos para este modelo.",
      actionHint:
        "Revisá la variable de entorno de tu proveedor o cambiá a otro disponible en la barra superior.",
      showTechnicalDetails: true,
    };
  }

  if (/429|rate limit|quota|insufficient_quota|límite de uso/.test(normalized)) {
    return {
      title: "Límite de uso alcanzado",
      summary:
        "El proveedor rechazó la solicitud por límite de peticiones o cuota disponible.",
      actionHint:
        "Esperá unos segundos y reintentá, o probá con otro proveedor/modelo en la barra superior.",
      showTechnicalDetails: true,
    };
  }

  if (/timeout|timed out|tiempo de espera|econnrefused|connection|conexión/.test(normalized)) {
    return {
      title: "Se agotó el tiempo de espera",
      summary:
        "No se pudo completar la conexión con el proveedor de modelos a tiempo.",
      actionHint:
        "Reintentá en unos segundos o probá con un modelo más rápido desde la barra superior.",
      showTechnicalDetails: true,
    };
  }

  return {
    title:
      runMode === "analyze"
        ? "No se pudo analizar la compatibilidad"
        : "No se pudo generar el CV",
    summary: firstLine,
    showTechnicalDetails: hasMultipleLines,
  };
}

export function BriefPanel({
  jobText,
  onJobTextChange,
  onAnalyze,
  onGenerate,
  onCancel,
  samples,
  onLoadSample,
  onClear,
  status,
  runMode,
  stage,
  stageHistory,
  stageMessage,
  config,
  profiles,
  profilesLoading,
  profileId,
  onProfileChange,
  onImportProfile,
  onEditProfile,
  onCreateOrImportProfile,
  schemas,
  schemaId,
  selectedSections,
  includeTechLinks,
  recommendedSchema = null,
  onApplyRecommendedSchema,
  onSchemaChange,
  templates,
  templateId,
  onTemplateChange,
  onOpenTemplateGallery,
  onToggleSection,
  onIncludeTechLinksChange,
  useJudge,
  onUseJudgeChange,
  provider,
  model,
  companyName,
  companyUrl,
  onCompanyNameChange,
  onCompanyUrlChange,
  lang,
  onLangChange,
  error,
  atsPassed,
}: BriefPanelProps) {
  const [samplesOpen, setSamplesOpen] = useState(false);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const statusContainerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (status === "analyzing" || status === "generating" || error) {
      statusContainerRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "nearest",
      });
    }
  }, [status, error]);

  const trimmed = jobText.trim();
  const words = trimmed ? trimmed.split(/\s+/).length : 0;
  const characters = jobText.length;
  const analyzing = status === "analyzing";
  const generating = status === "generating";
  const busy = analyzing || generating;
  const modelLabel =
    provider && model
      ? `${provider} / ${model}`
      : config?.ok
        ? `${config.provider ?? "—"} / ${config.model ?? "—"}`
        : "modelo sin configurar";

  const activeSchema =
    schemas.find((item) => item.id === schemaId) ?? schemas[0];
  const activeTemplate =
    templates.find((item) => item.id === templateId) ?? templates[0];
  const availableSections = activeSchema?.available_sections ?? [];
  const suggestedSchemaPreset =
    recommendedSchema && recommendedSchema !== schemaId
      ? (schemas.find((item) => item.id === recommendedSchema) ?? {
          id: recommendedSchema,
          name:
            recommendedSchema === "it"
              ? "Tecnología / IT"
              : "General / Primer empleo",
        })
      : null;

  return (
    <section
      className="flex min-h-0 flex-col bg-card lg:h-full lg:overflow-hidden lg:border-r lg:border-border"
      aria-label="Configuración y oferta laboral"
    >
      {/* Compact quick-settings bar: always visible above the fold */}
      <div className="shrink-0 border-b border-border px-4 py-3 sm:px-5">
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-[1.4fr_1fr_0.85fr]">
          <div className="min-w-0">
            <label
              htmlFor="profile-select"
              className="mb-1 block text-[11px] font-medium text-muted-foreground"
            >
              Perfil
            </label>
            <div className="flex items-center gap-1.5">
              <div className="relative min-w-0 flex-1">
                <select
                  id="profile-select"
                  value={profileId ?? ""}
                  onChange={(event) => onProfileChange(event.target.value)}
                  disabled={profilesLoading || profiles.length === 0}
                  className="h-9 w-full appearance-none rounded-lg border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                >
                  {profiles.length === 0 ? (
                    <option value="">
                      {profilesLoading ? "Cargando…" : "Sin perfiles"}
                    </option>
                  ) : (
                    profiles.map((profile) => (
                      <option key={profile.id} value={profile.id}>
                        {profile.name} ({profile.file})
                      </option>
                    ))
                  )}
                </select>
                <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
              </div>

              <div className="flex items-center gap-1">
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      className="btn-press h-9 w-8 shrink-0 rounded-lg"
                      onClick={onEditProfile}
                      disabled={profilesLoading || !profileId || busy}
                      aria-label="Editar perfil"
                    >
                      <Pencil className="size-3.5" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>Editar perfil actual</TooltipContent>
                </Tooltip>

                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      className="btn-press h-9 w-8 shrink-0 rounded-lg"
                      onClick={onCreateOrImportProfile}
                      disabled={profilesLoading || busy}
                      aria-label="Crear o importar CV"
                    >
                      <FilePlus2 className="size-3.5" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>
                    Crear perfil o importar desde PDF/texto
                  </TooltipContent>
                </Tooltip>

                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      className="btn-press h-9 w-8 shrink-0 rounded-lg"
                      onClick={onImportProfile}
                      disabled={profilesLoading || busy}
                      aria-label="Importar JSON"
                    >
                      <Plus className="size-3.5" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>Importar perfil JSON</TooltipContent>
                </Tooltip>
              </div>
            </div>
          </div>

          <div className="min-w-0">
            <label
              htmlFor="cv-schema"
              className="mb-1 block text-[11px] font-medium text-muted-foreground"
            >
              Esquema
            </label>
            <div className="relative">
              <select
                id="cv-schema"
                value={schemaId}
                onChange={(event) =>
                  onSchemaChange(event.target.value as CvSchemaId)
                }
                disabled={busy || schemas.length === 0}
                className="h-9 w-full appearance-none rounded-lg border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
              >
                {schemas.map((schema) => (
                  <option key={schema.id} value={schema.id}>
                    {schema.name}
                  </option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            </div>
          </div>

          <div className="min-w-0">
            <label
              htmlFor="cv-lang"
              className="mb-1 block text-[11px] font-medium text-muted-foreground"
            >
              Idioma
            </label>
            <div className="relative">
              <select
                id="cv-lang"
                value={lang}
                onChange={(event) =>
                  onLangChange(event.target.value as CvLanguageOption)
                }
                disabled={busy}
                className="h-9 w-full appearance-none rounded-lg border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
              >
                <option value="auto">Automático</option>
                <option value="es">Español</option>
                <option value="en">English</option>
              </select>
              <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            </div>
          </div>
        </div>

        <div className="mt-2.5 min-w-0">
          <div className="mb-1 flex items-center justify-between gap-2">
            <label
              htmlFor="template-select"
              className="block text-[11px] font-medium text-muted-foreground"
            >
              Plantilla
            </label>
            <div className="flex min-w-0 items-center gap-1.5">
              {activeTemplate?.package && (
                <Badge
                  variant="secondary"
                  className="hidden max-w-[24ch] truncate rounded-md px-1.5 py-0 font-mono text-[10px] font-normal text-muted-foreground sm:inline-flex"
                >
                  {activeTemplate.package}
                </Badge>
              )}
              {onOpenTemplateGallery && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="btn-press h-6 shrink-0 gap-1 rounded-md px-1.5 text-[11px] font-medium text-muted-foreground hover:text-foreground"
                  onClick={onOpenTemplateGallery}
                  disabled={busy || templates.length === 0}
                >
                  <LayoutGrid className="size-3" />
                  Ver diseños
                </Button>
              )}
            </div>
          </div>
          <div className="relative">
            <select
              id="template-select"
              value={templateId}
              onChange={(event) => onTemplateChange(event.target.value)}
              disabled={busy || templates.length === 0}
              className="h-9 w-full appearance-none rounded-lg border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
            >
              {templates.map((tpl) => (
                <option key={tpl.id} value={tpl.id}>
                  {tpl.name} · {tpl.style}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          </div>
          {activeTemplate?.description && (
            <p className="mt-1 truncate text-[11px] text-muted-foreground">
              {activeTemplate.description}
            </p>
          )}
        </div>

        {suggestedSchemaPreset && onApplyRecommendedSchema && (
          <div
            role="status"
            className="animate-enter mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-warning/30 bg-warning-soft px-2.5 py-1.5 text-xs text-foreground"
          >
            <span className="min-w-0 truncate">
              Sugerido por el puesto:{" "}
              <strong className="font-medium">
                {suggestedSchemaPreset.name}
              </strong>
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={generating}
              onClick={() =>
                onApplyRecommendedSchema(suggestedSchemaPreset.id)
              }
              className="btn-press h-6 shrink-0 rounded-md border-warning/40 bg-card px-2 text-[11px] font-medium text-foreground hover:bg-background"
            >
              Aplicar esquema
            </Button>
          </div>
        )}
      </div>

      {/* Main flexible workspace: fixed-height textarea + natural scroll for advanced options */}
      <div className="scroll-slim flex min-h-0 flex-1 flex-col overflow-y-auto px-4 pt-3.5 pb-4 sm:px-5">
        <div className="mb-2 flex shrink-0 flex-wrap items-center justify-between gap-2">
          <label
            htmlFor="job-description"
            className="text-sm font-medium text-foreground"
          >
            Descripción del puesto
          </label>

          <div className="flex items-center gap-1">
            {samples.length > 0 ? (
              <Popover open={samplesOpen} onOpenChange={setSamplesOpen}>
                <PopoverTrigger asChild>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="btn-press h-7 gap-1.5 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
                    disabled={busy}
                  >
                    <FileText className="size-3.5" />
                    Cargar ejemplo
                    <ChevronDown className="size-3 opacity-70" />
                  </Button>
                </PopoverTrigger>
                <PopoverContent
                  align="end"
                  sideOffset={6}
                  className="w-80 rounded-lg border-border bg-popover p-0 shadow-lg"
                >
                  <div className="border-b border-border px-3 py-2.5">
                    <p className="text-xs font-medium text-foreground">
                      Ofertas de ejemplo
                    </p>
                    <p className="mt-0.5 text-[11px] text-muted-foreground">
                      Escenarios de alto, medio o bajo encaje ATS.
                    </p>
                  </div>
                  <ul className="max-h-72 divide-y divide-border overflow-y-auto">
                    {samples.map((sample) => {
                      const fitStyle =
                        sample.expected_fit === "alto"
                          ? "border-success/25 bg-success-soft text-success"
                          : sample.expected_fit === "medio"
                            ? "border-warning/30 bg-warning-soft text-warning"
                            : "border-destructive/25 bg-destructive-soft text-destructive";
                      return (
                        <li key={sample.id}>
                          <button
                            type="button"
                            onClick={() => {
                              onLoadSample(sample);
                              setSamplesOpen(false);
                            }}
                            className="w-full px-3 py-2.5 text-left transition-colors hover:bg-muted/60"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs font-medium text-foreground">
                                {sample.title}
                              </span>
                              <Badge
                                variant="outline"
                                className={cn(
                                  "shrink-0 rounded-md px-1.5 py-0 font-mono text-[10px] uppercase",
                                  fitStyle,
                                )}
                              >
                                {sample.expected_fit}
                              </Badge>
                            </div>
                            <p className="mt-0.5 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground">
                              {sample.description}
                            </p>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </PopoverContent>
              </Popover>
            ) : (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="btn-press h-7 gap-1.5 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
                onClick={() => onLoadSample()}
                disabled={busy}
              >
                <FileText className="size-3.5" />
                Cargar ejemplo
              </Button>
            )}

            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="btn-press h-7 gap-1 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
              onClick={onClear}
              disabled={!jobText || busy}
            >
              <Eraser className="size-3.5" />
              Limpiar
            </Button>
          </div>
        </div>

        <Textarea
          id="job-description"
          value={jobText}
          onChange={(event) => onJobTextChange(event.target.value)}
          placeholder="Pegá acá la descripción completa del puesto (requisitos, responsabilidades, tecnologías)…"
          spellCheck={false}
          style={{ fieldSizing: "fixed" }}
          className="scroll-slim h-[210px] min-h-[180px] max-h-[260px] shrink-0 resize-none overflow-y-auto rounded-lg border border-input bg-background px-3.5 py-3 text-sm leading-relaxed text-foreground shadow-none [field-sizing:fixed] placeholder:text-muted-foreground/75 focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/12"
        />

        <div className="mt-1.5 flex shrink-0 items-center justify-between gap-2 text-[11px] text-muted-foreground">
          <span className="font-mono tabular-nums">
            {words} palabras · {characters} caracteres
          </span>
          <span className="font-mono">
            ⌘/Ctrl + Enter<span className="hidden sm:inline"> para generar</span>
          </span>
        </div>

        {/* Collapsible advanced options: expands naturally below the fixed-height textarea */}
        <Collapsible
          open={advancedOpen}
          onOpenChange={setAdvancedOpen}
          className="mt-2.5 shrink-0"
        >
          <CollapsibleTrigger asChild>
            <button
              type="button"
              className="btn-press flex w-full items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2 text-left text-xs text-foreground transition-colors hover:bg-muted/70"
            >
              <span className="flex min-w-0 items-center gap-2">
                <SlidersHorizontal className="size-3.5 shrink-0 text-muted-foreground" />
                <span className="font-medium">Opciones avanzadas</span>
                <span className="hidden truncate text-[11px] text-muted-foreground sm:inline">
                  · {selectedSections.length} secciones
                  {useJudge ? " · Juez ATS" : ""}
                  {companyName.trim() ? ` · ${companyName.trim()}` : ""}
                </span>
              </span>
              <ChevronDown
                className={cn(
                  "size-3.5 shrink-0 text-muted-foreground transition-transform duration-200",
                  advancedOpen && "rotate-180",
                )}
              />
            </button>
          </CollapsibleTrigger>

          <CollapsibleContent className="mt-2 shrink-0 space-y-3 rounded-lg border border-border bg-background p-3">
            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <span className="text-xs font-medium text-foreground">
                  Secciones del CV
                </span>
                <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                  {selectedSections.length}/{availableSections.length}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {availableSections.map((section) => {
                  const active = selectedSections.includes(section.key);
                  return (
                    <button
                      key={section.key}
                      type="button"
                      disabled={busy}
                      aria-pressed={active}
                      onClick={() => onToggleSection(section.key)}
                      className={cn(
                        "btn-press inline-flex items-center gap-1 rounded-md border px-2 py-1 text-xs transition-colors",
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-card text-muted-foreground hover:border-input hover:text-foreground",
                        busy && "pointer-events-none opacity-50",
                      )}
                    >
                      {active && <Check className="size-3" />}
                      <span>{section.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2 border-t border-border pt-2.5">
              <div className="flex items-center justify-between gap-3">
                <label
                  htmlFor="switch-tech-links"
                  className="cursor-pointer text-xs text-foreground"
                >
                  Mostrar links técnicos (GitHub / Portfolio)
                </label>
                <Switch
                  id="switch-tech-links"
                  size="sm"
                  checked={includeTechLinks}
                  disabled={busy}
                  onCheckedChange={onIncludeTechLinksChange}
                />
              </div>

              <div className="flex items-center justify-between gap-3">
                <label
                  htmlFor="switch-judge"
                  className="cursor-pointer text-xs text-foreground"
                >
                  Validar con juez ATS independiente (+1 llamada)
                </label>
                <Switch
                  id="switch-judge"
                  size="sm"
                  checked={useJudge}
                  disabled={busy}
                  onCheckedChange={onUseJudgeChange}
                />
              </div>
            </div>

            <div className="border-t border-border pt-2.5">
              <span className="mb-1.5 block text-xs font-medium text-foreground">
                Empresa (opcional, orienta el resumen)
              </span>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <div>
                  <label htmlFor="company-name" className="sr-only">
                    Nombre de la empresa
                  </label>
                  <input
                    id="company-name"
                    value={companyName}
                    onChange={(event) => onCompanyNameChange(event.target.value)}
                    placeholder="Nombre de la empresa"
                    maxLength={160}
                    disabled={busy}
                    className="h-8 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                  />
                </div>
                <div>
                  <label htmlFor="company-url" className="sr-only">
                    URL del sitio de la empresa
                  </label>
                  <input
                    id="company-url"
                    type="url"
                    value={companyUrl}
                    onChange={(event) => onCompanyUrlChange(event.target.value)}
                    placeholder="https://empresa.com"
                    maxLength={500}
                    disabled={busy}
                    spellCheck={false}
                    className="h-8 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                  />
                </div>
              </div>
            </div>
          </CollapsibleContent>
        </Collapsible>

        {(error || status !== "idle") && (
          <div
            ref={statusContainerRef}
            className="mt-3 flex shrink-0 flex-col gap-3"
          >
            {error &&
              (() => {
                const friendly = describePipelineError(error, runMode);
                return (
                  <Alert
                    variant="destructive"
                    className="animate-enter scroll-slim max-h-40 shrink-0 overflow-y-auto rounded-lg border-destructive/25 bg-destructive-soft text-foreground"
                  >
                    <CircleAlert className="size-4 text-destructive" />
                    <AlertTitle className="text-xs font-semibold">
                      {friendly.title}
                    </AlertTitle>
                    <AlertDescription className="mt-1 space-y-1.5 text-xs leading-relaxed break-words text-muted-foreground [&_p:not(:last-child)]:mb-0">
                      <p>{friendly.summary}</p>
                      {friendly.actionHint && (
                        <p className="font-medium text-foreground">
                          {friendly.actionHint}
                        </p>
                      )}
                      {friendly.showTechnicalDetails && (
                        <details className="pt-0.5">
                          <summary className="cursor-pointer text-[11px] font-medium text-foreground">
                            Detalle técnico
                          </summary>
                          <pre className="mt-1 max-h-36 overflow-auto whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-muted-foreground">
                            {error}
                          </pre>
                        </details>
                      )}
                    </AlertDescription>
                  </Alert>
                );
              })()}

            <GenerationStatus
              status={status}
              stage={stage}
              runMode={runMode}
              stageHistory={stageHistory}
              stageMessage={stageMessage}
              modelLabel={modelLabel}
              hasCompany={Boolean(companyName.trim() || companyUrl.trim())}
              useJudge={useJudge}
              atsPassed={atsPassed}
            />
          </div>
        )}
      </div>

      {/* Sticky action footer: always compact and visible without shrinking the brief area */}
      <div className="shrink-0 border-t border-border bg-card px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            className="btn-press h-10 gap-1.5 rounded-lg px-3 text-xs font-medium"
            onClick={onAnalyze}
            disabled={busy}
            aria-busy={analyzing}
          >
            {analyzing ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <ScanSearch className="size-3.5" />
            )}
            {analyzing ? "Analizando…" : "Analizar compatibilidad"}
          </Button>

          <Button
            type="button"
            className="btn-press h-10 min-w-[160px] flex-1 justify-between rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground shadow-xs hover:bg-primary/90"
            onClick={onGenerate}
            disabled={busy}
            aria-busy={generating}
          >
            <span className="flex items-center gap-2">
              {generating ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Sparkles className="size-4" />
              )}
              {generating
                ? "Generando CV…"
                : status === "error" && runMode === "generate"
                  ? "Reintentar"
                  : "Generar CV"}
            </span>
            <ArrowRight className="size-4 opacity-80" />
          </Button>

          {busy && (
            <Button
              type="button"
              variant="outline"
              className="btn-press h-10 gap-1.5 rounded-lg px-3 text-xs"
              onClick={onCancel}
            >
              <Square className="size-3" />
              Cancelar
            </Button>
          )}
        </div>
      </div>
    </section>
  );
}
