import { FileCheck2 } from "lucide-react";

import { ModelBadge } from "@/components/model-badge";
import type { ConfigResponse } from "@/types/cv-agent";

interface TopBarProps {
  config: ConfigResponse | null;
  configLoading: boolean;
  provider: string | null;
  model: string | null;
  onProviderChange: (provider: string) => void;
  onModelChange: (model: string) => void;
  onRefreshConfig: () => void;
}

export function TopBar({
  config,
  configLoading,
  provider,
  model,
  onProviderChange,
  onModelChange,
  onRefreshConfig,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-20 border-b border-border bg-card/95 backdrop-blur-xs">
      <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-xs">
            <FileCheck2 className="size-4" aria-hidden="true" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-base font-semibold tracking-tight text-foreground">
              buildfy
            </span>
            <span className="hidden text-xs text-muted-foreground sm:inline">
              Generador ATS
            </span>
          </div>
        </div>

        <ModelBadge
          config={config}
          loading={configLoading}
          provider={provider}
          model={model}
          onProviderChange={onProviderChange}
          onModelChange={onModelChange}
          onRefresh={onRefreshConfig}
        />
      </div>
    </header>
  );
}
