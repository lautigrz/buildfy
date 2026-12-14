import { Maximize2, Minus, Plus } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import type { PDFDocumentProxy } from "pdfjs-dist";
import workerSrc from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { RegistrationMarks } from "@/components/registration-marks";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

pdfjs.GlobalWorkerOptions.workerSrc = workerSrc;

interface PdfViewerProps {
  data: Uint8Array;
  fileName: string;
  onPageCount?: (count: number) => void;
}

interface PdfPageProps {
  doc: PDFDocumentProxy;
  pageNumber: number;
  width: number;
}

function PdfPage({ doc, pageNumber, width }: PdfPageProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [height, setHeight] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    let renderTask: { cancel: () => void; promise: Promise<void> } | undefined;

    doc
      .getPage(pageNumber)
      .then((page) => {
        if (cancelled) return;
        const base = page.getViewport({ scale: 1 });
        const viewport = page.getViewport({ scale: width / base.width });
        const canvas = canvasRef.current;
        const context = canvas?.getContext("2d");
        if (!canvas || !context) return;

        const ratio = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = Math.floor(viewport.width * ratio);
        canvas.height = Math.floor(viewport.height * ratio);
        canvas.style.width = `${Math.floor(viewport.width)}px`;
        canvas.style.height = `${Math.floor(viewport.height)}px`;
        setHeight(viewport.height);

        renderTask = page.render({
          canvas,
          canvasContext: context,
          viewport,
          transform:
            ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0],
        });
        void renderTask.promise.catch(() => undefined);
      })
      .catch(() => undefined);

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [doc, pageNumber, width]);

  return (
    <div style={{ height: height ?? undefined }} className="overflow-hidden">
      <canvas ref={canvasRef} className="block" />
    </div>
  );
}

export function PdfViewer({ data, fileName, onPageCount }: PdfViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const onPageCountRef = useRef(onPageCount);
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [containerWidth, setContainerWidth] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    onPageCountRef.current = onPageCount;
  }, [onPageCount]);

  useEffect(() => {
    if (!data) {
      setDoc(null);
      return;
    }

    let cancelled = false;
    setDoc(null);
    setError(null);
    setZoom(1);
    const task = pdfjs.getDocument({ data: data.slice() });

    task.promise
      .then((loaded) => {
        if (cancelled) return;
        setDoc(loaded);
        onPageCountRef.current?.(loaded.numPages);
      })
      .catch((reason: unknown) => {
        if (cancelled) return;
        setError(
          reason instanceof Error
            ? reason.message
            : "No se pudo abrir el PDF generado.",
        );
      });

    return () => {
      cancelled = true;
      void task.destroy();
    };
  }, [data]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (entry) setContainerWidth(entry.contentRect.width);
    });
    observer.observe(element);
    setContainerWidth(element.getBoundingClientRect().width);
    return () => observer.disconnect();
  }, []);

  const baseWidth = Math.min(Math.max(containerWidth - 64, 260), 820);
  const pageWidth = Math.round(baseWidth * zoom);
  const pages = doc
    ? Array.from({ length: doc.numPages }, (_, index) => index + 1)
    : [];

  return (
    <div className="relative h-full">
      <div
        ref={containerRef}
        className="scroll-slim h-full overflow-auto"
        role="region"
        aria-label="Páginas del PDF"
        tabIndex={0}
      >
        <div className="flex min-h-full flex-col items-center gap-8 px-4 py-8 sm:px-8">
          {error && (
            <div className="border border-proof/40 bg-proof-soft/40 px-4 py-3 font-mono text-[0.72rem] text-ink-2">
              {error}
            </div>
          )}

          {!doc && !error && (
            <div
              className="w-full max-w-[680px] space-y-3 border border-line bg-paper-2 p-6"
              style={{ minHeight: 420 }}
            >
              <Skeleton className="h-3 w-24 rounded-none bg-line" />
              <Skeleton className="mt-8 h-8 w-3/4 rounded-none bg-line" />
              <Skeleton className="h-2 w-full rounded-none bg-line" />
              <Skeleton className="h-2 w-11/12 rounded-none bg-line" />
              <Skeleton className="h-2 w-4/5 rounded-none bg-line" />
            </div>
          )}

          {doc &&
            pages.map((pageNumber) => (
              <div
                key={pageNumber}
                className="relative"
                style={{ width: pageWidth }}
              >
                <RegistrationMarks />
                <div className="sheet-shadow bg-white">
                  <PdfPage
                    doc={doc}
                    pageNumber={pageNumber}
                    width={pageWidth}
                  />
                </div>
                <div className="mt-2 flex items-center justify-between gap-3">
                  <span className="label !text-ink-2">
                    Página {String(pageNumber).padStart(2, "0")}
                  </span>
                  <span className="max-w-[60%] truncate font-mono text-[0.6rem] text-ink-2">
                    {fileName}
                  </span>
                </div>
              </div>
            ))}
        </div>
      </div>

      {doc && (
        <div className="absolute bottom-4 left-1/2 z-20 flex w-fit -translate-x-1/2 items-center gap-0.5 border border-line bg-paper-2 px-1.5 py-1">
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="rounded-none text-ink-2 hover:bg-paper-3"
            onClick={() => setZoom((value) => Math.max(0.7, value - 0.15))}
            disabled={zoom <= 0.7}
            aria-label="Alejar"
          >
            <Minus className="size-3.5" />
          </Button>
          <span className="w-12 text-center font-mono text-[0.65rem] text-ink-2 tabular-nums">
            {Math.round(zoom * 100)}%
          </span>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="rounded-none text-ink-2 hover:bg-paper-3"
            onClick={() => setZoom((value) => Math.min(1.75, value + 0.15))}
            disabled={zoom >= 1.75}
            aria-label="Acercar"
          >
            <Plus className="size-3.5" />
          </Button>
          <div className="mx-1 h-4 w-px bg-line" />
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className={cn(
              "rounded-none text-ink-2 hover:bg-paper-3",
              zoom === 1 && "bg-paper-3 text-ink",
            )}
            onClick={() => setZoom(1)}
            aria-label="Ajustar al ancho"
          >
            <Maximize2 className="size-3.5" />
          </Button>
        </div>
      )}
    </div>
  );
}
