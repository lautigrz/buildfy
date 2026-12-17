import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Download,
  ExternalLink,
  FolderOpen,
  LayoutGrid,
  LayoutTemplate,
  Loader2,
  PencilLine,
  ScanSearch,
} from "lucide-react";

import { PdfViewer } from "@/components/pdf-viewer";
import { ProofPlaceholder } from "@/components/proof-placeholder";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { CvResult, CvTemplateOption } from "@/types/cv-agent";

interface ProofPanelProps {
  pdfBytes: Uint8Array | null;
  fileName: string | null;
  downloadName: string;
  onDownloadNameChange: (value: string) => void;
  isGenerating: boolean;
  isAnalyzing?: boolean;
  isRerendering?: boolean;
  canEdit?: boolean;
  isEditing?: boolean;
  onEdit?: () => void;
  templates?: CvTemplateOption[];
  templateId?: string;
  onQuickTemplateChange?: (nextId: string) => void;
  onOpenTemplateGallery?: () => void;
  hasPreAnalysis?: boolean;
  onShowPreAnalysis?: () => void;
  result: CvResult | null;
  onDownload: () => void;
  onOpen: () => void;
  onReveal: () => void;
}

export function ProofPanel({
  pdfBytes,
  fileName,
  downloadName,
  onDownloadNameChange,
  isGenerating,
  isAnalyzing = false,
  isRerendering = false,
  canEdit = false,
  isEditing = false,
  onEdit,
  templates,
  templateId,
  onQuickTemplateChange,
  onOpenTemplateGallery,
  hasPreAnalysis = false,
  onShowPreAnalysis,
  result,
  onDownload,
  onOpen,
  onReveal,
}: ProofPanelProps) {
  const [pageCount, setPageCount] = useState<number | null>(null);
  const hasPdf = Boolean(pdfBytes && fileName);

  const statusPill = result
    ? result.ats_passed
      ? {
          icon: CheckCircle2,
          label: `ATS ${result.ats_score}/100`,
          className: "border-success/25 bg-success-soft text-success",
        }
      : {
          icon: CircleAlert,
          label: `Revisar ATS · ${result.ats_score}/100`,
          className: "border-warning/30 bg-warning-soft text-warning",
        }
    : null;

  return (
    <section
      className="flex min-h-[65vh] flex-col bg-muted lg:h-full lg:min-h-0 lg:overflow-hidden"
      aria-labelledby="proof-title"
    >
      <h2 id="proof-title" className="sr-only">
        Vista previa del PDF
      </h2>

      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-border bg-card px-4 py-2.5 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          <span className="max-w-[26ch] truncate text-xs font-medium text-foreground">
            {fileName ??
              (isAnalyzing
                ? "Analizando compatibilidad…"
                : isGenerating
                  ? "Componiendo el PDF…"
                  : "Vista previa A4")}
          </span>
          <Badge
            variant="secondary"
            className="rounded-md px-1.5 py-0 font-mono text-[11px] font-normal"
          >
            {hasPdf ? `${pageCount ?? "1"} pág.` : "A4"}
          </Badge>
          {statusPill && (
            <Badge
              variant="outline"
              className={cn(
                "animate-enter gap-1 rounded-md px-2 py-0 font-mono text-[11px] font-medium",
                statusPill.className,
              )}
            >
              <statusPill.icon className="size-3" />
              {statusPill.label}
            </Badge>
          )}
        </div>

        <div className="flex w-full flex-wrap items-center gap-1.5 sm:w-auto sm:flex-nowrap">
          {canEdit &&
            templates &&
            templates.length > 1 &&
            onQuickTemplateChange && (
              <div className="relative flex h-8 shrink-0 items-center">
                <LayoutTemplate
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
                />
                <select
                  aria-label="Cambiar plantilla sin LLM"
                  value={templateId ?? templates[0]?.id ?? ""}
                  onChange={(event) => onQuickTemplateChange(event.target.value)}
                  disabled={isGenerating || isAnalyzing || isRerendering}
                  title="Cambiar plantilla al instante sin usar el LLM"
                  className="h-8 max-w-[170px] appearance-none rounded-lg border border-input bg-background pr-6 pl-7 text-xs text-foreground transition-colors outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/15 disabled:opacity-50"
                >
                  {templates.map((tpl) => (
                    <option key={tpl.id} value={tpl.id}>
                      {tpl.name}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 right-2 size-3.5 -translate-y-1/2 text-muted-foreground"
                />
              </div>
            )}
          {canEdit && onOpenTemplateGallery && (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  className="btn-press size-8 shrink-0 rounded-lg"
                  onClick={onOpenTemplateGallery}
                  disabled={isGenerating || isAnalyzing || isRerendering}
                  aria-label="Ver galería de plantillas"
                >
                  <LayoutGrid className="size-3.5" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>Ver galería de plantillas</TooltipContent>
            </Tooltip>
          )}
          {onEdit && (
            <Button
              type="button"
              variant={isEditing ? "secondary" : "outline"}
              size="sm"
              disabled={!canEdit || isGenerating || isAnalyzing || isRerendering}
              className={cn(
                "btn-press h-8 shrink-0 gap-1.5 rounded-lg px-2.5 text-xs",
                isEditing && "border-primary/40 bg-secondary font-medium",
              )}
              onClick={onEdit}
            >
              <PencilLine className="size-3.5" />
              Editar CV
            </Button>
          )}
          {hasPreAnalysis && onShowPreAnalysis && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="btn-press h-8 shrink-0 gap-1.5 rounded-lg px-2.5 text-xs"
              onClick={onShowPreAnalysis}
            >
              <ScanSearch className="size-3.5" />
              Pre-análisis
            </Button>
          )}
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="btn-press size-8 shrink-0 rounded-lg"
                onClick={onOpen}
                disabled={!hasPdf}
                aria-label="Abrir PDF"
              >
                <ExternalLink className="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Abrir PDF</TooltipContent>
          </Tooltip>

          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="btn-press size-8 shrink-0 rounded-lg"
                onClick={onReveal}
                disabled={!hasPdf}
                aria-label="Mostrar en carpeta"
              >
                <FolderOpen className="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Mostrar en carpeta</TooltipContent>
          </Tooltip>

          <div className="flex h-8 min-w-0 flex-1 items-center overflow-hidden rounded-lg border border-input bg-background focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/15 sm:flex-none">
            <label htmlFor="pdf-file-name" className="sr-only">
              Nombre del archivo PDF
            </label>
            <input
              id="pdf-file-name"
              type="text"
              value={downloadName}
              onChange={(event) => onDownloadNameChange(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && hasPdf) {
                  event.preventDefault();
                  onDownload();
                }
              }}
              placeholder="nombre-del-cv"
              disabled={!hasPdf}
              maxLength={120}
              spellCheck={false}
              className="min-w-0 flex-1 bg-transparent px-2.5 font-mono text-xs text-foreground outline-none placeholder:text-muted-foreground disabled:opacity-50 sm:w-40 sm:flex-none"
            />
            <span className="shrink-0 border-l border-border bg-muted/50 px-2 py-1 font-mono text-[11px] text-muted-foreground">
              .pdf
            </span>
          </div>

          <Button
            type="button"
            size="sm"
            className="btn-press h-8 shrink-0 gap-1.5 rounded-lg bg-primary px-3 text-xs font-medium text-primary-foreground hover:bg-primary/90"
            onClick={onDownload}
            disabled={!hasPdf}
          >
            <Download className="size-3.5" />
            Descargar PDF
          </Button>
        </div>
      </div>

      <div className="proof-grid relative min-h-0 flex-1 overflow-hidden">
        {isRerendering && (
          <div
            role="status"
            aria-live="polite"
            className="pointer-events-none absolute top-3 right-3 z-20 inline-flex items-center gap-1.5 rounded-lg border border-border bg-card/95 px-2.5 py-1.5 text-xs font-medium text-foreground shadow-sm backdrop-blur-xs"
          >
            <Loader2 className="size-3.5 animate-spin text-muted-foreground" />
            <span>Recompilando…</span>
          </div>
        )}
        {pdfBytes && fileName ? (
          <div className="animate-enter h-full w-full">
            <PdfViewer
              data={pdfBytes}
              fileName={fileName}
              onPageCount={setPageCount}
            />
          </div>
        ) : (
          <div className="scroll-slim flex h-full items-start justify-center overflow-auto p-4 sm:p-6">
            <ProofPlaceholder
              isGenerating={isGenerating}
              isAnalyzing={isAnalyzing}
            />
          </div>
        )}
      </div>

      {result && (
        <div className="animate-enter flex items-center justify-between gap-3 border-t border-border bg-card px-4 py-2 text-[11px] text-muted-foreground sm:px-5">
          <span className="font-mono">PDF · A4 · Typst</span>
          <span className="font-mono tabular-nums">
            {`${result.ats_score}/100 · ${
              result.ats_passed
                ? "Verificado por ATS"
                : "Revisar observaciones"
            }`}
          </span>
        </div>
      )}
    </section>
  );
}
