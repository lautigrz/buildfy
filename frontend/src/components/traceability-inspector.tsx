import { useMemo, useState } from "react";
import { AlertTriangle, Check, FileSearch, GitCompareArrows } from "lucide-react";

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
  AuditIssue,
  AuditSeverity,
  CvResult,
  KeywordAnalysis,
  TraceabilityEntry,
  TraceabilitySection,
} from "@/types/cv-agent";

type TraceabilityFilter = "all" | "modified" | "issues";
type KeywordMatchKind = "exact" | "equivalent" | "semantic" | "other";

const SECTION_META: {
  key: TraceabilitySection;
  title: string;
  description: string;
}[] = [
  {
    key: "summary",
    title: "Resumen",
    description: "Síntesis profesional respaldada por el perfil base y evidencias.",
  },
  {
    key: "experience_bullet",
    title: "Experiencias",
    description: "Logros y responsabilidades adaptados por puesto.",
  },
  {
    key: "project_bullet",
    title: "Proyectos",
    description: "Aspectos técnicos y resultados seleccionados por proyecto.",
  },
  {
    key: "skill_group",
    title: "Habilidades",
    description: "Grupos de skills trazados contra el inventario del perfil.",
  },
];

const SOURCE_KIND_LABELS: Record<string, string> = {
  experience: "Experiencia",
  responsibility: "Responsabilidad",
  achievement: "Logro",
  project: "Proyecto",
  skill: "Habilidad",
  education: "Educación",
  certification: "Certificación",
  language: "Idioma",
  reference: "Referencia",
};

const SECTION_ALIASES: Record<TraceabilitySection, string[]> = {
  summary: ["summary", "resumen"],
  experience_bullet: ["experience_bullet", "experience", "experiencias"],
  project_bullet: ["project_bullet", "projects", "project", "proyectos"],
  skill_group: ["skill_group", "skills", "habilidades"],
};

function normalizeText(value: string): string {
  return value.trim().replace(/\s+/g, " ").toLowerCase();
}

function sourceKindLabel(kind: string): string {
  return SOURCE_KIND_LABELS[kind] ?? kind;
}

function parseEntryLabel(itemLabel: string): {
  path: string;
  context: string | null;
} {
  const match = itemLabel.match(/^([^\s(]+)\s*\((.+)\)$/);
  if (!match) {
    return { path: itemLabel, context: null };
  }
  return {
    path: match[1] ?? itemLabel,
    context: match[2]?.trim() || null,
  };
}

function isEntryModified(entry: TraceabilityEntry): boolean {
  if (entry.sources.length === 0) {
    return false;
  }

  if (entry.section === "skill_group") {
    const generatedItems = entry.generated_text
      .split(",")
      .map((item) => normalizeText(item))
      .filter(Boolean);
    const sourceTexts = new Set(
      entry.sources.map((source) => normalizeText(source.text)),
    );
    if (generatedItems.length === 0) {
      return false;
    }
    return (
      generatedItems.length !== entry.sources.length ||
      generatedItems.some((item) => !sourceTexts.has(item))
    );
  }

  const normalizedGenerated = normalizeText(entry.generated_text);
  if (entry.sources.length === 1) {
    return normalizeText(entry.sources[0].text) !== normalizedGenerated;
  }

  return !entry.sources.some(
    (source) => normalizeText(source.text) === normalizedGenerated,
  );
}

function locationMatches(candidate: string, target: string): boolean {
  if (!candidate || !target) return false;
  if (candidate === target) return true;
  return (
    target.startsWith(`${candidate}.`) ||
    target.startsWith(`${candidate} `) ||
    target.startsWith(`${candidate}(`) ||
    candidate.startsWith(`${target}.`) ||
    candidate.startsWith(`${target} `) ||
    candidate.startsWith(`${target}(`)
  );
}

function matchAuditIssues(
  entry: TraceabilityEntry,
  issues: AuditIssue[],
): AuditIssue[] {
  if (issues.length === 0) return [];

  const { path } = parseEntryLabel(entry.item_label);
  const normLabel = normalizeText(entry.item_label);
  const normPath = normalizeText(path);
  const parentExpOrProjPath = normPath.includes(".")
    ? normPath.split(".")[0]
    : normPath;
  const aliases = SECTION_ALIASES[entry.section];

  return issues.filter((issue) => {
    if (
      issue.source_ids &&
      issue.source_ids.length > 0 &&
      issue.source_ids.some((id) => entry.source_ids.includes(id))
    ) {
      return true;
    }

    const rawLoc = issue.location ? normalizeText(issue.location) : "";
    if (rawLoc) {
      if (
        locationMatches(rawLoc, normLabel) ||
        locationMatches(rawLoc, normPath) ||
        locationMatches(rawLoc, parentExpOrProjPath) ||
        aliases.includes(rawLoc)
      ) {
        return true;
      }
      return false;
    }

    const rawSection = issue.section ? normalizeText(issue.section) : "";
    if (rawSection && aliases.includes(rawSection)) {
      return true;
    }

    return false;
  });
}

function buildKeywordLookup(keywordAnalysis?: KeywordAnalysis | null): {
  classify: (keyword: string) => KeywordMatchKind;
  hasTaxonomy: boolean;
} {
  if (!keywordAnalysis) {
    return {
      classify: () => "other",
      hasTaxonomy: false,
    };
  }

  const exactSet = new Set(keywordAnalysis.exact.map(normalizeText));
  const equivalentSet = new Set(keywordAnalysis.equivalent.map(normalizeText));
  const semanticSet = new Set(keywordAnalysis.semantic.map(normalizeText));

  for (const detail of keywordAnalysis.details) {
    const key = normalizeText(detail.keyword);
    if (detail.category === "exact") exactSet.add(key);
    else if (detail.category === "equivalent") equivalentSet.add(key);
    else if (detail.category === "semantic") semanticSet.add(key);
  }

  return {
    hasTaxonomy: exactSet.size > 0 || equivalentSet.size > 0 || semanticSet.size > 0,
    classify: (keyword: string) => {
      const normalized = normalizeText(keyword);
      if (exactSet.has(normalized)) return "exact";
      if (equivalentSet.has(normalized)) return "equivalent";
      if (semanticSet.has(normalized)) return "semantic";
      return "other";
    },
  };
}

function severityMeta(severity: AuditSeverity): {
  label: string;
  className: string;
} {
  if (severity === "critical" || severity === "error") {
    return {
      label: "Crítica",
      className: "border-destructive/25 bg-destructive-soft text-destructive",
    };
  }
  if (severity === "warning") {
    return {
      label: "Observación",
      className: "border-warning/30 bg-warning-soft text-warning",
    };
  }
  return {
    label: "Nota",
    className: "border-border bg-muted text-muted-foreground",
  };
}

function KeywordBadge({
  keyword,
  kind,
}: {
  keyword: string;
  kind: KeywordMatchKind;
}) {
  if (kind === "exact") {
    return (
      <Badge
        variant="outline"
        title="Keyword exacta del puesto"
        className="rounded-md border-success/25 bg-success-soft px-1.5 py-0 font-mono text-[11px] font-normal text-success"
      >
        <span>{keyword}</span>
        <span className="ml-1 text-[9px] uppercase tracking-wider opacity-75">
          exacta
        </span>
      </Badge>
    );
  }

  if (kind === "equivalent") {
    return (
      <Badge
        variant="outline"
        title="Keyword equivalente respaldada por el perfil"
        className="rounded-md border-dashed border-foreground/25 bg-secondary px-1.5 py-0 font-mono text-[11px] font-normal text-foreground"
      >
        <span>{keyword}</span>
        <span className="ml-1 text-[9px] uppercase tracking-wider text-muted-foreground">
          equiv.
        </span>
      </Badge>
    );
  }

  if (kind === "semantic") {
    return (
      <Badge
        variant="outline"
        title="Término relacionado semánticamente"
        className="rounded-md border-warning/30 bg-warning-soft px-1.5 py-0 font-mono text-[11px] font-normal text-warning"
      >
        {keyword}
      </Badge>
    );
  }

  return (
    <Badge
      variant="secondary"
      className="rounded-md px-1.5 py-0 font-mono text-[11px] font-normal"
    >
      {keyword}
    </Badge>
  );
}

interface TraceabilityInspectorProps {
  result: CvResult;
}

export function TraceabilityInspector({ result }: TraceabilityInspectorProps) {
  const [filter, setFilter] = useState<TraceabilityFilter>("all");
  const traceability = result.traceability ?? null;
  const auditIssues = result.audit?.issues;

  const keywordLookup = useMemo(
    () => buildKeywordLookup(result.match_report?.keyword_analysis),
    [result.match_report?.keyword_analysis],
  );

  const enrichedEntries = useMemo(() => {
    if (!traceability) return [];
    const issuesList = auditIssues ?? [];
    return traceability.entries.map((entry, index) => {
      const modified = isEntryModified(entry);
      const issues = matchAuditIssues(entry, issuesList);
      return {
        id: `${entry.section}-${index}-${entry.item_label}`,
        entry,
        modified,
        issues,
      };
    });
  }, [traceability, auditIssues]);

  const counts = useMemo(() => {
    const total = enrichedEntries.length;
    const modified = enrichedEntries.filter((item) => item.modified).length;
    const withIssues = enrichedEntries.filter(
      (item) => item.issues.length > 0,
    ).length;
    return { total, modified, withIssues };
  }, [enrichedEntries]);

  const filteredEntries = useMemo(() => {
    if (filter === "modified") {
      return enrichedEntries.filter((item) => item.modified);
    }
    if (filter === "issues") {
      return enrichedEntries.filter((item) => item.issues.length > 0);
    }
    return enrichedEntries;
  }, [enrichedEntries, filter]);

  const groupedSections = useMemo(() => {
    return SECTION_META.map((section) => ({
      ...section,
      items: filteredEntries.filter(
        (item) => item.entry.section === section.key,
      ),
    })).filter((section) => section.items.length > 0);
  }, [filteredEntries]);

  if (!traceability || traceability.entries.length === 0) {
    return (
      <Card size="sm" className="animate-enter">
        <CardHeader className="border-b border-border">
          <div className="flex items-center gap-2">
            <FileSearch className="size-4 text-muted-foreground" />
            <CardTitle className="text-sm">
              Inspector de trazabilidad
            </CardTitle>
          </div>
          <CardDescription className="text-xs">
            Emparejamiento entre el CV generado y las fuentes del CV madre.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="rounded-md border border-dashed border-border bg-muted/25 px-4 py-6 text-center">
            <p className="text-xs font-medium text-foreground">
              Sin datos de trazabilidad disponibles
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {!traceability
                ? "Esta generación no incluyó un reporte de trazabilidad."
                : "No se registraron ítems trazables para las secciones activas del CV."}
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  const allTraced =
    traceability.missing_source_ids.length === 0 &&
    traceability.untraced_items.length === 0;

  return (
    <div className="animate-enter space-y-4">
      <Card size="sm">
        <CardHeader className="border-b border-border">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <GitCompareArrows className="size-4 text-muted-foreground" />
                <CardTitle className="text-sm">
                  Inspector de trazabilidad (CV generado ↔ CV madre)
                </CardTitle>
              </div>
              <CardDescription className="mt-0.5 text-xs">
                Verificá cada ítem final junto con sus fuentes originales del
                perfil y keywords incorporadas.
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant="outline"
                className={cn(
                  "gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
                  allTraced
                    ? "border-success/25 bg-success-soft text-success"
                    : "border-warning/30 bg-warning-soft text-warning",
                )}
              >
                {allTraced ? (
                  <Check className="size-3" />
                ) : (
                  <AlertTriangle className="size-3" />
                )}
                {allTraced
                  ? "100% trazado"
                  : `${traceability.untraced_items.length} sin fuente · ${traceability.missing_source_ids.length} IDs faltantes`}
              </Badge>
              <span className="font-mono text-xs text-muted-foreground tabular-nums">
                {traceability.cited_source_ids.length} fuentes citadas
              </span>
            </div>
          </div>
        </CardHeader>

        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div
            className="flex flex-wrap items-center gap-1.5"
            role="group"
            aria-label="Filtrar ítems de trazabilidad"
          >
            <Button
              type="button"
              size="xs"
              variant={filter === "all" ? "default" : "outline"}
              onClick={() => setFilter("all")}
              className="btn-press"
            >
              Todos
              <span className="font-mono text-[11px] opacity-80 tabular-nums">
                {counts.total}
              </span>
            </Button>
            <Button
              type="button"
              size="xs"
              variant={filter === "modified" ? "default" : "outline"}
              onClick={() => setFilter("modified")}
              className="btn-press"
            >
              Modificados
              <span className="font-mono text-[11px] opacity-80 tabular-nums">
                {counts.modified}
              </span>
            </Button>
            <Button
              type="button"
              size="xs"
              variant={filter === "issues" ? "default" : "outline"}
              onClick={() => setFilter("issues")}
              className="btn-press"
            >
              Con observaciones
              <span className="font-mono text-[11px] opacity-80 tabular-nums">
                {counts.withIssues}
              </span>
            </Button>
          </div>

          {keywordLookup.hasTaxonomy && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
              <span>Keywords:</span>
              <span className="inline-flex items-center gap-1 rounded border border-success/25 bg-success-soft px-1.5 py-0.5 font-mono text-[10px] text-success">
                exacta
              </span>
              <span className="inline-flex items-center gap-1 rounded border border-dashed border-foreground/25 bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-foreground">
                equiv.
              </span>
            </div>
          )}
        </CardContent>
      </Card>

      {groupedSections.length === 0 ? (
        <Card size="sm">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
            <p className="text-xs text-muted-foreground">
              {filter === "modified"
                ? "No hay ítems modificados respecto al texto original del CV madre."
                : "No hay ítems con observaciones de auditoría para mostrar."}
            </p>
            <Button
              type="button"
              size="xs"
              variant="outline"
              onClick={() => setFilter("all")}
            >
              Ver todos
            </Button>
          </CardContent>
        </Card>
      ) : (
        groupedSections.map((section) => (
          <Card key={section.key} size="sm">
            <CardHeader className="border-b border-border">
              <div className="flex items-baseline justify-between gap-2">
                <div>
                  <CardTitle className="text-sm">{section.title}</CardTitle>
                  <CardDescription className="text-xs">
                    {section.description}
                  </CardDescription>
                </div>
                <span className="font-mono text-xs text-muted-foreground tabular-nums">
                  {section.items.length}{" "}
                  {section.items.length === 1 ? "ítem" : "ítems"}
                </span>
              </div>
            </CardHeader>

            <CardContent className="space-y-3">
              {section.items.map(({ id, entry, modified, issues }) => {
                const { path, context } = parseEntryLabel(entry.item_label);
                const resolvedIds = new Set(
                  entry.sources.map((source) => source.id),
                );
                const missingIds = entry.source_ids.filter(
                  (sourceId) => !resolvedIds.has(sourceId),
                );

                return (
                  <article
                    key={id}
                    className={cn(
                      "rounded-lg border border-border bg-card p-3 transition-colors",
                      issues.length > 0 && "border-warning/40",
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {context ? (
                          <span className="text-xs font-medium text-foreground">
                            {context}
                          </span>
                        ) : null}
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {path}
                        </span>
                        {entry.parent_source_id && (
                          <Badge
                            variant="outline"
                            className="rounded-md px-1.5 py-0 font-mono text-[10px] font-normal text-muted-foreground"
                          >
                            {entry.parent_source_id}
                          </Badge>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5">
                        {entry.sources.length > 0 ? (
                          <Badge
                            variant="outline"
                            className={cn(
                              "rounded-md px-1.5 py-0 text-[10px] font-medium",
                              modified
                                ? "border-border bg-secondary text-foreground"
                                : "border-border bg-card text-muted-foreground",
                            )}
                          >
                            {modified ? "Adaptado" : "Literal"}
                          </Badge>
                        ) : (
                          <Badge
                            variant="outline"
                            className="rounded-md border-warning/30 bg-warning-soft px-1.5 py-0 text-[10px] font-medium text-warning"
                          >
                            Sin fuente
                          </Badge>
                        )}
                        {issues.length > 0 && (
                          <Badge
                            variant="outline"
                            className="rounded-md border-warning/30 bg-warning-soft px-1.5 py-0 text-[10px] font-medium text-warning"
                          >
                            {issues.length}{" "}
                            {issues.length === 1
                              ? "observación"
                              : "observaciones"}
                          </Badge>
                        )}
                      </div>
                    </div>

                    <div className="mt-2.5 grid gap-2.5 lg:grid-cols-2">
                      <div className="space-y-2 rounded-md border border-border bg-background/60 p-2.5">
                        <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                          CV generado
                        </p>
                        <p className="text-xs leading-relaxed text-foreground">
                          {entry.generated_text}
                        </p>

                        {entry.keywords_used.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 pt-0.5">
                            {entry.keywords_used.map((keyword) => (
                              <KeywordBadge
                                key={keyword}
                                keyword={keyword}
                                kind={keywordLookup.classify(keyword)}
                              />
                            ))}
                          </div>
                        )}
                      </div>

                      <div className="space-y-2 rounded-md border border-border/80 bg-muted/35 p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                            CV madre (fuente)
                          </p>
                          {entry.source_ids.length > 0 && (
                            <span className="font-mono text-[10px] text-muted-foreground tabular-nums">
                              {entry.source_ids.join(", ")}
                            </span>
                          )}
                        </div>

                        {entry.sources.length === 0 && missingIds.length === 0 ? (
                          <p className="text-xs text-muted-foreground">
                            No se declararon `source_ids` para este ítem.
                          </p>
                        ) : (
                          <ul className="space-y-2">
                            {entry.sources.map((source) => (
                              <li
                                key={source.id}
                                className="border-l-2 border-border pl-2.5"
                              >
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <Badge
                                    variant="outline"
                                    className="rounded-md bg-card px-1.5 py-0 text-[10px] font-medium text-foreground"
                                  >
                                    {sourceKindLabel(source.kind)}
                                  </Badge>
                                  <span className="font-mono text-[10px] text-muted-foreground">
                                    {source.id}
                                  </span>
                                </div>
                                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                                  {source.text}
                                </p>
                              </li>
                            ))}
                            {missingIds.map((missingId) => (
                              <li
                                key={missingId}
                                className="border-l-2 border-destructive/40 pl-2.5 text-xs text-destructive"
                              >
                                <span className="font-mono text-[11px]">
                                  {missingId}
                                </span>{" "}
                                — fuente no encontrada en el perfil madre.
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>

                    {issues.length > 0 && (
                      <ul className="mt-2.5 space-y-1.5 border-t border-border pt-2.5">
                        {issues.map((issue, issueIndex) => {
                          const meta = severityMeta(issue.severity);
                          const issueText =
                            issue.explanation ?? issue.message ?? "";
                          const issueFix =
                            issue.suggested_fix || issue.suggestion || "";
                          return (
                            <li
                              key={
                                issue.id ??
                                `${id}-issue-${issueIndex}-${issueText}`
                              }
                              className="flex flex-wrap items-start gap-2 rounded-md bg-warning-soft/60 px-2.5 py-1.5 text-xs"
                            >
                              <Badge
                                variant="outline"
                                className={cn(
                                  "mt-0.5 shrink-0 rounded-md px-1.5 py-0 text-[10px] font-medium",
                                  meta.className,
                                )}
                              >
                                {meta.label}
                              </Badge>
                              <div className="min-w-0 flex-1 space-y-0.5">
                                <p className="leading-relaxed text-foreground">
                                  {issueText}
                                </p>
                                {issueFix && (
                                  <p className="text-[11px] text-muted-foreground">
                                    Sugerencia: {issueFix}
                                  </p>
                                )}
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </article>
                );
              })}
            </CardContent>
          </Card>
        ))
      )}
    </div>
  );
}
