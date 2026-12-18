"""Adaptador para tableros públicos de Greenhouse."""

from __future__ import annotations

import concurrent.futures
from typing import Any

from src.job_sources.base import (
    JobSourceAdapter,
    html_to_clean_text,
    infer_modality,
    infer_regions,
    sanitize_public_url,
)
from src.job_sources.curated_boards import resolve_ats_boards
from src.job_sources.http import HttpClient, SourceHttpError
from src.job_sources.models import CuratedAtsBoard, ExternalJobListing, JobSearchQuery

GREENHOUSE_BOARD_URL = (
    "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
)


class GreenhouseAdapter(JobSourceAdapter):
    """Consulta tableros públicos de Greenhouse (curados y personalizados)."""

    source_id = "greenhouse"
    name = "Greenhouse"
    description = "Tableros ATS públicos de empresas tech con descripciones completas y sitio oficial."
    auth_type = "public"
    supports_company_boards = True
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Caché recomendada de 30 min por conjunto de tableros."
    default_ttl_seconds = 1800
    min_interval_seconds = 0
    attribution_label = "Greenhouse"
    attribution_url = "https://www.greenhouse.com"

    def cache_key_payload(self, query: JobSearchQuery) -> dict[str, Any]:
        boards = resolve_ats_boards("greenhouse", query.ats_boards)
        return {
            "source": self.source_id,
            "boards": [b.slug.casefold() for b in boards],
        }

    def _fetch_board(
        self,
        board: CuratedAtsBoard,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        url = GREENHOUSE_BOARD_URL.format(slug=board.slug)
        payload = client.get_json(url, params={"content": "true"})
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceHttpError(f"Greenhouse ({board.slug}) devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in payload["jobs"]:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(raw.get("absolute_url"))
            title = str(raw.get("title") or "").strip()
            if not offer_url or not title:
                continue

            loc_obj = raw.get("location")
            location = (
                str(loc_obj.get("name") or "").strip()
                if isinstance(loc_obj, dict)
                else str(loc_obj or "").strip()
            ) or board.region_hint

            departments = raw.get("departments")
            tags: list[str] = []
            if isinstance(departments, list):
                for dept in departments:
                    if isinstance(dept, dict) and dept.get("name"):
                        tags.append(str(dept["name"]).strip())

            description = html_to_clean_text(raw.get("content"))
            regions = infer_regions(location, extra=title)
            modality = infer_modality(location, title)
            published_at = str(raw.get("updated_at") or raw.get("first_published") or "").strip() or None
            job_id = str(raw.get("id") or offer_url)

            listings.append(
                ExternalJobListing(
                    id=f"{self.source_id}:{board.slug}:{job_id}",
                    source=self.source_id,
                    source_name=self.name,
                    title=title,
                    company=board.name,
                    company_url=sanitize_public_url(board.company_url),
                    location=location,
                    country="AR" if "argentina" in regions else None,
                    modality=modality,
                    regions=regions,
                    tags=tags[:10],
                    published_at=published_at,
                    description_text=description,
                    description_is_snippet=False,
                    url=offer_url,
                    salary=None,
                    attribution_label=f"{self.attribution_label} ({board.name})",
                    attribution_url=self.attribution_url,
                )
            )
        return listings

    def fetch_listings(
        self,
        query: JobSearchQuery,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        boards = resolve_ats_boards("greenhouse", query.ats_boards)
        if not boards:
            return []

        results: list[ExternalJobListing] = []
        errors: list[Exception] = []
        max_workers = min(8, len(boards))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self._fetch_board, board, client): board
                for board in boards
            }
            for future in concurrent.futures.as_completed(futures):
                try:
                    results.extend(future.result())
                except Exception as exc:
                    errors.append(exc)

        if not results and len(errors) == len(boards):
            raise SourceHttpError(
                f"No se pudo consultar ningún tablero de Greenhouse: {errors[0]}"
            )
        return results
