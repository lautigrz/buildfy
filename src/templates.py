"""Catálogo y resolución de plantillas Typst disponibles para el CV."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.cv_schemas import resolve_schema
from src.render import render_cv_png
from src.schema import Personal, TailoredCV

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE_ID = "silver-dev-cv"


@dataclass(frozen=True)
class TemplateEntry:
    """Metadatos de una plantilla Typst registrada en el catálogo."""

    id: str
    name: str
    package: str
    file: str
    description: str
    style: str
    default: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "package": self.package,
            "file": self.file,
            "description": self.description,
            "style": self.style,
            "default": self.default,
            "preview_url": f"/api/templates/preview?id={self.id}",
        }


TEMPLATES: tuple[TemplateEntry, ...] = (
    TemplateEntry(
        id="silver-dev-cv",
        name="Silver Dev (Clásica)",
        package="@preview/silver-dev-cv:1.0.2",
        file="templates/cv.typ",
        description=(
            "Diseño clásico de una columna con tipografía serif, alta legibilidad ATS "
            "y jerarquía tradicional."
        ),
        style="Clásica / Harvard",
        default=True,
    ),
    TemplateEntry(
        id="basic-resume",
        name="Basic Resume (Jake's)",
        package="@preview/basic-resume:0.2.10",
        file="templates/basic-resume.typ",
        description=(
            "Estilo minimalista inspirado en Jake's Resume, ideal para perfiles técnicos "
            "con títulos en versalitas y líneas divisoras limpias."
        ),
        style="Tech / Minimalista",
        default=False,
    ),
    TemplateEntry(
        id="modern-cv",
        name="Modern CV (Awesome)",
        package="@preview/modern-cv:0.10.0",
        file="templates/modern-cv.typ",
        description=(
            "Diseño moderno inspirado en Awesome-CV con tipografía sans-serif, color de "
            "acento sobrio y encabezados destacados."
        ),
        style="Moderna / Acento",
        default=False,
    ),
    TemplateEntry(
        id="rendercv",
        name="RenderCV",
        package="@preview/rendercv:0.3.0",
        file="templates/rendercv.typ",
        description=(
            "Plantilla profesional de ingeniería basada en RenderCV con márgenes "
            "equilibrados y alineación clara de fechas y ubicaciones."
        ),
        style="Profesional / Ingeniería",
        default=False,
    ),
    TemplateEntry(
        id="cv-soft-and-hard",
        name="Soft & Hard",
        package="@preview/cv-soft-and-hard:0.1.0",
        file="templates/cv-soft-and-hard.typ",
        description=(
            "Diseño estructurado con encabezados con línea lateral y tabla clara para "
            "agrupar habilidades técnicas y blandas."
        ),
        style="Estructurada / Habilidades",
        default=False,
    ),
    TemplateEntry(
        id="pro-academic-cv",
        name="Pro Academic",
        package="@preview/pro-academic-cv:0.1.1",
        file="templates/pro-academic-cv.typ",
        description=(
            "Estética académica y editorial en tipografía serif con encabezado centrado "
            "y bloques detallados de trayectoria."
        ),
        style="Académica / Editorial",
        default=False,
    ),
    TemplateEntry(
        id="exp-resume",
        name="Exp Resume",
        package="@preview/exp-resume:0.3.0",
        file="templates/exp-resume.typ",
        description=(
            "Diseño sobrio orientado a experiencia con tipografía serif clásica, "
            "encabezados en versalitas y énfasis en roles y proyectos."
        ),
        style="Experiencia / Clásica",
        default=False,
    ),
    TemplateEntry(
        id="acorn-resume",
        name="Acorn Resume",
        package="@preview/acorn-resume:0.1.0",
        file="templates/acorn-resume.typ",
        description=(
            "Plantilla limpia en tipografía sans-serif con títulos en mayúsculas, "
            "separadores nítidos y estructura muy escaneable por ATS."
        ),
        style="Limpia / Sans-Serif",
        default=False,
    ),
)

_TEMPLATES_BY_ID: dict[str, TemplateEntry] = {
    entry.id.casefold(): entry for entry in TEMPLATES
}


def list_templates(root: Path | None = None) -> list[TemplateEntry]:
    """Devuelve las plantillas del catálogo cuyo archivo `.typ` existe en disco."""
    base = Path(root) if root is not None else PROJECT_ROOT
    return [entry for entry in TEMPLATES if (base / entry.file).is_file()]


def templates_as_dicts(root: Path | None = None) -> list[dict[str, Any]]:
    """Serializa las plantillas disponibles a diccionarios JSON-friendly."""
    base = Path(root) if root is not None else PROJECT_ROOT
    items: list[dict[str, Any]] = []
    for entry in list_templates(base):
        data = entry.to_dict()
        preview = base / "templates" / "previews" / f"{entry.id}.png"
        if preview.is_file():
            data["preview_url"] = (
                f"/api/templates/preview?id={entry.id}&v={preview.stat().st_mtime_ns}"
            )
        items.append(data)
    return items


def _match_entry_by_path(resolved_path: Path, base: Path) -> TemplateEntry | None:
    for entry in TEMPLATES:
        candidate = (base / entry.file).resolve()
        if candidate == resolved_path:
            return entry
    return None


def resolve_template(
    template_arg: str | Path | None,
    root: Path | None = None,
) -> tuple[Path, TemplateEntry | None]:
    """Resuelve un ID de plantilla o ruta `.typ` a `(ruta, TemplateEntry | None)`."""
    base = Path(root) if root is not None else PROJECT_ROOT

    if template_arg is None or (isinstance(template_arg, str) and not template_arg.strip()):
        default_entry = _TEMPLATES_BY_ID[DEFAULT_TEMPLATE_ID]
        return base / default_entry.file, default_entry

    raw = str(template_arg).strip()
    by_id = _TEMPLATES_BY_ID.get(raw.casefold())
    if by_id is not None:
        path = base / by_id.file
        if not path.is_file():
            raise ValueError(
                f"La plantilla '{by_id.id}' está registrada pero no existe el archivo: {path}"
            )
        return path, by_id

    candidate = Path(template_arg)
    if candidate.is_file():
        resolved = candidate.resolve()
        return candidate, _match_entry_by_path(resolved, base)

    rel_candidate = base / candidate
    if rel_candidate.is_file():
        resolved = rel_candidate.resolve()
        return rel_candidate, _match_entry_by_path(resolved, base)

    available_ids = ", ".join(entry.id for entry in list_templates(base))
    if not available_ids:
        available_ids = ", ".join(entry.id for entry in TEMPLATES)
    raise ValueError(
        f"No se encontró la plantilla '{raw}'. "
        f"Plantillas disponibles: {available_ids} (o indicá una ruta a un archivo .typ)."
    )


def template_preview_path(template_id: str, root: Path | None = None) -> Path:
    """Devuelve la ruta al PNG de vista previa para un ID válido del catálogo."""
    base = Path(root) if root is not None else PROJECT_ROOT
    raw = str(template_id or "").strip()
    entry = _TEMPLATES_BY_ID.get(raw.casefold())
    if entry is None:
        raise ValueError(f"Plantilla no encontrada: '{raw}'.")
    return base / "templates" / "previews" / f"{entry.id}.png"


def _build_preview_payload(root: Path | None = None) -> dict[str, Any]:
    """Construye un payload de ejemplo limpio (Lucía Fernández) para vistas previas."""
    base = Path(root) if root is not None else PROJECT_ROOT
    fixture_path = base / "tests" / "fixtures" / "profile.json"
    personal: dict[str, Any] = {
        "name": "Lucía Fernández",
        "email": "lucia.fernandez@example.com",
        "phone": "+54 11 5555 1234",
        "location": "Buenos Aires, Argentina",
        "linkedin": "https://www.linkedin.com/in/luciafernandez",
        "github": "https://github.com/luciafernandez",
    }
    if fixture_path.is_file():
        try:
            loaded = json.loads(fixture_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("personal"), dict):
                personal = dict(loaded["personal"])
        except (OSError, json.JSONDecodeError):
            pass

    lang = "en"
    schema = resolve_schema("it")
    validated_personal = Personal.model_validate(personal)
    validated_cv = TailoredCV.model_validate(
        {
            "lang": lang,
            "summary": (
                "Backend engineer with 7 years of experience building Python services, "
                "distributed APIs, and reliable cloud infrastructure on AWS."
            ),
            "experience": [
                {
                    "company": "Nimbus Labs",
                    "title": "Senior Backend Engineer",
                    "start": "2022-03",
                    "end": None,
                    "location": "Buenos Aires, Argentina (Remote)",
                    "bullets": [
                        "Led the migration of a monolithic Django service to FastAPI microservices, cutting p95 latency by 38% and unblocking 3 backend engineers.",
                        "Designed and operated GitHub Actions CI/CD pipelines with Docker, blue-green deploys and rollback, reducing release time from 4 hours to 18 minutes.",
                        "Modeled PostgreSQL schemas and added Redis caching for high-traffic endpoints, sustaining 2,500 requests per second on AWS.",
                        "Mentored 4 junior engineers and introduced code review guidelines plus OpenTelemetry and Grafana observability.",
                    ],
                },
                {
                    "company": "Acme Retail",
                    "title": "Backend Engineer",
                    "start": "2019-06",
                    "end": "2022-02",
                    "location": "Buenos Aires, Argentina",
                    "bullets": [
                        "Built REST APIs in Python and Flask for inventory and order management used by 120 stores.",
                        "Automated reconciliation jobs with Celery and PostgreSQL, eliminating 15 hours per week of manual work.",
                        "Containerized services with Docker and deployed them to AWS ECS, reducing environment setup from 2 days to 30 minutes.",
                    ],
                },
                {
                    "company": "DataForge",
                    "title": "Junior Software Engineer",
                    "start": "2017-08",
                    "end": "2019-05",
                    "location": "Córdoba, Argentina (Remote)",
                    "bullets": [
                        "Developed internal tools in Python and JavaScript that reduced support ticket resolution time by 25%.",
                        "Added unit and integration tests with pytest, raising coverage from 41% to 78%.",
                        "Maintained ETL jobs and SQL reports over MySQL for the operations and finance teams.",
                    ],
                },
            ],
            "projects": [
                {
                    "name": "FleetPulse",
                    "description": "Real-time fleet tracking API for small logistics companies.",
                    "technologies": ["Python", "FastAPI", "PostgreSQL", "Redis", "Docker"],
                    "link": "https://github.com/luciafernandez/fleetpulse",
                    "bullets": [
                        "Processes telemetry from 300 vehicles with a FastAPI ingestion endpoint and PostgreSQL time-series tables.",
                        "Caches live vehicle positions in Redis, keeping dashboard reads under 80 ms.",
                        "Packaged with Docker Compose and documented with OpenAPI examples.",
                    ],
                }
            ],
            "skills": [
                {"category": "Languages", "items": ["Python", "SQL", "JavaScript"]},
                {"category": "Frameworks", "items": ["FastAPI", "Django", "Flask"]},
                {
                    "category": "Cloud & DevOps",
                    "items": ["AWS", "Docker", "CI/CD", "GitHub Actions"],
                },
                {"category": "Databases", "items": ["PostgreSQL", "Redis", "MySQL"]},
            ],
            "education": [
                {
                    "institution": "Universidad Tecnológica Nacional",
                    "degree": "BSc in Information Systems Engineering",
                    "dates": "2013 - 2019",
                    "location": "Córdoba, Argentina",
                }
            ],
            "certifications": [
                {
                    "name": "AWS Certified Solutions Architect - Associate",
                    "issuer": "Amazon Web Services",
                    "date": "2023",
                }
            ],
            "languages": [
                {"name": "Spanish", "level": "Native"},
                {"name": "English", "level": "C1"},
            ],
            "references": [],
            "ats_keywords_matched": ["Python", "FastAPI", "PostgreSQL", "AWS", "Docker"],
            "gaps": [],
        }
    )
    return {
        "personal": validated_personal.model_dump(),
        **validated_cv.model_dump(),
        "schema": schema.to_template_dict(lang),
    }


def generate_template_previews(
    root: Path | None = None,
    *,
    ppi: float = 216.0,
) -> list[Path]:
    """Compila las vistas previas PNG de todas las plantillas del catálogo."""
    base = Path(root) if root is not None else PROJECT_ROOT
    payload = _build_preview_payload(base)
    generated: list[Path] = []
    for entry in list_templates(base):
        out_path = template_preview_path(entry.id, base)
        render_cv_png(payload, out_path, base / entry.file, ppi=ppi)
        generated.append(out_path)
    return generated


if __name__ == "__main__":
    paths = generate_template_previews()
    for path in paths:
        print(f"{path}: {path.stat().st_size} bytes")
