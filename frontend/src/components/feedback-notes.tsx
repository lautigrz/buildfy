import type { CvFeedback, CvResultSchema } from "@/types/cv-agent";

function Chips({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap gap-1">
      {items.map((item) => (
        <span
          key={item}
          className="border border-line bg-paper-2 px-1.5 py-0.5 font-mono text-[0.62rem] text-ink-2"
        >
          {item}
        </span>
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
    <li className="border-l-2 border-line pl-2.5">
      <p className="font-mono text-[0.68rem] leading-5 text-ink">{title}</p>
      {subtitle && (
        <p className="font-mono text-[0.6rem] leading-5 text-ink-3">
          {subtitle}
        </p>
      )}
      <p className="mt-0.5 font-mono text-[0.66rem] leading-5 text-ink-3">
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
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <p className="label">Feedback del CV</p>
        <span className="font-mono text-[0.62rem] text-ink-3">
          {showProjects
            ? `${projects.length} proyectos · ${experiences.length} experiencias`
            : `${experiences.length} experiencias`}
        </span>
      </div>
      <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
        {isGeneral
          ? "Por qué se priorizaron estas experiencias y habilidades, y qué quedó fuera."
          : "Por qué se priorizaron estos proyectos, tecnologías y experiencias, y qué quedó fuera."}
      </p>

      {!feedback ? (
        <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
          Sin datos de feedback para esta generación.
        </p>
      ) : (
        <div className="mt-3 grid gap-6 lg:grid-cols-2">
          <div>
            {showProjects && (
              <>
                <p className="label">Proyectos incluidos</p>
                {projects.length === 0 ? (
                  <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
                    El CV final no incluyó proyectos.
                  </p>
                ) : (
                  <ul className="mt-2 space-y-2">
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
              </>
            )}

            <p className={showProjects ? "label mt-5" : "label"}>
              Experiencias incluidas
            </p>
            {experiences.length === 0 ? (
              <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
                El CV final no incluyó experiencias.
              </p>
            ) : (
              <ul className="mt-2 space-y-2">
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

          <div>
            <p className="label">
              {isGeneral
                ? "Habilidades y herramientas del puesto"
                : "Tecnologías del puesto"}
            </p>
            {technologies.length === 0 ? (
              <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
                {isGeneral
                  ? "El puesto no menciona habilidades o herramientas del perfil."
                  : "El puesto no menciona tecnologías del perfil."}
              </p>
            ) : (
              <div className="mt-2">
                {coveredTechnologies.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {coveredTechnologies.map((technology) => (
                      <span
                        key={technology.name}
                        className="border border-line bg-paper-2 px-1.5 py-0.5 font-mono text-[0.62rem] text-ink-2"
                      >
                        {technology.name}
                      </span>
                    ))}
                  </div>
                )}
                {omittedTechnologies.length > 0 && (
                  <div className="mt-2">
                    <p className="font-mono text-[0.62rem] text-ink-3 uppercase">
                      No incluidas
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {omittedTechnologies.map((technology) => (
                        <span
                          key={technology.name}
                          className="border border-proof/50 px-1.5 py-0.5 font-mono text-[0.62rem] text-proof-deep"
                        >
                          {technology.name}
                        </span>
                      ))}
                    </div>
                    <p className="mt-1 font-mono text-[0.64rem] leading-5 text-ink-3">
                      {omittedTechnologies[0]?.reason}
                    </p>
                  </div>
                )}
              </div>
            )}

            <p className="label mt-5">Quedaron fuera</p>
            {!hasOmitted ? (
              <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
                No quedaron proyectos ni experiencias fuera del CV final.
              </p>
            ) : (
              <ul className="mt-2 space-y-2">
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
      )}

      <div className="mt-5">
        <div className="flex items-baseline justify-between gap-2">
          <p className="label">Faltantes para el puesto</p>
          <span className="font-mono text-[0.62rem] text-ink-3">
            {gaps.length.toString().padStart(2, "0")}
          </span>
        </div>
        {gaps.length === 0 ? (
          <p className="mt-2 font-mono text-[0.68rem] leading-5 text-ink-3">
            Sin faltantes: el puesto está cubierto por tu perfil.
          </p>
        ) : (
          <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
            {gaps.map((gap) => (
              <li
                key={gap}
                className="border-l-2 border-proof pl-2.5 font-mono text-[0.68rem] leading-5 text-ink-2"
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
