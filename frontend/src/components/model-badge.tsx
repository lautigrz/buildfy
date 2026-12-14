import {
  Check,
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
  const displayModel = selectedModel || "sin configurar";
  const displayProvider = selectedProvider || "—";

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label="Elegir proveedor y modelo"
          className={cn(
            "group flex min-w-0 max-w-[12rem] items-center gap-2 border border-line bg-paper-2 px-3 py-2 text-left transition-colors sm:max-w-[22rem]",
            "hover:border-line-strong focus-visible:border-proof",
          )}
        >
          <span
            className={cn(
              "size-1.5 shrink-0",
              ok ? "bg-ink" : "bg-proof",
              loading && "animate-pulse",
            )}
          />
          <span className="label hidden shrink-0 !text-ink-3 sm:block">
            Modelo
          </span>
          <span className="min-w-0 truncate font-mono text-[0.7rem] text-ink">
            {loading ? "detectando…" : ok ? displayModel : "sin configurar"}
          </span>
          <Settings2 className="size-3.5 shrink-0 text-ink-3 transition-colors group-hover:text-ink" />
        </button>
      </PopoverTrigger>

      <PopoverContent
        align="end"
        sideOffset={8}
        className="w-[23rem] max-w-[calc(100vw-2rem)] rounded-none border-line bg-paper-2 p-0"
      >
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <div className="min-w-0">
            <p className="label">Modelo en uso</p>
            <p className="mt-1 truncate font-mono text-[0.72rem] text-ink">
              {loading ? "detectando…" : ok ? displayModel : "sin configurar"}
            </p>
            <p className="mt-0.5 font-mono text-[0.62rem] text-ink-3">
              {loading ? "—" : ok ? displayProvider : "—"}
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="rounded-none text-ink-2 hover:bg-paper-3 hover:text-ink"
            onClick={onRefresh}
            aria-label="Volver a detectar los proveedores"
          >
            <RefreshCw className={cn("size-3.5", loading && "animate-spin")} />
          </Button>
        </div>

        <div className="space-y-4 p-4">
          {ok ? (
            <>
              <div className="space-y-2">
                <label
                  htmlFor="provider-select"
                  className="label block"
                >
                  Proveedor
                </label>
                <select
                  id="provider-select"
                  value={selectedProvider}
                  onChange={(event) => onProviderChange(event.target.value)}
                  disabled={loading || available.length === 0}
                  className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none focus:border-proof disabled:text-ink-3"
                >
                  {available.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-2">
                <label htmlFor="model-input" className="label block">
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
                  className="w-full border border-line bg-paper px-2 py-2 font-mono text-[0.72rem] text-ink outline-none placeholder:text-ink-3 focus:border-proof disabled:text-ink-3"
                />
                <datalist id="model-options">
                  {modelOptions.map((name) => (
                    <option key={name} value={name} />
                  ))}
                </datalist>
                <p className="font-mono text-[0.6rem] leading-5 text-ink-3">
                  Elegí una sugerencia o escribí el slug exacto del modelo.
                </p>
              </div>
            </>
          ) : (
            <div className="flex gap-2 border border-proof/40 bg-proof-soft/40 p-3 text-[0.72rem] text-ink-2">
              <CircleAlert className="mt-0.5 size-4 shrink-0 text-proof-deep" />
              <div className="space-y-1">
                <p className="font-mono text-ink">No hay modelo configurado.</p>
                <p>
                  {config?.error ??
                    "Definí una API key antes de abrir la aplicación."}
                </p>
              </div>
            </div>
          )}

          <Separator className="bg-line" />

          <div>
            <p className="label mb-2">Proveedores disponibles</p>
            <div className="flex flex-wrap gap-1.5">
              {PROVIDERS.map((name) => {
                const isAvailable = available.includes(name);
                return (
                  <Badge
                    key={name}
                    variant="outline"
                    className={cn(
                      "gap-1 rounded-none border-line bg-paper px-2 py-1 font-mono text-[0.65rem] font-normal tracking-[0.08em] text-ink-2 uppercase",
                      isAvailable && "border-ink/30 text-ink",
                    )}
                  >
                    {isAvailable ? (
                      <Check className="size-2.5" />
                    ) : (
                      <Minus className="size-2.5 text-ink-3" />
                    )}
                    {name}
                  </Badge>
                );
              })}
            </div>
          </div>

          <p className="text-[0.68rem] leading-5 text-ink-3">
            La selección se aplica a la próxima generación. Las API keys se leen
            del entorno al iniciar Electron.
          </p>
        </div>

        {loading && (
          <div className="flex items-center gap-2 border-t border-line px-4 py-2 text-[0.68rem] text-ink-3">
            <Loader2 className="size-3 animate-spin" />
            Consultando el entorno local…
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}
