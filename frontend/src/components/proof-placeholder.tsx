import { FileText, Loader2 } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const lineWidths = ["84%", "94%", "76%", "88%", "64%", "90%", "72%"];

export function ProofPlaceholder({ loading = false }: { loading?: boolean }) {
  return (
    <div className="w-full max-w-[440px]">
      <div
        className={cn(
          "sheet-shadow flex aspect-[210/297] flex-col rounded-lg border border-border bg-card p-6 sm:p-7",
          loading && "animate-pulse",
        )}
      >
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            {loading ? (
              <Loader2 className="size-3.5 animate-spin text-foreground" />
            ) : (
              <FileText className="size-3.5" />
            )}
            <span>
              {loading ? "Generando documento…" : "Vista previa del CV"}
            </span>
          </div>
          <span className="font-mono text-[11px] text-muted-foreground">
            A4 · 1 pág.
          </span>
        </div>

        <div className="mt-7">
          <h3 className="text-lg font-semibold tracking-tight text-foreground">
            {loading ? "Adaptando tu perfil al puesto" : "Tu CV adaptado aparecerá acá"}
          </h3>
          <p className="mt-1.5 max-w-[44ch] text-xs leading-relaxed text-muted-foreground">
            {loading
              ? "Seleccionando experiencia relevante, verificando keywords ATS y compilando el PDF con Typst."
              : "Elegí tu perfil arriba a la izquierda, pegá la descripción del puesto y presioná Generar CV."}
          </p>
        </div>

        <div className="mt-8 space-y-2.5">
          {lineWidths.map((width, index) =>
            loading ? (
              <Skeleton
                key={`${width}-${index}`}
                className="h-2.5 rounded-sm bg-muted"
                style={{ width }}
              />
            ) : (
              <div
                key={`${width}-${index}`}
                className={cn(
                  "h-1.5 rounded-full",
                  index === 0 ? "bg-input" : "bg-muted",
                )}
                style={{ width }}
              />
            ),
          )}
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
      </div>
    </div>
  );
}
