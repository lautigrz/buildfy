import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Check,
  FileText,
  LayoutGrid,
  Maximize2,
  Sparkles,
  ZoomIn,
  ZoomOut,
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

const MIN_ZOOM = 75;
const MAX_ZOOM = 125;
const ZOOM_STEP = 25;
const BASE_WIDTH_PX = 680;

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
  const [zoomMode, setZoomMode] = useState<"fit" | "manual">("fit");
  const [zoomPercent, setZoomPercent] = useState<number>(100);
  const [failedPreviews, setFailedPreviews] = useState<Record<string, boolean>>(
    {},
  );
  const galleryScrollRef = useRef<HTMLDivElement | null>(null);
  const savedScrollTopRef = useRef<number>(0);

  const expandedTemplate = expandedId
    ? (templates.find((tpl) => tpl.id === expandedId) ?? null)
    : null;

  const openExpanded = (templateId: string) => {
    savedScrollTopRef.current = galleryScrollRef.current?.scrollTop ?? 0;
    setExpandedId(templateId);
    setZoomMode("fit");
    setZoomPercent(100);
  };

  const closeExpanded = () => {
    setExpandedId(null);
    setZoomMode("fit");
    setZoomPercent(100);
  };

  const handleOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) {
      savedScrollTopRef.current = 0;
      closeExpanded();
    }
    onOpenChange(nextOpen);
  };

  useLayoutEffect(() => {
    if (!open || expandedId !== null) return;
    if (galleryScrollRef.current) {
      galleryScrollRef.current.scrollTop = savedScrollTopRef.current;
    }
  }, [expandedId, open]);

  const handleSelect = (templateId: string) => {
    closeExpanded();
    onSelectTemplate(templateId);
  };

  const markPreviewFailed = (templateId: string) => {
    setFailedPreviews((prev) =>
      prev[templateId] ? prev : { ...prev, [templateId]: true },
    );
  };

  const zoomIn = useCallback(() => {
    setZoomMode("manual");
    setZoomPercent((prev) => Math.min(MAX_ZOOM, prev + ZOOM_STEP));
  }, []);

  const zoomOut = useCallback(() => {
    setZoomMode("manual");
    setZoomPercent((prev) => Math.max(MIN_ZOOM, prev - ZOOM_STEP));
  }, []);

  const resetFit = useCallback(() => {
    setZoomMode("fit");
    setZoomPercent(100);
  }, []);

  const toggleClickZoom = () => {
    if (zoomMode === "fit" || zoomPercent < MAX_ZOOM) {
      setZoomMode("manual");
      setZoomPercent(MAX_ZOOM);
    } else {
      resetFit();
    }
  };

  useEffect(() => {
    if (!open || !expandedId) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "+" || event.key === "=") {
        event.preventDefault();
        zoomIn();
      } else if (event.key === "-" || event.key === "_") {
        event.preventDefault();
        zoomOut();
      } else if (event.key === "0") {
        event.preventDefault();
        resetFit();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [expandedId, open, resetFit, zoomIn, zoomOut]);

  return (
    <Dialog open={open} onOpenChange={handleOpenChange}>
      <DialogContent className="flex max-h-[92vh] w-full flex-col gap-0 overflow-hidden p-0 sm:max-w-5xl">
        {expandedTemplate ? (
          <>
            <DialogHeader className="shrink-0 border-b border-border px-5 py-3.5 pr-12">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="btn-press -ml-2 h-7 gap-1.5 rounded-md px-2 text-xs text-muted-foreground hover:text-foreground"
                    onClick={closeExpanded}
                  >
                    <ArrowLeft className="size-3.5" />
                    Volver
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

                {!failedPreviews[expandedTemplate.id] && (
                  <div
                    className="flex items-center gap-1 rounded-lg border border-border bg-muted/40 p-0.5"
                    role="group"
                    aria-label="Controles de zoom"
                  >
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      className="size-7 rounded-md"
                      onClick={zoomOut}
                      disabled={zoomMode === "manual" && zoomPercent <= MIN_ZOOM}
                      aria-label="Alejar"
                      title="Alejar (-)"
                    >
                      <ZoomOut className="size-3.5" />
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="h-7 min-w-[3.5rem] rounded-md px-2 font-mono text-[11px] tabular-nums"
                      onClick={resetFit}
                      title="Ajustar a la ventana (0)"
                    >
                      {zoomMode === "fit" ? "Ajustar" : `${zoomPercent}%`}
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-sm"
                      className="size-7 rounded-md"
                      onClick={zoomIn}
                      disabled={zoomMode === "manual" && zoomPercent >= MAX_ZOOM}
                      aria-label="Acercar"
                      title="Acercar (+)"
                    >
                      <ZoomIn className="size-3.5" />
                    </Button>
                    {zoomMode === "manual" && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        className="size-7 rounded-md"
                        onClick={resetFit}
                        aria-label="Ajustar página completa"
                        title="Ajustar página completa (0)"
                      >
                        <Maximize2 className="size-3.5" />
                      </Button>
                    )}
                  </div>
                )}
              </div>
              <DialogDescription className="text-xs leading-relaxed text-muted-foreground">
                {expandedTemplate.description} · Hacé clic en la hoja o usá los
                controles (+ / −) para acercar el detalle tipográfico.
              </DialogDescription>
            </DialogHeader>

            <div className="scroll-slim min-h-0 flex-1 overflow-auto bg-muted/40 p-4 sm:p-6">
              {failedPreviews[expandedTemplate.id] ? (
                <div className="mx-auto flex aspect-[210/297] max-h-[68vh] w-full max-w-md flex-col items-center justify-center gap-2.5 rounded-lg border border-border bg-white p-6 text-center shadow-sm">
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
                <div className="flex min-w-full justify-center">
                  <button
                    type="button"
                    onClick={toggleClickZoom}
                    aria-label={
                      zoomMode === "fit" || zoomPercent < MAX_ZOOM
                        ? `Acercar vista previa de ${expandedTemplate.name}`
                        : `Ajustar vista previa de ${expandedTemplate.name}`
                    }
                    className={cn(
                      "block shrink-0 overflow-hidden rounded-lg border border-border bg-white shadow-md outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      zoomMode === "fit" || zoomPercent < MAX_ZOOM
                        ? "cursor-zoom-in"
                        : "cursor-zoom-out",
                    )}
                    style={
                      zoomMode === "manual"
                        ? {
                            width: `${Math.round((BASE_WIDTH_PX * zoomPercent) / 100)}px`,
                          }
                        : undefined
                    }
                  >
                    <img
                      src={getPreviewUrl(expandedTemplate)}
                      alt={`Vista previa de ${expandedTemplate.name}`}
                      onError={() => markPreviewFailed(expandedTemplate.id)}
                      className={cn(
                        "block select-none",
                        zoomMode === "fit"
                          ? "max-h-[68vh] w-auto max-w-full object-contain"
                          : "h-auto w-full",
                      )}
                    />
                  </button>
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
                  onClick={closeExpanded}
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
                Compará los diseños disponibles en formato A4 y hacé clic en
                cualquier hoja para abrirla con zoom.
                {canQuickSwitch && (
                  <span className="mt-1 block font-medium text-foreground/80">
                    El cambio se aplica al CV generado al instante, sin volver a
                    llamar al LLM.
                  </span>
                )}
              </DialogDescription>
            </DialogHeader>

            <div
              ref={galleryScrollRef}
              className="scroll-slim min-h-0 flex-1 overflow-y-auto px-5 py-4"
            >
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
                      <div className="relative flex aspect-[210/297] w-full items-start justify-center overflow-hidden border-b border-border bg-muted/30 p-2">
                        {failed ? (
                          <div className="flex h-full w-full flex-col items-center justify-center gap-2 rounded-md border border-border bg-white p-4 text-center">
                            <FileText className="size-8 text-muted-foreground/50" />
                            <span className="text-xs font-medium text-muted-foreground">
                              Vista previa no disponible
                            </span>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => openExpanded(tpl.id)}
                            aria-label={`Ampliar vista previa de ${tpl.name}`}
                            className="flex h-full w-full cursor-zoom-in items-start justify-center overflow-hidden rounded-md border border-border/70 bg-white text-left shadow-xs outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <img
                              src={previewUrl}
                              alt={`Vista previa de ${tpl.name}`}
                              loading="lazy"
                              onError={() => markPreviewFailed(tpl.id)}
                              className="h-full w-full object-contain object-top transition-transform duration-200 group-hover:scale-[1.015]"
                            />
                          </button>
                        )}

                        {isActive && (
                          <Badge className="pointer-events-none absolute bottom-3 left-3 rounded-md px-2 py-0.5 text-[10px] font-medium shadow-xs">
                            Activa
                          </Badge>
                        )}

                        <Button
                          type="button"
                          variant="secondary"
                          size="icon"
                          onClick={() => openExpanded(tpl.id)}
                          aria-label={`Ampliar ${tpl.name}`}
                          title="Ampliar con zoom"
                          className="btn-press absolute right-3 bottom-3 size-7 rounded-lg border border-border/80 bg-card/95 text-foreground shadow-xs backdrop-blur-xs hover:bg-card"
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
                              className="btn-press h-8 w-full rounded-lg text-xs font-medium hover:border-black! hover:bg-black! hover:text-white!"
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
