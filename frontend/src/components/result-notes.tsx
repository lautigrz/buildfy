import {
  Check,
  CircleAlert,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from "lucide-react";

import { FeedbackNotes } from "@/components/feedback-notes";
import { TraceabilityInspector } from "@/components/traceability-inspector";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";
import type {
  AuditIssue,
  AuditSeverity,
  CvResult,
  CvSchemaId,
  CvSchemaPreset,
  JobRequirement,
} from "@/types/cv-agent";

interface ResultNotesProps {
  result: CvResult;
  currentSchemaId?: CvSchemaId;
  schemas?: CvSchemaPreset[];
  onApplySchema?: (id: CvSchemaId) => void;
}

export function ResultNotes({
  result,
  currentSchemaId,
  schemas,
  onApplySchema,
}: ResultNotesProps) {
  const failed = result.checks.filter((check) => !check.passed);
  const judge = result.judge;
  const judgeActive = Boolean(judge?.evaluated && judge.score !== null);
  const audit =
    result.audit && result.audit.evaluated !== false ? result.audit : null;
  const auditScore = audit
    ? (audit.document_ats_score ?? audit.score ?? null)
    : null;
  const resolvedIssues: AuditIssue[] = result.resolved_issues ?? [];
  const autoRepaired = Boolean(result.auto_repaired);
  const autoRepairAttempts = result.auto_repair_attempts ?? 0;

  const auditSeverityMeta = (severity: AuditSeverity) => {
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
  };
  const jobAnalysis = result.job_analysis ?? null;
  const keyRequirements: JobRequirement[] = jobAnalysis
    ? [
        ...jobAnalysis.requirements.filter(
          (req) => req.priority === "must_have",
        ),
        ...jobAnalysis.requirements.filter(
          (req) => req.priority === "nice_to_have",
        ),
      ].slice(0, 6)
    : [];
  const analyzedMustHave = jobAnalysis
    ? jobAnalysis.requirements.filter((req) => req.priority === "must_have")
    : [];
  const analyzedNiceToHave = jobAnalysis
    ? jobAnalysis.requirements.filter((req) => req.priority === "nice_to_have")
    : [];
  const suggestedSchemaPreset =
    jobAnalysis &&
    currentSchemaId &&
    jobAnalysis.recommended_schema !== currentSchemaId
      ? (schemas?.find(
          (item) => item.id === jobAnalysis.recommended_schema,
        ) ?? {
          id: jobAnalysis.recommended_schema,
          name:
            jobAnalysis.recommended_schema === "it"
              ? "Tecnología / IT"
              : "General / Primer empleo",
        })
      : null;
  const recommendedSchemaLabel = jobAnalysis
    ? (schemas?.find((item) => item.id === jobAnalysis.recommended_schema)
        ?.name ??
      (jobAnalysis.recommended_schema === "it"
        ? "Tecnología / IT"
        : "General / Primer empleo"))
    : null;
  const jobMeta = jobAnalysis
    ? [
        jobAnalysis.work_area.trim(),
        jobAnalysis.seniority.trim(),
        `Idioma ${jobAnalysis.detected_lang.toUpperCase()}`,
      ].filter(Boolean)
    : [];

  const verdictMeta =
    judge?.verdict === "alto"
      ? {
          label: "Probabilidad alta",
          className: "border-success/25 bg-success-soft text-success",
        }
      : judge?.verdict === "medio"
        ? {
            label: "Probabilidad media",
            className: "border-warning/30 bg-warning-soft text-warning",
          }
        : judge?.verdict === "bajo"
          ? {
              label: "Probabilidad baja",
              className:
                "border-destructive/25 bg-destructive-soft text-destructive",
            }
          : null;

  const statusTag = (status: "met" | "partial" | "missing") => {
    if (status === "met") {
      return {
        label: "Cumplido",
        className: "border-success/25 bg-success-soft text-success",
      };
    }
    if (status === "partial") {
      return {
        label: "Parcial",
        className: "border-warning/30 bg-warning-soft text-warning",
      };
    }
    return {
      label: "Faltante",
      className: "border-destructive/25 bg-destructive-soft text-destructive",
    };
  };

  const scoreBarColor =
    result.ats_score >= 75
      ? "bg-success"
      : result.ats_score >= 50
        ? "bg-warning"
        : "bg-destructive";

  return (
    <section className="animate-enter w-full space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant="outline"
            className={cn(
              "gap-1.5 rounded-md px-2.5 py-0.5 text-xs font-medium",
              result.ats_passed
                ? "border-success/25 bg-success-soft text-success"
                : "border-warning/30 bg-warning-soft text-warning",
            )}
          >
            {result.ats_passed ? (
              <Check className="size-3" />
            ) : (
              <CircleAlert className="size-3" />
            )}
            {result.ats_passed ? "ATS técnico verificado" : "ATS técnico con avisos"}
          </Badge>

          {verdictMeta && (
            <Badge
              variant="outline"
              className={cn(
                "rounded-md px-2.5 py-0.5 text-xs font-medium",
                verdictMeta.className,
              )}
            >
              {verdictMeta.label}
            </Badge>
          )}

          {audit && (
            <Badge
              variant="outline"
              className={cn(
                "gap-1.5 rounded-md px-2.5 py-0.5 text-xs font-medium",
                audit.passed
                  ? "border-success/25 bg-success-soft text-success"
                  : "border-destructive/25 bg-destructive-soft text-destructive",
              )}
            >
              {audit.passed ? (
                <ShieldCheck className="size-3" />
              ) : (
                <ShieldAlert className="size-3" />
              )}
              {auditScore !== null
                ? `Auditoría ${auditScore}/100`
                : audit.passed
                  ? "Auditoría aprobada"
                  : "Auditoría con hallazgos"}
            </Badge>
          )}

          {autoRepaired && (
            <Badge
              variant="outline"
              className="gap-1.5 rounded-md border-success/25 bg-success-soft px-2.5 py-0.5 text-xs font-medium text-success"
            >
              <Wrench className="size-3" />
              Autocorregido
              {resolvedIssues.length > 0
                ? ` · ${resolvedIssues.length} ${
                    resolvedIssues.length === 1 ? "hallazgo" : "hallazgos"
                  }`
                : ""}
            </Badge>
          )}
        </div>

        <span className="font-mono text-xs text-muted-foreground tabular-nums">
          {result.keywords.length} keywords · {result.gaps.length} faltantes ·{" "}
          {result.lang.toUpperCase()}
          {result.schema?.name ? ` · ${result.schema.name}` : ""}
        </span>
      </div>

      <Tabs defaultValue="summary" className="w-full">
        <TabsList className="w-full justify-start sm:w-fit">
          <TabsTrigger value="summary">Resumen y puntaje</TabsTrigger>
          <TabsTrigger value="requirements">Requisitos</TabsTrigger>
          <TabsTrigger value="feedback">Selección y keywords</TabsTrigger>
          <TabsTrigger value="traceability">Trazabilidad</TabsTrigger>
        </TabsList>

        <TabsContent value="summary" className="mt-3 space-y-4">
          <Card size="sm" className="animate-enter">
            <CardHeader className="border-b border-border">
              <div className="flex items-baseline justify-between gap-3">
                <div>
                  <CardTitle>
                    {judgeActive
                      ? "Evaluación del Juez ATS"
                      : "Score ATS técnico"}
                  </CardTitle>
                  <CardDescription className="mt-0.5 text-xs">
                    {judgeActive && judge
                      ? `Evaluado sobre el texto extraído del PDF${
                          judge.model ? ` (${judge.model})` : ""
                        }.`
                      : "Basado en estructura, keywords, hechos, experiencia y herramientas."}
                  </CardDescription>
                </div>
                <div className="text-right">
                  <span className="font-mono text-xl font-semibold text-foreground tabular-nums">
                    {result.ats_score}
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
                aria-label={
                  judgeActive
                    ? "Probabilidad de filtro (Juez ATS)"
                    : "Score ATS técnico"
                }
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={result.ats_score}
              >
                <div
                  className={cn(
                    "h-full rounded-full transition-[width] duration-300",
                    scoreBarColor,
                  )}
                  style={{
                    width: `${Math.max(0, Math.min(100, result.ats_score))}%`,
                  }}
                />
              </div>

              {judgeActive && judge ? (
                <>
                  {judge.summary && (
                    <p className="text-sm leading-relaxed text-foreground">
                      {judge.summary}
                    </p>
                  )}

                  {typeof result.technical_score === "number" && (
                    <p className="font-mono text-xs text-muted-foreground tabular-nums">
                      Chequeo técnico determinístico del PDF:{" "}
                      {result.technical_score}/100
                    </p>
                  )}

                  {judge.rubric && (
                    <ul className="grid gap-2 border-t border-border pt-3 sm:grid-cols-2 lg:grid-cols-4">
                      <li className="rounded-md border border-border bg-muted/35 px-3 py-2">
                        <p className="text-[11px] text-muted-foreground">
                          Excluyentes
                        </p>
                        <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                          {judge.rubric.must_have_score}/40
                        </p>
                      </li>
                      <li className="rounded-md border border-border bg-muted/35 px-3 py-2">
                        <p className="text-[11px] text-muted-foreground">
                          Experiencia
                        </p>
                        <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                          {judge.rubric.experience_score}/25
                        </p>
                      </li>
                      <li className="rounded-md border border-border bg-muted/35 px-3 py-2">
                        <p className="text-[11px] text-muted-foreground">
                          Keywords
                        </p>
                        <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                          {judge.rubric.skills_keywords_score}/20
                        </p>
                      </li>
                      <li className="rounded-md border border-border bg-muted/35 px-3 py-2">
                        <p className="text-[11px] text-muted-foreground">
                          Claridad y rubro
                        </p>
                        <p className="mt-0.5 font-mono text-sm font-medium text-foreground tabular-nums">
                          {judge.rubric.clarity_fit_score}/15
                        </p>
                      </li>
                    </ul>
                  )}

                  {judge.recommendations.length > 0 && (
                    <div className="border-t border-border pt-3">
                      <p className="mb-2 text-xs font-medium text-foreground">
                        Recomendaciones accionables
                      </p>
                      <ul className="space-y-1.5">
                        {judge.recommendations.map((rec) => (
                          <li
                            key={rec}
                            className="border-l-2 border-primary/40 pl-3 text-xs leading-relaxed text-muted-foreground"
                          >
                            {rec}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </>
              ) : (
                judge?.error && (
                  <p className="text-xs text-destructive">
                    Juez ATS no disponible: {judge.error}
                  </p>
                )
              )}

              {result.score_components && result.score_components.length > 0 && (
                <details className="border-t border-border pt-2.5">
                  <summary className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground">
                    Ver desglose técnico determinístico
                  </summary>
                  <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
                    {result.score_components.map((component) => (
                      <li
                        key={component.name}
                        className="flex items-baseline justify-between gap-2 rounded-md bg-muted/40 px-2.5 py-1.5 text-xs"
                      >
                        <span className="text-muted-foreground">
                          {component.name}
                        </span>
                        <span className="shrink-0 font-mono font-medium text-foreground tabular-nums">
                          {component.points}/{component.weight}
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </CardContent>
          </Card>

          {failed.length > 0 && (
            <div className="animate-enter space-y-1.5 rounded-lg border border-destructive/25 bg-destructive-soft p-3">
              {failed.map((check) => (
                <p
                  key={check.name}
                  className="text-xs leading-relaxed text-foreground"
                >
                  <span className="font-medium text-destructive">
                    {check.name}:
                  </span>{" "}
                  {check.detail || "no pasó la verificación"}
                </p>
              ))}
            </div>
          )}

          {(autoRepaired || autoRepairAttempts > 0) && (
            <Card
              size="sm"
              className={cn(
                "animate-enter",
                autoRepaired
                  ? "border-success/25 bg-success-soft/35"
                  : "border-warning/30 bg-warning-soft/35",
              )}
            >
              <CardHeader className="border-b border-border/70">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Wrench
                      className={cn(
                        "size-4",
                        autoRepaired ? "text-success" : "text-warning",
                      )}
                    />
                    <CardTitle className="text-sm">
                      {autoRepaired
                        ? "Autocorrección post-auditoría aplicada"
                        : "Reintento de autocorrección ejecutado"}
                    </CardTitle>
                  </div>
                  <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                    {autoRepairAttempts}{" "}
                    {autoRepairAttempts === 1 ? "reintento" : "reintentos"}
                  </span>
                </div>
                <CardDescription className="mt-0.5 text-xs">
                  {autoRepaired
                    ? `Se regeneró y re-auditó el CV resolviendo ${resolvedIssues.length} hallazgo(s) crítico(s).`
                    : "Se ejecutó el reintento máximo permitido (1), pero persisten hallazgos críticos en la auditoría."}
                </CardDescription>
              </CardHeader>
              {resolvedIssues.length > 0 && (
                <CardContent className="space-y-2 text-xs">
                  <p className="font-medium text-foreground">
                    Hallazgos resueltos automáticamente
                  </p>
                  <ul className="space-y-1.5">
                    {resolvedIssues.map((issue, idx) => {
                      const issueText =
                        issue.explanation ?? issue.message ?? "";
                      const issueFix =
                        issue.suggested_fix || issue.suggestion || "";
                      return (
                        <li
                          key={
                            issue.id ??
                            `resolved-${idx}-${issue.location ?? ""}-${issueText}`
                          }
                          className="rounded-md border border-success/20 bg-card/80 px-2.5 py-1.5"
                        >
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge
                              variant="outline"
                              className="rounded-md border-success/25 bg-success-soft px-1.5 py-0 text-[10px] font-medium text-success"
                            >
                              Resuelto
                            </Badge>
                            {issue.location && (
                              <span className="font-mono text-[11px] text-muted-foreground">
                                {issue.location}
                              </span>
                            )}
                          </div>
                          <p className="mt-1 leading-relaxed text-foreground">
                            {issueText}
                          </p>
                          {issueFix && (
                            <p className="mt-0.5 text-[11px] text-muted-foreground">
                              Corrección aplicada: {issueFix}
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </CardContent>
              )}
            </Card>
          )}

          {audit && (
            <Card size="sm" className="animate-enter">
              <CardHeader className="border-b border-border">
                <div className="flex items-baseline justify-between gap-3">
                  <div>
                    <CardTitle className="text-sm">
                      Auditoría de fidelidad y calidad ATS
                    </CardTitle>
                    <CardDescription className="mt-0.5 text-xs">
                      {audit.passed
                        ? "Sin hallazgos críticos de fidelidad ni de estructura ATS."
                        : "Se detectaron hallazgos críticos que requieren revisión."}
                    </CardDescription>
                  </div>
                  {auditScore !== null && (
                    <div className="text-right">
                      <span className="font-mono text-lg font-semibold text-foreground tabular-nums">
                        {auditScore}
                      </span>
                      <span className="font-mono text-xs text-muted-foreground">
                        /100
                      </span>
                    </div>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {audit.summary && (
                  <p className="leading-relaxed text-foreground">
                    {audit.summary}
                  </p>
                )}

                {audit.issues.length > 0 && (
                  <div>
                    <p className="mb-1.5 font-medium text-foreground">
                      Hallazgos detectados ({audit.issues.length})
                    </p>
                    <ul className="space-y-1.5">
                      {audit.issues.map((issue, idx) => {
                        const meta = auditSeverityMeta(issue.severity);
                        const issueText =
                          issue.explanation ?? issue.message ?? "";
                        const issueFix =
                          issue.suggested_fix || issue.suggestion || "";
                        return (
                          <li
                            key={
                              issue.id ??
                              `audit-issue-${idx}-${issue.location ?? ""}-${issueText}`
                            }
                            className="flex flex-wrap items-start gap-2 rounded-md border border-border bg-muted/35 px-2.5 py-1.5"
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
                              {issue.location && (
                                <p className="font-mono text-[10px] text-muted-foreground">
                                  {issue.location}
                                </p>
                              )}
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
                  </div>
                )}

                {audit.recommendations && audit.recommendations.length > 0 && (
                  <div className="border-t border-border pt-2.5">
                    <p className="mb-1.5 font-medium text-foreground">
                      Recomendaciones de auditoría
                    </p>
                    <ul className="space-y-1">
                      {audit.recommendations.map((rec) => (
                        <li
                          key={rec}
                          className="border-l-2 border-primary/40 pl-3 leading-relaxed text-muted-foreground"
                        >
                          {rec}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {jobAnalysis && (
            <Card size="sm" className="animate-enter">
              <CardHeader className="border-b border-border">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <CardTitle className="text-sm">
                      Puesto detectado · {jobAnalysis.role_title}
                    </CardTitle>
                    {jobMeta.length > 0 && (
                      <CardDescription className="mt-0.5 text-xs">
                        {jobMeta.join(" · ")}
                      </CardDescription>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {recommendedSchemaLabel && (
                      <Badge
                        variant="outline"
                        className="rounded-md px-2 py-0.5 text-[11px] font-normal text-muted-foreground"
                      >
                        Esquema sugerido: {recommendedSchemaLabel}
                      </Badge>
                    )}
                    {suggestedSchemaPreset && onApplySchema && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => onApplySchema(suggestedSchemaPreset.id)}
                        className="btn-press h-6 rounded-md border-warning/40 bg-warning-soft px-2 text-[11px] font-medium text-foreground hover:bg-warning-soft/80"
                      >
                        Aplicar esquema
                      </Button>
                    )}
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {(jobAnalysis.experience_required ||
                  jobAnalysis.education_required) && (
                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-muted-foreground">
                    {jobAnalysis.experience_required && (
                      <span>
                        <span className="font-medium text-foreground">
                          Experiencia:{" "}
                        </span>
                        {jobAnalysis.experience_required}
                      </span>
                    )}
                    {jobAnalysis.education_required && (
                      <span>
                        <span className="font-medium text-foreground">
                          Educación:{" "}
                        </span>
                        {jobAnalysis.education_required}
                      </span>
                    )}
                  </div>
                )}

                {keyRequirements.length > 0 ? (
                  <div>
                    <div className="mb-1.5 flex items-baseline justify-between gap-2">
                      <p className="font-medium text-foreground">
                        Requisitos clave detectados
                      </p>
                      {jobAnalysis.requirements.length >
                        keyRequirements.length && (
                        <span className="font-mono text-[11px] text-muted-foreground tabular-nums">
                          {keyRequirements.length} de{" "}
                          {jobAnalysis.requirements.length}
                        </span>
                      )}
                    </div>
                    <ul className="space-y-1.5">
                      {keyRequirements.map((req) => (
                        <li
                          key={req.id}
                          className="flex items-start justify-between gap-2 border-l-2 border-border pl-3 leading-relaxed text-muted-foreground"
                        >
                          <span>{req.text}</span>
                          <Badge
                            variant="outline"
                            className={cn(
                              "mt-0.5 shrink-0 rounded-md px-1.5 py-0 text-[10px] font-medium",
                              req.priority === "must_have"
                                ? "border-border bg-muted text-foreground"
                                : "border-border bg-card text-muted-foreground",
                            )}
                          >
                            {req.priority === "must_have"
                              ? "Excluyente"
                              : "Deseable"}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  jobAnalysis.responsibilities.length > 0 && (
                    <div>
                      <p className="mb-1.5 font-medium text-foreground">
                        Responsabilidades principales
                      </p>
                      <ul className="space-y-1 border-l-2 border-border pl-3 text-muted-foreground">
                        {jobAnalysis.responsibilities
                          .slice(0, 4)
                          .map((resp) => (
                            <li key={resp}>{resp}</li>
                          ))}
                      </ul>
                    </div>
                  )
                )}
              </CardContent>
            </Card>
          )}

          {result.company && (
            <Card size="sm" className="animate-enter">
              <CardHeader className="border-b border-border">
                <div className="flex items-baseline justify-between gap-2">
                  <CardTitle className="text-sm">
                    Contexto de empresa · {result.company.name}
                  </CardTitle>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {result.company.researched ? "investigada" : "no disponible"}
                  </span>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {result.company.facts.length > 0 && (
                  <ul className="space-y-1 border-l-2 border-border pl-3 text-muted-foreground">
                    {result.company.facts.map((fact) => (
                      <li key={fact}>{fact}</li>
                    ))}
                  </ul>
                )}
                {result.company.summary_angle && (
                  <p className="text-muted-foreground">
                    <span className="font-medium text-foreground">
                      Ángulo del resumen:{" "}
                    </span>
                    {result.company.summary_angle}
                  </p>
                )}
                {!result.company.researched && result.company.error && (
                  <p className="text-destructive">{result.company.error}</p>
                )}
                {result.feedback?.company?.reason && (
                  <p className="text-muted-foreground">
                    {result.feedback.company.reason}
                  </p>
                )}
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="requirements" className="mt-3">
          {judgeActive &&
          judge &&
          (judge.must_have.length > 0 || judge.nice_to_have.length > 0) ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {judge.must_have.length > 0 && (
                <Card size="sm" className="animate-enter">
                  <CardHeader className="border-b border-border">
                    <CardTitle className="text-sm">
                      Requisitos excluyentes
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-2.5">
                      {judge.must_have.map((item) => {
                        const tag = statusTag(item.status);
                        return (
                          <li
                            key={item.requirement}
                            className="border-l-2 border-border pl-3"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <span className="text-xs font-medium text-foreground">
                                {item.requirement}
                              </span>
                              <Badge
                                variant="outline"
                                className={cn(
                                  "shrink-0 rounded-md px-1.5 py-0 text-[10px] font-medium",
                                  tag.className,
                                )}
                              >
                                {tag.label}
                              </Badge>
                            </div>
                            {item.evidence && (
                              <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                                {item.evidence}
                              </p>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </CardContent>
                </Card>
              )}

              {judge.nice_to_have.length > 0 && (
                <Card size="sm" className="animate-enter">
                  <CardHeader className="border-b border-border">
                    <CardTitle className="text-sm">
                      Requisitos deseables
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ul className="space-y-2.5">
                      {judge.nice_to_have.map((item) => {
                        const tag = statusTag(item.status);
                        return (
                          <li
                            key={item.requirement}
                            className="border-l-2 border-border pl-3"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <span className="text-xs font-medium text-foreground">
                                {item.requirement}
                              </span>
                              <Badge
                                variant="outline"
                                className={cn(
                                  "shrink-0 rounded-md px-1.5 py-0 text-[10px] font-medium",
                                  tag.className,
                                )}
                              >
                                {tag.label}
                              </Badge>
                            </div>
                            {item.evidence && (
                              <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                                {item.evidence}
                              </p>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </CardContent>
                </Card>
              )}
            </div>
          ) : jobAnalysis && jobAnalysis.requirements.length > 0 ? (
            <div className="space-y-3">
              <div className="grid gap-4 lg:grid-cols-2">
                {analyzedMustHave.length > 0 && (
                  <Card size="sm" className="animate-enter">
                    <CardHeader className="border-b border-border">
                      <CardTitle className="text-sm">
                        Requisitos excluyentes detectados
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <ul className="space-y-2.5">
                        {analyzedMustHave.map((item) => (
                          <li
                            key={item.id}
                            className="border-l-2 border-border pl-3"
                          >
                            <p className="text-xs font-medium text-foreground">
                              {item.text}
                            </p>
                            {item.canonical_terms.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {item.canonical_terms.map((term) => (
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
                        ))}
                      </ul>
                    </CardContent>
                  </Card>
                )}

                {analyzedNiceToHave.length > 0 && (
                  <Card size="sm" className="animate-enter">
                    <CardHeader className="border-b border-border">
                      <CardTitle className="text-sm">
                        Requisitos deseables detectados
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <ul className="space-y-2.5">
                        {analyzedNiceToHave.map((item) => (
                          <li
                            key={item.id}
                            className="border-l-2 border-border pl-3"
                          >
                            <p className="text-xs font-medium text-foreground">
                              {item.text}
                            </p>
                            {item.canonical_terms.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-1">
                                {item.canonical_terms.map((term) => (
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
                        ))}
                      </ul>
                    </CardContent>
                  </Card>
                )}
              </div>
              <p className="text-xs text-muted-foreground">
                Activá el Juez ATS independiente en Opciones avanzadas para
                evaluar el cumplimiento de cada requisito sobre el PDF final.
              </p>
            </div>
          ) : (
            <Card size="sm">
              <CardContent className="text-xs text-muted-foreground">
                Activá el Juez ATS independiente en Opciones avanzadas para ver el
                análisis detallado de requisitos excluyentes y deseables.
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="feedback" className="mt-3 space-y-4">
          <Card size="sm" className="animate-enter">
            <CardHeader className="border-b border-border">
              <CardTitle className="text-sm">Keywords verificadas</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-1.5">
                {result.keywords.length === 0 ? (
                  <span className="text-xs text-muted-foreground">
                    Sin keywords verificadas.
                  </span>
                ) : (
                  result.keywords.map((keyword) => (
                    <Badge
                      key={keyword}
                      variant="secondary"
                      className="rounded-md px-2 py-0.5 font-mono text-[11px] font-normal"
                    >
                      {keyword}
                    </Badge>
                  ))
                )}
              </div>

              {result.missing_keywords.length > 0 && (
                <div className="border-t border-border pt-3">
                  <p className="mb-1.5 text-xs font-medium text-muted-foreground">
                    Keywords no verificadas
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {result.missing_keywords.map((keyword) => (
                      <Badge
                        key={keyword}
                        variant="outline"
                        className="rounded-md border-destructive/25 bg-destructive-soft px-2 py-0.5 font-mono text-[11px] font-normal text-destructive"
                      >
                        {keyword}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card size="sm" className="animate-enter">
            <CardContent>
              <FeedbackNotes
                feedback={result.feedback}
                gaps={result.gaps}
                schema={result.schema}
              />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="traceability" className="mt-3">
          <TraceabilityInspector result={result} />
        </TabsContent>
      </Tabs>
    </section>
  );
}
