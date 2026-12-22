import { Briefcase, FileCheck2, FileText } from "lucide-react";

import { DoctorDialog } from "@/components/doctor-dialog";
import { ExtensionDialog } from "@/components/extension-dialog";
import { ModelBadge } from "@/components/model-badge";
import { cn } from "@/lib/utils";
import type {
  ConfigResponse,
  StageRoutingConfig,
  StageRoutingPreset,
} from "@/types/cv-agent";

export type AppView = "generator" | "explorer";

interface TopBarProps {
  activeView: AppView;
  onViewChange: (view: AppView) => void;
  config: ConfigResponse | null;
  configLoading: boolean;
  provider: string | null;
  model: string | null;
  stageRouting: StageRoutingConfig;
  onProviderChange: (provider: string) => void;
  onModelChange: (model: string) => void;
  onPresetChange: (preset: StageRoutingPreset) => void;
  onStageRoutingChange: (next: StageRoutingConfig) => void;
  onRefreshConfig: () => void;
}

export function TopBar({
  activeView,
  onViewChange,
  config,
  configLoading,
  provider,
  model,
  stageRouting,
  onProviderChange,
  onModelChange,
  onPresetChange,
  onStageRoutingChange,
  onRefreshConfig,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-card/95 backdrop-blur-xs">
      <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs">
              <FileCheck2 className="size-4" aria-hidden="true" />
            </div>
            <span className="text-base font-semibold tracking-tight text-foreground">
              buildfy
            </span>
          </div>

          <nav
            aria-label="Vistas principales"
            className="inline-flex items-center rounded-lg border border-border bg-muted/60 p-0.5"
          >
            <button
              type="button"
              onClick={() => onViewChange("generator")}
              aria-pressed={activeView === "generator"}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                activeView === "generator"
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              <FileText className="size-3.5" aria-hidden="true" />
              <span>Generador</span>
            </button>
            <button
              type="button"
              onClick={() => onViewChange("explorer")}
              aria-pressed={activeView === "explorer"}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                activeView === "explorer"
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Briefcase className="size-3.5" aria-hidden="true" />
              <span>Explorar ofertas</span>
            </button>
          </nav>
        </div>

        <div className="flex items-center gap-2">
          <ExtensionDialog />
          <DoctorDialog />
          <ModelBadge
            config={config}
            loading={configLoading}
            provider={provider}
            model={model}
            stageRouting={stageRouting}
            onProviderChange={onProviderChange}
            onModelChange={onModelChange}
            onPresetChange={onPresetChange}
            onStageRoutingChange={onStageRoutingChange}
            onRefresh={onRefreshConfig}
          />
        </div>
      </div>
    </header>
  );
}
