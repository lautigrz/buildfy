import { useState } from "react";
import {
  ArrowLeft,
  Check,
  FileText,
  LayoutGrid,
  Sparkles,
  ZoomIn,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import type { CvTemplateOption } from "@/types/cv-agent";

interface TemplateGalleryDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  templates: CvTemplateOption[];
  selectedTemplateId: string;
  canQuickSwitch?: boolean;
  isBusy?: boolean;
  onSelectTemplate: (templateId: string) => void;
}

function getPreviewUrl(tpl: CvTemplateOption): string {
  return (
    tpl.preview_url ?? `/api/templates/preview?id=${encodeURIComponent(tpl.id)}`
  );
}

export function TemplateGalleryDialog({
  open,
  onOpenChange,
  templates,
  selectedTemplateId,
  canQuickSwitch = false,
  isBusy = false,
  onSelectTemplate,
}: TemplateGalleryDialogProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [failedPreviews, setFailedPreviews] = useState<Record<string, boolean>>(
    {},
  );

  const expandedTemplate = expandedId
    ? (templates.find((tpl) => tpl.id === expandedId) ?? null)
    : null;

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) {
      setExpandedId(null);
    }
    onOpenChange(nextOpen);
  };

  const handleSelect = (templateId: string) => {
    setExpandedId(null);
    onSelectTemplate(templateId);
  };

  const markPreviewFailed = (templateId: string) => {
    setFailedPreviews((prev) =>
      prev[templateId] ? prev : { ...prev, [templateId]: true },
    );
  };

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="flex max-h-[90vh] w-full flex-col gap-0 overflow-hidden p-0 sm:max-w-5xl">
        {expandedTemplate ? (
          <>
            <DialogHeader className="shrink-0 border-b border-border px-5 py-4 pr-12">
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="btn-press -ml-2 h-7 gap-1.5 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
                  onClick={() => setExpandedId(null)}
                >
                  <ArrowLeft className="size-3.5" />
                  Volver a la galería
                </Button>
                <span className="text-border" aria-hidden="true">
                  /
                </span>
                <DialogTitle className="text-base font-semibold tracking-tight text-foreground">
                  {expandedTemplate.name}
                </DialogTitle>
                <Badge
                  variant="secondary"
                  className="rounded-md px-2 py-0 text-[11px] font-normal"
                >
                  {expandedTemplate.style}
                </Badge>
                {expandedTemplate.id === selectedTemplateId && (
                  <Badge className="rounded-md px-2 py-0 text-[11px] font-medium">
                    Activa
                  </Badge>
                )}
              </div>
              <DialogDescription className="text-xs leading-relaxed text-muted-foreground">
                {expandedTemplate.description}
              </DialogDescription>
            </DialogHeader>

            <div className="scroll-slim flex min-h-0 flex-1 items-center justify-center overflow-y-auto bg-muted/40 p-4 sm:p-6">
              {failedPreviews[expandedTemplate.id] ? (
                <div className="flex aspect-[210/297] max-h-[70vh] w-full max-w-md flex-col items-center justify-center gap-2.5 rounded-lg border border-border bg-white p-6 text-center shadow-sm">
                  <FileText className="size-10 text-muted-foreground/50" />
                  <p className="text-sm font-medium text-foreground">
                    Vista previa no disponible
                  </p>
                  <p className="max-w-[28ch] text-xs text-muted-foreground">
                    No se pudo cargar la miniatura de {expandedTemplate.name}.
                    Igualmente podés seleccionar este diseño.
                  </p>
                </div>
              ) : (
                <div className="overflow-hidden rounded-lg border border-border bg-white shadow-md">
                  <img
                    src={getPreviewUrl(expandedTemplate)}
                    alt={`Vista previa de ${expandedTemplate.name}`}
                    onError={() => markPreviewFailed(expandedTemplate.id)}
                    className="block max-h-[70vh] w-auto max-w-full object-contain"
                  />
                </div>
              )}
            </div>

            <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-border bg-card px-5 py-3">
              <div className="min-w-0 space-y-0.5">
                <p className="truncate font-mono text-[11px] text-muted-foreground">
                  {expandedTemplate.package}
                </p>
                {canQuickSwitch && (
                  <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                    <Sparkles className="size-3 shrink-0 text-primary" />
                    <span>
                      El cambio se aplica al CV generado al instante, sin volver
                      a llamar al LLM.
                    </span>
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="btn-press h-8 gap-1.5 rounded-lg px-3 text-xs"
                  onClick={() => setExpandedId(null)}
                >
                  <ArrowLeft className="size-3.5" />
                  Volver a la galería
                </Button>
                {expandedTemplate.id === selectedTemplateId ? (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled
                    className="h-8 gap-1.5 rounded-lg px-3 text-xs"
                  >
                    <Check className="size-3.5" />
                    Seleccionada
                  </Button>
                ) : (
                  <Button
                    type="button"
                    size="sm"
                    disabled={isBusy}
                    className="btn-press h-8 gap-1.5 rounded-lg px-3 text-xs font-medium"
                    onClick={() => handleSelect(expandedTemplate.id)}
                  >
                    Usar esta plantilla
                  </Button>
                )}
              </div>
            </div>
          </>
        ) : (
          <>
            <DialogHeader className="shrink-0 border-b border-border px-5 py-4 pr-12">
              <div className="flex items-center gap-2">
                <LayoutGrid className="size-4 text-muted-foreground" />
                <DialogTitle className="text-base font-semibold tracking-tight text-foreground">
                  Galería de plantillas
                </DialogTitle>
              </div>
              <DialogDescription className="text-xs leading-relaxed text-muted-foreground">
                Compará los diseños disponibles en formato A4 y hacé clic en la
                lupa para inspeccionar el detalle tipográfico antes de elegir.
                {canQuickSwitch && (
                  <span className="mt-1 block font-medium text-foreground/80">
                    El cambio se aplica al CV generado al instante, sin volver a
                    llamar al LLM.
                  </span>
                )}
              </DialogDescription>
            </DialogHeader>

            <div className="scroll-slim min-h-0 flex-1 overflow-y-auto px-5 py-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {templates.map((tpl) => {
                  const isActive = tpl.id === selectedTemplateId;
                  const failed = Boolean(failedPreviews[tpl.id]);
                  const previewUrl = getPreviewUrl(tpl);

                  return (
                    <article
                      key={tpl.id}
                      className={cn(
                        "group flex flex-col overflow-hidden rounded-xl border bg-card transition-colors",
                        isActive
                          ? "border-primary/60 ring-1 ring-primary/25"
                          : "border-border hover:border-input",
                      )}
                    >
                      <div className="relative aspect-[210/297] w-full overflow-hidden border-b border-border bg-white">
                        {failed ? (
                          <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-muted/30 p-4 text-center">
                            <FileText className="size-8 text-muted-foreground/50" />
                            <span className="text-xs font-medium text-muted-foreground">
                              Vista previa no disponible
                            </span>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setExpandedId(tpl.id)}
                            aria-label={`Ampliar vista previa de ${tpl.name}`}
                            className="block h-full w-full cursor-zoom-in p-1.5 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
                          >
                            <img
                              src={previewUrl}
                              alt={`Vista previa de ${tpl.name}`}
                              loading="lazy"
                              onError={() => markPreviewFailed(tpl.id)}
                              className="h-full w-full object-contain transition-transform duration-200 group-hover:scale-[1.015]"
                            />
                          </button>
                        )}

                        {isActive && (
                          <Badge className="pointer-events-none absolute top-2 left-2 rounded-md px-2 py-0.5 text-[10px] font-medium shadow-xs">
                            Activa
                          </Badge>
                        )}

                        <Button
                          type="button"
                          variant="secondary"
                          size="icon"
                          onClick={() => setExpandedId(tpl.id)}
                          aria-label={`Ampliar ${tpl.name}`}
                          title="Ampliar vista previa"
                          className="btn-press absolute top-2 right-2 size-7 rounded-lg border border-border/80 bg-card/90 text-foreground shadow-xs backdrop-blur-xs hover:bg-card"
                        >
                          <ZoomIn className="size-3.5" />
                        </Button>
                      </div>

                      <div className="flex flex-1 flex-col gap-2 p-3.5">
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="text-sm leading-snug font-semibold text-foreground">
                            {tpl.name}
                          </h3>
                          <Badge
                            variant="secondary"
                            className="shrink-0 rounded-md px-1.5 py-0 text-[10px] font-normal text-muted-foreground"
                          >
                            {tpl.style}
                          </Badge>
                        </div>

                        <p className="line-clamp-2 flex-1 text-xs leading-relaxed text-muted-foreground">
                          {tpl.description}
                        </p>

                        <p className="truncate font-mono text-[10px] text-muted-foreground/80">
                          {tpl.package}
                        </p>

                        <div className="pt-1">
                          {isActive ? (
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              disabled
                              className="h-8 w-full gap-1.5 rounded-lg text-xs"
                            >
                              <Check className="size-3.5" />
                              Seleccionada
                            </Button>
                          ) : (
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => handleSelect(tpl.id)}
                              className="btn-press h-8 w-full rounded-lg text-xs font-medium hover:border-primary hover:bg-primary hover:text-primary-foreground"
                            >
                              Usar diseño
                            </Button>
                          )}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
