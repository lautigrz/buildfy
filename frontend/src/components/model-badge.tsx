import { useState } from "react";
import {
  Check,
  ChevronDown,
  CircleAlert,
  Cpu,
  HelpCircle,
  Loader2,
  Minus,
  RefreshCw,
  Settings2,
  ShieldCheck,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Separator } from "@/components/ui/separator";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type {
  ConfigResponse,
  StageRoutingConfig,
  StageRoutingPreset,
} from "@/types/cv-agent";

const PROVIDERS = [
  "gemini",
  "anthropic",
  "openai",
  "deepseek",
  "openrouter",
  "ollama",
] as const;

interface PresetOption {
  id: StageRoutingPreset;
  label: string;
  description: string;
  disabled: boolean;
  disabledReason?: string;
}

function StageHelpTooltip({ text, label }: { text: string; label: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={label}
          className="inline-flex shrink-0 cursor-help items-center justify-center rounded-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/25"
        >
          <HelpCircle className="size-3.5" aria-hidden="true" />
        </button>
      </TooltipTrigger>
      <TooltipContent
        side="top"
        sideOffset={6}
        className="max-w-[260px] text-xs leading-relaxed"
      >
        {text}
      </TooltipContent>
    </Tooltip>
  );
}

interface ModelBadgeProps {
  config: ConfigResponse | null;
  loading: boolean;
  provider: string | null;
  model: string | null;
  stageRouting: StageRoutingConfig;
  onProviderChange: (provider: string) => void;
  onModelChange: (model: string) => void;
  onPresetChange: (preset: StageRoutingPreset) => void;
  onStageRoutingChange: (next: StageRoutingConfig) => void;
  onRefresh: () => void;
}

export function ModelBadge({
  config,
  loading,
  provider,
  model,
  stageRouting,
  onProviderChange,
  onModelChange,
  onPresetChange,
  onStageRoutingChange,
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

  const externalProviders = available.filter((p) => p !== "ollama");
  const hasExternal = externalProviders.length > 0;
  const ollamaInfo = config?.local?.ollama;
  const ollamaAvailable =
    available.includes("ollama") || Boolean(ollamaInfo?.available);
  const ollamaModelsCount =
    ollamaInfo?.models?.length ?? config?.models?.ollama?.length ?? 0;

  const analysisProvider = stageRouting.analysisProvider ?? "";
  const analysisModel = stageRouting.analysisModel ?? "";
  const analysisModelOptions = analysisProvider
    ? (config?.models?.[analysisProvider] ?? [])
    : [];

  const judgeProvider = stageRouting.judgeProvider ?? "";
  const judgeModel = stageRouting.judgeModel ?? "";
  const judgeModelOptions = judgeProvider
    ? (config?.models?.[judgeProvider] ?? [])
    : [];

  const [manualStageOpen, setManualStageOpen] = useState<boolean | null>(null);
  const [lastPreset, setLastPreset] = useState<StageRoutingPreset>(
    stageRouting.preset,
  );

  if (stageRouting.preset !== lastPreset) {
    setLastPreset(stageRouting.preset);
    if (
      stageRouting.preset === "custom" ||
      stageRouting.preset === "hybrid_local_analysis"
    ) {
      setManualStageOpen(true);
    }
  }

  const stageConfigOpen =
    manualStageOpen ??
    (stageRouting.preset === "custom" ||
      stageRouting.preset === "hybrid_local_analysis");

  const routingTag =
    stageRouting.preset === "hybrid_local_analysis"
      ? "Híbrido"
      : stageRouting.preset === "all_local" || selectedProvider === "ollama"
        ? "Local"
        : null;

  const presets: PresetOption[] = [
    {
      id: "all_external",
      label: "Todo externo",
      description: "Usa un proveedor externo para todas las etapas.",
      disabled: !hasExternal,
      disabledReason: "Requiere al menos un proveedor externo configurado.",
    },
    {
      id: "hybrid_local_analysis",
      label: "Híbrido: Pre-análisis local → Generación externa",
      description: "Pre-análisis con Ollama local y generación con modelo externo.",
      disabled: !(ollamaAvailable && hasExternal),
      disabledReason: !ollamaAvailable
        ? "Requiere Ollama local activo."
        : "Requiere al menos un proveedor externo configurado.",
    },
    {
      id: "all_local",
      label: "Todo local (Ollama)",
      description: "Ejecuta análisis y generación en tu equipo (sin juez por defecto).",
      disabled: !ollamaAvailable,
      disabledReason: "Requiere Ollama local activo.",
    },
    {
      id: "custom",
      label: "Personalizado por etapa",
      description: "Elegí proveedor y modelo específicos para cada etapa.",
      disabled: false,
    },
  ];

  const handleAnalysisProviderChange = (nextProvider: string) => {
    if (!nextProvider) {
      onStageRoutingChange({
        ...stageRouting,
        preset: "custom",
        analysisProvider: null,
        analysisModel: null,
      });
      return;
    }
    const firstModel = config?.models?.[nextProvider]?.[0] ?? null;
    onStageRoutingChange({
      ...stageRouting,
      preset: "custom",
      analysisProvider: nextProvider,
      analysisModel: firstModel,
    });
  };

  const handleJudgeProviderChange = (nextProvider: string) => {
    if (!nextProvider) {
      onStageRoutingChange({
        ...stageRouting,
        preset: "custom",
        judgeProvider: null,
        judgeModel: null,
      });
      return;
    }
    const firstModel = config?.models?.[nextProvider]?.[0] ?? null;
    onStageRoutingChange({
      ...stageRouting,
      preset: "custom",
      judgeProvider: nextProvider,
      judgeModel: firstModel,
    });
  };

  const hasCustomStageRouting = Boolean(analysisProvider || judgeProvider);
  const isJudgeSkippedByDefault =
    stageRouting.preset === "all_local" ||
    (!judgeProvider && selectedProvider === "ollama");

  const effectiveAnalysisLabel = analysisProvider
    ? `${analysisProvider} / ${analysisModel || analysisModelOptions[0] || "predeterminado"}`
    : selectedProvider
      ? `${selectedProvider} / ${displayModel}`
      : "—";

  const effectiveGenerationLabel = selectedProvider
    ? `${selectedProvider} / ${displayModel}`
    : "—";

  const effectiveJudgeLabel = judgeProvider
    ? `${judgeProvider} / ${judgeModel || judgeModelOptions[0] || "predeterminado"}`
    : isJudgeSkippedByDefault
      ? "Omitido (Ollama)"
      : selectedProvider
        ? `${selectedProvider} / ${displayModel}`
        : "—";

  const focusStageControl = (targetId: string, openStages: boolean) => {
    if (openStages && !stageConfigOpen) {
      setManualStageOpen(true);
    }
    requestAnimationFrame(() => {
      const el = document.getElementById(targetId);
      if (el instanceof HTMLElement) {
        el.scrollIntoView({ block: "nearest", behavior: "smooth" });
        el.focus();
      }
    });
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label="Elegir proveedor y modelo"
          className={cn(
            "btn-press group flex h-8 min-w-0 max-w-[16rem] items-center gap-2 rounded-lg border border-border bg-background px-2.5 text-left sm:max-w-[24rem]",
            "hover:border-input hover:bg-muted/60",
          )}
        >
          <span
            className={cn(
              "size-2 shrink-0 rounded-full",
              loading
                ? "animate-pulse bg-muted-foreground"
                : ok
                  ? "bg-emerald-500"
                  : "bg-destructive",
            )}
          />
          <span className="hidden shrink-0 text-xs text-muted-foreground sm:inline">
            Modelo
          </span>
          <span className="min-w-0 truncate font-mono text-xs text-foreground">
            {loading ? "Detectando…" : displayModel}
          </span>
          {!loading && ok && routingTag && (
            <span
              className={cn(
                "shrink-0 rounded border px-1.5 py-0.5 text-[10px] leading-none font-medium",
                routingTag === "Local"
                  ? "border-success/30 bg-success/10 text-success"
                  : "border-primary/25 bg-primary/10 text-primary",
              )}
            >
              {routingTag}
            </span>
          )}
          <Settings2 className="size-3.5 shrink-0 text-muted-foreground transition-colors group-hover:text-foreground" />
        </button>
      </PopoverTrigger>

      <PopoverContent
        align="end"
        sideOffset={8}
        className="w-[26rem] max-w-[calc(100vw-2rem)] max-h-[80vh] overflow-y-auto scroll-slim rounded-lg border-border bg-popover p-0 shadow-lg"
      >
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <p className="text-xs font-medium text-muted-foreground">
                Modelo activo
              </p>
              {!loading && ok && routingTag && (
                <Badge
                  variant="secondary"
                  className={cn(
                    "h-4 rounded px-1.5 text-[10px] font-medium",
                    routingTag === "Local"
                      ? "bg-success/15 text-success"
                      : "bg-primary/10 text-primary",
                  )}
                >
                  {routingTag}
                </Badge>
              )}
            </div>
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
                <div className="flex items-center gap-1.5">
                  <p className="text-xs font-medium text-foreground">
                    Estrategia por etapa
                  </p>
                  <StageHelpTooltip
                    label="Ayuda sobre estrategia de ejecución"
                    text="Elegí un preset rápido o configurá un proveedor y modelo distinto para cada etapa del pipeline."
                  />
                </div>
                <div
                  role="radiogroup"
                  aria-label="Estrategia por etapa"
                  className="grid gap-1.5"
                >
                  {presets.map((option) => {
                    const active = stageRouting.preset === option.id;
                    return (
                      <button
                        key={option.id}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        disabled={loading || option.disabled}
                        title={option.disabled ? option.disabledReason : undefined}
                        onClick={() => onPresetChange(option.id)}
                        className={cn(
                          "flex w-full items-start gap-2 rounded-lg border px-2.5 py-2 text-left transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15",
                          active
                            ? "border-primary/50 bg-primary/5"
                            : "border-border bg-background hover:bg-muted/50",
                          option.disabled &&
                            "cursor-not-allowed opacity-55 hover:bg-background",
                        )}
                      >
                        <span
                          className={cn(
                            "mt-0.5 flex size-3.5 shrink-0 items-center justify-center rounded-full border",
                            active
                              ? "border-primary bg-primary text-primary-foreground"
                              : "border-muted-foreground/40",
                          )}
                        >
                          {active && <Check className="size-2.5" />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block text-xs font-medium text-foreground">
                            {option.label}
                          </span>
                          <span className="mt-0.5 block text-[11px] leading-snug text-muted-foreground">
                            {option.disabled && option.disabledReason
                              ? option.disabledReason
                              : option.description}
                          </span>
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <Separator />

              <div className="space-y-1.5 rounded-lg border border-border bg-muted/20 p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[11px] font-medium text-foreground">
                    Resumen por etapa
                  </p>
                  <button
                    type="button"
                    onClick={() =>
                      focusStageControl("analysis-provider-select", true)
                    }
                    className="text-[11px] font-medium text-primary transition-colors hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/25"
                  >
                    Elegir modelo por etapa
                  </button>
                </div>
                <div className="grid gap-1">
                  {[
                    {
                      label: "Análisis",
                      value: effectiveAnalysisLabel,
                      targetId: "analysis-provider-select",
                      openStages: true,
                    },
                    {
                      label: "Generación",
                      value: effectiveGenerationLabel,
                      targetId: "provider-select",
                      openStages: false,
                    },
                    {
                      label: "Auditoría / Juez",
                      value: effectiveJudgeLabel,
                      targetId: "judge-provider-select",
                      openStages: true,
                    },
                  ].map((row) => (
                    <button
                      key={row.label}
                      type="button"
                      onClick={() =>
                        focusStageControl(row.targetId, row.openStages)
                      }
                      className="flex w-full items-center justify-between gap-2 rounded-md px-2 py-1 text-left transition-colors hover:bg-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/25"
                    >
                      <span className="shrink-0 text-[11px] text-muted-foreground">
                        {row.label}
                      </span>
                      <span className="min-w-0 truncate font-mono text-[11px] text-foreground">
                        {row.value}
                      </span>
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center gap-1.5">
                  <p className="text-xs font-medium text-muted-foreground">
                    Generación del CV
                  </p>
                  <StageHelpTooltip
                    label="Ayuda sobre generación del CV"
                    text="Redacta el resumen, selecciona tus experiencias/proyectos más relevantes y adapta cada bullet con trazabilidad. Conviene usar el modelo más preciso."
                  />
                </div>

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
              </div>

              <Collapsible
                open={stageConfigOpen}
                onOpenChange={setManualStageOpen}
                className="rounded-lg border border-border bg-muted/25"
              >
                <CollapsibleTrigger asChild>
                  <button
                    type="button"
                    className="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-muted/50"
                  >
                    <span className="flex items-center gap-2">
                      <span>Elegir modelo por etapa</span>
                      <Badge
                        variant="secondary"
                        className="h-4 rounded px-1.5 text-[10px] font-normal text-muted-foreground"
                      >
                        {hasCustomStageRouting ? "Personalizado" : "Heredado"}
                      </Badge>
                    </span>
                    <ChevronDown
                      className={cn(
                        "size-3.5 text-muted-foreground transition-transform",
                        stageConfigOpen && "rotate-180",
                      )}
                    />
                  </button>
                </CollapsibleTrigger>

                <CollapsibleContent className="space-y-3 border-t border-border px-3 py-3">
                  <div className="space-y-2">
                    <div className="flex items-center gap-1.5">
                      <p className="text-[11px] font-medium text-foreground">
                        Análisis y matching
                      </p>
                      <StageHelpTooltip
                        label="Ayuda sobre análisis y matching"
                        text="Extrae los requisitos de la oferta y calcula tu compatibilidad antes de redactar el CV. Podés usar Ollama local o un modelo rápido para ahorrar tokens."
                      />
                    </div>
                    <div className="grid gap-2">
                      <div className="relative">
                        <select
                          id="analysis-provider-select"
                          aria-label="Proveedor para análisis y matching"
                          value={analysisProvider}
                          onChange={(event) =>
                            handleAnalysisProviderChange(event.target.value)
                          }
                          disabled={loading || available.length === 0}
                          className="h-8 w-full appearance-none rounded-md border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                        >
                          <option value="">Igual que generación</option>
                          {available.map((name) => (
                            <option key={name} value={name}>
                              {name}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
                      </div>

                      <input
                        id="analysis-model-input"
                        aria-label="Modelo para análisis y matching"
                        type="text"
                        list="analysis-model-options"
                        value={analysisModel}
                        onChange={(event) =>
                          onStageRoutingChange({
                            ...stageRouting,
                            preset: "custom",
                            analysisModel: event.target.value,
                          })
                        }
                        disabled={loading || !analysisProvider}
                        placeholder={
                          analysisProvider
                            ? (analysisModelOptions[0] ?? "modelo")
                            : "Igual que generación"
                        }
                        spellCheck={false}
                        className="h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                      />
                      <datalist id="analysis-model-options">
                        {analysisModelOptions.map((name) => (
                          <option key={name} value={name} />
                        ))}
                      </datalist>
                    </div>
                  </div>

                  <Separator />

                  <div className="space-y-2">
                    <div className="flex items-center gap-1.5">
                      <p className="text-[11px] font-medium text-foreground">
                        Auditoría y Juez ATS
                      </p>
                      <StageHelpTooltip
                        label="Ayuda sobre auditoría y juez ATS"
                        text="Revisa el PDF final para detectar errores de fidelidad, evaluar el encaje ATS y autocorregir hallazgos críticos. Podés usar un modelo rápido o desactivarlo."
                      />
                    </div>
                    <div className="grid gap-2">
                      <div className="relative">
                        <select
                          id="judge-provider-select"
                          aria-label="Proveedor para auditoría y juez ATS"
                          value={judgeProvider}
                          onChange={(event) =>
                            handleJudgeProviderChange(event.target.value)
                          }
                          disabled={loading || available.length === 0}
                          className="h-8 w-full appearance-none rounded-md border border-input bg-background pr-7 pl-2.5 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                        >
                          <option value="">Igual que generación</option>
                          {available.map((name) => (
                            <option key={name} value={name}>
                              {name}
                            </option>
                          ))}
                        </select>
                        <ChevronDown className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
                      </div>

                      <input
                        id="judge-model-input"
                        aria-label="Modelo para auditoría y juez ATS"
                        type="text"
                        list="judge-model-options"
                        value={judgeModel}
                        onChange={(event) =>
                          onStageRoutingChange({
                            ...stageRouting,
                            preset: "custom",
                            judgeModel: event.target.value,
                          })
                        }
                        disabled={loading || !judgeProvider}
                        placeholder={
                          judgeProvider
                            ? (judgeModelOptions[0] ?? "modelo")
                            : "Igual que generación"
                        }
                        spellCheck={false}
                        className="h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground transition-colors outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                      />
                      <datalist id="judge-model-options">
                        {judgeModelOptions.map((name) => (
                          <option key={name} value={name} />
                        ))}
                      </datalist>
                    </div>
                  </div>
                </CollapsibleContent>
              </Collapsible>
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

          <div className="flex items-center justify-between gap-2 rounded-lg border border-border bg-muted/25 px-2.5 py-2">
            {ollamaInfo?.available ? (
              <>
                <div className="flex items-center gap-1.5">
                  <Badge
                    variant="secondary"
                    className="gap-1 rounded-md bg-success/15 px-2 py-0.5 text-[11px] font-medium text-success"
                  >
                    <Cpu className="size-3" />
                    Ollama local
                  </Badge>
                </div>
                <span className="text-[11px] text-muted-foreground">
                  {ollamaModelsCount}{" "}
                  {ollamaModelsCount === 1
                    ? "modelo detectado"
                    : "modelos detectados"}
                </span>
              </>
            ) : (
              <p className="text-[11px] leading-relaxed text-muted-foreground">
                Ollama local es opcional (
                <span className="font-mono">
                  {ollamaInfo?.base_url ?? "http://localhost:11434"}
                </span>
                ).
              </p>
            )}
          </div>

          <div className="flex items-start gap-2 rounded-lg border border-border/80 bg-muted/20 px-2.5 py-2 text-[11px] leading-relaxed text-muted-foreground">
            <ShieldCheck className="mt-0.5 size-3.5 shrink-0 text-success" />
            <p>
              Privacidad: tu email, teléfono y links personales no se envían a
              modelos externos.
            </p>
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
