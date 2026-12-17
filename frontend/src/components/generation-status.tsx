import { Check, HelpCircle, Loader2, X, Zap } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type {
  RunMode,
  RunStage,
  RunStatus,
  StageHistory,
  StepStatus,
} from "@/types/run";

interface GenerationStatusProps {
  status: RunStatus;
  stage: RunStage;
  runMode?: RunMode;
  stageHistory?: StageHistory;
  stageMessage?: string | null;
  modelLabel: string;
  hasCompany?: boolean;
  useJudge?: boolean;
  atsPassed?: boolean;
}

type PipelineStageId = Exclude<RunStage, "idle" | "done">;

const STAGE_CATALOG: readonly {
  id: PipelineStageId;
  label: string;
  description: string;
  core?: boolean;
}[] = [
  {
    id: "loading",
    label: "Perfil",
    description:
      "Carga tu perfil local y enmascara datos personales antes de llamar a cualquier modelo (local, sin LLM).",
    core: true,
  },
  {
    id: "analyzing_job",
    label: "Análisis",
    description:
      "Usa LLM para extraer requisitos clave, stack técnico y señales ATS de la oferta laboral.",
    core: true,
  },
  {
    id: "matching",
    label: "Encaje",
    description:
      "Calcula compatibilidad, fortalezas y brechas frente al puesto para priorizar qué destacar (LLM).",
  },
  {
    id: "company",
    label: "Empresa",
    description:
      "Consulta la web de la empresa para sumar contexto real al resumen profesional (opcional, sin inventar experiencia).",
  },
  {
    id: "llm",
    label: "Modelo",
    description:
      "Redacta el resumen, selecciona tus experiencias/proyectos y adapta cada bullet con trazabilidad al perfil (LLM).",
    core: true,
  },
  {
    id: "rendering",
    label: "PDF",
    description:
      "Compila el CV con Typst y ajusta el espaciado para garantizar una sola página A4 (determinista, local).",
    core: true,
  },
  {
    id: "ats",
    label: "ATS",
    description:
      "Verifica legibilidad de texto, cantidad de páginas, contacto y palabras clave del PDF (determinista, local).",
    core: true,
  },
  {
    id: "auditing",
    label: "Auditoría",
    description:
      "Revisa la fidelidad del CV contra tu perfil y detecta posibles inconsistencias antes de entregarlo (LLM).",
  },
  {
    id: "judge",
    label: "Juez",
    description:
      "Evalúa el encaje ATS del PDF final y aplica autocorrecciones ante hallazgos críticos (LLM).",
  },
];

function formatDuration(ms?: number): string | null {
  if (typeof ms !== "number" || !Number.isFinite(ms) || ms < 0) return null;
  if (ms < 100) return "<0.1s";
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`;
  const minutes = Math.floor(ms / 60000);
  const seconds = Math.round((ms % 60000) / 1000);
  return `${minutes}m ${seconds}s`;
}

function resolveStepStatus(
  stepId: PipelineStageId,
  index: number,
  activeIndex: number,
  runStatus: RunStatus,
  runStage: RunStage,
  stageHistory: StageHistory,
): StepStatus {
  const entry = stageHistory[stepId];
  if (entry) {
    if (runStatus === "error" && entry.status === "active") {
      return "error";
    }
    if (
      (runStatus === "success" || runStage === "done") &&
      entry.status === "active"
    ) {
      return entry.cached ? "cached" : "completed";
    }
    return entry.status;
  }

  if (runStatus === "success" || runStage === "done") {
    return "completed";
  }
  if (activeIndex >= 0 && index < activeIndex) {
    return "completed";
  }
  if (index === activeIndex) {
    return runStatus === "error" ? "error" : "active";
  }
  return "pending";
}

const ANALYZE_STAGE_IDS: ReadonlySet<PipelineStageId> = new Set([
  "loading",
  "analyzing_job",
  "matching",
]);

export function GenerationStatus({
  status,
  stage,
  runMode = "generate",
  stageHistory = {},
  stageMessage,
  modelLabel,
  hasCompany = false,
  useJudge = false,
  atsPassed,
}: GenerationStatusProps) {
  if (status === "idle") return null;

  const isAnalyzeMode = status === "analyzing" || runMode === "analyze";
  const isRunning = status === "generating" || status === "analyzing";

  const visibleStages = STAGE_CATALOG.filter((item) => {
    if (isAnalyzeMode) {
      return ANALYZE_STAGE_IDS.has(item.id);
    }
    if (item.core) return true;
    if (item.id === "company" && hasCompany) return true;
    if (item.id === "judge" && useJudge) return true;
    return Boolean(stageHistory[item.id]) || stage === item.id;
  });

  const activeIndex =
    status === "success" || stage === "done"
      ? visibleStages.length
      : visibleStages.findIndex((item) => item.id === stage);

  const progress =
    status === "success" || stage === "done"
      ? 100
      : status === "error"
        ? Math.max(8, (Math.max(activeIndex, 0) / visibleStages.length) * 100)
        : Math.min(
            96,
            Math.max(
              8,
              ((Math.max(activeIndex, 0) + 0.5) / visibleStages.length) * 100,
            ),
          );

  const currentStage =
    activeIndex >= 0 && activeIndex < visibleStages.length
      ? visibleStages[activeIndex]
      : null;

  const activeMessage =
    stageMessage?.trim() ||
    (currentStage ? stageHistory[currentStage.id]?.message?.trim() : undefined) ||
    null;

  const stateBadge =
    isRunning
      ? {
          label: currentStage
            ? currentStage.id === "llm"
              ? `Generando (${modelLabel})`
              : `${currentStage.label}…`
            : isAnalyzeMode
              ? "Analizando…"
              : "En curso",
          className: "border-border bg-muted text-foreground",
        }
      : status === "success"
        ? isAnalyzeMode
          ? {
              label: "Compatibilidad analizada",
              className: "border-success/25 bg-success-soft text-success",
            }
          : {
              label:
                atsPassed === false
                  ? "PDF listo · revisar ATS"
                  : "PDF verificado",
              className:
                atsPassed === false
                  ? "border-warning/30 bg-warning-soft text-warning"
                  : "border-success/25 bg-success-soft text-success",
            }
        : {
            label: "Interrumpido",
            className:
              "border-destructive/25 bg-destructive-soft text-destructive",
          };

  return (
    <section
      className="animate-enter mt-2.5 rounded-lg border border-border bg-muted/40 p-2.5"
      aria-live="polite"
      aria-label="Estado de generación"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-foreground">Progreso</span>
        <Badge
          variant="outline"
          className={cn(
            "max-w-[16rem] truncate rounded-md px-2 py-0.5 text-[11px] font-medium",
            stateBadge.className,
          )}
        >
          {stateBadge.label}
        </Badge>
      </div>

      <Progress
        value={progress}
        aria-label="Progreso del pipeline"
        className={cn(
          "mt-2 h-1.5 rounded-full bg-border [&_[data-slot=progress-indicator]]:transition-transform [&_[data-slot=progress-indicator]]:duration-300 [&_[data-slot=progress-indicator]]:ease-out",
          status === "error"
            ? "[&_[data-slot=progress-indicator]]:bg-destructive"
            : "[&_[data-slot=progress-indicator]]:bg-primary",
        )}
      />

      {isRunning && activeMessage && (
        <p className="mt-1.5 truncate text-[11px] text-muted-foreground">
          {activeMessage}
        </p>
      )}

      <ol className="mt-2 grid grid-cols-2 gap-1.5 sm:grid-cols-3">
        {visibleStages.map((item, index) => {
          const stepStatus = resolveStepStatus(
            item.id,
            index,
            activeIndex,
            status,
            stage,
            stageHistory,
          );
          const entry = stageHistory[item.id];
          const duration =
            stepStatus === "completed" || stepStatus === "cached"
              ? formatDuration(entry?.durationMs)
              : null;

          return (
            <li
              key={item.id}
              aria-current={stepStatus === "active" ? "step" : undefined}
              className={cn(
                "flex min-w-0 items-center justify-between gap-1.5 rounded-md px-2 py-1 text-[11px] transition-colors duration-150",
                stepStatus === "active" &&
                  "bg-card font-medium text-foreground shadow-2xs ring-1 ring-primary/25",
                stepStatus === "completed" && "text-foreground",
                stepStatus === "cached" && "bg-card/70 text-foreground",
                stepStatus === "error" &&
                  "bg-destructive-soft font-medium text-destructive ring-1 ring-destructive/20",
                stepStatus === "pending" && "text-muted-foreground",
              )}
            >
              <span className="flex min-w-0 items-center gap-1.5">
                <span className="relative flex size-3.5 shrink-0 items-center justify-center">
                  {stepStatus === "completed" ? (
                    <Check className="size-3 text-success" />
                  ) : stepStatus === "cached" ? (
                    <Zap className="size-3 text-muted-foreground" />
                  ) : stepStatus === "active" ? (
                    <>
                      <span className="absolute inset-0 animate-pulse rounded-full bg-primary/15" />
                      <Loader2 className="relative size-3 animate-spin text-foreground" />
                    </>
                  ) : stepStatus === "error" ? (
                    <X className="size-3 text-destructive" />
                  ) : (
                    <span className="size-2 rounded-full border border-input bg-background" />
                  )}
                </span>
                <span className="truncate">{item.label}</span>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      aria-label={`Qué hace la etapa ${item.label}`}
                      className="inline-flex shrink-0 cursor-help items-center justify-center rounded-sm text-muted-foreground/75 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/25"
                    >
                      <HelpCircle className="size-3" aria-hidden="true" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent
                    side="top"
                    sideOffset={6}
                    className="max-w-[240px] text-xs leading-relaxed"
                  >
                    {item.description}
                  </TooltipContent>
                </Tooltip>
              </span>

              {(stepStatus === "cached" || duration) && (
                <span className="flex shrink-0 items-center gap-1">
                  {stepStatus === "cached" && (
                    <span className="rounded bg-muted px-1 py-px font-mono text-[9px] font-medium text-muted-foreground ring-1 ring-border">
                      caché
                    </span>
                  )}
                  {duration && (
                    <span className="font-mono text-[10px] text-muted-foreground tabular-nums">
                      {duration}
                    </span>
                  )}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
