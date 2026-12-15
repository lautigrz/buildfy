"""Feedback sobre la selección de proyectos, tecnologías y experiencia."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from src.cv_schemas import ResolvedSchema
from src.schema import CompanyBrief, Profile, TailoredCV


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[^\w\s+#./-]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _contains_term(container: str, term: str) -> bool:
    if not term:
        return False
    pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
    return re.search(pattern, container) is not None


def _join_es(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " y " + items[-1]


def _dedupe(items: list[str]) -> list[str]:
    values: list[str] = []
    seen: set[str] = set()
    for item in items:
        normalized = _normalize(item)
        if normalized and normalized not in seen:
            seen.add(normalized)
            values.append(item)
    return values


def _matched_terms(items: list[str], normalized_job: str) -> list[str]:
    return [
        item
        for item in items
        if _contains_term(normalized_job, _normalize(item))
    ]


def _cv_text(cv: TailoredCV) -> str:
    parts: list[str] = [cv.summary]
    for role in cv.experience:
        parts.extend([role.company, role.title, *role.bullet_texts])
    for project in cv.projects:
        parts.extend(
            [
                project.name,
                project.description or "",
                *project.technologies,
                *project.bullet_texts,
            ]
        )
    for group in cv.skills:
        parts.extend(group.items)
    for item in cv.education:
        parts.extend([item.institution, item.degree, item.details or ""])
    for item in cv.certifications:
        parts.extend([item.name, item.issuer or ""])
    for item in cv.languages:
        parts.extend([item.name, item.level])
    return _normalize(" ".join(parts))


def _profile_technology_terms(profile: Profile) -> list[str]:
    values: list[str] = []
    for items in profile.skills.model_dump().values():
        values.extend(str(item) for item in items)
    for experience in profile.experience:
        for achievement in experience.achievements:
            values.extend(achievement.tags)
    for project in profile.projects:
        values.extend(project.technologies)
    return _dedupe(values)


def _role_key(company: str, title: str) -> tuple[str, str]:
    return _normalize(company), _normalize(title)


def _variants(*values: str | None) -> set[str]:
    variants: set[str] = set()
    for value in values:
        normalized = _normalize(value) if value else ""
        if normalized:
            variants.add(normalized)
    return variants


def _role_matches(role: Any, company: str, title: str) -> bool:
    return _normalize(company) in _variants(
        role.company, role.company_en
    ) and _normalize(title) in _variants(role.title, role.title_en)


def _role_terms(profile: Profile, company: str, title: str) -> list[str]:
    for role in profile.experience:
        if _role_matches(role, company, title):
            values: list[str] = []
            for achievement in role.achievements:
                values.extend(achievement.tags)
            return _dedupe(values)
    return []


def _project_feedback(
    profile: Profile,
    cv: TailoredCV,
    normalized_job: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    selected_names = {_normalize(project.name) for project in cv.projects}
    projects: list[dict[str, Any]] = []

    for project in cv.projects:
        technologies = _dedupe(project.technologies)
        matched = _matched_terms(technologies, normalized_job)
        if matched:
            reason = (
                f"Cubre {_join_es(matched)}, mencionadas en la descripción del "
                "puesto."
            )
        else:
            reason = (
                "Se incluyó por su relevancia general; sus tecnologías no "
                "aparecen literalmente en la descripción del puesto."
            )
        projects.append(
            {
                "name": project.name,
                "reason": reason,
                "matched_technologies": matched,
            }
        )

    omitted: list[dict[str, Any]] = []
    for project in profile.projects:
        if _variants(project.name, project.name_en) & selected_names:
            continue
        matched = _matched_terms(_dedupe(project.technologies), normalized_job)
        if matched:
            reason = (
                f"Quedó fuera del CV final; cubre {_join_es(matched)}, pero se "
                "priorizaron otros proyectos para mantener una página."
            )
        else:
            reason = "Quedó fuera del CV final por menor afinidad con el puesto."
        omitted.append(
            {
                "name": project.name,
                "reason": reason,
                "matched_technologies": matched,
            }
        )

    return projects, omitted


def _experience_feedback(
    profile: Profile,
    cv: TailoredCV,
    normalized_job: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    selected_keys = {
        _role_key(role.company, role.title) for role in cv.experience
    }
    experiences: list[dict[str, Any]] = []

    for role in cv.experience:
        matched = _matched_terms(
            _role_terms(profile, role.company, role.title),
            normalized_job,
        )
        if matched:
            reason = (
                f"Incluida por su experiencia en {_join_es(matched)}, "
                "mencionadas en el puesto."
            )
        else:
            reason = (
                "Incluida por continuidad; no se detectaron coincidencias "
                "directas con el puesto."
            )
        experiences.append(
            {
                "company": role.company,
                "title": role.title,
                "reason": reason,
                "matched_terms": matched,
            }
        )

    omitted: list[dict[str, Any]] = []
    for role in profile.experience:
        if any(
            _normalize(company) in _variants(role.company, role.company_en)
            and _normalize(title) in _variants(role.title, role.title_en)
            for company, title in selected_keys
        ):
            continue
        matched = _matched_terms(
            _role_terms(profile, role.company, role.title),
            normalized_job,
        )
        if matched:
            reason = (
                f"Quedó fuera del CV final; cubre {_join_es(matched)}, pero se "
                "priorizaron otros puestos para mantener una página."
            )
        else:
            reason = "Quedó fuera del CV final por menor afinidad con el puesto."
        omitted.append(
            {
                "company": role.company,
                "title": role.title,
                "reason": reason,
                "matched_terms": matched,
            }
        )

    return experiences, omitted


def _technology_feedback(
    profile: Profile,
    cv: TailoredCV,
    normalized_job: str,
) -> list[dict[str, Any]]:
    cv_text = _cv_text(cv)
    technologies: list[dict[str, Any]] = []
    for technology in _profile_technology_terms(profile):
        normalized = _normalize(technology)
        if not _contains_term(normalized_job, normalized):
            continue
        covered = _contains_term(cv_text, normalized)
        technologies.append(
            {
                "name": technology,
                "status": "covered" if covered else "omitted",
                "reason": (
                    "Aparece en el CV final y en el puesto."
                    if covered
                    else "El puesto la menciona y está en el perfil, pero no "
                    "entró en el CV final."
                ),
            }
        )
    return technologies


def _company_feedback(company: CompanyBrief | None) -> dict[str, Any] | None:
    if company is None:
        return None
    if company.researched:
        if company.facts:
            detail = f" con {len(company.facts)} dato(s) del sitio oficial"
        else:
            detail = " con el contexto disponible del sitio oficial"
        reason = (
            f"El resumen se orientó a {company.name}{detail}. "
            "El modelo solo reformuló hechos que existen en el perfil."
        )
    elif company.error:
        reason = (
            f"No se pudo investigar {company.name}: {company.error} "
            "El resumen se adaptó solo a la descripción del puesto."
        )
    else:
        reason = (
            f"No se investigó {company.name}. El resumen se adaptó solo a la "
            "descripción del puesto."
        )
    return {
        "name": company.name,
        "researched": company.researched,
        "reason": reason,
    }


def build_feedback(
    profile: Profile,
    cv: TailoredCV,
    job_description: str,
    company: CompanyBrief | None = None,
    schema: ResolvedSchema | None = None,
) -> dict[str, Any]:
    """Explica proyectos, tecnologías y experiencia incluidos y omitidos."""
    normalized_job = _normalize(job_description)
    if schema is not None and not schema.has_section("projects"):
        projects, omitted_projects = [], []
    else:
        projects, omitted_projects = _project_feedback(profile, cv, normalized_job)
    experiences, omitted_experiences = _experience_feedback(
        profile,
        cv,
        normalized_job,
    )
    technologies = _technology_feedback(profile, cv, normalized_job)

    return {
        "company": _company_feedback(company),
        "projects": projects,
        "omitted_projects": omitted_projects,
        "experiences": experiences,
        "omitted_experiences": omitted_experiences,
        "technologies": technologies,
    }
