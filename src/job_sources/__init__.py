"""Paquete extensible de adaptadores para explorar ofertas laborales LATAM y remotas."""

from src.job_sources.base import (
    JobSourceAdapter,
    html_to_clean_text,
    infer_modality,
    infer_regions,
    matches_query,
    sanitize_public_url,
)
from src.job_sources.cache import JobSourceCache
from src.job_sources.curated_boards import (
    CURATED_ATS_BOARDS,
    curated_boards_as_dicts,
    resolve_ats_boards,
)
from src.job_sources.http import HttpClient, SourceHttpError, SourceRateLimitError
from src.job_sources.models import (
    CuratedAtsBoard,
    ExternalJobListing,
    JobModality,
    JobRegionFilter,
    JobSearchQuery,
    JobSearchResponse,
    JobSourceAuthType,
    JobSourceDescriptor,
    SourceFetchStatus,
)
from src.job_sources.registry import (
    JobSourceRegistry,
    build_default_registry,
    list_job_sources,
    search_jobs,
)

__all__ = [
    "CURATED_ATS_BOARDS",
    "CuratedAtsBoard",
    "ExternalJobListing",
    "HttpClient",
    "JobModality",
    "JobRegionFilter",
    "JobSearchQuery",
    "JobSearchResponse",
    "JobSourceAdapter",
    "JobSourceAuthType",
    "JobSourceCache",
    "JobSourceDescriptor",
    "JobSourceRegistry",
    "SourceFetchStatus",
    "SourceHttpError",
    "SourceRateLimitError",
    "build_default_registry",
    "curated_boards_as_dicts",
    "html_to_clean_text",
    "infer_modality",
    "infer_regions",
    "list_job_sources",
    "matches_query",
    "resolve_ats_boards",
    "sanitize_public_url",
    "search_jobs",
]
