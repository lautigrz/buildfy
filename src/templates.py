"""Catálogo y resolución de plantillas Typst disponibles para el CV."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
    return [entry.to_dict() for entry in list_templates(root)]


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
