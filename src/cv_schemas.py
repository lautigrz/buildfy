"""Esquemas (presets) de CV y configuración de secciones activas."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

CvSchemaId = Literal["it", "general"]
CvSectionKey = Literal[
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "references",
]

DEFAULT_SCHEMA_ID: CvSchemaId = "it"

SECTION_KEYS: tuple[CvSectionKey, ...] = (
    "summary",
    "experience",
    "projects",
    "skills",
    "education",
    "certifications",
    "languages",
    "references",
)

SECTION_UI_LABELS: dict[CvSectionKey, str] = {
    "summary": "Resumen / Perfil",
    "experience": "Experiencia",
    "projects": "Proyectos",
    "skills": "Habilidades",
    "education": "Educación",
    "certifications": "Certificaciones / Cursos",
    "languages": "Idiomas",
    "references": "Referencias",
}


@dataclass(frozen=True)
class CvSchemaPreset:
    id: CvSchemaId
    name: str
    description: str
    default_sections: tuple[CvSectionKey, ...]
    include_tech_links: bool
    include_availability: bool
    labels_es: dict[str, str]
    labels_en: dict[str, str]

    def labels_for(self, lang: str) -> dict[str, str]:
        return dict(self.labels_en if lang == "en" else self.labels_es)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "default_sections": list(self.default_sections),
            "include_tech_links": self.include_tech_links,
            "include_availability": self.include_availability,
            "labels": {
                "es": dict(self.labels_es),
                "en": dict(self.labels_en),
            },
            "available_sections": [
                {"key": key, "label": SECTION_UI_LABELS[key]}
                for key in SECTION_KEYS
            ],
        }


@dataclass(frozen=True)
class ResolvedSchema:
    id: CvSchemaId
    name: str
    sections: tuple[CvSectionKey, ...]
    include_tech_links: bool
    include_availability: bool
    labels_es: dict[str, str]
    labels_en: dict[str, str]

    def has_section(self, key: CvSectionKey) -> bool:
        return key in self.sections

    def labels_for(self, lang: str) -> dict[str, str]:
        return dict(self.labels_en if lang == "en" else self.labels_es)

    def to_template_dict(self, lang: str) -> dict[str, Any]:
        return {
            "id": self.id,
            "sections": list(self.sections),
            "labels": self.labels_for(lang),
            "include_tech_links": self.include_tech_links,
            "include_availability": self.include_availability,
        }

    def to_result_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "sections": list(self.sections),
            "include_tech_links": self.include_tech_links,
            "include_availability": self.include_availability,
        }


SCHEMA_PRESETS: dict[CvSchemaId, CvSchemaPreset] = {
    "it": CvSchemaPreset(
        id="it",
        name="Tecnología / IT",
        description=(
            "Enfocado en puestos técnicos: incluye proyectos, stack de "
            "habilidades técnicas, certificaciones y links a GitHub/Portfolio."
        ),
        default_sections=(
            "summary",
            "experience",
            "projects",
            "skills",
            "education",
            "certifications",
            "languages",
        ),
        include_tech_links=True,
        include_availability=False,
        labels_es={
            "summary": "Resumen",
            "experience": "Experiencia",
            "projects": "Proyectos",
            "skills": "Habilidades",
            "education": "Educación",
            "certifications": "Certificaciones",
            "languages": "Idiomas",
            "references": "Referencias",
            "availability": "Disponibilidad",
            "present": "Actualidad",
            "credential": "Credencial",
        },
        labels_en={
            "summary": "Summary",
            "experience": "Experience",
            "projects": "Projects",
            "skills": "Skills",
            "education": "Education",
            "certifications": "Certifications",
            "languages": "Languages",
            "references": "References",
            "availability": "Availability",
            "present": "Present",
            "credential": "Credential",
        },
    ),
    "general": CvSchemaPreset(
        id="general",
        name="General / Primer empleo",
        description=(
            "Para puestos fuera de IT (comercio, atención al cliente, "
            "administración, oficios o primer empleo): omite proyectos y links "
            "técnicos por defecto, y prioriza experiencia práctica, "
            "herramientas, cursos y disponibilidad."
        ),
        default_sections=(
            "summary",
            "experience",
            "skills",
            "education",
            "certifications",
            "languages",
            "references",
        ),
        include_tech_links=False,
        include_availability=True,
        labels_es={
            "summary": "Perfil profesional",
            "experience": "Experiencia laboral",
            "projects": "Proyectos",
            "skills": "Habilidades y herramientas",
            "education": "Educación",
            "certifications": "Cursos y capacitaciones",
            "languages": "Idiomas",
            "references": "Referencias",
            "availability": "Disponibilidad",
            "present": "Actualidad",
            "credential": "Credencial",
        },
        labels_en={
            "summary": "Professional Profile",
            "experience": "Work Experience",
            "projects": "Projects",
            "skills": "Skills & Tools",
            "education": "Education",
            "certifications": "Courses & Training",
            "languages": "Languages",
            "references": "References",
            "availability": "Availability",
            "present": "Present",
            "credential": "Credential",
        },
    ),
}

SCHEMA_IDS: tuple[CvSchemaId, ...] = tuple(SCHEMA_PRESETS.keys())


def parse_sections_arg(raw: str | None) -> list[str] | None:
    """Parsea una lista de secciones separadas por coma desde CLI."""
    if raw is None:
        return None
    items = [item.strip().lower() for item in raw.split(",") if item.strip()]
    if not items:
        raise ValueError("Debés indicar al menos una sección en --sections.")
    return items


def resolve_schema(
    schema_id: str | None = None,
    sections: Sequence[str] | None = None,
    *,
    include_tech_links: bool | None = None,
    include_availability: bool | None = None,
) -> ResolvedSchema:
    """Resuelve un esquema predefinido y aplica overrides de secciones."""
    selected_id = (schema_id or DEFAULT_SCHEMA_ID).strip().lower()
    if selected_id not in SCHEMA_PRESETS:
        allowed = ", ".join(SCHEMA_IDS)
        raise ValueError(
            f"Esquema de CV no soportado: '{schema_id}'. Opciones válidas: {allowed}."
        )
    preset = SCHEMA_PRESETS[selected_id]  # type: ignore[index]

    if sections is None:
        resolved_sections = preset.default_sections
    else:
        normalized: list[CvSectionKey] = []
        seen: set[str] = set()
        invalid: list[str] = []
        for raw_key in sections:
            key = str(raw_key).strip().lower()
            if not key:
                continue
            if key not in SECTION_KEYS:
                invalid.append(raw_key)
                continue
            if key not in seen:
                seen.add(key)
                normalized.append(key)  # type: ignore[arg-type]
        if invalid:
            allowed = ", ".join(SECTION_KEYS)
            raise ValueError(
                f"Secciones de CV desconocidas: {', '.join(invalid)}. "
                f"Opciones válidas: {allowed}."
            )
        if not normalized:
            raise ValueError("Debés seleccionar al menos una sección para el CV.")
        # Mantener orden canónico de SECTION_KEYS para consistencia ATS.
        resolved_sections = tuple(
            key for key in SECTION_KEYS if key in seen
        )

    return ResolvedSchema(
        id=preset.id,
        name=preset.name,
        sections=resolved_sections,
        include_tech_links=(
            preset.include_tech_links
            if include_tech_links is None
            else bool(include_tech_links)
        ),
        include_availability=(
            preset.include_availability
            if include_availability is None
            else bool(include_availability)
        ),
        labels_es=dict(preset.labels_es),
        labels_en=dict(preset.labels_en),
    )


def schemas_as_dicts() -> list[dict[str, Any]]:
    """Devuelve todos los esquemas disponibles listos para serializar a JSON."""
    return [preset.to_dict() for preset in SCHEMA_PRESETS.values()]
