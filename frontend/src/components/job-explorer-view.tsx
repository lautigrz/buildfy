import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  Briefcase,
  Building2,
  Calendar,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Globe,
  Info,
  KeyRound,
  Loader2,
  MapPin,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { getCvAgentApi } from "@/lib/browser-api";
import { cn } from "@/lib/utils";
import type {
  CuratedAtsBoard,
  ExternalJobListing,
  JobModality,
  JobModalityFilter,
  JobRegionFilter,
  JobSourceDescriptor,
  SourceFetchStatus,
} from "@/types/cv-agent";

interface JobExplorerViewProps {
  isActive: boolean;
  isBusy: boolean;
  onAnalyzeJob: (listing: ExternalJobListing) => void;
  onLoadJob: (listing: ExternalJobListing) => void;
}

const REGION_OPTIONS: { value: JobRegionFilter; label: string }[] = [
  { value: "argentina", label: "Argentina" },
  { value: "latam", label: "LATAM" },
  { value: "remote_global", label: "Remoto global" },
  { value: "all", label: "Todas" },
];

const MODALITY_OPTIONS: { value: JobModalityFilter; label: string }[] = [
  { value: "all", label: "Todas" },
  { value: "remote", label: "Remoto" },
  { value: "hybrid", label: "Híbrido" },
  { value: "onsite", label: "Presencial" },
];

function modalityLabel(modality: JobModality): string {
  switch (modality) {
    case "remote":
      return "Remoto";
    case "hybrid":
      return "Híbrido";
    case "onsite":
      return "Presencial";
    default:
      return "Sin especificar";
  }
}

function formatPublishedDate(iso: string | null): string | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;

  const diffMs = Date.now() - date.getTime();
  const diffDays = Math.floor(diffMs / 86_400_000);
  if (diffDays <= 0) return "Hoy";
  if (diffDays === 1) return "Ayer";
  if (diffDays < 30) return `Hace ${diffDays} días`;

  return new Intl.DateTimeFormat("es-AR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

function boardKey(platform: "greenhouse" | "lever", slug: string): string {
  return `${platform}:${slug.trim().toLowerCase()}`;
}

export function JobExplorerView({
  isActive,
  isBusy,
  onAnalyzeJob,
  onLoadJob,
}: JobExplorerViewProps) {
  const [sources, setSources] = useState<JobSourceDescriptor[]>([]);
  const [curatedBoards, setCuratedBoards] = useState<CuratedAtsBoard[]>([]);
  const [sourcesLoading, setSourcesLoading] = useState(false);
  const [sourcesError, setSourcesError] = useState<string | null>(null);

  const [keywords, setKeywords] = useState("");
  const [region, setRegion] = useState<JobRegionFilter>("argentina");
  const [modality, setModality] = useState<JobModalityFilter>("all");
  const [selectedSources, setSelectedSources] = useState<string[]>([]);
  const [selectedAtsBoards, setSelectedAtsBoards] = useState<string[]>([]);
  const [customAtsBoards, setCustomAtsBoards] = useState<string[]>([]);
  const [customPlatform, setCustomPlatform] = useState<"greenhouse" | "lever">(
    "greenhouse",
  );
  const [customSlug, setCustomSlug] = useState("");
  const [atsOpen, setAtsOpen] = useState(false);

  const [jobs, setJobs] = useState<ExternalJobListing[]>([]);
  const [total, setTotal] = useState(0);
  const [statuses, setStatuses] = useState<SourceFetchStatus[]>([]);
  const [searching, setSearching] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const hasInitializedRef = useRef(false);

  const selectedJob = useMemo(
    () => jobs.find((item) => item.id === selectedJobId) ?? jobs[0] ?? null,
    [jobs, selectedJobId],
  );

  const runSearch = useCallback(
    async (overrides?: {
      keywords?: string;
      region?: JobRegionFilter;
      modality?: JobModalityFilter;
      sources?: string[];
      atsBoards?: string[];
      forceRefresh?: boolean;
    }) => {
      const api = getCvAgentApi();
      if (!api?.searchJobs) {
        setSearchError("El explorador de ofertas no está disponible en este entorno.");
        return;
      }

      const activeSources = overrides?.sources ?? selectedSources;
      if (activeSources.length === 0) {
        toast.info("Seleccioná al menos una fuente configurada para buscar.");
        return;
      }

      setSearching(true);
      setSearchError(null);
      try {
        const response = await api.searchJobs({
          keywords: (overrides?.keywords ?? keywords).trim() || undefined,
          region: overrides?.region ?? region,
          modality: overrides?.modality ?? modality,
          sources: activeSources,
          atsBoards: overrides?.atsBoards ?? selectedAtsBoards,
          forceRefresh: overrides?.forceRefresh ?? false,
        });

        setHasSearched(true);
        if (!response.ok) {
          setJobs([]);
          setTotal(0);
          setStatuses(response.statuses ?? []);
          setSearchError(response.error ?? "No se pudieron buscar ofertas.");
          return;
        }

        const nextJobs = response.jobs ?? [];
        setJobs(nextJobs);
        setTotal(response.total ?? nextJobs.length);
        setStatuses(response.statuses ?? []);
        setSelectedJobId((current) =>
          current && nextJobs.some((item) => item.id === current)
            ? current
            : (nextJobs[0]?.id ?? null),
        );
      } catch (reason) {
        setHasSearched(true);
        setSearchError(
          reason instanceof Error
            ? reason.message
            : "Error inesperado al buscar ofertas.",
        );
      } finally {
        setSearching(false);
      }
    },
    [keywords, modality, region, selectedAtsBoards, selectedSources],
  );

  useEffect(() => {
    if (!isActive || hasInitializedRef.current) return;
    hasInitializedRef.current = true;

    const init = async () => {
      const api = getCvAgentApi();
      if (!api?.listJobSources) {
        setSourcesError(
          "El explorador de ofertas no está disponible en este entorno.",
        );
        return;
      }

      setSourcesLoading(true);
      setSourcesError(null);
      try {
        const data = await api.listJobSources();
        if (!data.ok) {
          setSourcesError(
            data.error ?? "No se pudieron cargar las fuentes de ofertas.",
          );
          return;
        }

        const loadedSources = data.sources ?? [];
        const loadedBoards = data.curated_boards ?? [];
        setSources(loadedSources);
        setCuratedBoards(loadedBoards);

        const defaultEnabled = loadedSources
          .filter((item) => item.configured && item.default_enabled)
          .map((item) => item.id);
        const initialSources =
          defaultEnabled.length > 0
            ? defaultEnabled
            : loadedSources
                .filter((item) => item.configured)
                .map((item) => item.id);

        const initialBoards = loadedBoards.map((item) =>
          boardKey(item.platform, item.slug),
        );

        setSelectedSources(initialSources);
        setSelectedAtsBoards(initialBoards);

        if (initialSources.length > 0) {
          void runSearch({
            keywords: "",
            region: "argentina",
            modality: "all",
            sources: initialSources,
            atsBoards: initialBoards,
            forceRefresh: false,
          });
        }
      } catch (reason) {
        setSourcesError(
          reason instanceof Error
            ? reason.message
            : "No se pudieron cargar las fuentes de ofertas.",
        );
      } finally {
        setSourcesLoading(false);
      }
    };

    void init();
  }, [isActive, runSearch]);

  const toggleSource = useCallback((source: JobSourceDescriptor) => {
    if (!source.configured) return;
    setSelectedSources((current) =>
      current.includes(source.id)
        ? current.filter((id) => id !== source.id)
        : [...current, source.id],
    );
  }, []);

  const toggleAtsBoard = useCallback((key: string) => {
    setSelectedAtsBoards((current) =>
      current.includes(key)
        ? current.filter((item) => item !== key)
        : [...current, key],
    );
  }, []);

  const addCustomAtsBoard = useCallback(() => {
    const raw = customSlug.trim().toLowerCase();
    if (!raw) return;

    let key: string;
    if (raw.startsWith("greenhouse:") || raw.startsWith("lever:")) {
      const [platform, slug] = raw.split(":", 2);
      if (!slug?.trim()) return;
      key = `${platform}:${slug.trim()}`;
    } else {
      const cleaned = raw.replace(/[^a-z0-9._-]/g, "");
      if (!cleaned) return;
      key = boardKey(customPlatform, cleaned);
    }

    setCustomAtsBoards((current) =>
      current.includes(key) ? current : [...current, key],
    );
    setSelectedAtsBoards((current) =>
      current.includes(key) ? current : [...current, key],
    );
    setCustomSlug("");
  }, [customPlatform, customSlug]);

  const removeCustomAtsBoard = useCallback((key: string) => {
    setCustomAtsBoards((current) => current.filter((item) => item !== key));
    setSelectedAtsBoards((current) => current.filter((item) => item !== key));
  }, []);

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    void runSearch({ forceRefresh: false });
  };

  return (
    <section
      aria-label="Explorador de ofertas laborales"
      className="mx-auto flex min-h-0 w-full max-w-[1600px] flex-1 flex-col lg:h-[calc(100dvh-3.5rem)] lg:overflow-hidden"
    >
      {/* Top filter bar */}
      <div className="shrink-0 space-y-3 border-b border-border bg-card/80 px-4 py-3 sm:px-6">
        <form
          onSubmit={handleSubmit}
          className="flex flex-wrap items-center gap-2"
        >
          <div className="relative min-w-[220px] flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <input
              type="text"
              value={keywords}
              onChange={(event) => setKeywords(event.target.value)}
              placeholder="Buscar por rol, tecnología o empresa (ej. React, Python, Backend)..."
              aria-label="Palabras clave de búsqueda"
              className="h-9 w-full rounded-md border border-input bg-background pr-3 pl-9 text-sm text-foreground placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            />
          </div>

          <Select
            value={region}
            onValueChange={(value) => setRegion(value as JobRegionFilter)}
          >
            <SelectTrigger
              aria-label="Filtrar por región"
              className="h-9 w-[150px] bg-background text-xs"
            >
              <SelectValue placeholder="Región" />
            </SelectTrigger>
            <SelectContent>
              {REGION_OPTIONS.map((opt) => (
                <SelectItem key={opt.value} value={opt.value}>
                  {opt.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={modality}
            onValueChange={(value) => setModality(value as JobModalityFilter)}
          >
            <SelectTrigger
              aria-label="Filtrar por modalidad"
              className="h-9 w-[135px] bg-background text-xs"
            >
              <SelectValue placeholder="Modalidad" />
            </SelectTrigger>
            <SelectContent>
              {MODALITY_OPTIONS.map((opt) => (
                <SelectItem key={opt.value} value={opt.value}>
                  {opt.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Button type="submit" size="sm" disabled={searching || sourcesLoading}>
            {searching ? (
              <Loader2 className="mr-1.5 size-3.5 animate-spin" />
            ) : (
              <Search className="mr-1.5 size-3.5" />
            )}
            Buscar
          </Button>

          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={searching || sourcesLoading}
                onClick={() => void runSearch({ forceRefresh: true })}
              >
                <RefreshCw
                  className={cn("mr-1.5 size-3.5", searching && "animate-spin")}
                />
                Actualizar
              </Button>
            </TooltipTrigger>
            <TooltipContent>
              Ignora la caché local y consulta nuevamente las APIs
            </TooltipContent>
          </Tooltip>
        </form>

        {/* Sources selector */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs font-medium text-muted-foreground">
            Fuentes:
          </span>

          {sourcesLoading && (
            <div className="flex items-center gap-1.5">
              <Skeleton className="h-6 w-20 rounded-full" />
              <Skeleton className="h-6 w-24 rounded-full" />
              <Skeleton className="h-6 w-20 rounded-full" />
            </div>
          )}

          {sourcesError && (
            <span className="text-xs text-destructive">{sourcesError}</span>
          )}

          {!sourcesLoading &&
            sources.map((source) => {
              const active = selectedSources.includes(source.id);
              const isSnippet = source.description_quality === "snippet";

              if (!source.configured) {
                return (
                  <Tooltip key={source.id}>
                    <TooltipTrigger asChild>
                      <span
                        tabIndex={0}
                        className="inline-flex cursor-not-allowed items-center gap-1 rounded-full border border-dashed border-border bg-muted/40 px-2.5 py-0.5 text-xs text-muted-foreground opacity-75"
                      >
                        <KeyRound className="size-3" aria-hidden="true" />
                        <span>{source.name}</span>
                      </span>
                    </TooltipTrigger>
                    <TooltipContent className="max-w-xs space-y-1">
                      <p className="font-medium">{source.name} (sin configurar)</p>
                      <p className="text-xs opacity-90">{source.description}</p>
                      {source.required_env_vars.length > 0 && (
                        <p className="font-mono text-[11px]">
                          Definí: {source.required_env_vars.join(", ")}
                        </p>
                      )}
                    </TooltipContent>
                  </Tooltip>
                );
              }

              return (
                <Tooltip key={source.id}>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      onClick={() => toggleSource(source)}
                      aria-pressed={active}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors",
                        active
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background text-muted-foreground hover:border-foreground/30 hover:text-foreground",
                      )}
                    >
                      <span>{source.name}</span>
                      {isSnippet && (
                        <span
                          className={cn(
                            "rounded px-1 py-0 text-[10px] font-normal",
                            active
                              ? "bg-primary-foreground/20 text-primary-foreground"
                              : "bg-muted text-muted-foreground",
                          )}
                        >
                          Resumen parcial
                        </span>
                      )}
                    </button>
                  </TooltipTrigger>
                  <TooltipContent className="max-w-xs space-y-1">
                    <p className="font-medium">{source.name}</p>
                    <p className="text-xs opacity-90">{source.description}</p>
                    {source.rate_limit_note && (
                      <p className="text-[11px] opacity-80">
                        {source.rate_limit_note}
                      </p>
                    )}
                  </TooltipContent>
                </Tooltip>
              );
            })}
        </div>

        {/* Collapsible ATS boards */}
        <Collapsible open={atsOpen} onOpenChange={setAtsOpen}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <CollapsibleTrigger asChild>
              <button
                type="button"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
              >
                {atsOpen ? (
                  <ChevronDown className="size-3.5" aria-hidden="true" />
                ) : (
                  <ChevronRight className="size-3.5" aria-hidden="true" />
                )}
                <span>Tableros ATS (Greenhouse / Lever)</span>
                <Badge variant="secondary" className="px-1.5 py-0 text-[10px]">
                  {selectedAtsBoards.length} activos
                </Badge>
              </button>
            </CollapsibleTrigger>

            {/* Per-source status strip */}
            {statuses.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {statuses.map((st) => {
                  const hasIssue = !st.ok || Boolean(st.warning);
                  const pill = (
                    <span
                      key={st.source}
                      className={cn(
                        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px]",
                        !st.ok
                          ? "border-destructive/40 bg-destructive/10 text-destructive"
                          : st.warning
                            ? "border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                            : "border-border bg-muted/50 text-muted-foreground",
                      )}
                    >
                      <span
                        className={cn(
                          "size-1.5 rounded-full",
                          !st.ok
                            ? "bg-destructive"
                            : st.warning
                              ? "bg-amber-500"
                              : "bg-emerald-500",
                        )}
                      />
                      <span>
                        {st.source_name}: {st.count}
                      </span>
                      {st.cached && (
                        <span className="opacity-75">(caché)</span>
                      )}
                    </span>
                  );

                  if (!hasIssue && !st.fetched_at) return pill;
                  return (
                    <Tooltip key={st.source}>
                      <TooltipTrigger asChild>{pill}</TooltipTrigger>
                      <TooltipContent className="max-w-xs space-y-1 text-xs">
                        <p className="font-medium">{st.source_name}</p>
                        {st.error && (
                          <p className="text-destructive">{st.error}</p>
                        )}
                        {st.warning && <p>{st.warning}</p>}
                        {st.fetched_at && (
                          <p className="text-[11px] opacity-80">
                            Actualizado:{" "}
                            {new Date(st.fetched_at).toLocaleTimeString("es-AR")}
                          </p>
                        )}
                      </TooltipContent>
                    </Tooltip>
                  );
                })}
              </div>
            )}
          </div>

          <CollapsibleContent className="mt-2.5 space-y-2.5 rounded-lg border border-border bg-background/70 p-3">
            {curatedBoards.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-[11px] font-medium text-muted-foreground">
                  Empresas sugeridas:
                </span>
                {curatedBoards.map((board) => {
                  const key = boardKey(board.platform, board.slug);
                  const active = selectedAtsBoards.includes(key);
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => toggleAtsBoard(key)}
                      aria-pressed={active}
                      className={cn(
                        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] transition-colors",
                        active
                          ? "border-primary/60 bg-primary/10 font-medium text-primary"
                          : "border-border bg-card text-muted-foreground hover:text-foreground",
                      )}
                    >
                      <span>{board.name}</span>
                      <span className="text-[10px] opacity-70">
                        ({board.platform})
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            {customAtsBoards.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="mr-1 text-[11px] font-medium text-muted-foreground">
                  Personalizados:
                </span>
                {customAtsBoards.map((key) => {
                  const active = selectedAtsBoards.includes(key);
                  return (
                    <span
                      key={key}
                      className={cn(
                        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px]",
                        active
                          ? "border-primary/60 bg-primary/10 font-medium text-primary"
                          : "border-border bg-card text-muted-foreground",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => toggleAtsBoard(key)}
                        className="hover:underline"
                      >
                        {key}
                      </button>
                      <button
                        type="button"
                        onClick={() => removeCustomAtsBoard(key)}
                        aria-label={`Quitar tablero ${key}`}
                        className="rounded-xs p-0.5 hover:bg-muted"
                      >
                        <X className="size-3" />
                      </button>
                    </span>
                  );
                })}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <Select
                value={customPlatform}
                onValueChange={(value) =>
                  setCustomPlatform(value as "greenhouse" | "lever")
                }
              >
                <SelectTrigger
                  aria-label="Plataforma ATS"
                  className="h-8 w-[130px] bg-card text-xs"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="greenhouse">Greenhouse</SelectItem>
                  <SelectItem value="lever">Lever</SelectItem>
                </SelectContent>
              </Select>
              <input
                type="text"
                value={customSlug}
                onChange={(event) => setCustomSlug(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    addCustomAtsBoard();
                  }
                }}
                placeholder="Slug de empresa (ej. vercel, airbnb o lever:netflix)"
                aria-label="Slug de tablero ATS"
                className="h-8 min-w-[220px] flex-1 rounded-md border border-input bg-card px-2.5 text-xs text-foreground placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-8 text-xs"
                onClick={addCustomAtsBoard}
              >
                <Plus className="mr-1 size-3.5" />
                Agregar
              </Button>
            </div>
          </CollapsibleContent>
        </Collapsible>
      </div>

      {/* Master-detail split */}
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[minmax(340px,40%)_1fr] lg:overflow-hidden">
        {/* Left column: results list */}
        <div className="flex min-h-0 flex-col border-b border-border bg-muted/20 lg:border-r lg:border-b-0">
          <div className="flex shrink-0 items-center justify-between border-b border-border/70 px-4 py-2 text-xs text-muted-foreground">
            <span>
              {searching
                ? "Buscando ofertas..."
                : hasSearched
                  ? `${total} oferta${total === 1 ? "" : "s"} encontrada${total === 1 ? "" : "s"}`
                  : "Listo para buscar ofertas"}
            </span>
            {region !== "all" && hasSearched && jobs.length > 0 && (
              <span className="text-[11px] opacity-80">
                Región:{" "}
                {REGION_OPTIONS.find((item) => item.value === region)?.label}
              </span>
            )}
          </div>

          <ScrollArea className="min-h-0 flex-1">
            <div className="space-y-2 p-3">
              {searchError && (
                <Alert variant="destructive">
                  <AlertCircle className="size-4" />
                  <AlertDescription className="text-xs">
                    {searchError}
                  </AlertDescription>
                </Alert>
              )}

              {searching && jobs.length === 0 && (
                <>
                  {Array.from({ length: 6 }).map((_, idx) => (
                    <div
                      key={idx}
                      className="space-y-2 rounded-lg border border-border bg-card p-3"
                    >
                      <Skeleton className="h-4 w-3/4" />
                      <Skeleton className="h-3 w-1/2" />
                      <div className="flex gap-1.5 pt-1">
                        <Skeleton className="h-4 w-16 rounded-full" />
                        <Skeleton className="h-4 w-20 rounded-full" />
                      </div>
                    </div>
                  ))}
                </>
              )}

              {!searching && !searchError && hasSearched && jobs.length === 0 && (
                <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-card/60 px-4 py-10 text-center">
                  <Briefcase
                    className="mb-2.5 size-8 text-muted-foreground/60"
                    aria-hidden="true"
                  />
                  <p className="text-sm font-medium text-foreground">
                    No encontramos ofertas con esos filtros
                  </p>
                  <p className="mt-1 max-w-xs text-xs text-muted-foreground">
                    Probá ampliar la región a LATAM o Todas, cambiar las
                    palabras clave o activar más fuentes.
                  </p>
                  {region !== "all" && (
                    <div className="mt-4 flex flex-wrap justify-center gap-2">
                      {region === "argentina" && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setRegion("latam");
                            void runSearch({ region: "latam" });
                          }}
                        >
                          Buscar en LATAM
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setRegion("all");
                          void runSearch({ region: "all" });
                        }}
                      >
                        Ver todas las regiones
                      </Button>
                    </div>
                  )}
                </div>
              )}

              {!searching && !hasSearched && jobs.length === 0 && !searchError && (
                <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-card/60 px-4 py-10 text-center">
                  <Search
                    className="mb-2.5 size-8 text-muted-foreground/60"
                    aria-hidden="true"
                  />
                  <p className="text-sm font-medium text-foreground">
                    Explorá ofertas de Argentina y LATAM
                  </p>
                  <p className="mt-1 max-w-xs text-xs text-muted-foreground">
                    Elegí las fuentes y filtros arriba y presioná Buscar para
                    ver puestos listos para pre-analizar.
                  </p>
                </div>
              )}

              {jobs.map((job) => {
                const isSelected = selectedJob?.id === job.id;
                const dateLabel = formatPublishedDate(job.published_at);
                return (
                  <button
                    key={job.id}
                    type="button"
                    onClick={() => setSelectedJobId(job.id)}
                    className={cn(
                      "w-full rounded-lg border p-3 text-left transition-all",
                      isSelected
                        ? "border-primary/70 bg-card shadow-xs ring-1 ring-primary/20"
                        : "border-border/80 bg-card/70 hover:border-border hover:bg-card",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="line-clamp-2 text-sm font-semibold text-foreground">
                        {job.title}
                      </h3>
                      {dateLabel && (
                        <span className="shrink-0 text-[11px] text-muted-foreground">
                          {dateLabel}
                        </span>
                      )}
                    </div>

                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted-foreground">
                      <span className="font-medium text-foreground/85">
                        {job.company}
                      </span>
                      {job.location && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="line-clamp-1">{job.location}</span>
                        </>
                      )}
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      {job.modality !== "unknown" && (
                        <Badge
                          variant="secondary"
                          className="px-1.5 py-0 text-[10px] font-medium"
                        >
                          {modalityLabel(job.modality)}
                        </Badge>
                      )}
                      <Badge
                        variant="outline"
                        className="px-1.5 py-0 text-[10px] font-normal"
                      >
                        {job.source_name}
                      </Badge>
                      {job.description_is_snippet && (
                        <Badge
                          variant="outline"
                          className="border-amber-500/40 bg-amber-500/10 px-1.5 py-0 text-[10px] font-normal text-amber-700 dark:text-amber-300"
                        >
                          Resumen parcial
                        </Badge>
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
          </ScrollArea>
        </div>

        {/* Right column: detail preview */}
        <div className="flex min-h-0 flex-col bg-card">
          {!selectedJob ? (
            <div className="flex flex-1 flex-col items-center justify-center px-6 py-12 text-center">
              <Briefcase
                className="mb-3 size-10 text-muted-foreground/40"
                aria-hidden="true"
              />
              <p className="text-sm font-medium text-foreground">
                Seleccioná una oferta para ver el detalle
              </p>
              <p className="mt-1 max-w-sm text-xs text-muted-foreground">
                Podés revisar la descripción completa y enviarla directamente al
                pre-análisis de compatibilidad o al generador de CV.
              </p>
            </div>
          ) : (
            <>
              <div className="shrink-0 space-y-3 border-b border-border px-5 py-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline" className="text-[11px]">
                      {selectedJob.source_name}
                    </Badge>
                    {selectedJob.modality !== "unknown" && (
                      <Badge variant="secondary" className="text-[11px]">
                        {modalityLabel(selectedJob.modality)}
                      </Badge>
                    )}
                    {selectedJob.salary && (
                      <Badge
                        variant="secondary"
                        className="bg-emerald-500/10 text-[11px] text-emerald-700 dark:text-emerald-300"
                      >
                        {selectedJob.salary}
                      </Badge>
                    )}
                  </div>

                  <h2 className="text-lg leading-snug font-semibold text-foreground">
                    {selectedJob.title}
                  </h2>

                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span className="inline-flex items-center gap-1 font-medium text-foreground">
                      <Building2 className="size-3.5" aria-hidden="true" />
                      {selectedJob.company}
                    </span>
                    {selectedJob.location && (
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="size-3.5" aria-hidden="true" />
                        {selectedJob.location}
                      </span>
                    )}
                    {formatPublishedDate(selectedJob.published_at) && (
                      <span className="inline-flex items-center gap-1">
                        <Calendar className="size-3.5" aria-hidden="true" />
                        {formatPublishedDate(selectedJob.published_at)}
                      </span>
                    )}
                  </div>
                </div>

                {selectedJob.tags.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {selectedJob.tags.slice(0, 10).map((tag) => (
                      <Badge
                        key={tag}
                        variant="secondary"
                        className="px-2 py-0 text-[11px] font-normal"
                      >
                        {tag}
                      </Badge>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <div className="flex flex-wrap items-center gap-3 text-xs">
                    <a
                      href={selectedJob.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                    >
                      <span>
                        Ver oferta en {selectedJob.attribution_label}
                      </span>
                      <ExternalLink className="size-3.5" aria-hidden="true" />
                    </a>

                    {selectedJob.company_url && (
                      <a
                        href={selectedJob.company_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-muted-foreground hover:text-foreground hover:underline"
                      >
                        <Globe className="size-3.5" aria-hidden="true" />
                        <span>Sitio de la empresa</span>
                      </a>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => onLoadJob(selectedJob)}
                    >
                      <ArrowRight className="mr-1.5 size-3.5" />
                      Cargar en generador
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      disabled={isBusy}
                      onClick={() => onAnalyzeJob(selectedJob)}
                    >
                      <Sparkles className="mr-1.5 size-3.5" />
                      Analizar compatibilidad
                    </Button>
                  </div>
                </div>
              </div>

              <ScrollArea className="min-h-0 flex-1">
                <div className="space-y-4 px-5 py-4">
                  {selectedJob.description_is_snippet && (
                    <Alert className="border-amber-500/40 bg-amber-500/10 text-foreground">
                      <Info className="size-4 text-amber-600 dark:text-amber-400" />
                      <AlertDescription className="text-xs leading-relaxed">
                        Esta fuente devuelve solo un resumen parcial de la
                        oferta. Para un pre-análisis más preciso, podés abrir la{" "}
                        <a
                          href={selectedJob.url}
                          target="_blank"
                          rel="noreferrer"
                          className="font-medium underline"
                        >
                          oferta original en {selectedJob.attribution_label}
                        </a>{" "}
                        y completar los detalles en el generador si hace falta.
                      </AlertDescription>
                    </Alert>
                  )}

                  <div className="text-sm leading-relaxed whitespace-pre-line text-foreground/90">
                    {selectedJob.description_text ||
                      "Esta oferta no incluye descripción detallada. Abrí el enlace original para consultarla."}
                  </div>
                </div>
              </ScrollArea>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
