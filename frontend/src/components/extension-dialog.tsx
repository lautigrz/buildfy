import { useCallback, useState } from "react";
import {
  Check,
  Copy,
  Eye,
  EyeOff,
  Globe,
  KeyRound,
  Loader2,
  Puzzle,
  RefreshCw,
} from "lucide-react";
import { toast } from "sonner";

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
import type { ExtensionConfigResponse } from "@/types/cv-agent";

function maskToken(token: string): string {
  const length = Math.min(Math.max(token.length, 24), 36);
  return "•".repeat(length);
}

export function ExtensionDialog() {
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [config, setConfig] = useState<ExtensionConfigResponse | null>(null);
  const [showToken, setShowToken] = useState(false);
  const [copiedField, setCopiedField] = useState<"url" | "token" | null>(null);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getCvAgentApi().getExtensionConfig();
      setConfig(data);
    } catch (error) {
      setConfig({
        ok: false,
        error:
          error instanceof Error
            ? error.message
            : "Error inesperado al cargar la configuración de la extensión.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  const handleOpenChange = useCallback(
    (nextOpen: boolean) => {
      setOpen(nextOpen);
      if (nextOpen) {
        setShowToken(false);
        setCopiedField(null);
        void loadConfig();
      }
    },
    [loadConfig],
  );

  const copyValue = useCallback(
    async (value: string, field: "url" | "token", successMessage: string) => {
      try {
        await navigator.clipboard.writeText(value);
        setCopiedField(field);
        toast.success(successMessage);
        window.setTimeout(() => {
          setCopiedField((current) => (current === field ? null : current));
        }, 1800);
      } catch {
        toast.error("No se pudo copiar al portapapeles.");
      }
    },
    [],
  );

  const serverUrl = config?.server_url ?? "http://127.0.0.1:8000";
  const token = config?.token ?? "";

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogTrigger asChild>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="btn-press h-8 gap-1.5 rounded-lg px-2.5 text-xs font-medium"
        >
          <Puzzle className="size-3.5 text-muted-foreground" aria-hidden="true" />
          <span className="hidden sm:inline">Extensión</span>
        </Button>
      </DialogTrigger>

      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-base">
            <Puzzle className="size-4 text-primary" aria-hidden="true" />
            Extensión del navegador
          </DialogTitle>
          <DialogDescription>
            Analizá ofertas en LinkedIn, Computrabajo, Bumeran, ZonaJobs, Indeed o
            Get on Board y envialas directo a buildfy.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          {loading ? (
            <div className="flex items-center justify-center gap-2.5 rounded-lg border border-border bg-muted/30 py-8 text-xs text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              Cargando configuración…
            </div>
          ) : config && !config.ok ? (
            <Alert variant="destructive">
              <AlertTitle>Error de configuración</AlertTitle>
              <AlertDescription>
                {config.error ?? "No se pudo obtener la configuración local."}
              </AlertDescription>
            </Alert>
          ) : config ? (
            <>
              <div className="space-y-2.5 rounded-lg border border-border bg-card p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-xs font-medium text-foreground">
                    <Globe className="size-3.5 text-muted-foreground" aria-hidden="true" />
                    Endpoint local
                  </span>
                  {config.active_profile && (
                    <Badge
                      variant="secondary"
                      className="h-5 px-1.5 text-[10px] font-medium"
                    >
                      Perfil: {config.active_profile}
                    </Badge>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <code className="min-w-0 flex-1 truncate rounded-md border border-border bg-muted/40 px-2.5 py-1.5 font-mono text-xs text-foreground">
                    {serverUrl}
                  </code>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() =>
                      void copyValue(
                        serverUrl,
                        "url",
                        "Endpoint copiado al portapapeles.",
                      )
                    }
                    className="h-8 shrink-0 gap-1.5 px-2.5 text-xs"
                  >
                    {copiedField === "url" ? (
                      <Check className="size-3.5 text-emerald-600 dark:text-emerald-400" />
                    ) : (
                      <Copy className="size-3.5" />
                    )}
                    Copiar
                  </Button>
                </div>

                <div className="pt-1">
                  <span className="flex items-center gap-1.5 text-xs font-medium text-foreground">
                    <KeyRound className="size-3.5 text-muted-foreground" aria-hidden="true" />
                    Token local
                  </span>
                  <div className="mt-1.5 flex items-center gap-1.5">
                    <code className="min-w-0 flex-1 truncate rounded-md border border-border bg-muted/40 px-2.5 py-1.5 font-mono text-xs text-foreground">
                      {token ? (showToken ? token : maskToken(token)) : "No disponible"}
                    </code>
                    <Button
                      type="button"
                      variant="outline"
                      size="icon"
                      onClick={() => setShowToken((prev) => !prev)}
                      disabled={!token}
                      aria-label={showToken ? "Ocultar token" : "Mostrar token"}
                      className="size-8 shrink-0"
                    >
                      {showToken ? (
                        <EyeOff className="size-3.5" />
                      ) : (
                        <Eye className="size-3.5" />
                      )}
                    </Button>
                    <Button
                      type="button"
                      variant="default"
                      size="sm"
                      disabled={!token}
                      onClick={() =>
                        void copyValue(
                          token,
                          "token",
                          "Token copiado al portapapeles.",
                        )
                      }
                      className="h-8 shrink-0 gap-1.5 px-2.5 text-xs"
                    >
                      {copiedField === "token" ? (
                        <Check className="size-3.5" />
                      ) : (
                        <Copy className="size-3.5" />
                      )}
                      Copiar token
                    </Button>
                  </div>
                </div>
              </div>

              <div className="rounded-lg border border-border bg-muted/25 p-3">
                <p className="text-xs font-semibold text-foreground">
                  Cómo instalar en Chrome, Edge o Brave
                </p>
                <ol className="mt-2 list-decimal space-y-1.5 pl-4 text-xs leading-relaxed text-muted-foreground">
                  <li>
                    Abrí{" "}
                    <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px] text-foreground">
                      chrome://extensions
                    </code>{" "}
                    (o{" "}
                    <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px] text-foreground">
                      edge://extensions
                    </code>
                    ) y activá <strong className="text-foreground">Modo desarrollador</strong>.
                  </li>
                  <li>
                    Hacé clic en{" "}
                    <strong className="text-foreground">Cargar descomprimida</strong> y
                    seleccioná la carpeta{" "}
                    <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px] text-foreground">
                      extension/
                    </code>{" "}
                    del proyecto.
                  </li>
                  <li>
                    Abrí la extensión en cualquier oferta laboral, pegá el{" "}
                    <strong className="text-foreground">token local</strong> y guardá para
                    conectar con este servidor.
                  </li>
                </ol>
              </div>
            </>
          ) : null}
        </div>

        <DialogFooter className="gap-2 sm:justify-between">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadConfig()}
            disabled={loading}
            className="gap-1.5"
          >
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
            Actualizar
          </Button>
          <Button type="button" size="sm" onClick={() => setOpen(false)}>
            Cerrar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
