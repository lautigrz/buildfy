"""Adaptador para la API de Jooble Argentina (requiere JOOBLE_API_KEY)."""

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

JOOBLE_API_URL_TEMPLATE = "https://ar.jooble.org/api/{api_key}"


class JoobleAdapter(JobSourceAdapter):
    """Consulta ofertas en Argentina/LATAM mediante Jooble (requiere API key)."""

    source_id = "jooble"
    name = "Jooble Argentina"
    description = "Agregador con cobertura en Argentina (devuelve extractos; requiere JOOBLE_API_KEY)."
    auth_type = "api_key"
    required_env_vars = ("JOOBLE_API_KEY",)
    default_enabled = True
    description_quality = "snippet"
    rate_limit_note = "Caché de 15 min por búsqueda; requiere JOOBLE_API_KEY."
    default_ttl_seconds = 900
    min_interval_seconds = 0
    attribution_label = "Jooble"
    attribution_url = "https://ar.jooble.org"

    def cache_key_payload(self, query: JobSearchQuery) -> dict[str, Any]:
        return {
            "source": self.source_id,
            "keywords": (query.keywords or "").strip().casefold(),
            "region": query.region,
        }

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        api_key = os.environ.get("JOOBLE_API_KEY", "").strip()
        if not api_key:
            raise SourceHttpError("Falta la variable de entorno JOOBLE_API_KEY.")

        location_hint = "Argentina" if query.region in {"argentina", "latam"} else ""
        payload = {
            "keywords": (query.keywords or "").strip() or "developer",
            "location": location_hint,
        }
        data = client.post_json(
            JOOBLE_API_URL_TEMPLATE.format(api_key=api_key),
            payload,
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceHttpError("Jooble devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in data["jobs"]:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(raw.get("link"))
            title = str(raw.get("title") or "").strip()
            company = str(raw.get("company") or "Empresa en Jooble").strip()
            if not offer_url or not title:
                continue

            location = str(raw.get("location") or "Argentina").strip()
            snippet = html_to_clean_text(raw.get("snippet"))
            regions = infer_regions(location, extra="argentina")
            if "argentina" not in regions and query.region == "argentina":
                regions.insert(0, "argentina")
                if "latam" not in regions:
                    regions.append("latam")
            modality = infer_modality(location, title)
            salary = str(raw.get("salary") or "").strip() or None
            published_at = str(raw.get("updated") or "").strip() or None
            job_type = str(raw.get("type") or "").strip()
            tags = [job_type] if job_type else []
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
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags,
                    published_at=published_at,
                    description_text=snippet,
                    description_is_snippet=True,
                    url=offer_url,
                    salary=salary,
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings
