"""Etapa 1 del pipeline: análisis estructurado de la descripción del puesto."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Literal

from pydantic import Field, field_validator, model_validator

from src.pipeline.base import StageError, StageResult, run_structured_stage
from src.pipeline.cache import StageCache
from src.pipeline.models import StageModelConfig, _StrictModel, resolve_stage_model
from src.providers import (
    DEFAULT_MODELS,
    LLMProvider,
    ProviderError,
    create_provider,
    resolve_provider,
)

JOB_ANALYZER_STAGE = "job_analysis"
JOB_ANALYSIS_SCHEMA_VERSION = "1.0"
JOB_ANALYZER_TOOL_NAME = "submit_job_analysis"

JOB_ANALYZER_SYSTEM_PROMPT = """Sos un especialista en análisis de ofertas laborales y extracción de requisitos para sistemas ATS.

Tu tarea es analizar la descripción del puesto y devolver una estructura JSON exacta con la información explícita del aviso.

Reglas estrictas:
- Extraé únicamente lo que figura en la descripción del puesto. Nunca inventes requisitos, responsabilidades, herramientas, seniority, experiencia ni formación que no estén mencionados.
- Diferenciá claramente la prioridad de cada requisito en `requirements`:
  - `"must_have"`: requisitos excluyentes, obligatorios, indispensables o requeridos.
  - `"nice_to_have"`: requisitos deseables, valorados, opcionales o un plus.
- Asigná a cada ítem de `requirements` un `id` corto, único y estable (por ejemplo `"req-1"`, `"req-2"`, ...), una `category` concisa (`"technical"`, `"experience"`, `"education"`, `"soft_skill"`, `"language"`, `"availability"`, `"domain"`, `"other"`), el `text` fiel al aviso y `canonical_terms` con los términos técnicos o clave normalizados mencionados en ese requisito.
- Detectá el idioma principal de la oferta y devolvé `"es"` o `"en"` en `detected_lang`.
- Recomendá el esquema de CV en `recommended_schema`:
  - `"it"` para roles de tecnología, desarrollo de software, datos, infraestructura, QA, ciberseguridad o ingeniería de producto.
  - `"general"` para puestos no IT (comercio, depósito, ventas, administración, atención al cliente, logística, gastronomía, oficios o primer empleo).
- Si la experiencia o educación requerida no están indicadas explícitamente en el aviso, devolvé `null` en `experience_required` o `education_required`.
- Completá `ats_keywords` con palabras clave o términos cortos relevantes que aparezcan en la descripción del puesto."""


def _strip_list(items: list[str]) -> list[str]:
    return [item.strip() for item in items if item.strip()]


class JobRequirement(_StrictModel):
    """Requisito individual extraído de la descripción del puesto."""

    id: str
    text: str
    category: str
    priority: Literal["must_have", "nice_to_have"]
    canonical_terms: list[str] = Field(default_factory=list)

    @field_validator("id", "text")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El campo no puede estar vacío.")
        return cleaned

    @field_validator("category")
    @classmethod
    def _clean_category(cls, value: str) -> str:
        return value.strip()

    @field_validator("canonical_terms")
    @classmethod
    def _clean_canonical_terms(cls, value: list[str]) -> list[str]:
        return _strip_list(value)


class JobAnalysis(_StrictModel):
    """Salida estructurada del análisis de una oferta laboral."""

    role_title: str
    work_area: str
    seniority: str
    detected_lang: Literal["es", "en"]
    recommended_schema: Literal["it", "general"]
    responsibilities: list[str] = Field(default_factory=list)
    requirements: list[JobRequirement] = Field(default_factory=list)
    technical_knowledge: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    tools_and_technologies: list[str] = Field(default_factory=list)
    experience_required: str | None = None
    education_required: str | None = None
    ats_keywords: list[str] = Field(default_factory=list)

    @field_validator("role_title")
    @classmethod
    def _require_role_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("role_title no puede estar vacío.")
        return cleaned

    @field_validator("work_area", "seniority")
    @classmethod
    def _clean_text_field(cls, value: str) -> str:
        return value.strip()

    @field_validator("experience_required", "education_required")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator(
        "responsibilities",
        "technical_knowledge",
        "soft_skills",
        "tools_and_technologies",
        "ats_keywords",
    )
    @classmethod
    def _clean_string_lists(cls, value: list[str]) -> list[str]:
        return _strip_list(value)

    @model_validator(mode="after")
    def _validate_unique_requirement_ids(self) -> JobAnalysis:
        seen: set[str] = set()
        duplicates: list[str] = []
        for req in self.requirements:
            if req.id in seen and req.id not in duplicates:
                duplicates.append(req.id)
            seen.add(req.id)
        if duplicates:
            raise ValueError(
                "IDs de requisitos duplicados: " + ", ".join(duplicates)
            )
        return self

    @property
    def must_have(self) -> list[JobRequirement]:
        """Requisitos excluyentes u obligatorios del puesto."""
        return [req for req in self.requirements if req.priority == "must_have"]

    @property
    def nice_to_have(self) -> list[JobRequirement]:
        """Requisitos deseables o valorados del puesto."""
        return [req for req in self.requirements if req.priority == "nice_to_have"]


def build_job_analyzer_prompt(job_description: str) -> str:
    """Construye el prompt de usuario para analizar la descripción del puesto."""
    cleaned = job_description.strip()
    return (
        "Analizá la siguiente descripción del puesto y devolvé el JSON estructurado "
        f"usando la herramienta `{JOB_ANALYZER_TOOL_NAME}`.\n\n"
        "<job_description>\n"
        f"{cleaned}\n"
        "</job_description>"
    )


def analyze_job(
    job_description: str,
    *,
    client: LLMProvider | None = None,
    provider: str | None = None,
    model: str | None = None,
    stage_overrides: Mapping[str, StageModelConfig] | None = None,
    cache: StageCache | None = None,
    use_cache: bool = True,
    max_attempts: int = 2,
) -> StageResult[JobAnalysis]:
    """Ejecuta la Etapa 1 (JobAnalyzer) sobre una descripción de puesto."""
    cleaned_job = job_description.strip()
    if not cleaned_job:
        raise StageError("La descripción del puesto está vacía.")

    stage_provider, stage_model = resolve_stage_model(
        JOB_ANALYZER_STAGE,
        default_provider=provider,
        default_model=model,
        overrides=stage_overrides,
    )

    active_client: LLMProvider
    if client is None:
        try:
            provider_name, model_name = resolve_provider(stage_provider, stage_model)
            active_client = create_provider(provider_name)
        except ProviderError as exc:
            raise StageError(str(exc)) from exc
    else:
        active_client = client
        provider_name = stage_provider or getattr(client, "name", None) or "custom"
        model_name = (
            stage_model
            or os.environ.get("CV_MODEL")
            or DEFAULT_MODELS.get(provider_name, "test-model")
        )

    active_cache = cache if use_cache else None
    cache_key = (
        StageCache.make_key(
            JOB_ANALYZER_STAGE,
            JOB_ANALYSIS_SCHEMA_VERSION,
            {"job_description": cleaned_job, "model": model_name},
        )
        if active_cache is not None
        else None
    )

    return run_structured_stage(
        JOB_ANALYZER_STAGE,
        schema=JobAnalysis,
        system_prompt=JOB_ANALYZER_SYSTEM_PROMPT,
        user_prompt=build_job_analyzer_prompt(cleaned_job),
        client=active_client,
        model=model_name,
        tool_name=JOB_ANALYZER_TOOL_NAME,
        tool_description="Envía el análisis estructurado de la descripción del puesto.",
        cache=active_cache,
        cache_key=cache_key,
        max_attempts=max_attempts,
    )
