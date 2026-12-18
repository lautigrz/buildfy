"""Adaptador para la API pública de Get on Board (foco LATAM)."""

from __future__ import annotations

import concurrent.futures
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
from src.job_sources.models import ExternalJobListing, JobModality, JobSearchQuery

GETONBOARD_CATEGORIES: tuple[str, ...] = (
    "programming",
    "data-science-analytics",
    "devops-sysadmin",
    "design-ux",
)
GETONBOARD_URL_TEMPLATE = (
    "https://www.getonbrd.com/api/v0/categories/{category}/jobs"
)


def _clean_company_web(raw_url: object) -> str | None:
    candidate = sanitize_public_url(str(raw_url) if raw_url is not None else None)
    if not candidate:
        return None
    host = (urlparse(candidate).hostname or "").casefold()
    if "getonbrd.com" in host:
        return None
    return candidate


def _map_remote_modality(raw_modality: object, remote_flag: object, location: str, title: str) -> JobModality:
    mod = str(raw_modality or "").strip().casefold()
    if mod in {"fully_remote", "remote_local", "remote"}:
        return "remote"
    if mod in {"hybrid", "partially_remote"}:
        return "hybrid"
    if mod in {"no_remote", "onsite"}:
        return "onsite"
    flag = remote_flag if isinstance(remote_flag, bool) else None
    return infer_modality(location, title, remote_flag=flag)


def _format_published(value: object) -> str | None:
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


def _format_salary(attrs: dict) -> str | None:
    min_sal = attrs.get("min_salary")
    max_sal = attrs.get("max_salary")
    if min_sal and max_sal:
        return f"USD {min_sal:,} - {max_sal:,}" if isinstance(min_sal, (int, float)) and isinstance(max_sal, (int, float)) else f"USD {min_sal} - {max_sal}"
    if min_sal:
        return f"USD {min_sal:,}+" if isinstance(min_sal, (int, float)) else f"USD {min_sal}+"
    if max_sal:
        return f"Hasta USD {max_sal:,}" if isinstance(max_sal, (int, float)) else f"Hasta USD {max_sal}"
    return None


def _build_description(attrs: dict) -> str:
    sections: list[str] = []
    pairs = (
        ("Descripción", attrs.get("description")),
        ("Funciones", attrs.get("functions")),
        ("Deseables", attrs.get("desirable")),
        ("Beneficios", attrs.get("benefits")),
    )
    for heading, raw_html in pairs:
        cleaned = html_to_clean_text(raw_html)
        if cleaned:
            sections.append(f"{heading}:\n{cleaned}")
    return "\n\n".join(sections).strip()


class GetOnBoardAdapter(JobSourceAdapter):
    """Consulta empleos tech de LATAM desde la API pública de Get on Board."""

    source_id = "getonboard"
    name = "Get on Board"
    description = "Portal tech líder en Latinoamérica con descripciones completas y sitio oficial de empresa."
    auth_type = "public"
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Caché recomendada de 20 min sobre categorías tech clave."
    default_ttl_seconds = 1200
    min_interval_seconds = 0
    attribution_label = "Get on Board"
    attribution_url = "https://www.getonbrd.com"

    def _fetch_category(
        self,
        category: str,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        url = GETONBOARD_URL_TEMPLATE.format(category=category)
        payload = client.get_json(
            url,
            params={"per_page": 25, "expand": '["company"]'},
        )
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise SourceHttpError(f"Get on Board devolvió un formato inesperado para {category}.")

        included_companies: dict[str, dict] = {}
        raw_included = payload.get("included")
        if isinstance(raw_included, list):
            for inc in raw_included:
                if isinstance(inc, dict) and inc.get("type") == "company" and inc.get("id"):
                    included_companies[str(inc["id"])] = inc

        listings: list[ExternalJobListing] = []
        for item in payload["data"]:
            if not isinstance(item, dict):
                continue
            attrs = item.get("attributes")
            if not isinstance(attrs, dict):
                continue
            links = item.get("links") if isinstance(item.get("links"), dict) else {}
            offer_url = sanitize_public_url(
                links.get("public_url") or attrs.get("public_url")
            )
            title = str(attrs.get("title") or "").strip()
            if not offer_url or not title:
                continue

            company_name = ""
            company_url: str | None = None

            # Resolución de empresa embebida o en `included`.
            company_block = attrs.get("company")
            if isinstance(company_block, dict):
                comp_data = company_block.get("data")
                if isinstance(comp_data, dict):
                    comp_attrs = comp_data.get("attributes")
                    if isinstance(comp_attrs, dict):
                        company_name = str(comp_attrs.get("name") or "").strip()
                        company_url = _clean_company_web(comp_attrs.get("web"))
                    elif comp_data.get("id") and str(comp_data["id"]) in included_companies:
                        inc_attrs = included_companies[str(comp_data["id"])].get("attributes") or {}
                        company_name = str(inc_attrs.get("name") or "").strip()
                        company_url = _clean_company_web(inc_attrs.get("web"))

            if not company_name:
                rels = item.get("relationships") if isinstance(item.get("relationships"), dict) else {}
                comp_rel = rels.get("company") if isinstance(rels.get("company"), dict) else {}
                comp_data = comp_rel.get("data") if isinstance(comp_rel.get("data"), dict) else {}
                comp_id = str(comp_data.get("id") or "")
                if comp_id and comp_id in included_companies:
                    inc_attrs = included_companies[comp_id].get("attributes") or {}
                    company_name = str(inc_attrs.get("name") or "").strip()
                    company_url = _clean_company_web(inc_attrs.get("web"))

            company_name = company_name or "Empresa en Get on Board"

            countries = attrs.get("countries")
            country_list = (
                [str(c).strip() for c in countries if str(c).strip()]
                if isinstance(countries, list)
                else []
            )
            remote_zone = str(attrs.get("remote_zone") or "").strip()
            location_parts = list(country_list)
            if remote_zone and remote_zone not in location_parts:
                location_parts.append(remote_zone)
            location = ", ".join(location_parts) if location_parts else "LATAM"

            modality = _map_remote_modality(
                attrs.get("remote_modality"),
                attrs.get("remote"),
                location,
                title,
            )
            extra = " ".join(
                part
                for part in (
                    "latam",
                    remote_zone,
                    "remote" if modality == "remote" else "",
                )
                if part
            )
            regions = infer_regions(location, extra=extra)
            if "latam" not in regions:
                regions.append("latam")

            tags = [category]
            raw_tags = attrs.get("tags")
            if isinstance(raw_tags, list):
                for tag in raw_tags:
                    cleaned = str(tag).strip()
                    if cleaned and cleaned not in tags:
                        tags.append(cleaned)

            job_id = str(item.get("id") or offer_url)
            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=company_name,
                    company_url=company_url,
                    location=location,
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags[:12],
                    published_at=_format_published(attrs.get("published_at")),
                    description_text=_build_description(attrs),
                    description_is_snippet=False,
                    url=offer_url,
                    salary=_format_salary(attrs),
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            )
        return listings

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        seen_ids: set[str] = set()
        results: list[ExternalJobListing] = []
        errors: list[Exception] = []

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=len(GETONBOARD_CATEGORIES)
        ) as executor:
            futures = {
                executor.submit(self._fetch_category, cat, client): cat
                for cat in GETONBOARD_CATEGORIES
            }
            for future in concurrent.futures.as_completed(futures):
                try:
                    for listing in future.result():
                        if listing.id not in seen_ids:
                            seen_ids.add(listing.id)
                            results.append(listing)
                except Exception as exc:
                    errors.append(exc)

        if not results and len(errors) == len(GETONBOARD_CATEGORIES):
            raise SourceHttpError(
                f"No se pudo consultar Get on Board: {errors[0]}"
            )
        return results
