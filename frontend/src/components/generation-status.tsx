import { Check, Loader2, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";
import type { RunStage, RunStatus } from "@/types/run";

interface GenerationStatusProps {
  status: RunStatus;
  stage: RunStage;
  modelLabel: string;
  atsPassed?: boolean;
}

const STAGES = [
  { id: "loading", label: "Perfil" },
  { id: "company", label: "Empresa" },
  { id: "llm", label: "Modelo" },
  { id: "rendering", label: "PDF" },
  { id: "ats", label: "ATS" },
  { id: "judge", label: "Juez" },
] as const;

export function GenerationStatus({
  status,
  stage,
  modelLabel,
  atsPassed,
}: GenerationStatusProps) {
  if (status === "idle") return null;

  const activeIndex =
    status === "success" || stage === "done"
      ? STAGES.length
      : STAGES.findIndex((item) => item.id === stage);

  const progress =
    status === "success" || stage === "done"
      ? 100
      : ((Math.max(activeIndex, 0) + 1) / STAGES.length) * 100;

  const currentStage =
    activeIndex >= 0 && activeIndex < STAGES.length
      ? STAGES[activeIndex]
      : null;

  const stateBadge =
    status === "generating"
      ? {
          label: currentStage
            ? currentStage.id === "llm"
              ? `Generando (${modelLabel})`
              : `${currentStage.label}…`
            : "En curso",
          className: "border-border bg-muted text-foreground",
        }
      : status === "success"
        ? {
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
            className: "border-destructive/25 bg-destructive-soft text-destructive",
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
        className="mt-2 h-1.5 rounded-full bg-border [&_[data-slot=progress-indicator]]:bg-primary [&_[data-slot=progress-indicator]]:transition-transform [&_[data-slot=progress-indicator]]:duration-300"
      />

      <ol className="mt-2.5 grid grid-cols-3 gap-1.5 sm:grid-cols-6">
        {STAGES.map((item, index) => {
          const complete = status === "success" || index < activeIndex;
          const active = index === activeIndex && status !== "success";
          const failed = active && status === "error";

          return (
            <li
              key={item.id}
              aria-current={active ? "step" : undefined}
              className={cn(
                "flex items-center gap-1.5 rounded-md px-1.5 py-1 text-[11px] transition-colors duration-150",
                active && status === "generating" && "bg-card font-medium text-foreground shadow-2xs ring-1 ring-border",
                complete && "text-foreground",
                failed && "bg-destructive-soft font-medium text-destructive",
                !complete && !active && "text-muted-foreground",
              )}
            >
              <span className="flex size-3.5 shrink-0 items-center justify-center">
                {complete ? (
                  <Check className="size-3 text-success" />
                ) : active && status === "generating" ? (
                  <Loader2 className="size-3 animate-spin text-foreground" />
                ) : failed ? (
                  <X className="size-3 text-destructive" />
                ) : (
                  <span className="size-1.5 rounded-full bg-input" />
                )}
              </span>
              <span className="truncate">{item.label}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
