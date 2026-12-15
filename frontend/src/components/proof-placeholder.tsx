import { FileText, Loader2 } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const lineWidths = ["84%", "94%", "76%", "88%", "64%", "90%", "72%"];

interface ProofPlaceholderProps {
  isGenerating?: boolean;
  isAnalyzing?: boolean;
  loading?: boolean;
}

export function ProofPlaceholder({
  isGenerating = false,
  isAnalyzing = false,
  loading = false,
}: ProofPlaceholderProps) {
  const active = isGenerating || isAnalyzing || loading;

  return (
    <div className="w-full max-w-[440px]">
      <div
        className="sheet-shadow flex aspect-[210/297] flex-col rounded-lg border border-border bg-card p-6 sm:p-7"
        aria-busy={active || undefined}
      >
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            {active ? (
              <Loader2 className="size-3.5 animate-spin text-foreground" />
            ) : (
              <FileText className="size-3.5" />
            )}
            <span>
              {isAnalyzing
                ? "Analizando compatibilidad…"
                : active
                  ? "Generando documento…"
                  : "Vista previa del CV"}
            </span>
          </div>
          <span className="font-mono text-[11px] text-muted-foreground">
            A4 · 1 pág.
          </span>
        </div>

        {active ? (
          <div className="animate-enter flex flex-1 flex-col">
            <div className="mt-6 space-y-2 border-b border-border pb-4">
              <Skeleton className="h-5 w-44 rounded-md" />
              <Skeleton className="h-3 w-32 rounded-sm" />
              <div className="flex flex-wrap gap-2 pt-1">
                <Skeleton className="h-2 w-20 rounded-sm" />
                <Skeleton className="h-2 w-24 rounded-sm" />
                <Skeleton className="h-2 w-16 rounded-sm" />
              </div>
            </div>

            <div className="mt-5 space-y-2">
              <Skeleton className="h-2.5 w-20 rounded-sm" />
              <Skeleton className="h-2 w-full rounded-sm" />
              <Skeleton className="h-2 w-[92%] rounded-sm" />
              <Skeleton className="h-2 w-[78%] rounded-sm" />
            </div>

            <div className="mt-6 space-y-4">
              <Skeleton className="h-2.5 w-24 rounded-sm" />
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <Skeleton className="h-3 w-36 rounded-sm" />
                  <Skeleton className="h-2 w-14 rounded-sm" />
                </div>
                <Skeleton className="h-2 w-[95%] rounded-sm" />
                <Skeleton className="h-2 w-[84%] rounded-sm" />
              </div>
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <Skeleton className="h-3 w-32 rounded-sm" />
                  <Skeleton className="h-2 w-14 rounded-sm" />
                </div>
                <Skeleton className="h-2 w-[90%] rounded-sm" />
                <Skeleton className="h-2 w-[74%] rounded-sm" />
              </div>
            </div>

            <div className="mt-auto grid grid-cols-2 gap-4 border-t border-border pt-4">
              <div className="space-y-2">
                <Skeleton className="h-2.5 w-16 rounded-sm" />
                <Skeleton className="h-2 w-24 rounded-sm" />
                <Skeleton className="h-2 w-20 rounded-sm" />
              </div>
              <div className="space-y-2">
                <Skeleton className="h-2.5 w-14 rounded-sm" />
                <Skeleton className="h-2 w-28 rounded-sm" />
                <Skeleton className="h-2 w-16 rounded-sm" />
              </div>
            </div>
          </div>
        ) : (
          <>
            <div className="mt-7">
              <h3 className="text-lg font-semibold tracking-tight text-foreground">
                Tu CV adaptado aparecerá acá
              </h3>
              <p className="mt-1.5 max-w-[44ch] text-xs leading-relaxed text-muted-foreground">
                Elegí tu perfil arriba a la izquierda, pegá la descripción del
                puesto y presioná Generar CV.
              </p>
            </div>

            <div className="mt-8 space-y-2.5">
              {lineWidths.map((width, index) => (
                <div
                  key={`${width}-${index}`}
                  className={cn(
                    "h-1.5 rounded-full",
                    index === 0 ? "bg-input" : "bg-muted",
                  )}
                  style={{ width }}
                />
              ))}
            </div>

            <div className="mt-auto grid grid-cols-2 gap-4 border-t border-border pt-4">
              <div className="space-y-1.5">
                <div className="h-2 w-16 rounded-full bg-muted" />
                <div className="h-1.5 w-24 rounded-full bg-muted/70" />
                <div className="h-1.5 w-20 rounded-full bg-muted/70" />
              </div>
              <div className="space-y-1.5">
                <div className="h-2 w-14 rounded-full bg-muted" />
                <div className="h-1.5 w-28 rounded-full bg-muted/70" />
                <div className="h-1.5 w-16 rounded-full bg-muted/70" />
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
