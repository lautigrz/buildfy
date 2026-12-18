"""Adaptador para la API de Adzuna (requiere ADZUNA_APP_ID y ADZUNA_APP_KEY)."""

from __future__ import annotations

import os
from typing import Any

from src.job_sources.base import (
    JobSourceAdapter,
    html_to_clean_text,
    infer_modality,
    infer_regions,
    sanitize_public_url,
)
from src.job_sources.http import HttpClient, SourceHttpError
from src.job_sources.models import ExternalJobListing, JobSearchQuery

ADZUNA_API_URL_TEMPLATE = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"


def _adzuna_country() -> str:
    raw = os.environ.get("ADZUNA_COUNTRY", "").strip().lower()
    return raw if raw.isalpha() and len(raw) == 2 else "br"


def _format_salary(raw: dict) -> str | None:
    sal_min = raw.get("salary_min")
    sal_max = raw.get("salary_max")
    try:
        min_v = int(float(sal_min)) if sal_min is not None else 0
        max_v = int(float(sal_max)) if sal_max is not None else 0
    except (TypeError, ValueError):
        return None
    if min_v > 0 and max_v > 0:
        return f"{min_v:,} - {max_v:,}"
    if min_v > 0:
        return f"{min_v:,}+"
    if max_v > 0:
        return f"Hasta {max_v:,}"
    return None


class AdzunaAdapter(JobSourceAdapter):
    """Consulta ofertas desde Adzuna (requiere ADZUNA_APP_ID y ADZUNA_APP_KEY)."""

    source_id = "adzuna"
    name = "Adzuna"
    description = "Agregador internacional con cobertura regional configurable (devuelve extractos; requiere API key)."
    auth_type = "api_key"
    required_env_vars = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY")
    optional_env_vars = ("ADZUNA_COUNTRY",)
    default_enabled = True
    description_quality = "snippet"
    rate_limit_note = "Caché de 15 min por búsqueda; país configurable vía ADZUNA_COUNTRY (default: br)."
    default_ttl_seconds = 900
    min_interval_seconds = 0
    attribution_label = "Adzuna"
    attribution_url = "https://www.adzuna.com"

    def cache_key_payload(self, query: JobSearchQuery) -> dict[str, Any]:
        return {
            "source": self.source_id,
            "keywords": (query.keywords or "").strip().casefold(),
            "country": _adzuna_country(),
        }

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
        app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
        if not app_id or not app_key:
            raise SourceHttpError(
                "Faltan las variables de entorno ADZUNA_APP_ID y/o ADZUNA_APP_KEY."
            )

        country = _adzuna_country()
        params: dict[str, Any] = {
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 30,
        }
        if (query.keywords or "").strip():
            params["what"] = query.keywords.strip()

        data = client.get_json(
            ADZUNA_API_URL_TEMPLATE.format(country=country),
            params=params,
        )
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise SourceHttpError("Adzuna devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in data["results"]:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(raw.get("redirect_url"))
            title = str(raw.get("title") or "").strip()
            comp_obj = raw.get("company")
            company = (
                str(comp_obj.get("display_name") or "").strip()
                if isinstance(comp_obj, dict)
                else str(comp_obj or "").strip()
            ) or "Empresa en Adzuna"
            if not offer_url or not title:
                continue

            loc_obj = raw.get("location")
            location = (
                str(loc_obj.get("display_name") or "").strip()
                if isinstance(loc_obj, dict)
                else str(loc_obj or "").strip()
            ) or country.upper()

            extra = "latam" if country in {"br", "mx", "ar", "cl", "co", "pe"} else ""
            regions = infer_regions(location, extra=extra)
            modality = infer_modality(location, title)
            description = html_to_clean_text(raw.get("description"))

            cat_obj = raw.get("category")
            tags: list[str] = []
            if isinstance(cat_obj, dict) and cat_obj.get("label"):
                tags.append(str(cat_obj["label"]).strip())

            job_id = str(raw.get("id") or offer_url)

            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=company,
                    company_url=None,
                    location=location,
                    country=country.upper(),
                    modality=modality,
                    regions=regions,
                    tags=tags,
                    published_at=str(raw.get("created") or "").strip() or None,
                    description_text=description,
                    description_is_snippet=True,
                    url=offer_url,
                    salary=_format_salary(raw),
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings
