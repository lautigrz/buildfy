"""Modelos Pydantic para el perfil de origen y el CV adaptado por el LLM."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from src.cv_schemas import CvSchemaId

MAX_SUMMARY_LINES = 5
MAX_SUMMARY_CHARS = 540
MIN_EXPERIENCE_BULLETS = 3
MAX_EXPERIENCE_BULLETS = 5
MAX_PROJECTS = 4
MAX_PROJECT_BULLETS = 4
MAX_SKILL_GROUPS = 4
MAX_SKILL_ITEMS = 8
MAX_CERTIFICATIONS = 3
MAX_REFERENCES = 3

SkillProficiency = Literal["proven", "basic", "unspecified"]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class Personal(_StrictModel):
    name: str
    email: str
    phone: str | None = None
    location: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None
    availability: str | None = None
    availability_en: str | None = None


class Responsibility(_StrictModel):
    id: str | None = None
    text: str
    tags: list[str] = Field(default_factory=list)


class Achievement(_StrictModel):
    id: str | None = None
    text: str
    tags: list[str] = Field(default_factory=list)
    metrics: list[str] | None = None


class Experience(_StrictModel):
    id: str | None = None
    company: str
    company_en: str | None = None
    title: str
    title_en: str | None = None
    start: str
    end: str | None = None
    location: str | None = None
    achievements: list[Achievement] = Field(default_factory=list)
    responsibilities: list[Responsibility] = Field(default_factory=list)


class Project(_StrictModel):
    id: str | None = None
    name: str
    name_en: str | None = None
    description: str
    technologies: list[str] = Field(default_factory=list)
    link: str | None = None
    highlights: list[str] = Field(default_factory=list)


class Skills(BaseModel):
    """Categorías de habilidades del perfil (IT estándar o dinámicas)."""

    model_config = ConfigDict(extra="allow", validate_default=True)

    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    cloud: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_extra_categories(self) -> Skills:
        extra = self.model_extra or {}
        for key, value in extra.items():
            if not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            ):
                raise ValueError(
                    f"la categoría de skills '{key}' debe ser una lista de textos"
                )
        return self


class SkillEntry(_StrictModel):
    id: str | None = None
    name: str
    category: str = "general"
    concept: str | None = None
    synonyms: list[str] = Field(default_factory=list)
    proficiency: SkillProficiency = "unspecified"
    evidence_ids: list[str] = Field(default_factory=list)


class Reference(_StrictModel):
    id: str | None = None
    name: str
    role: str | None = None
    role_en: str | None = None
    company: str | None = None
    company_en: str | None = None
    contact: str | None = None


class Education(_StrictModel):
    id: str | None = None
    institution: str
    institution_en: str | None = None
    degree: str
    degree_en: str | None = None
    dates: str | None = None
    location: str | None = None
    details: str | None = None


class Certification(_StrictModel):
    id: str | None = None
    name: str
    name_en: str | None = None
    issuer: str | None = None
    issuer_en: str | None = None
    date: str | None = None
    link: str | None = None


class Language(_StrictModel):
    id: str | None = None
    name: str
    name_en: str | None = None
    level: str
    level_en: str | None = None


class Profile(_StrictModel):
    schema_version: Literal[1, 2] = 1
    default_schema: CvSchemaId | None = None
    personal: Personal
    summary_base: str
    experience: list[Experience] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    skills: Skills = Field(default_factory=Skills)
    skill_entries: list[SkillEntry] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    references: list[Reference] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_ids_and_evidence(self) -> Profile:
        seen_ids: dict[str, str] = {}
        evidence_ids: set[str] = set()

        def _register(
            entity_id: str | None, location: str, *, is_evidence: bool = True
        ) -> None:
            if entity_id is None or not entity_id.strip():
                return
            if entity_id in seen_ids:
                raise ValueError(
                    f"id duplicado '{entity_id}' en {location} "
                    f"(ya definido en {seen_ids[entity_id]})"
                )
            seen_ids[entity_id] = location
            if is_evidence:
                evidence_ids.add(entity_id)

        for idx, exp in enumerate(self.experience):
            _register(exp.id, f"experience[{idx}]")
            for r_idx, resp in enumerate(exp.responsibilities):
                _register(resp.id, f"experience[{idx}].responsibilities[{r_idx}]")
            for a_idx, ach in enumerate(exp.achievements):
                _register(ach.id, f"experience[{idx}].achievements[{a_idx}]")

        for idx, proj in enumerate(self.projects):
            _register(proj.id, f"projects[{idx}]")
        for idx, edu in enumerate(self.education):
            _register(edu.id, f"education[{idx}]")
        for idx, cert in enumerate(self.certifications):
            _register(cert.id, f"certifications[{idx}]")
        for idx, lang in enumerate(self.languages):
            _register(lang.id, f"languages[{idx}]")
        for idx, ref in enumerate(self.references):
            _register(ref.id, f"references[{idx}]")
        for idx, skill in enumerate(self.skill_entries):
            _register(skill.id, f"skill_entries[{idx}]", is_evidence=False)

        for idx, skill in enumerate(self.skill_entries):
            for evidence_id in skill.evidence_ids:
                if not evidence_id or not evidence_id.strip() or evidence_id not in evidence_ids:
                    raise ValueError(
                        f"skill_entries[{idx}] ('{skill.name}') referencia "
                        f"evidence_id inexistente '{evidence_id}'"
                    )

        return self


class TailoredExperience(_StrictModel):
    company: str
    title: str
    start: str
    end: str | None = None
    location: str | None = None
    bullets: list[str]

    @field_validator("bullets")
    @classmethod
    def _check_bullets(cls, value: list[str]) -> list[str]:
        cleaned = [bullet.strip() for bullet in value if bullet.strip()]
        if not MIN_EXPERIENCE_BULLETS <= len(cleaned) <= MAX_EXPERIENCE_BULLETS:
            raise ValueError(
                f"cada puesto debe tener entre {MIN_EXPERIENCE_BULLETS} y "
                f"{MAX_EXPERIENCE_BULLETS} bullets (recibidos: {len(cleaned)})"
            )
        return cleaned


class TailoredProject(_StrictModel):
    name: str
    description: str | None = None
    technologies: list[str] = Field(default_factory=list)
    link: str | None = None
    bullets: list[str]

    @field_validator("bullets")
    @classmethod
    def _check_bullets(cls, value: list[str]) -> list[str]:
        cleaned = [bullet.strip() for bullet in value if bullet.strip()]
        if not 1 <= len(cleaned) <= MAX_PROJECT_BULLETS:
            raise ValueError(
                f"cada proyecto debe tener entre 1 y {MAX_PROJECT_BULLETS} bullets"
            )
        return cleaned


class TailoredSkillGroup(_StrictModel):
    category: str
    items: list[str]

    @field_validator("items")
    @classmethod
    def _check_items(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("cada grupo de skills debe incluir al menos una skill")
        if len(cleaned) > MAX_SKILL_ITEMS:
            raise ValueError(
                f"cada grupo de skills admite como máximo {MAX_SKILL_ITEMS} ítems "
                f"(recibidos: {len(cleaned)})"
            )
        return cleaned


class CompanyBrief(_StrictModel):
    name: str
    url: str | None = None
    researched: bool = False
    facts: list[str] = Field(default_factory=list)
    summary_angle: str | None = None
    source: str | None = None
    error: str | None = None


class TailoredEducation(_StrictModel):
    institution: str
    degree: str
    dates: str | None = None
    location: str | None = None
    details: str | None = None


class TailoredCertification(_StrictModel):
    name: str
    issuer: str | None = None
    date: str | None = None
    link: str | None = None


class TailoredLanguage(_StrictModel):
    name: str
    level: str


class TailoredReference(_StrictModel):
    name: str
    role: str | None = None
    company: str | None = None
    contact: str | None = None


def _section_enabled(info: ValidationInfo, key: str) -> bool:
    context = info.context
    if not isinstance(context, dict) or "enabled_sections" not in context:
        return True
    return key in context["enabled_sections"]


class TailoredCV(_StrictModel):
    lang: Literal["es", "en"]
    summary: str = Field(
        description=(
            "Resumen profesional de 3 a 5 líneas (540 caracteres como máximo) "
            "que combine cualidades respaldadas por el perfil con la experiencia laboral."
        ),
        json_schema_extra={"maxLength": MAX_SUMMARY_CHARS},
    )
    experience: list[TailoredExperience] = Field(default_factory=list)
    projects: list[TailoredProject] = Field(default_factory=list)
    skills: list[TailoredSkillGroup] = Field(default_factory=list)
    education: list[TailoredEducation] = Field(default_factory=list)
    certifications: list[TailoredCertification] = Field(default_factory=list)
    languages: list[TailoredLanguage] = Field(default_factory=list)
    references: list[TailoredReference] = Field(default_factory=list)
    ats_keywords_matched: list[str] = Field(
        description=(
            "Keywords cortas (1-5 palabras) del puesto que aparecen textualmente "
            "en el CV, por ejemplo: Python, CI/CD, GitHub Actions, microservices."
        ),
    )
    gaps: list[str] = Field(
        default_factory=list,
        description=(
            "Requisitos del puesto que NO están respaldados por el perfil. "
            "Nunca deben aparecer en el CV."
        ),
    )

    @field_validator("summary")
    @classmethod
    def _check_summary(cls, value: str, info: ValidationInfo) -> str:
        text = value.strip()
        if not text:
            if not _section_enabled(info, "summary"):
                return ""
            raise ValueError("el resumen no puede estar vacío")
        lines = [line for line in text.splitlines() if line.strip()]
        if len(lines) > MAX_SUMMARY_LINES:
            raise ValueError(
                f"el resumen no puede superar {MAX_SUMMARY_LINES} líneas "
                f"(recibidas: {len(lines)})"
            )
        if len(text) > MAX_SUMMARY_CHARS:
            raise ValueError(
                f"el resumen no puede superar {MAX_SUMMARY_CHARS} caracteres "
                f"(~{MAX_SUMMARY_LINES} líneas); recibidos: {len(text)}. "
                "Sintetizalo sin copiar summary_base completo."
            )
        return text

    @field_validator("experience")
    @classmethod
    def _check_experience(
        cls, value: list[TailoredExperience], info: ValidationInfo
    ) -> list[TailoredExperience]:
        if not value and _section_enabled(info, "experience"):
            raise ValueError("el CV debe incluir al menos un puesto de experiencia")
        return value

    @field_validator("projects")
    @classmethod
    def _check_projects(cls, value: list[TailoredProject]) -> list[TailoredProject]:
        if len(value) > MAX_PROJECTS:
            raise ValueError(f"se permiten como máximo {MAX_PROJECTS} proyectos")
        return value

    @field_validator("skills")
    @classmethod
    def _check_skills(
        cls, value: list[TailoredSkillGroup], info: ValidationInfo
    ) -> list[TailoredSkillGroup]:
        if not value and _section_enabled(info, "skills"):
            raise ValueError("el CV debe incluir al menos un grupo de skills")
        if len(value) > MAX_SKILL_GROUPS:
            raise ValueError(
                f"se permiten como máximo {MAX_SKILL_GROUPS} grupos de skills "
                f"(recibidos: {len(value)})"
            )
        return value

    @field_validator("certifications")
    @classmethod
    def _check_certifications(
        cls, value: list[TailoredCertification]
    ) -> list[TailoredCertification]:
        if len(value) > MAX_CERTIFICATIONS:
            raise ValueError(
                f"se permiten como máximo {MAX_CERTIFICATIONS} certificaciones"
            )
        return value

    @field_validator("references")
    @classmethod
    def _check_references(
        cls, value: list[TailoredReference]
    ) -> list[TailoredReference]:
        if len(value) > MAX_REFERENCES:
            raise ValueError(
                f"se permiten como máximo {MAX_REFERENCES} referencias"
            )
        return value

    @field_validator("ats_keywords_matched")
    @classmethod
    def _check_keywords(cls, value: list[str]) -> list[str]:
        cleaned = [keyword.strip() for keyword in value if keyword.strip()]
        if not cleaned:
            raise ValueError("el CV debe reportar al menos una keyword cubierta")
        too_long = [keyword for keyword in cleaned if len(keyword.split()) > 5]
        if too_long:
            raise ValueError(
                "las keywords deben tener 1-5 palabras, no frases de requisitos: "
                + ", ".join(f"'{keyword}'" for keyword in too_long)
            )
        return cleaned
