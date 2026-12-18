"""Adaptador para el feed JSON público de RemoteOK."""

from __future__ import annotations

from datetime import datetime, timezone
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

REMOTEOK_API_URL = "https://remoteok.com/api"


def _format_salary(raw: dict) -> str | None:
    sal_min = raw.get("salary_min")
    sal_max = raw.get("salary_max")
    try:
        min_val = int(sal_min) if sal_min else 0
        max_val = int(sal_max) if sal_max else 0
    except (TypeError, ValueError):
        return None
    if min_val > 0 and max_val > 0:
        return f"USD {min_val:,} - {max_val:,}"
    if min_val > 0:
        return f"USD {min_val:,}+"
    if max_val > 0:
        return f"Hasta USD {max_val:,}"
    return None


def _format_date(raw: dict) -> str | None:
    date_str = str(raw.get("date") or "").strip()
    if date_str:
        return date_str
    epoch = raw.get("epoch")
    if isinstance(epoch, (int, float)):
        try:
            return (
                datetime.fromtimestamp(float(epoch), tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z")
            )
        except (OSError, OverflowError, ValueError):
            return None
    return None


def _extract_company_url(raw: dict) -> str | None:
    for key in ("company_url", "company_website"):
        candidate = sanitize_public_url(raw.get(key))
        if candidate:
            host = (urlparse(candidate).hostname or "").casefold()
            if "remoteok.com" not in host and "remoteok.io" not in host:
                return candidate
    return None


class RemoteOkAdapter(JobSourceAdapter):
    """Consulta empleos remotos públicos desde RemoteOK."""

    source_id = "remoteok"
    name = "RemoteOK"
    description = "Feed público de ofertas remotas tech con etiquetas y salario estimado."
    auth_type = "public"
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Máx. 1 consulta cada 30 s (caché sugerida de 45 min)."
    default_ttl_seconds = 2700
    min_interval_seconds = 30
    attribution_label = "RemoteOK"
    attribution_url = "https://remoteok.com"

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        data = client.get_json(REMOTEOK_API_URL)
        if not isinstance(data, list):
            raise SourceHttpError("RemoteOK devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for idx, raw in enumerate(data):
            if not isinstance(raw, dict):
                continue
            # El elemento 0 suele ser aviso legal/metadatos sin `position` ni `id`.
            if idx == 0 and (not raw.get("position") or not raw.get("id")):
                continue
            title = str(raw.get("position") or "").strip()
            company = str(raw.get("company") or "").strip()
            offer_url = sanitize_public_url(raw.get("url") or raw.get("apply_url"))
            if not title or not company or not offer_url:
                continue

            location = str(raw.get("location") or "Worldwide").strip()
            description = html_to_clean_text(raw.get("description"))
            raw_tags = raw.get("tags")
            tags = (
                [str(t).strip() for t in raw_tags if str(t).strip()]
                if isinstance(raw_tags, list)
                else []
            )
            regions = infer_regions(location, extra="remote")
            modality = infer_modality(location, title, remote_flag=True)
            job_id = str(raw.get("id") or raw.get("slug") or offer_url)

            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=company,
                    company_url=_extract_company_url(raw),
                    location=location or "Worldwide",
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags[:12],
                    published_at=_format_date(raw),
                    description_text=description,
                    description_is_snippet=False,
                    url=offer_url,
                    salary=_format_salary(raw),
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings
