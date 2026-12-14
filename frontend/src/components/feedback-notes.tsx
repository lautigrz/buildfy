import { Badge } from "@/components/ui/badge";
import type { CvFeedback, CvResultSchema } from "@/types/cv-agent";

function Chips({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {items.map((item) => (
        <Badge
          key={item}
          variant="secondary"
          className="rounded-md px-1.5 py-0 font-mono text-[11px] font-normal"
        >
          {item}
        </Badge>
      ))}
    </div>
  );
}

function FeedbackEntry({
  title,
  subtitle,
  reason,
  chips,
}: {
  title: string;
  subtitle?: string;
  reason: string;
  chips: string[];
}) {
  return (
    <li className="border-l-2 border-border pl-3">
      <p className="text-xs font-medium text-foreground">{title}</p>
      {subtitle && (
        <p className="text-[11px] text-muted-foreground">{subtitle}</p>
      )}
      <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
        {reason}
      </p>
      <Chips items={chips} />
    </li>
  );
}

export function FeedbackNotes({
  feedback,
  gaps,
  schema,
}: {
  feedback?: CvFeedback;
  gaps: string[];
  schema?: CvResultSchema | null;
}) {
  const showProjects = !schema || schema.sections.includes("projects");
  const isGeneral = schema?.id === "general";
  const projects = showProjects ? (feedback?.projects ?? []) : [];
  const omittedProjects = showProjects ? (feedback?.omitted_projects ?? []) : [];
  const experiences = feedback?.experiences ?? [];
  const omittedExperiences = feedback?.omitted_experiences ?? [];
  const technologies = feedback?.technologies ?? [];
  const coveredTechnologies = technologies.filter(
    (technology) => technology.status === "covered",
  );
  const omittedTechnologies = technologies.filter(
    (technology) => technology.status === "omitted",
  );
  const hasOmitted =
    omittedProjects.length > 0 || omittedExperiences.length > 0;

  return (
    <div className="space-y-5">
      <div>
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold text-foreground">
            Criterio de selección
          </h3>
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            {showProjects
              ? `${projects.length} proyectos · ${experiences.length} experiencias`
              : `${experiences.length} experiencias`}
          </span>
        </div>
        <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
          {isGeneral
            ? "Por qué se priorizaron estas experiencias y habilidades, y qué quedó fuera."
            : "Por qué se priorizaron estos proyectos, tecnologías y experiencias, y qué quedó fuera."}
        </p>
      </div>

      {!feedback ? (
        <p className="text-xs text-muted-foreground">
          Sin datos de feedback para esta generación.
        </p>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-4">
            {showProjects && (
              <div>
                <p className="mb-2 text-xs font-medium text-foreground">
                  Proyectos incluidos
                </p>
                {projects.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    El CV final no incluyó proyectos.
                  </p>
                ) : (
                  <ul className="space-y-2.5">
                    {projects.map((project) => (
                      <FeedbackEntry
                        key={project.name}
                        title={project.name}
                        reason={project.reason}
                        chips={project.matched_technologies}
                      />
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div>
              <p className="mb-2 text-xs font-medium text-foreground">
                Experiencias incluidas
              </p>
              {experiences.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  El CV final no incluyó experiencias.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {experiences.map((experience) => (
                    <FeedbackEntry
                      key={`${experience.company}-${experience.title}`}
                      title={`${experience.title} — ${experience.company}`}
                      reason={experience.reason}
                      chips={experience.matched_terms}
                    />
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="space-y-4">
            <div>
              <p className="mb-2 text-xs font-medium text-foreground">
                {isGeneral
                  ? "Habilidades y herramientas del puesto"
                  : "Tecnologías del puesto"}
              </p>
              {technologies.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  {isGeneral
                    ? "El puesto no menciona habilidades o herramientas del perfil."
                    : "El puesto no menciona tecnologías del perfil."}
                </p>
              ) : (
                <div className="space-y-2.5">
                  {coveredTechnologies.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {coveredTechnologies.map((technology) => (
                        <Badge
                          key={technology.name}
                          variant="secondary"
                          className="rounded-md px-2 py-0.5 font-mono text-[11px] font-normal"
                        >
                          {technology.name}
                        </Badge>
                      ))}
                    </div>
                  )}
                  {omittedTechnologies.length > 0 && (
                    <div>
                      <p className="mb-1 text-[11px] font-medium text-muted-foreground">
                        No incluidas
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {omittedTechnologies.map((technology) => (
                          <Badge
                            key={technology.name}
                            variant="outline"
                            className="rounded-md border-destructive/25 bg-destructive-soft px-2 py-0.5 font-mono text-[11px] font-normal text-destructive"
                          >
                            {technology.name}
                          </Badge>
                        ))}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {omittedTechnologies[0]?.reason}
                      </p>
                    </div>
                  )}
                </div>
              )}
            </div>

            <div>
              <p className="mb-2 text-xs font-medium text-foreground">
                Quedaron fuera
              </p>
              {!hasOmitted ? (
                <p className="text-xs text-muted-foreground">
                  No quedaron proyectos ni experiencias fuera del CV final.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {omittedProjects.map((project) => (
                    <FeedbackEntry
                      key={`fuera-${project.name}`}
                      title={project.name}
                      subtitle="Proyecto"
                      reason={project.reason}
                      chips={project.matched_technologies}
                    />
                  ))}
                  {omittedExperiences.map((experience) => (
                    <FeedbackEntry
                      key={`fuera-${experience.company}-${experience.title}`}
                      title={`${experience.title} — ${experience.company}`}
                      subtitle="Experiencia"
                      reason={experience.reason}
                      chips={experience.matched_terms}
                    />
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="border-t border-border pt-4">
        <div className="flex items-baseline justify-between gap-2">
          <p className="text-xs font-medium text-foreground">
            Faltantes para el puesto
          </p>
          <span className="font-mono text-xs text-muted-foreground tabular-nums">
            {gaps.length.toString().padStart(2, "0")}
          </span>
        </div>
        {gaps.length === 0 ? (
          <p className="mt-1.5 text-xs text-muted-foreground">
            Sin faltantes: el puesto está cubierto por tu perfil.
          </p>
        ) : (
          <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
            {gaps.map((gap) => (
              <li
                key={gap}
                className="border-l-2 border-destructive/50 pl-2.5 text-xs leading-relaxed text-muted-foreground"
              >
                {gap}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
