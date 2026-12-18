"""Modelos Pydantic para el explorador de ofertas laborales externas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

JobModality = Literal["remote", "hybrid", "onsite", "unknown"]
JobRegionFilter = Literal["argentina", "latam", "remote_global", "all"]
JobSourceAuthType = Literal["public", "optional_api_key", "api_key"]


class CuratedAtsBoard(BaseModel):
    """Tablero ATS público (Greenhouse o Lever) curado para búsquedas en LATAM/remoto."""

    platform: Literal["greenhouse", "lever"]
    slug: str
    name: str
    company_url: str | None = None
    region_hint: str = "LATAM / Remoto"


class JobSourceDescriptor(BaseModel):
    """Metadatos públicos de una fuente de empleos registrada."""

    id: str
    name: str
    description: str
    auth_type: JobSourceAuthType
    configured: bool
    required_env_vars: list[str] = Field(default_factory=list)
    optional_env_vars: list[str] = Field(default_factory=list)
    supports_company_boards: bool = False
    default_enabled: bool = True
    description_quality: Literal["full", "snippet"] = "full"
    rate_limit_note: str = ""
    default_ttl_seconds: int = 1800
    attribution_label: str = ""
    attribution_url: str = ""


class JobSearchQuery(BaseModel):
    """Parámetros de búsqueda unificados para todas las fuentes."""

    keywords: str = ""
    region: JobRegionFilter = "argentina"
    modality: Literal["all", "remote", "hybrid", "onsite"] = "all"
    sources: list[str] | None = None
    ats_boards: list[str] = Field(default_factory=list)
    limit: int = Field(default=40, ge=1, le=200)
    force_refresh: bool = False


class ExternalJobListing(BaseModel):
    """Oferta laboral normalizada proveniente de una API externa."""

    id: str
    source: str
    source_name: str
    title: str
    company: str
    company_url: str | None = None
    location: str
    country: str | None = None
    modality: JobModality = "unknown"
    regions: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    published_at: str | None = None
    description_text: str
    description_is_snippet: bool = False
    url: str
    salary: str | None = None
    attribution_label: str
    attribution_url: str


class SourceFetchStatus(BaseModel):
    """Estado de consulta de una fuente individual dentro de una búsqueda."""

    source: str
    source_name: str
    ok: bool
    cached: bool = False
    count: int = 0
    error: str | None = None
    warning: str | None = None
    fetched_at: str | None = None
    ttl_seconds: int = 0


class JobSearchResponse(BaseModel):
    """Respuesta consolidada del explorador de ofertas."""

    ok: bool = True
    jobs: list[ExternalJobListing] = Field(default_factory=list)
    total: int = 0
    statuses: list[SourceFetchStatus] = Field(default_factory=list)
