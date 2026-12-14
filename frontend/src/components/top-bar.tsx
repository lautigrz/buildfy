import { BookOpenCheck, Terminal } from "lucide-react";

import { Badge } from "@/components/ui/badge";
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
    <header className="relative z-20 border-b border-line bg-paper/95">
      <div className="mx-auto flex h-16 max-w-[1600px] items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="relative flex size-9 items-center justify-center border border-ink bg-paper-2">
            <span className="display text-[1.05rem] leading-none">CV</span>
            <span className="absolute -top-1 -right-1 size-2 bg-proof" />
          </div>
          <div>
            <div className="display text-[1.35rem] leading-none">Atelier</div>
            <div className="label mt-1 hidden sm:block">
              Taller de CV · local
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <div className="hidden items-center gap-2 md:flex">
            <Badge
              variant="outline"
              className="gap-1.5 rounded-none border-line bg-paper-2 px-2 py-1 font-mono text-[0.62rem] font-normal tracking-[0.12em] text-ink-2 uppercase"
            >
              <Terminal className="size-2.5" />
              CLI local
            </Badge>
            <Badge
              variant="outline"
              className="gap-1.5 rounded-none border-line bg-paper-2 px-2 py-1 font-mono text-[0.62rem] font-normal tracking-[0.12em] text-ink-2 uppercase"
            >
              <BookOpenCheck className="size-2.5" />
              Typst
            </Badge>
          </div>
          <div className="hidden h-6 w-px bg-line md:block" />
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
      </div>
    </header>
  );
}
