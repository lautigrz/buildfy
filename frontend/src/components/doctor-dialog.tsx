import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  RefreshCw,
  Stethoscope,
  XCircle,
} from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { getCvAgentApi } from "@/lib/browser-api";
import type { DoctorCheckStatus, DoctorReport } from "@/types/cv-agent";

function statusMeta(status: DoctorCheckStatus) {
  if (status === "ok") {
    return {
      label: "OK",
      variant: "secondary" as const,
      badgeClass: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
      Icon: CheckCircle2,
      iconClass: "text-emerald-600 dark:text-emerald-400",
    };
  }
  if (status === "warning") {
    return {
      label: "Advertencia",
      variant: "outline" as const,
      badgeClass: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
      Icon: AlertTriangle,
      iconClass: "text-amber-600 dark:text-amber-400",
    };
  }
  return {
    label: "Error",
    variant: "destructive" as const,
    badgeClass: "border-destructive/30 bg-destructive/10 text-destructive",
    Icon: XCircle,
    iconClass: "text-destructive",
  };
}

export function DoctorDialog() {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<DoctorReport | null>(null);

  const runChecks = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getCvAgentApi().runDoctor();
      setReport(data);
    } catch (error) {
      setReport({
        ok: false,
        checks: [],
        summary: "No se pudo ejecutar el diagnóstico.",
        error:
          error instanceof Error
            ? error.message
            : "Error inesperado al diagnosticar el entorno.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (open) {
      void runChecks();
    }
  }, [open, runChecks]);

  const errorCount =
    report?.checks.filter((item) => item.status === "error").length ?? 0;
  const warningCount =
    report?.checks.filter((item) => item.status === "warning").length ?? 0;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="btn-press h-8 gap-1.5 rounded-lg px-2.5 text-xs font-medium"
        >
          <Stethoscope className="size-3.5 text-muted-foreground" aria-hidden="true" />
          <span className="hidden sm:inline">Diagnóstico</span>
        </Button>
      </DialogTrigger>

      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-base">
            <Stethoscope className="size-4 text-primary" aria-hidden="true" />
            Diagnóstico del entorno
          </DialogTitle>
          <DialogDescription>
            Verifica Python, Typst, lectura de PDFs, claves API y perfiles válidos.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          {loading ? (
            <div className="flex items-center justify-center gap-2.5 rounded-lg border border-border bg-muted/30 py-8 text-xs text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              Ejecutando verificaciones…
            </div>
          ) : report ? (
            <>
              {report.error && report.checks.length === 0 ? (
                <Alert variant="destructive">
                  <AlertTitle>Error de diagnóstico</AlertTitle>
                  <AlertDescription>{report.error}</AlertDescription>
                </Alert>
              ) : (
                <Alert
                  variant={errorCount > 0 ? "destructive" : "default"}
                  className={
                    errorCount === 0 && warningCount === 0
                      ? "border-emerald-500/30 bg-emerald-500/5"
                      : undefined
                  }
                >
                  <AlertTitle className="text-xs font-semibold">
                    {errorCount > 0
                      ? "Hay componentes con error"
                      : warningCount > 0
                        ? "Entorno operativo con advertencias"
                        : "Todo listo para generar CVs"}
                  </AlertTitle>
                  <AlertDescription className="text-xs">
                    {report.summary || "Verificación completada."}
                  </AlertDescription>
                </Alert>
              )}

              {report.checks.length > 0 && (
                <ul className="max-h-80 space-y-2 overflow-y-auto pr-1">
                  {report.checks.map((check) => {
                    const meta = statusMeta(check.status);
                    const StatusIcon = meta.Icon;
                    return (
                      <li
                        key={check.id}
                        className="flex items-start gap-2.5 rounded-lg border border-border bg-card p-2.5"
                      >
                        <StatusIcon
                          className={`mt-0.5 size-4 shrink-0 ${meta.iconClass}`}
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-medium text-foreground">
                              {check.label}
                            </span>
                            <Badge
                              variant={meta.variant}
                              className={`h-5 px-1.5 text-[10px] font-medium ${meta.badgeClass}`}
                            >
                              {meta.label}
                            </Badge>
                          </div>
                          {check.detail && (
                            <p className="mt-1 text-[11px] leading-relaxed break-words text-muted-foreground">
                              {check.detail}
                            </p>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </>
          ) : null}
        </div>

        <DialogFooter className="gap-2 sm:justify-between">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void runChecks()}
            disabled={loading}
            className="gap-1.5"
          >
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
            Volver a verificar
          </Button>
          <Button type="button" size="sm" onClick={() => setOpen(false)}>
            Cerrar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
