import { Skeleton } from "@/components/ui/skeleton";
import { RegistrationMarks } from "@/components/registration-marks";
import { cn } from "@/lib/utils";

const lineWidths = ["82%", "96%", "74%", "88%", "61%", "93%", "70%"];

export function ProofPlaceholder({ loading = false }: { loading?: boolean }) {
  return (
    <div className="relative mx-auto w-full max-w-[680px] px-3 py-4">
      <RegistrationMarks />
      <div
        className={cn(
          "sheet-shadow relative flex aspect-[210/297] flex-col bg-paper-2 p-6 sm:p-9",
          loading && "animate-pulse",
        )}
      >
        <div className="flex items-start justify-between border-b border-line pb-3">
          <span className="label">
            {loading ? "Componiendo" : "Prueba pendiente"}
          </span>
          <span className="label">A4 / PDF</span>
        </div>

        <div className="mt-8">
          <p className="font-mono text-[0.65rem] tracking-[0.12em] text-ink-3 uppercase">
            Hoja 01
          </p>
          <h2 className="display mt-2 max-w-[10ch] text-[2.4rem] leading-[0.95] text-ink sm:text-[3.2rem]">
            {loading ? "Armando el CV." : "Tu CV va acá."}
          </h2>
          <p className="mt-3 max-w-[38ch] font-mono text-[0.72rem] leading-6 text-ink-2">
            {loading
              ? "El pipeline está trabajando. La hoja se reemplaza por el PDF real cuando termina."
              : "Pegá el puesto a la izquierda y generá la primera versión. El PDF se compila localmente con Typst."}
          </p>
        </div>

        <div className="mt-10 space-y-3">
          {lineWidths.map((width, index) =>
            loading ? (
              <Skeleton
                key={width}
                className="h-2 rounded-none bg-line"
                style={{ width }}
              />
            ) : (
              <div
                key={`${width}-${index}`}
                className={cn("h-px", index === 0 ? "bg-proof" : "bg-line")}
                style={{ width }}
              />
            ),
          )}
        </div>

        <div className="mt-auto grid grid-cols-2 gap-4 border-t border-line pt-4">
          <div>
            <p className="label mb-2">Keywords</p>
            <div className="space-y-1.5">
              <div className="h-1.5 w-20 bg-line" />
              <div className="h-1.5 w-28 bg-line" />
              <div className="h-1.5 w-16 bg-line" />
            </div>
          </div>
          <div>
            <p className="label mb-2">Proof</p>
            <div className="space-y-1.5">
              <div className="h-1.5 w-24 bg-line" />
              <div className="h-1.5 w-16 bg-line" />
              <div className="h-1.5 w-28 bg-line" />
            </div>
          </div>
        </div>

        <div
          className={cn(
            "stamp absolute top-6 right-5 text-[0.58rem] sm:top-9 sm:right-9",
            loading ? "border-line-strong text-ink-3" : "text-proof",
          )}
        >
          {loading ? "Press run" : "Sin documento"}
        </div>
      </div>
    </div>
  );
}
