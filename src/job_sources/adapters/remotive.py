"""Adaptador para la API pública de Remotive."""

from __future__ import annotations

from urllib.parse import urlparse

from src.job_sources.base import (
    JobSourceAdapter,
    html_to_clean_text,
    infer_modality,
    infer_regions,
    sanitize_public_url,
)
from src.job_sources.http import HttpClient, SourceHttpError
from src.job_sources.models import ExternalJobListing, JobSearchQuery

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"


def _extract_company_url(item: dict) -> str | None:
    for key in ("company_url", "company_website", "company_site"):
        candidate = sanitize_public_url(item.get(key))
        if candidate:
            host = (urlparse(candidate).hostname or "").casefold()
            if "remotive.com" not in host:
                return candidate
    return None


class RemotiveAdapter(JobSourceAdapter):
    """Consulta empleos remotos públicos desde Remotive."""

    source_id = "remotive"
    name = "Remotive"
    description = "Ofertas remotas internacionales con descripción completa."
    auth_type = "public"
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Máx. 1 consulta cada 35 s (caché sugerida de 45 min)."
    default_ttl_seconds = 2700
    min_interval_seconds = 35
    attribution_label = "Remotive"
    attribution_url = "https://remotive.com"

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        data = client.get_json(REMOTIVE_API_URL)
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceHttpError("Remotive devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in data["jobs"]:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(raw.get("url"))
            title = str(raw.get("title") or "").strip()
            company = str(raw.get("company_name") or "").strip()
            if not offer_url or not title or not company:
                continue

            location = str(raw.get("candidate_required_location") or "Worldwide").strip()
            description = html_to_clean_text(raw.get("description"))
            raw_tags = raw.get("tags")
            tags = [str(t).strip() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []
            category = str(raw.get("category") or "").strip()
            if category and category not in tags:
                tags.insert(0, category)

            regions = infer_regions(location, extra="remote")
            modality = infer_modality(location, title, remote_flag=True)
            salary = str(raw.get("salary") or "").strip() or None
            published_at = str(raw.get("publication_date") or "").strip() or None
            job_id = str(raw.get("id") or offer_url)

            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=company,
                    company_url=_extract_company_url(raw),
                    location=location or "Remote",
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags[:12],
                    published_at=published_at,
                    description_text=description,
                    description_is_snippet=False,
                    url=offer_url,
                    salary=salary,
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings
