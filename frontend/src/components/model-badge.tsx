import {
  Check,
  ChevronDown,
  CircleAlert,
  Loader2,
  Minus,
  RefreshCw,
  Settings2,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import type { ConfigResponse } from "@/types/cv-agent";

const PROVIDERS = [
  "gemini",
  "anthropic",
  "openai",
  "deepseek",
  "openrouter",
] as const;

interface ModelBadgeProps {
  config: ConfigResponse | null;
  loading: boolean;
  provider: string | null;
  model: string | null;
  onProviderChange: (provider: string) => void;
  onModelChange: (model: string) => void;
  onRefresh: () => void;
}

export function ModelBadge({
  config,
  loading,
  provider,
  model,
  onProviderChange,
  onModelChange,
  onRefresh,
}: ModelBadgeProps) {
  const ok = Boolean(config?.ok);
  const available = config?.available ?? [];
  const selectedProvider = provider ?? config?.provider ?? "";
  const selectedModel = model ?? config?.model ?? "";
  const modelOptions = selectedProvider
    ? (config?.models?.[selectedProvider] ?? [])
    : [];
  const displayModel = selectedModel || "Sin configurar";
  const displayProvider = selectedProvider || "—";

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label="Elegir proveedor y modelo"
          className={cn(
            "btn-press group flex h-8 min-w-0 max-w-[14rem] items-center gap-2 rounded-lg border border-border bg-background px-2.5 text-left sm:max-w-[22rem]",
            "hover:border-input hover:bg-muted/60",
          )}
        >
          <span
            className={cn(
              "size-2 shrink-0 rounded-full",
              loading
                ? "animate-pulse bg-muted-foreground"
                : ok
                  ? "bg-success"
                  : "bg-destructive",
            )}
          />
          <span className="hidden shrink-0 text-xs text-muted-foreground sm:inline">
            Modelo
          </span>
          <span className="min-w-0 truncate font-mono text-xs text-foreground">
            {loading ? "Detectando…" : displayModel}
          </span>
          <Settings2 className="size-3.5 shrink-0 text-muted-foreground transition-colors group-hover:text-foreground" />
        </button>
      </PopoverTrigger>

      <PopoverContent
        align="end"
        sideOffset={8}
        className="w-[22rem] max-w-[calc(100vw-2rem)] rounded-lg border-border bg-popover p-0 shadow-lg"
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="min-w-0">
            <p className="text-xs font-medium text-muted-foreground">
              Modelo activo
            </p>
            <p className="mt-0.5 truncate font-mono text-xs font-medium text-foreground">
              {loading ? "Detectando…" : displayModel}
            </p>
            <p className="mt-0.5 text-[11px] text-muted-foreground capitalize">
              {loading ? "—" : displayProvider}
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={onRefresh}
            aria-label="Volver a detectar los proveedores"
          >
            <RefreshCw className={cn("size-3.5", loading && "animate-spin")} />
          </Button>
        </div>

        <div className="space-y-3.5 p-4">
          {ok ? (
            <>
              <div className="space-y-1.5">
                <label
                  htmlFor="provider-select"
                  className="block text-xs font-medium text-foreground"
                >
                  Proveedor
                </label>
                <div className="relative">
                  <select
                    id="provider-select"
                    value={selectedProvider}
                    onChange={(event) => onProviderChange(event.target.value)}
                    disabled={loading || available.length === 0}
                    className="h-9 w-full appearance-none rounded-lg border border-input bg-background pr-8 pl-3 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                  >
                    {available.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown className="pointer-events-none absolute top-1/2 right-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
                </div>
              </div>

              <div className="space-y-1.5">
                <label
                  htmlFor="model-input"
                  className="block text-xs font-medium text-foreground"
                >
                  Modelo
                </label>
                <input
                  id="model-input"
                  type="text"
                  list="model-options"
                  value={selectedModel}
                  onChange={(event) => onModelChange(event.target.value)}
                  disabled={loading || available.length === 0}
                  placeholder={modelOptions[0] ?? "modelo"}
                  spellCheck={false}
                  className="h-9 w-full rounded-lg border border-input bg-background px-3 font-mono text-xs text-foreground transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                />
                <datalist id="model-options">
                  {modelOptions.map((name) => (
                    <option key={name} value={name} />
                  ))}
                </datalist>
                <p className="text-[11px] leading-relaxed text-muted-foreground">
                  Elegí una sugerencia o escribí el slug exacto del modelo.
                </p>
              </div>
            </>
          ) : (
            <div className="flex gap-2.5 rounded-lg border border-destructive/25 bg-destructive-soft p-3 text-xs text-foreground">
              <CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" />
              <div className="space-y-1">
                <p className="font-medium">No hay modelo configurado</p>
                <p className="text-muted-foreground">
                  {config?.error ??
                    "Definí una API key antes de abrir la aplicación."}
                </p>
              </div>
            </div>
          )}

          <Separator />

          <div>
            <p className="mb-2 text-xs font-medium text-muted-foreground">
              Proveedores detectados
            </p>
            <div className="flex flex-wrap gap-1.5">
              {PROVIDERS.map((name) => {
                const isAvailable = available.includes(name);
                return (
                  <Badge
                    key={name}
                    variant={isAvailable ? "secondary" : "outline"}
                    className={cn(
                      "gap-1 rounded-md px-2 py-0.5 font-mono text-[11px] font-normal",
                      !isAvailable && "text-muted-foreground opacity-65",
                    )}
                  >
                    {isAvailable ? (
                      <Check className="size-2.5 text-success" />
                    ) : (
                      <Minus className="size-2.5" />
                    )}
                    {name}
                  </Badge>
                );
              })}
            </div>
          </div>

          <p className="text-[11px] leading-relaxed text-muted-foreground">
            El cambio aplica en la próxima generación.
          </p>
        </div>

        {loading && (
          <div className="flex items-center gap-2 border-t border-border px-4 py-2 text-xs text-muted-foreground">
            <Loader2 className="size-3 animate-spin" />
            Consultando entorno local…
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
