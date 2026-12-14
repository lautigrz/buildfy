"""Catálogo de descripciones de puesto de ejemplo para pruebas ATS y Juez."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ExpectedFit = Literal["alto", "medio", "bajo"]


@dataclass(frozen=True)
class SampleJob:
    id: str
    file: str
    title: str
    schema: Literal["it", "general"]
    expected_fit: ExpectedFit
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "file": self.file,
            "title": self.title,
            "schema": self.schema,
            "expected_fit": self.expected_fit,
            "description": self.description,
        }


KNOWN_SAMPLES: tuple[SampleJob, ...] = (
    SampleJob(
        id="it-alto-encaje",
        file="it-alto-encaje.txt",
        title="IT · Full Stack Junior (Alto encaje)",
        schema="it",
        expected_fit="alto",
        description="Alineado al perfil IT: TypeScript, Node.js, Java/Spring Boot, PostgreSQL y React.",
    ),
    SampleJob(
        id="it-encaje-medio",
        file="it-encaje-medio.txt",
        title="IT · Full Stack Semi-Senior (Encaje medio)",
        schema="it",
        expected_fit="medio",
        description="Cubre el stack base pero pide Kubernetes, Terraform e Inglés B2.",
    ),
    SampleJob(
        id="it-bajo-encaje",
        file="it-bajo-encaje.txt",
        title="IT · Senior Data & ML Engineer (Bajo encaje)",
        schema="it",
        expected_fit="bajo",
        description="Faltan excluyentes clave: 5+ años, PySpark, Airflow, Snowflake e Inglés C1.",
    ),
    SampleJob(
        id="general-alto-encaje",
        file="general-alto-encaje.txt",
        title="General · Repositor / Depósito (Alto encaje)",
        schema="general",
        expected_fit="alto",
        description="Alineado al perfil general: reposición, vencimientos, frenteo, zorra manual y turnos rotativos.",
    ),
    SampleJob(
        id="general-bajo-encaje",
        file="general-bajo-encaje.txt",
        title="General · Encargado de Depósito (Encaje medio)",
        schema="general",
        expected_fit="medio",
        description="Cubre depósito/stock pero exige Tango/SAP y 2 años liderando equipo.",
    ),
    SampleJob(
        id="general-muy-bajo-encaje",
        file="general-muy-bajo-encaje.txt",
        title="General · Chofer / Autoelevador (Bajo encaje)",
        schema="general",
        expected_fit="bajo",
        description="Faltan licencias excluyentes (LiNTI/CNRT, autoelevador SRT) y 3 años en ruta.",
    ),
    SampleJob(
        id="ejemplo",
        file="ejemplo.txt",
        title="IT · Backend Python (Ejemplo base)",
        schema="it",
        expected_fit="medio",
        description="Aviso original de ejemplo incluido en el repositorio.",
    ),
)

_BY_FILE = {sample.file: sample for sample in KNOWN_SAMPLES}


def _jobs_dir(root: Path | None) -> Path:
    base = Path(root) if root is not None else PROJECT_ROOT
    return base / "jobs"


def list_samples(root: Path | None = None) -> list[SampleJob]:
    """Lista los ejemplos disponibles en jobs/*.txt ordenados por escenario."""
    jobs_dir = _jobs_dir(root)
    if not jobs_dir.is_dir():
        return []

    found: list[SampleJob] = []
    seen_files: set[str] = set()

    for sample in KNOWN_SAMPLES:
        if (jobs_dir / sample.file).is_file():
            found.append(sample)
            seen_files.add(sample.file)

    for path in sorted(jobs_dir.glob("*.txt"), key=lambda item: item.name.casefold()):
        if path.name in seen_files:
            continue
        found.append(
            SampleJob(
                id=path.stem,
                file=path.name,
                title=path.stem.replace("-", " ").replace("_", " ").title(),
                schema="it",
                expected_fit="medio",
                description=f"Archivo de ejemplo: jobs/{path.name}",
            )
        )

    return found


def load_sample_text(sample_id: str | None = None, root: Path | None = None) -> str:
    """Lee el contenido de un ejemplo por id o nombre de archivo (default: ejemplo.txt)."""
    jobs_dir = _jobs_dir(root)
    if not sample_id:
        default_file = jobs_dir / "ejemplo.txt"
        return default_file.read_text(encoding="utf-8") if default_file.is_file() else ""

    target_id = sample_id.strip()
    for sample in list_samples(root):
        if target_id in {sample.id, sample.file}:
            path = jobs_dir / sample.file
            return path.read_text(encoding="utf-8") if path.is_file() else ""
    return ""


def samples_as_dicts(root: Path | None = None) -> list[dict[str, Any]]:
    return [sample.to_dict() for sample in list_samples(root)]
