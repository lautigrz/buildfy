import { useState } from "react";
import {
  ArrowRight,
  Building2,
  ChevronDown,
  CircleAlert,
  Eraser,
  FileText,
  Languages,
  LayoutTemplate,
  Loader2,
  Plus,
  Sparkles,
  Square,
  UserRound,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import { GenerationStatus } from "@/components/generation-status";
import { cn } from "@/lib/utils";
import type {
  ConfigResponse,
  CvLanguageOption,
  CvSchemaId,
  CvSchemaPreset,
  CvSectionKey,
  ProfileSummary,
  SampleJob,
} from "@/types/cv-agent";
import type { RunStage, RunStatus } from "@/types/run";

interface BriefPanelProps {
  jobText: string;
  onJobTextChange: (value: string) => void;
  onGenerate: () => void;
  onCancel: () => void;
  samples: SampleJob[];
  onLoadSample: (sample?: SampleJob) => void;
  onClear: () => void;
  status: RunStatus;
  stage: RunStage;
  config: ConfigResponse | null;
  profiles: ProfileSummary[];
  profilesLoading: boolean;
  profileId: string | null;
  onProfileChange: (id: string) => void;
  onImportProfile: () => void;
  schemas: CvSchemaPreset[];
  schemaId: CvSchemaId;
  selectedSections: CvSectionKey[];
  includeTechLinks: boolean;
  onSchemaChange: (id: CvSchemaId) => void;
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

export function BriefPanel({
  jobText,
  onJobTextChange,
  onGenerate,
  onCancel,
  samples,
  onLoadSample,
  onClear,
  status,
  stage,
  config,
  profiles,
  profilesLoading,
  profileId,
  onProfileChange,
  onImportProfile,
  schemas,
  schemaId,
  selectedSections,
  includeTechLinks,
  onSchemaChange,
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
  const trimmed = jobText.trim();
  const words = trimmed ? trimmed.split(/\s+/).length : 0;
  const characters = jobText.length;
  const generating = status === "generating";
  const modelLabel =
    provider && model
      ? `${provider} / ${model}`
      : config?.ok
        ? `${config.provider ?? "—"} / ${config.model ?? "—"}`
        : "modelo sin configurar";

  const activeSchema =
    schemas.find((item) => item.id === schemaId) ?? schemas[0];
  const availableSections = activeSchema?.available_sections ?? [];

  return (
    <section
      className="scroll-slim min-h-0 overflow-y-auto border-line lg:border-r"
      aria-labelledby="brief-title"
    >
      <div className="p-4 sm:p-6 lg:p-7">
        <div className="rule-label">
          <span className="label">01 / Brief</span>
        </div>

        <h1
          id="brief-title"
          className="display mt-4 max-w-[12ch] text-[2.35rem] leading-[0.95] text-ink sm:text-[2.75rem]"
        >
          El puesto, palabra por palabra.
        </h1>
        <p className="mt-3 max-w-[54ch] font-mono text-[0.72rem] leading-6 text-ink-2">
          Pegá la descripción completa. El agente extrae las keywords, ordena
          tu experiencia y deja fuera lo que no está en tu perfil.
        </p>

        <div className="mt-6 border border-line bg-paper-2">
          <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
            <span className="label flex items-center gap-1.5">
              <UserRound className="size-3" />
              Perfil de origen
            </span>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="gap-1.5 rounded-none px-2 font-mono text-[0.64rem] text-ink-2 hover:bg-paper-3 hover:text-ink"
              onClick={onImportProfile}
              disabled={profilesLoading}
            >
              <Plus className="size-3" />
              Importar JSON
            </Button>
          </div>
          <div className="p-3">
            <label htmlFor="profile-select" className="sr-only">
              Elegir perfil
            </label>
            <select
              id="profile-select"
              value={profileId ?? ""}
              onChange={(event) => onProfileChange(event.target.value)}
              disabled={profilesLoading || profiles.length === 0}
              className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none focus:border-proof disabled:text-ink-3"
            >
              {profiles.length === 0 ? (
                <option value="">
                  {profilesLoading ? "Cargando perfiles…" : "Sin perfiles"}
                </option>
              ) : (
                profiles.map((profile) => (
                  <option key={profile.id} value={profile.id}>
                    {profile.name} — {profile.file}
                  </option>
                ))
              )}
            </select>
            <p className="mt-2 font-mono text-[0.6rem] leading-5 text-ink-3">
              data/profile.json + data/profiles/*.json. El perfil es la fuente:
              el modelo selecciona y reformula, no copia todo.
            </p>
          </div>
        </div>

        <div className="mt-4 border border-line bg-paper-2">
          <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
            <span className="label flex items-center gap-1.5">
              <LayoutTemplate className="size-3" />
              Esquema y secciones
            </span>
            <span className="font-mono text-[0.6rem] text-ink-3 tabular-nums">
              {selectedSections.length} activas
            </span>
          </div>
          <div className="p-3">
            <label htmlFor="cv-schema" className="sr-only">
              Elegir esquema del CV
            </label>
            <select
              id="cv-schema"
              value={schemaId}
              onChange={(event) =>
                onSchemaChange(event.target.value as CvSchemaId)
              }
              disabled={generating || schemas.length === 0}
              className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none focus:border-proof disabled:text-ink-3"
            >
              {schemas.map((schema) => (
                <option key={schema.id} value={schema.id}>
                  {schema.name}
                </option>
              ))}
            </select>
            {activeSchema?.description && (
              <p className="mt-2 font-mono text-[0.6rem] leading-5 text-ink-3">
                {activeSchema.description}
              </p>
            )}

            <div className="mt-3 grid grid-cols-2 gap-1.5">
              {availableSections.map((section) => {
                const checked = selectedSections.includes(section.key);
                return (
                  <label
                    key={section.key}
                    className="flex cursor-pointer items-center gap-2 border border-line bg-paper px-2 py-1.5 font-mono text-[0.64rem] text-ink-2 transition-colors hover:border-proof/60 has-[:checked]:border-ink has-[:checked]:text-ink"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={generating}
                      onChange={() => onToggleSection(section.key)}
                      className="size-3 accent-proof-deep"
                    />
                    <span className="truncate">{section.label}</span>
                  </label>
                );
              })}
            </div>

            <label className="mt-2.5 flex cursor-pointer items-center gap-2 border-t border-line pt-2.5 font-mono text-[0.62rem] text-ink-2">
              <input
                type="checkbox"
                checked={includeTechLinks}
                disabled={generating}
                onChange={(event) =>
                  onIncludeTechLinksChange(event.target.checked)
                }
                className="size-3 accent-proof-deep"
              />
              <span>Mostrar links técnicos (GitHub / Portfolio)</span>
            </label>

            <label className="mt-2 flex cursor-pointer items-center gap-2 font-mono text-[0.62rem] text-ink-2">
              <input
                type="checkbox"
                checked={useJudge}
                disabled={generating}
                onChange={(event) => onUseJudgeChange(event.target.checked)}
                className="size-3 accent-proof-deep"
              />
              <span>Validar con juez ATS independiente (+1 llamada LLM)</span>
            </label>
          </div>
        </div>

        <div className="mt-4 border border-line bg-paper-2">
          <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
            <span className="label flex items-center gap-1.5">
              <Building2 className="size-3" />
              Empresa (opcional)
            </span>
            <span className="font-mono text-[0.6rem] text-ink-3">
              Personaliza el resumen
            </span>
          </div>
          <div className="grid gap-2 p-3">
            <label htmlFor="company-name" className="sr-only">
              Nombre de la empresa
            </label>
            <input
              id="company-name"
              value={companyName}
              onChange={(event) => onCompanyNameChange(event.target.value)}
              placeholder="Nombre de la empresa"
              maxLength={160}
              disabled={generating}
              className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none placeholder:text-ink-3 focus:border-proof disabled:text-ink-3"
            />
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
              disabled={generating}
              spellCheck={false}
              className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none placeholder:text-ink-3 focus:border-proof disabled:text-ink-3"
            />
            <p className="font-mono text-[0.6rem] leading-5 text-ink-3">
              Si agregás la URL, se descarga el sitio y se usa solo como contexto
              para orientar el resumen. No agrega experiencia al perfil.
            </p>
          </div>
        </div>

        <div className="mt-4 border border-line bg-paper-2">
          <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
            <span className="label flex items-center gap-1.5">
              <Languages className="size-3" />
              Idioma del CV
            </span>
            <span className="font-mono text-[0.6rem] text-ink-3">
              Auto / ES / EN
            </span>
          </div>
          <div className="p-3">
            <label htmlFor="cv-lang" className="sr-only">
              Elegir idioma del CV
            </label>
            <select
              id="cv-lang"
              value={lang}
              onChange={(event) =>
                onLangChange(event.target.value as CvLanguageOption)
              }
              disabled={generating}
              className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none focus:border-proof disabled:text-ink-3"
            >
              <option value="auto">Automático (según el puesto)</option>
              <option value="es">Español</option>
              <option value="en">English</option>
            </select>
            <p className="mt-2 font-mono text-[0.6rem] leading-5 text-ink-3">
              En inglés se usan los equivalentes _en del perfil para títulos,
              proyectos, educación e idiomas.
            </p>
          </div>
        </div>

        <div className="mt-4 border border-line bg-paper-2 transition-colors focus-within:border-proof">
          <div className="flex items-center justify-between gap-3 border-b border-line px-3 py-2">
            <label htmlFor="job-description" className="label cursor-pointer">
              Descripción del puesto
            </label>
            <span className="font-mono text-[0.62rem] text-ink-3 tabular-nums">
              {words} palabras · {characters} caracteres
            </span>
          </div>

          <Textarea
            id="job-description"
            value={jobText}
            onChange={(event) => onJobTextChange(event.target.value)}
            placeholder="Pegá acá la descripción del puesto…"
            spellCheck={false}
            className="h-[250px] max-h-[250px] resize-none overflow-y-auto rounded-none border-0 bg-transparent p-4 font-mono text-sm leading-6 text-ink shadow-none placeholder:text-ink-3 focus-visible:border-0 focus-visible:ring-0 [field-sizing:fixed]"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-2 py-1.5">
            <div className="flex items-center gap-1">
              {samples.length > 0 ? (
                <Popover open={samplesOpen} onOpenChange={setSamplesOpen}>
                  <PopoverTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="gap-1.5 rounded-none px-2 font-mono text-[0.64rem] text-ink-2 hover:bg-paper-3 hover:text-ink"
                      disabled={generating}
                    >
                      <FileText className="size-3" />
                      Cargar ejemplo
                      <ChevronDown className="size-3 opacity-70" />
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent
                    align="start"
                    sideOffset={6}
                    className="w-80 rounded-none border-line bg-paper p-0 shadow-md"
                  >
                    <div className="border-b border-line bg-paper-2 px-3 py-2">
                      <p className="label">Escenarios de prueba ATS</p>
                      <p className="mt-0.5 font-mono text-[0.58rem] text-ink-3">
                        Elegí un puesto de alto, medio o bajo encaje.
                      </p>
                    </div>
                    <ul className="max-h-72 divide-y divide-line overflow-y-auto">
                      {samples.map((sample) => {
                        const fitStyle =
                          sample.expected_fit === "alto"
                            ? "border-ink bg-ink text-paper-2"
                            : sample.expected_fit === "medio"
                              ? "border-ink-2 bg-paper-2 text-ink"
                              : "border-proof bg-proof-soft/50 text-proof-deep";
                        return (
                          <li key={sample.id}>
                            <button
                              type="button"
                              onClick={() => {
                                onLoadSample(sample);
                                setSamplesOpen(false);
                              }}
                              className="w-full px-3 py-2 text-left transition-colors hover:bg-paper-2"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono text-[0.66rem] text-ink">
                                  {sample.title}
                                </span>
                                <span
                                  className={cn(
                                    "shrink-0 border px-1.5 py-0.5 font-mono text-[0.56rem] uppercase",
                                    fitStyle,
                                  )}
                                >
                                  {sample.expected_fit}
                                </span>
                              </div>
                              <p className="mt-0.5 font-mono text-[0.58rem] leading-4 text-ink-3">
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
                  className="gap-1.5 rounded-none px-2 font-mono text-[0.64rem] text-ink-2 hover:bg-paper-3 hover:text-ink"
                  onClick={() => onLoadSample()}
                >
                  <FileText className="size-3" />
                  Cargar ejemplo
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="gap-1.5 rounded-none px-2 font-mono text-[0.64rem] text-ink-2 hover:bg-paper-3 hover:text-ink"
                onClick={onClear}
                disabled={!jobText}
              >
                <Eraser className="size-3" />
                Limpiar
              </Button>
            </div>
            <span className="pr-1 font-mono text-[0.6rem] text-ink-3">
              ⌘/Ctrl + Enter
            </span>
          </div>
        </div>

        <div className="mt-4 flex gap-2">
          <Button
            type="button"
            className="h-12 flex-1 justify-between gap-3 rounded-none bg-proof-deep px-4 font-mono text-[0.67rem] font-normal tracking-[0.14em] text-paper-2 uppercase hover:bg-proof disabled:bg-line-strong disabled:text-ink-3"
            onClick={onGenerate}
            disabled={generating}
            aria-busy={generating}
          >
            <span className="flex items-center gap-2">
              {generating ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Sparkles className="size-3.5" />
              )}
              {generating
                ? "Generando CV"
                : status === "error"
                  ? "Reintentar"
                  : "Generar CV"}
            </span>
            <ArrowRight className="size-3.5" />
          </Button>

          {generating && (
            <Button
              type="button"
              variant="outline"
              className="h-12 gap-2 rounded-none border-line bg-paper-2 px-3 font-mono text-[0.62rem] tracking-[0.1em] text-ink-2 uppercase hover:bg-paper-3 hover:text-ink"
              onClick={onCancel}
            >
              <Square className="size-3" />
              Cancelar
            </Button>
          )}
        </div>

        <div className="mt-2 flex items-center justify-between gap-3">
          <span className="font-mono text-[0.6rem] text-ink-3">
            {config?.ok
              ? `Se usará ${modelLabel}`
              : "Configurá una API key para generar"}
          </span>
          <span className="font-mono text-[0.6rem] text-ink-3">
            Local · sin servidor
          </span>
        </div>

        {error && (
          <Alert
            variant="destructive"
            className="mt-4 rounded-none border-proof/50 bg-proof-soft/40 text-ink"
          >
            <CircleAlert className="size-4 text-proof-deep" />
            <AlertTitle className="font-mono text-[0.66rem] tracking-[0.12em] uppercase">
              No se pudo generar
            </AlertTitle>
            <AlertDescription className="mt-1 font-mono text-[0.66rem] leading-5 break-words text-ink-2">
              <p>{error.split("\n")[0]}</p>
              {error.includes("\n") && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-ink-3">
                    Detalle técnico
                  </summary>
                  <pre className="mt-1 max-h-44 overflow-auto whitespace-pre-wrap break-words font-mono text-[0.62rem] leading-5 text-ink-2">
                    {error}
                  </pre>
                </details>
              )}
            </AlertDescription>
          </Alert>
        )}

        <GenerationStatus
          status={status}
          stage={stage}
          modelLabel={modelLabel}
          atsPassed={atsPassed}
        />
      </div>
    </section>
  );
}
