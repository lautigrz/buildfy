import { Check, CircleAlert } from "lucide-react";

import { FeedbackNotes } from "@/components/feedback-notes";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import type { CvResult } from "@/types/cv-agent";

export function ResultNotes({ result }: { result: CvResult }) {
  const failed = result.checks.filter((check) => !check.passed);
  const judge = result.judge;
  const judgeActive = Boolean(judge?.evaluated && judge.score !== null);
  const verdictMeta =
    judge?.verdict === "alto"
      ? { label: "Probabilidad alta", className: "bg-ink text-paper-2" }
      : judge?.verdict === "medio"
        ? { label: "Probabilidad media", className: "border border-ink bg-paper text-ink" }
        : judge?.verdict === "bajo"
          ? { label: "Probabilidad baja", className: "bg-proof-deep text-paper-2" }
          : null;

  const statusTag = (status: "met" | "partial" | "missing") => {
    if (status === "met") {
      return { label: "Cumplido", className: "border-ink bg-ink text-paper-2" };
    }
    if (status === "partial") {
      return { label: "Parcial", className: "border-ink-2 bg-paper text-ink-2" };
    }
    return {
      label: "Faltante",
      className: "border-proof bg-proof-soft/50 text-proof-deep",
    };
  };

  return (
    <section className="w-full">
      <div className="rule-label">
        <span className="label">Notas del proof</span>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge
          className={cn(
            "gap-1.5 rounded-none px-2 py-1 font-mono text-[0.62rem] font-normal tracking-[0.12em] uppercase",
            result.ats_passed
              ? "bg-ink text-paper-2"
              : "bg-proof-deep text-paper-2",
          )}
        >
          {result.ats_passed ? (
            <Check className="size-2.5" />
          ) : (
            <CircleAlert className="size-2.5" />
          )}
          {result.ats_passed ? "ATS técnico pass" : "ATS técnico review"}
        </Badge>
        {verdictMeta && (
          <Badge
            className={cn(
              "rounded-none px-2 py-1 font-mono text-[0.62rem] font-normal tracking-[0.12em] uppercase",
              verdictMeta.className,
            )}
          >
            Juez: {verdictMeta.label}
          </Badge>
        )}
        <span className="font-mono text-[0.65rem] text-ink-3">
          {result.keywords.length} keywords · {result.gaps.length} faltantes ·{" "}
          {result.lang.toUpperCase()}
          {result.schema?.name ? ` · ${result.schema.name}` : ""}
        </span>
      </div>

      <div className="mt-3 border border-line bg-paper-2 px-3 py-2.5">
        <div className="flex items-baseline justify-between gap-2">
          <span className="label">
            {judgeActive
              ? "Probabilidad de filtro (Juez ATS)"
              : "Score ATS técnico"}
          </span>
          <span className="font-mono text-[0.72rem] text-ink tabular-nums">
            {result.ats_score}/100
          </span>
        </div>
        <div
          className="mt-2 h-1 w-full bg-line"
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
            className="h-full bg-proof"
            style={{ width: `${Math.max(0, Math.min(100, result.ats_score))}%` }}
          />
        </div>

        {judgeActive && judge ? (
          <>
            {judge.summary && (
              <p className="mt-2 font-mono text-[0.66rem] leading-5 text-ink">
                {judge.summary}
              </p>
            )}
            <p className="mt-1 font-mono text-[0.6rem] leading-5 text-ink-3">
              Evaluado sobre el texto real del PDF contra el aviso
              {judge.model ? ` (${judge.model})` : ""}.
              {typeof result.technical_score === "number"
                ? ` Chequeo técnico determinístico: ${result.technical_score}/100.`
                : ""}
            </p>
            {judge.rubric && (
              <ul className="mt-2.5 grid gap-1.5 border-t border-line pt-2.5 sm:grid-cols-2">
                <li className="flex items-baseline justify-between gap-2 font-mono text-[0.62rem]">
                  <span className="text-ink-2">Requisitos excluyentes</span>
                  <span className="text-ink tabular-nums">
                    {judge.rubric.must_have_score}/40
                  </span>
                </li>
                <li className="flex items-baseline justify-between gap-2 font-mono text-[0.62rem]">
                  <span className="text-ink-2">Experiencia y encaje</span>
                  <span className="text-ink tabular-nums">
                    {judge.rubric.experience_score}/25
                  </span>
                </li>
                <li className="flex items-baseline justify-between gap-2 font-mono text-[0.62rem]">
                  <span className="text-ink-2">Keywords y herramientas</span>
                  <span className="text-ink tabular-nums">
                    {judge.rubric.skills_keywords_score}/20
                  </span>
                </li>
                <li className="flex items-baseline justify-between gap-2 font-mono text-[0.62rem]">
                  <span className="text-ink-2">Claridad y adecuación</span>
                  <span className="text-ink tabular-nums">
                    {judge.rubric.clarity_fit_score}/15
                  </span>
                </li>
              </ul>
            )}

            {(judge.must_have.length > 0 || judge.nice_to_have.length > 0) && (
              <div className="mt-3 grid gap-4 border-t border-line pt-3 lg:grid-cols-2">
                {judge.must_have.length > 0 && (
                  <div>
                    <p className="label">Requisitos excluyentes</p>
                    <ul className="mt-2 space-y-2">
                      {judge.must_have.map((item) => {
                        const tag = statusTag(item.status);
                        return (
                          <li
                            key={item.requirement}
                            className="border-l-2 border-line pl-2.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[0.66rem] leading-5 text-ink">
                                {item.requirement}
                              </span>
                              <span
                                className={cn(
                                  "shrink-0 border px-1.5 py-0.5 font-mono text-[0.58rem] uppercase",
                                  tag.className,
                                )}
                              >
                                {tag.label}
                              </span>
                            </div>
                            {item.evidence && (
                              <p className="mt-0.5 font-mono text-[0.62rem] leading-5 text-ink-3">
                                {item.evidence}
                              </p>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}

                {judge.nice_to_have.length > 0 && (
                  <div>
                    <p className="label">Requisitos deseables</p>
                    <ul className="mt-2 space-y-2">
                      {judge.nice_to_have.map((item) => {
                        const tag = statusTag(item.status);
                        return (
                          <li
                            key={item.requirement}
                            className="border-l-2 border-line pl-2.5"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[0.66rem] leading-5 text-ink">
                                {item.requirement}
                              </span>
                              <span
                                className={cn(
                                  "shrink-0 border px-1.5 py-0.5 font-mono text-[0.58rem] uppercase",
                                  tag.className,
                                )}
                              >
                                {tag.label}
                              </span>
                            </div>
                            {item.evidence && (
                              <p className="mt-0.5 font-mono text-[0.62rem] leading-5 text-ink-3">
                                {item.evidence}
                              </p>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {judge.recommendations.length > 0 && (
              <div className="mt-3 border-t border-line pt-3">
                <p className="label">Recomendaciones del juez</p>
                <ul className="mt-1.5 space-y-1">
                  {judge.recommendations.map((rec) => (
                    <li
                      key={rec}
                      className="border-l-2 border-proof pl-2.5 font-mono text-[0.65rem] leading-5 text-ink-2"
                    >
                      {rec}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        ) : (
          <>
            <p className="mt-1.5 font-mono text-[0.6rem] leading-5 text-ink-3">
              Descuenta faltantes, hechos, experiencia, herramientas e idiomas.
            </p>
            {judge?.error && (
              <p className="mt-1 font-mono text-[0.62rem] leading-5 text-proof-deep">
                Juez ATS no disponible: {judge.error}
              </p>
            )}
          </>
        )}

        {result.score_components && result.score_components.length > 0 && (
          <details className="mt-2">
            <summary className="cursor-pointer font-mono text-[0.62rem] text-ink-3">
              Ver desglose del chequeo técnico ATS
            </summary>
            <ul className="mt-2 space-y-1">
              {result.score_components.map((component) => (
                <li
                  key={component.name}
                  className="flex items-baseline justify-between gap-2 font-mono text-[0.62rem] leading-5"
                >
                  <span className="text-ink-2">{component.name}</span>
                  <span className="shrink-0 text-ink tabular-nums">
                    {component.points}/{component.weight}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>

      {failed.length > 0 && (
        <div className="mt-3 space-y-1.5 border border-proof/40 bg-proof-soft/35 p-2.5">
          {failed.map((check) => (
            <p
              key={check.name}
              className="font-mono text-[0.66rem] leading-5 text-ink-2"
            >
              <span className="text-proof-deep">{check.name}:</span>{" "}
              {check.detail || "no pasó la verificación"}
            </p>
          ))}
        </div>
      )}

      <div className="mt-4">
        <p className="label">Keywords cubiertas</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {result.keywords.length === 0 ? (
            <span className="font-mono text-[0.68rem] text-ink-3">
              Sin keywords verificadas.
            </span>
          ) : (
            result.keywords.map((keyword) => (
              <span
                key={keyword}
                className="border border-line bg-paper-2 px-1.5 py-0.5 font-mono text-[0.65rem] text-ink-2"
              >
                {keyword}
              </span>
            ))
          )}
        </div>
      </div>

      {result.missing_keywords.length > 0 && (
        <div className="mt-3">
          <p className="label">Keywords no verificadas</p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {result.missing_keywords.map((keyword) => (
              <span
                key={keyword}
                className="border border-proof/50 px-1.5 py-0.5 font-mono text-[0.65rem] text-proof-deep"
              >
                {keyword}
              </span>
            ))}
          </div>
        </div>
      )}

      <Separator className="my-4 bg-line" />

      {result.company && (
        <div className="mb-5">
          <div className="flex items-baseline justify-between gap-2">
            <p className="label">Investigación de empresa</p>
            <span className="font-mono text-[0.62rem] text-ink-3">
              {result.company.researched ? "investigada" : "no disponible"}
            </span>
          </div>
          <div className="mt-2 border border-line bg-paper-2 px-3 py-2.5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="font-mono text-[0.72rem] text-ink">
                {result.company.name}
              </span>
              {result.company.source && (
                <span className="max-w-full truncate font-mono text-[0.6rem] text-ink-3">
                  {result.company.source}
                </span>
              )}
            </div>
            {result.company.facts.length > 0 && (
              <ul className="mt-2 space-y-1 border-l-2 border-line pl-2.5">
                {result.company.facts.map((fact) => (
                  <li
                    key={fact}
                    className="font-mono text-[0.66rem] leading-5 text-ink-2"
                  >
                    {fact}
                  </li>
                ))}
              </ul>
            )}
            {result.company.summary_angle && (
              <p className="mt-2 font-mono text-[0.66rem] leading-5 text-ink-2">
                <span className="text-ink-3">Ángulo del resumen: </span>
                {result.company.summary_angle}
              </p>
            )}
            {!result.company.researched && result.company.error && (
              <p className="mt-2 font-mono text-[0.62rem] leading-5 text-proof-deep">
                {result.company.error}
              </p>
            )}
            {result.feedback?.company?.reason && (
              <p className="mt-2 font-mono text-[0.62rem] leading-5 text-ink-3">
                {result.feedback.company.reason}
              </p>
            )}
          </div>
        </div>
      )}

      <FeedbackNotes
        feedback={result.feedback}
        gaps={result.gaps}
        schema={result.schema}
      />
    </section>
  );
}
