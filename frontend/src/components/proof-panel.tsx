import {
  Download,
  ExternalLink,
  FolderOpen,
} from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { PdfViewer } from "@/components/pdf-viewer";
import { ProofPlaceholder } from "@/components/proof-placeholder";
import { cn } from "@/lib/utils";
import type { CvResult } from "@/types/cv-agent";

interface ProofPanelProps {
  pdfBytes: Uint8Array | null;
  fileName: string | null;
  downloadName: string;
  onDownloadNameChange: (value: string) => void;
  isGenerating: boolean;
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
  result,
  onDownload,
  onOpen,
  onReveal,
}: ProofPanelProps) {
  const [pageCount, setPageCount] = useState<number | null>(null);
  const hasPdf = Boolean(pdfBytes && fileName);

  const stamp = result
    ? result.ats_passed
      ? { label: "ATS pass", className: "border-ink text-ink" }
      : { label: "ATS review", className: "border-proof text-proof" }
    : isGenerating
      ? { label: "Press run", className: "border-line-strong text-ink-3" }
      : null;

  return (
    <section
      className="flex min-h-[70vh] flex-col bg-paper-3 lg:min-h-0"
      aria-labelledby="proof-title"
    >
      <h2 id="proof-title" className="sr-only">
        Vista previa del PDF
      </h2>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-paper-2 px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="label">02 / Proof</span>
            <span className="h-px w-8 bg-line" />
            <span className="font-mono text-[0.62rem] text-ink-3">
              {hasPdf ? `${pageCount ?? "—"} pág.` : "A4"}
            </span>
          </div>
          <p className="mt-1 max-w-[38ch] truncate font-mono text-[0.72rem] text-ink">
            {fileName ?? (isGenerating ? "Componiendo el PDF…" : "Sin documento")}
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="icon"
                className="rounded-none border-line bg-paper-2 text-ink-2 hover:bg-paper-3 hover:text-ink"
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
                className="rounded-none border-line bg-paper-2 text-ink-2 hover:bg-paper-3 hover:text-ink"
                onClick={onReveal}
                disabled={!hasPdf}
                aria-label="Mostrar en carpeta"
              >
                <FolderOpen className="size-3.5" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Mostrar en carpeta</TooltipContent>
          </Tooltip>

          <div className="flex h-8 items-center border border-line bg-paper focus-within:border-proof">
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
              className="w-36 bg-transparent px-2 font-mono text-[0.68rem] text-ink outline-none placeholder:text-ink-3 disabled:text-ink-3 sm:w-48"
            />
            <span className="border-l border-line px-1.5 font-mono text-[0.62rem] text-ink-3">
              .pdf
            </span>
          </div>

          <Button
            type="button"
            className="h-8 gap-2 rounded-none bg-proof-deep px-3 font-mono text-[0.62rem] font-normal tracking-[0.12em] text-paper-2 uppercase hover:bg-proof disabled:bg-line-strong"
            onClick={onDownload}
            disabled={!hasPdf}
          >
            <Download className="size-3" />
            Descargar PDF
          </Button>
        </div>
      </div>

      <div className="proof-grid relative min-h-0 flex-1 overflow-hidden">
        {pdfBytes && fileName ? (
          <PdfViewer
            data={pdfBytes}
            fileName={fileName}
            onPageCount={setPageCount}
          />
        ) : (
          <div className="scroll-slim h-full overflow-auto">
            <ProofPlaceholder loading={isGenerating} />
          </div>
        )}

        {stamp && (
          <div
            className={cn(
              "stamp pointer-events-none absolute top-6 right-5 z-30 bg-paper-3/80 sm:top-8 sm:right-8",
              stamp.className,
            )}
          >
            {stamp.label}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-line bg-paper-2 px-4 py-2 sm:px-5">
        <span className="label">
          PDF · A4 · Typst
        </span>
        <span className="font-mono text-[0.6rem] text-ink-3">
          {result
            ? `${result.ats_score}/100 · ${
                result.ats_passed
                  ? "Verificado por ATS"
                  : "Revisar observaciones"
              }`
            : "Pipeline local"}
        </span>
      </div>
    </section>
  );
}
