import { Check, Loader2, X } from "lucide-react";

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
  { id: "loading", index: "01", label: "Brief", detail: "Perfil y puesto" },
  {
    id: "company",
    index: "02",
    label: "Empresa",
    detail: "Investigación del sitio",
  },
  { id: "llm", index: "03", label: "Modelo", detail: "Generación del CV" },
  { id: "rendering", index: "04", label: "Typst", detail: "Composición del PDF" },
  { id: "ats", index: "05", label: "ATS", detail: "Chequeo técnico" },
  { id: "judge", index: "06", label: "Juez", detail: "Evaluación de filtro" },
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

  const stateLabel =
    status === "generating"
      ? "en curso"
      : status === "success"
        ? "completado"
        : "interrumpido";

  return (
    <section
      className="mt-5 border border-line bg-paper-2"
      aria-live="polite"
      aria-label="Estado de generación"
    >
      <div className="flex items-center justify-between border-b border-line px-3 py-2">
        <span className="label">Corrida de impresión</span>
        <span className="font-mono text-[0.65rem] tracking-[0.1em] text-ink-2 uppercase">
          {stateLabel}
        </span>
      </div>

      <div className="px-3 pt-3">
        <Progress
          value={progress}
          className="h-px rounded-none bg-line [&_[data-slot=progress-indicator]]:bg-proof"
        />
      </div>

      <ol className="space-y-0 px-3 py-3">
        {STAGES.map((item, index) => {
          const complete = status === "success" || index < activeIndex;
          const active = index === activeIndex && status !== "success";
          const failed = active && status === "error";
          const detail =
            item.id === "llm" && status !== "success" && !complete
              ? modelLabel
              : item.detail;

          return (
            <li
              key={item.id}
              className="grid grid-cols-[1.5rem_1.25rem_1fr] items-start gap-2 py-1.5"
              aria-current={active ? "step" : undefined}
            >
              <span
                className={cn(
                  "font-mono text-[0.62rem] leading-4 tracking-[0.08em]",
                  complete || active ? "text-ink-2" : "text-ink-3",
                )}
              >
                {item.index}
              </span>
              <span className="flex h-4 items-center justify-center">
                {complete ? (
                  <Check className="size-3 text-ink" />
                ) : active && status === "generating" ? (
                  <Loader2 className="size-3 animate-spin text-proof-deep" />
                ) : failed ? (
                  <X className="size-3 text-proof-deep" />
                ) : (
                  <span className="size-1.5 border border-line-strong" />
                )}
              </span>
              <span className="flex min-w-0 items-baseline justify-between gap-3">
                <span
                  className={cn(
                    "font-mono text-[0.72rem]",
                    complete || active ? "text-ink" : "text-ink-3",
                  )}
                >
                  {item.label}
                </span>
                <span className="truncate text-right font-mono text-[0.62rem] text-ink-3">
                  {detail}
                </span>
              </span>
            </li>
          );
        })}
      </ol>

      {status === "success" && (
        <div className="border-t border-line px-3 py-2 font-mono text-[0.65rem] text-ink-2">
          {atsPassed === false
            ? "PDF listo. El ATS marcó observaciones."
            : "PDF listo y verificado."}
        </div>
      )}
    </section>
  );
}
