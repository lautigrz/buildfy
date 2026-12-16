import type {
  CvBullet,
  CvSectionKey,
  TailoredCvData,
} from "@/types/cv-agent";

export const MAX_SUMMARY_LINES = 5;
export const MAX_SUMMARY_CHARS = 540;
export const MIN_EXPERIENCE_BULLETS = 3;
export const MAX_EXPERIENCE_BULLETS = 5;
export const MAX_PROJECTS = 4;
export const MAX_PROJECT_BULLETS = 4;
export const MAX_SKILL_GROUPS = 4;
export const MAX_SKILL_ITEMS = 8;
export const MAX_CERTIFICATIONS = 3;
export const MAX_REFERENCES = 3;

export function bulletText(bullet: CvBullet): string {
  return typeof bullet === "string" ? bullet : bullet.text;
}

export function withBulletText(bullet: CvBullet, text: string): CvBullet {
  if (typeof bullet === "string") {
    return text;
  }
  return {
    ...bullet,
    text,
  };
}

export function newBullet(): CvBullet {
  return {
    text: "",
    source_ids: [],
    keywords_used: [],
  };
}

export function cloneCv(cv: TailoredCvData): TailoredCvData {
  return structuredClone(cv);
}

export function summaryStats(summary: string): {
  chars: number;
  lines: number;
} {
  const trimmed = summary.trim();
  const lines = trimmed
    ? trimmed.split(/\r?\n/).filter((line) => line.trim().length > 0).length
    : 0;
  return {
    chars: trimmed.length,
    lines,
  };
}

function normalizeOptionalText(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function normalizeBulletForSubmit(bullet: CvBullet): CvBullet {
  if (typeof bullet === "string") {
    return bullet.trim();
  }
  return {
    ...bullet,
    text: bullet.text.trim(),
    source_ids: [...bullet.source_ids],
    keywords_used: [...bullet.keywords_used],
  };
}

export function normalizeDraftForSubmit(cv: TailoredCvData): TailoredCvData {
  return {
    lang: cv.lang,
    summary: cv.summary.trim(),
    summary_source_ids: [...cv.summary_source_ids],
    experience: cv.experience.map((exp) => ({
      company: exp.company.trim(),
      title: exp.title.trim(),
      start: exp.start.trim(),
      end: normalizeOptionalText(exp.end),
      location: normalizeOptionalText(exp.location),
      source_experience_id: exp.source_experience_id ?? null,
      bullets: exp.bullets.map(normalizeBulletForSubmit),
    })),
    projects: cv.projects.map((proj) => ({
      name: proj.name.trim(),
      description: normalizeOptionalText(proj.description),
      technologies: proj.technologies
        .map((item) => item.trim())
        .filter((item) => item.length > 0),
      link: normalizeOptionalText(proj.link),
      source_project_id: proj.source_project_id ?? null,
      bullets: proj.bullets.map(normalizeBulletForSubmit),
    })),
    skills: cv.skills.map((group) => ({
      category: group.category.trim(),
      items: group.items
        .map((item) => item.trim())
        .filter((item) => item.length > 0),
      source_skill_ids: [...group.source_skill_ids],
    })),
    education: cv.education.map((edu) => ({
      institution: edu.institution.trim(),
      degree: edu.degree.trim(),
      dates: normalizeOptionalText(edu.dates),
      location: normalizeOptionalText(edu.location),
      details: normalizeOptionalText(edu.details),
    })),
    certifications: cv.certifications.map((cert) => ({
      name: cert.name.trim(),
      issuer: normalizeOptionalText(cert.issuer),
      date: normalizeOptionalText(cert.date),
      link: normalizeOptionalText(cert.link),
    })),
    languages: cv.languages.map((language) => ({
      name: language.name.trim(),
      level: language.level.trim(),
    })),
    references: cv.references.map((ref) => ({
      name: ref.name.trim(),
      role: normalizeOptionalText(ref.role),
      company: normalizeOptionalText(ref.company),
      contact: normalizeOptionalText(ref.contact),
    })),
    ats_keywords_matched: [...cv.ats_keywords_matched],
    gaps: [...cv.gaps],
  };
}

export function validateCvDraft(
  cv: TailoredCvData,
  sections: CvSectionKey[],
): string[] {
  const issues: string[] = [];
  const enabled = new Set<CvSectionKey>(sections);

  if (enabled.has("summary")) {
    const { chars, lines } = summaryStats(cv.summary);
    if (chars === 0) {
      issues.push("Resumen: no puede estar vacío.");
    } else {
      if (lines > MAX_SUMMARY_LINES) {
        issues.push(
          `Resumen: no puede superar ${MAX_SUMMARY_LINES} líneas (actual: ${lines}).`,
        );
      }
      if (chars > MAX_SUMMARY_CHARS) {
        issues.push(
          `Resumen: no puede superar ${MAX_SUMMARY_CHARS} caracteres (actual: ${chars}).`,
        );
      }
    }
  }

  if (enabled.has("experience")) {
    if (cv.experience.length === 0) {
      issues.push("Experiencia: debe incluir al menos un puesto.");
    }
    cv.experience.forEach((exp, idx) => {
      const label = `Experiencia #${idx + 1}`;
      if (!exp.title.trim()) {
        issues.push(`${label}: el título del puesto no puede estar vacío.`);
      }
      if (!exp.company.trim()) {
        issues.push(`${label}: la empresa no puede estar vacía.`);
      }
      if (!exp.start.trim()) {
        issues.push(`${label}: la fecha de inicio no puede estar vacía.`);
      }
      if (
        exp.bullets.length < MIN_EXPERIENCE_BULLETS ||
        exp.bullets.length > MAX_EXPERIENCE_BULLETS
      ) {
        issues.push(
          `${label}: debe tener entre ${MIN_EXPERIENCE_BULLETS} y ${MAX_EXPERIENCE_BULLETS} bullets (actual: ${exp.bullets.length}).`,
        );
      }
      if (exp.bullets.some((bullet) => !bulletText(bullet).trim())) {
        issues.push(`${label}: ningún bullet puede estar vacío.`);
      }
    });
  }

  if (enabled.has("projects")) {
    if (cv.projects.length > MAX_PROJECTS) {
      issues.push(
        `Proyectos: se permiten como máximo ${MAX_PROJECTS} proyectos.`,
      );
    }
    cv.projects.forEach((proj, idx) => {
      const label = `Proyecto #${idx + 1}`;
      if (!proj.name.trim()) {
        issues.push(`${label}: el nombre no puede estar vacío.`);
      }
      if (proj.bullets.length < 1 || proj.bullets.length > MAX_PROJECT_BULLETS) {
        issues.push(
          `${label}: debe tener entre 1 y ${MAX_PROJECT_BULLETS} bullets (actual: ${proj.bullets.length}).`,
        );
      }
      if (proj.bullets.some((bullet) => !bulletText(bullet).trim())) {
        issues.push(`${label}: ningún bullet puede estar vacío.`);
      }
    });
  }

  if (enabled.has("skills")) {
    if (cv.skills.length === 0) {
      issues.push("Habilidades: debe incluir al menos un grupo de habilidades.");
    }
    if (cv.skills.length > MAX_SKILL_GROUPS) {
      issues.push(
        `Habilidades: se permiten como máximo ${MAX_SKILL_GROUPS} grupos.`,
      );
    }
    cv.skills.forEach((group, idx) => {
      const label = `Grupo de habilidades #${idx + 1}`;
      if (!group.category.trim()) {
        issues.push(`${label}: la categoría no puede estar vacía.`);
      }
      const items = group.items
        .map((item) => item.trim())
        .filter((item) => item.length > 0);
      if (items.length === 0) {
        issues.push(`${label}: debe incluir al menos un ítem.`);
      } else if (items.length > MAX_SKILL_ITEMS) {
        issues.push(
          `${label}: admite como máximo ${MAX_SKILL_ITEMS} ítems (actual: ${items.length}).`,
        );
      }
    });
  }

  if (enabled.has("education")) {
    cv.education.forEach((edu, idx) => {
      const label = `Educación #${idx + 1}`;
      if (!edu.institution.trim()) {
        issues.push(`${label}: la institución no puede estar vacía.`);
      }
      if (!edu.degree.trim()) {
        issues.push(`${label}: el título no puede estar vacío.`);
      }
    });
  }

  if (enabled.has("certifications")) {
    if (cv.certifications.length > MAX_CERTIFICATIONS) {
      issues.push(
        `Certificaciones: se permiten como máximo ${MAX_CERTIFICATIONS} certificaciones.`,
      );
    }
    cv.certifications.forEach((cert, idx) => {
      if (!cert.name.trim()) {
        issues.push(`Certificación #${idx + 1}: el nombre no puede estar vacío.`);
      }
    });
  }

  if (enabled.has("languages")) {
    cv.languages.forEach((language, idx) => {
      const label = `Idioma #${idx + 1}`;
      if (!language.name.trim()) {
        issues.push(`${label}: el nombre no puede estar vacío.`);
      }
      if (!language.level.trim()) {
        issues.push(`${label}: el nivel no puede estar vacío.`);
      }
    });
  }

  if (enabled.has("references")) {
    if (cv.references.length > MAX_REFERENCES) {
      issues.push(
        `Referencias: se permiten como máximo ${MAX_REFERENCES} referencias.`,
      );
    }
    cv.references.forEach((ref, idx) => {
      if (!ref.name.trim()) {
        issues.push(`Referencia #${idx + 1}: el nombre no puede estar vacío.`);
      }
    });
  }

  return issues;
}

export function cvEquals(a: TailoredCvData, b: TailoredCvData): boolean {
  return (
    JSON.stringify(normalizeDraftForSubmit(a)) ===
    JSON.stringify(normalizeDraftForSubmit(b))
  );
}
