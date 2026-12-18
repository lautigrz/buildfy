"""Adaptador para la API pública de Himalayas."""

from __future__ import annotations

import os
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

HIMALAYAS_API_URL = "https://himalayas.app/jobs/api"


def _format_pub_date(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return (
                datetime.fromtimestamp(float(value), tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z")
            )
        except (OSError, OverflowError, ValueError):
            return None
    text = str(value).strip()
    return text or None


def _format_salary(raw: dict) -> str | None:
    min_sal = raw.get("minSalary")
    max_sal = raw.get("maxSalary")
    currency = str(raw.get("currency") or "USD").strip()
    if min_sal and max_sal:
        return f"{currency} {min_sal:,} - {max_sal:,}" if isinstance(min_sal, (int, float)) and isinstance(max_sal, (int, float)) else f"{currency} {min_sal} - {max_sal}"
    if min_sal:
        return f"{currency} {min_sal:,}+" if isinstance(min_sal, (int, float)) else f"{currency} {min_sal}+"
    if max_sal:
        return f"Hasta {currency} {max_sal:,}" if isinstance(max_sal, (int, float)) else f"Hasta {currency} {max_sal}"
    return None


def _extract_company_url(raw: dict) -> str | None:
    for key in ("companyUrl", "companyWebsite", "company_url"):
        candidate = sanitize_public_url(raw.get(key))
        if candidate:
            host = (urlparse(candidate).hostname or "").casefold()
            if "himalayas.app" not in host:
                return candidate
    return None


class HimalayasAdapter(JobSourceAdapter):
    """Consulta empleos remotos desde Himalayas con API key opcional."""

    source_id = "himalayas"
    name = "Himalayas"
    description = "Ofertas remotas con restricciones de ubicación, zona horaria y descripción completa."
    auth_type = "optional_api_key"
    optional_env_vars = ("HIMALAYAS_API_KEY",)
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Caché recomendada de 20 min; soporta HIMALAYAS_API_KEY opcional."
    default_ttl_seconds = 1200
    min_interval_seconds = 0
    attribution_label = "Himalayas"
    attribution_url = "https://himalayas.app"

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        headers: dict[str, str] = {}
        api_key = os.environ.get("HIMALAYAS_API_KEY", "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        data = client.get_json(
            HIMALAYAS_API_URL,
            headers=headers or None,
            params={"limit": 50},
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceHttpError("Himalayas devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in data["jobs"]:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(
                raw.get("applicationLink") or raw.get("guid") or raw.get("url")
            )
            title = str(raw.get("title") or "").strip()
            company = str(raw.get("companyName") or raw.get("companySlug") or "").strip()
            if not offer_url or not title or not company:
                continue

            loc_restrictions = raw.get("locationRestrictions")
            tz_restrictions = raw.get("timezoneRestrictions")
            loc_parts: list[str] = []
            if isinstance(loc_restrictions, list):
                loc_parts.extend(str(item).strip() for item in loc_restrictions if str(item).strip())
            if isinstance(tz_restrictions, list):
                for tz in tz_restrictions:
                    if isinstance(tz, (int, float)):
                        sign = "+" if tz >= 0 else ""
                        loc_parts.append(f"UTC{sign}{int(tz)}")
                    elif str(tz).strip():
                        loc_parts.append(str(tz).strip())

            location = ", ".join(loc_parts) if loc_parts else "Worldwide (Remote)"
            extra_region = "worldwide remote" if not loc_restrictions else " ".join(loc_parts)
            regions = infer_regions(location, extra=extra_region)
            if not loc_restrictions and "remote_global" not in regions:
                regions.append("remote_global")

            modality = infer_modality(location, title, remote_flag=True)
            description = html_to_clean_text(raw.get("description") or raw.get("excerpt"))

            tags: list[str] = []
            for key in ("categories", "parentCategories", "tags", "seniority"):
                vals = raw.get(key)
                if isinstance(vals, list):
                    for v in vals:
                        cleaned = str(v).strip()
                        if cleaned and cleaned not in tags:
                            tags.append(cleaned)

            job_id = str(raw.get("guid") or raw.get("id") or offer_url)

            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=company,
                    company_url=_extract_company_url(raw),
                    location=location,
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags[:12],
                    published_at=_format_pub_date(raw.get("pubDate")),
                    description_text=description,
                    description_is_snippet=False,
                    url=offer_url,
                    salary=_format_salary(raw),
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings
