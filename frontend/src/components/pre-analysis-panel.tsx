import { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  FileText,
  Layers,
  RefreshCw,
  Sparkles,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type {
  CvSchemaId,
  CvSchemaPreset,
  CvSectionKey,
  KeywordCategory,
  MatchStatus,
  PreAnalysisResult,
  SchemaSuggestion,
} from "@/types/cv-agent";

interface PreAnalysisPanelProps {
  analysis: PreAnalysisResult;
  currentSchemaId: CvSchemaId;
  selectedSections: CvSectionKey[];
  schemas: CvSchemaPreset[];
  isBusy: boolean;
  isStale: boolean;
  hasPdf: boolean;
  onApplySuggestion: (suggestion: SchemaSuggestion) => void;
  onGenerateNow: () => void;
  onReAnalyze: () => void;
  onShowPdf?: () => void;
}

const MATCH_STATUS_META: Record<
  MatchStatus,
  { label: string; className: string }
> = {
  direct: {
    label: "Directo",
    className: "border-success/25 bg-success-soft text-success",
  },
  equivalent: {
    label: "Equivalente",
    className: "border-success/25 bg-success-soft/60 text-success",
  },
  partial: {
    label: "Parcial",
    className: "border-warning/30 bg-warning-soft text-warning",
  },
  related_non_equivalent: {
    label: "Relacionado (no equiv.)",
    className: "border-border bg-muted text-muted-foreground",
  },
  missing: {
    label: "Faltante",
    className: "border-destructive/25 bg-destructive-soft text-destructive",
  },
};

const KEYWORD_CATEGORY_META: {
  key: KeywordCategory;
  label: string;
  hint: string;
  badgeClass: string;
}[] = [
  {
    key: "exact",
    label: "Exactas",
    hint: "Presentes textualmente en el perfil",
    badgeClass: "border-success/25 bg-success-soft text-success",
  },
  {
    key: "equivalent",
    label: "Equivalentes",
    hint: "Sinónimo o concepto respaldado",
    badgeClass: "border-success/20 bg-secondary text-foreground",
  },
  {
    key: "semantic",
    label: "Semánticas",
    hint: "Solo contexto; sin equivalencia directa",
    badgeClass: "border-warning/30 bg-warning-soft text-warning",
  },
  {
    key: "missing",
    label: "Faltantes",
    hint: "Sin respaldo; bloqueadas del CV",
    badgeClass: "border-destructive/25 bg-destructive-soft text-destructive",
  },
];

const DEFAULT_SECTION_LABELS: Record<CvSectionKey, string> = {
  summary: "Resumen / Perfil",
  experience: "Experiencia",
  projects: "Proyectos",
  skills: "Habilidades",
  education: "Educación",
  certifications: "Certificaciones / Cursos",
  languages: "Idiomas",
  references: "Referencias",
};

function sectionsEqual(a: CvSectionKey[], b: CvSectionKey[]): boolean {
  if (a.length !== b.length) return false;
  const setA = new Set(a);
  return b.every((item) => setA.has(item));
}

export function PreAnalysisPanel({
  analysis,
  currentSchemaId,
  selectedSections,
  schemas,
  isBusy,
  isStale,
  hasPdf,
  onApplySuggestion,
  onGenerateNow,
  onReAnalyze,
  onShowPdf,
}: PreAnalysisPanelProps) {
  const [statusFilter, setStatusFilter] = useState<MatchStatus | "all">("all");

  const { job_analysis: job, match_report: match, schema_suggestion: suggestion } =
    analysis;

  const sectionLabelMap = useMemo(() => {
    const map: Record<string, string> = { ...DEFAULT_SECTION_LABELS };
    for (const preset of schemas) {
      for (const option of preset.available_sections) {
        map[option.key] = option.label;
      }
    }
    return map;
  }, [schemas]);

  const verdictMeta =
    match.fit_verdict === "alto"
      ? {
          label: "Ajuste alto",
          badgeClass: "border-success/25 bg-success-soft text-success",
          barClass: "bg-success",
        }
      : match.fit_verdict === "medio"
        ? {
            label: "Ajuste medio",
            badgeClass: "border-warning/30 bg-warning-soft text-warning",
            barClass: "bg-warning",
          }
        : {
            label: "Ajuste bajo",
            badgeClass:
              "border-destructive/25 bg-destructive-soft text-destructive",
            barClass: "bg-destructive",
          };

  const filteredRequirements = useMemo(() => {
    if (statusFilter === "all") return match.requirement_matches;
    return match.requirement_matches.filter(
      (item) => item.status === statusFilter,
    );
  }, [match.requirement_matches, statusFilter]);

  const suggestionApplied =
    suggestion.schema_id === currentSchemaId &&
    sectionsEqual(suggestion.sections, selectedSections);

  const statusCounts: { key: MatchStatus; count: number }[] = [
    { key: "direct", count: match.breakdown.direct_count },
    { key: "equivalent", count: match.breakdown.equivalent_count },
    { key: "partial", count: match.breakdown.partial_count },
    {
      key: "related_non_equivalent",
      count: match.breakdown.related_non_equivalent_count,
    },
    { key: "missing", count: match.breakdown.missing_count },
  ];

  const totalKeywords =
    match.keyword_analysis.exact.length +
    match.keyword_analysis.equivalent.length +
    match.keyword_analysis.semantic.length +
    match.keyword_analysis.missing.length;

  return (
    <section
      className="flex min-h-[65vh] flex-col bg-muted lg:h-full lg:min-h-0 lg:overflow-hidden"
      aria-labelledby="pre-analysis-title"
    >
      {/* Top header with direct CTA */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-border bg-card px-4 py-2.5 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          <h2
            id="pre-analysis-title"
            className="truncate text-xs font-medium text-foreground"
          >
            Pre-análisis · {job.role_title}
          </h2>
          <Badge
            variant="outline"
            className={cn(
              "shrink-0 rounded-md px-2 py-0 font-mono text-[11px] font-medium",
              verdictMeta.badgeClass,
            )}
          >
            {match.profile_fit_score}/100 · {verdictMeta.label}
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {hasPdf && onShowPdf && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="btn-press h-8 gap-1.5 rounded-lg px-2.5 text-xs"
              onClick={onShowPdf}
              disabled={isBusy}
            >
              <FileText className="size-3.5" />
              Ver PDF
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            className="btn-press h-8 gap-1.5 rounded-lg bg-primary px-3 text-xs font-medium text-primary-foreground hover:bg-primary/90"
            onClick={onGenerateNow}
            disabled={isBusy}
          >
            <Sparkles className="size-3.5" />
            Generar CV ahora
            <ArrowRight className="size-3.5 opacity-80" />
          </Button>
        </div>
      </div>

      {/* Scrollable analysis content */}
      <div className="scroll-slim flex-1 space-y-4 overflow-y-auto p-4 sm:p-5">
        {isStale && (
          <div
            role="status"
            className="animate-enter flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/30 bg-warning-soft px-3 py-2 text-xs text-foreground"
          >
            <span>
              La oferta o el perfil cambió desde este pre-análisis.
            </span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isBusy}
              onClick={onReAnalyze}
              className="btn-press h-7 gap-1 rounded-md border-warning/40 bg-card px-2 text-[11px] font-medium"
            >
              <RefreshCw className="size-3" />
              Volver a analizar
            </Button>
          </div>
        )}

        {/* Fit score & breakdown */}
        <Card size="sm" className="animate-enter">
          <CardHeader className="border-b border-border">
            <div className="flex items-baseline justify-between gap-3">
              <div className="min-w-0">
                <CardTitle className="text-sm">
                  Compatibilidad perfil-puesto
                </CardTitle>
                <CardDescription className="mt-0.5 text-xs">
                  {[
                    analysis.candidate_name,
                    job.work_area,
                    job.seniority,
                    `Idioma ${job.detected_lang.toUpperCase()}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </CardDescription>
              </div>
              <div className="shrink-0 text-right">
                <span className="font-mono text-xl font-semibold text-foreground tabular-nums">
                  {match.profile_fit_score}
                </span>
                <span className="font-mono text-xs text-muted-foreground">
                  /100
                </span>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-3">
            <div
              className="h-2 w-full overflow-hidden rounded-full bg-muted"
              role="meter"
              aria-label="Puntaje de compatibilidad"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={match.profile_fit_score}
            >
              <div
                className={cn(
                  "h-full rounded-full transition-[width] duration-300",
                  verdictMeta.barClass,
                )}
                style={{
                  width: `${Math.max(0, Math.min(100, match.profile_fit_score))}%`,
                }}
              />
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-md border border-border bg-muted/35 px-3 py-2">
                <p className="text-[11px] text-muted-foreground">Excluyentes</p>
                <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                  {Math.round(match.breakdown.must_have_ratio * 100)}%
                </p>
              </div>
              <div className="rounded-md border border-border bg-muted/35 px-3 py-2">
                <p className="text-[11px] text-muted-foreground">Deseables</p>
                <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                  {Math.round(match.breakdown.nice_to_have_ratio * 100)}%
                </p>
              </div>
              <div className="rounded-md border border-border bg-muted/35 px-3 py-2">
                <p className="text-[11px] text-muted-foreground">Keywords</p>
                <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                  {Math.round(match.breakdown.keyword_coverage_ratio * 100)}%
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 border-t border-border pt-2.5">
              {statusCounts.map(({ key, count }) => {
                const meta = MATCH_STATUS_META[key];
                return (
                  <Badge
                    key={key}
                    variant="outline"
                    className={cn(
                      "rounded-md px-2 py-0.5 font-mono text-[11px] font-normal",
                      meta.className,
                    )}
                  >
                    {meta.label}: {count}
                  </Badge>
                );
              })}
            </div>

            {match.missing_must_haves.length > 0 && (
              <div className="rounded-md border border-destructive/25 bg-destructive-soft px-3 py-2 text-xs">
                <p className="flex items-center gap-1.5 font-medium text-destructive">
                  <AlertTriangle className="size-3.5 shrink-0" />
                  Excluyentes sin cobertura ({match.missing_must_haves.length})
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4 text-muted-foreground">
                  {match.missing_must_haves.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Suggested schema & sections */}
        <Card size="sm" className="animate-enter">
          <CardHeader className="border-b border-border">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Layers className="size-3.5 text-muted-foreground" />
                <CardTitle className="text-sm">
                  Esquema y secciones sugeridas
                </CardTitle>
              </div>
              {suggestionApplied ? (
                <Badge
                  variant="outline"
                  className="gap-1 rounded-md border-success/25 bg-success-soft px-2 py-0.5 text-[11px] font-medium text-success"
                >
                  <Check className="size-3" />
                  Aplicado
                </Badge>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => onApplySuggestion(suggestion)}
                  className="btn-press h-7 rounded-md px-2.5 text-xs"
                >
                  Aplicar sugerencia
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            <p className="text-muted-foreground">{suggestion.reason}</p>
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge
                variant="secondary"
                className="rounded-md px-2 py-0.5 font-medium"
              >
                {suggestion.schema_name}
              </Badge>
              {suggestion.sections.map((section) => (
                <Badge
                  key={section}
                  variant="outline"
                  className="rounded-md px-2 py-0.5 font-normal text-muted-foreground"
                >
                  {sectionLabelMap[section] ?? section}
                </Badge>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* 5-state Requirements */}
        <Card size="sm" className="animate-enter">
          <CardHeader className="border-b border-border">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-sm">
                Requisitos ({match.requirement_matches.length})
              </CardTitle>
              <div className="flex flex-wrap gap-1">
                <button
                  type="button"
                  onClick={() => setStatusFilter("all")}
                  className={cn(
                    "rounded-md border px-2 py-0.5 text-[11px] transition-colors",
                    statusFilter === "all"
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-background text-muted-foreground hover:text-foreground",
                  )}
                >
                  Todos
                </button>
                {statusCounts
                  .filter((item) => item.count > 0)
                  .map(({ key, count }) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setStatusFilter(key)}
                      className={cn(
                        "rounded-md border px-2 py-0.5 text-[11px] transition-colors",
                        statusFilter === key
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-background text-muted-foreground hover:text-foreground",
                      )}
                    >
                      {MATCH_STATUS_META[key].label} ({count})
                    </button>
                  ))}
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {filteredRequirements.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No hay requisitos en esta categoría.
              </p>
            ) : (
              <ul className="space-y-2.5">
                {filteredRequirements.map((req) => {
                  const statusMeta = MATCH_STATUS_META[req.status];
                  return (
                    <li
                      key={req.requirement_id}
                      className="border-l-2 border-border pl-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="text-xs font-medium text-foreground">
                          {req.requirement_text}
                        </span>
                        <div className="flex shrink-0 items-center gap-1">
                          <Badge
                            variant="outline"
                            className="rounded-md px-1.5 py-0 text-[10px] font-normal text-muted-foreground"
                          >
                            {req.priority === "must_have"
                              ? "Excluyente"
                              : "Deseable"}
                          </Badge>
                          <Badge
                            variant="outline"
                            className={cn(
                              "rounded-md px-1.5 py-0 text-[10px] font-medium",
                              statusMeta.className,
                            )}
                          >
                            {statusMeta.label}
                          </Badge>
                        </div>
                      </div>
                      {req.rationale && (
                        <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                          {req.rationale}
                        </p>
                      )}
                      {req.matched_terms.length > 0 && (
                        <div className="mt-1 flex flex-wrap gap-1">
                          {req.matched_terms.map((term) => (
                            <Badge
                              key={term}
                              variant="secondary"
                              className="rounded-md px-1.5 py-0 font-mono text-[10px] font-normal"
                            >
                              {term}
                            </Badge>
                          ))}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </CardContent>
        </Card>

        {/* 4-category Keywords */}
        <Card size="sm" className="animate-enter">
          <CardHeader className="border-b border-border">
            <CardTitle className="text-sm">
              Keywords del puesto ({totalKeywords})
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            {KEYWORD_CATEGORY_META.map((cat) => {
              const items = match.keyword_analysis[cat.key];
              return (
                <div
                  key={cat.key}
                  className="rounded-md border border-border bg-muted/25 p-2.5"
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-xs font-medium text-foreground">
                      {cat.label}
                    </span>
                    <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                      {items.length}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {cat.hint}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {items.length === 0 ? (
                      <span className="text-[11px] text-muted-foreground">
                        —
                      </span>
                    ) : (
                      items.map((kw) => (
                        <Badge
                          key={kw}
                          variant="outline"
                          className={cn(
                            "rounded-md px-1.5 py-0 font-mono text-[10px] font-normal",
                            cat.badgeClass,
                          )}
                        >
                          {kw}
                        </Badge>
                      ))
                    )}
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </section>
  );
}
