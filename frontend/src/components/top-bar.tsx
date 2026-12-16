import { FileCheck2 } from "lucide-react";

import { DoctorDialog } from "@/components/doctor-dialog";
import { ModelBadge } from "@/components/model-badge";
import type {
  ConfigResponse,
  StageRoutingConfig,
  StageRoutingPreset,
} from "@/types/cv-agent";

interface TopBarProps {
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
        <div className="flex items-center gap-2.5">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs">
            <FileCheck2 className="size-4" aria-hidden="true" />
          </div>
          <span className="text-base font-semibold tracking-tight text-foreground">
            buildfy
          </span>
        </div>

        <div className="flex items-center gap-2">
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
