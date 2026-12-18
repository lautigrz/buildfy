"""Adaptador para tableros públicos de Lever."""

from __future__ import annotations

import concurrent.futures
from datetime import datetime, timezone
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
from src.job_sources.models import (
    CuratedAtsBoard,
    ExternalJobListing,
    JobModality,
    JobSearchQuery,
)

LEVER_POSTINGS_URL = "https://api.lever.co/v0/postings/{slug}"


def _format_lever_date(value: object) -> str | None:
    if isinstance(value, (int, float)) and value > 0:
        # Lever entrega milisegundos desde epoch.
        seconds = float(value) / 1000.0 if value > 10_000_000_000 else float(value)
        try:
            return (
                datetime.fromtimestamp(seconds, tz=timezone.utc)
                .replace(microsecond=0)
                .isoformat()
                .replace("+00:00", "Z")
            )
        except (OSError, OverflowError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _build_lever_description(raw: dict) -> str:
    parts: list[str] = []
    intro = str(raw.get("descriptionPlain") or "").strip()
    if not intro:
        intro = html_to_clean_text(raw.get("description"))
    if intro:
        parts.append(intro)

    lists = raw.get("lists")
    if isinstance(lists, list):
        for section in lists:
            if not isinstance(section, dict):
                continue
            heading = str(section.get("text") or "").strip()
            body = html_to_clean_text(section.get("content"))
            if heading and body:
                parts.append(f"{heading}\n{body}")
            elif body:
                parts.append(body)

    additional = str(raw.get("additionalPlain") or "").strip()
    if not additional:
        additional = html_to_clean_text(raw.get("additional"))
    if additional:
        parts.append(additional)

    return "\n\n".join(parts).strip()


def _map_workplace_type(raw_type: object, location: str, title: str) -> JobModality:
    wt = str(raw_type or "").strip().casefold()
    if wt == "remote":
        return "remote"
    if wt == "hybrid":
        return "hybrid"
    if wt in {"onsite", "on-site"}:
        return "onsite"
    return infer_modality(location, title)


class LeverAdapter(JobSourceAdapter):
    """Consulta tableros públicos de Lever (curados y personalizados)."""

    source_id = "lever"
    name = "Lever"
    description = "Tableros ATS públicos de empresas en Lever con requisitos detallados y sitio oficial."
    auth_type = "public"
    supports_company_boards = True
    default_enabled = True
    description_quality = "full"
    rate_limit_note = "Caché recomendada de 30 min por conjunto de tableros."
    default_ttl_seconds = 1800
    min_interval_seconds = 0
    attribution_label = "Lever"
    attribution_url = "https://www.lever.co"

    def cache_key_payload(self, query: JobSearchQuery) -> dict[str, Any]:
        boards = resolve_ats_boards("lever", query.ats_boards)
        return {
            "source": self.source_id,
            "boards": [b.slug.casefold() for b in boards],
        }

    def _fetch_board(
        self,
        board: CuratedAtsBoard,
        client: HttpClient,
    ) -> list[ExternalJobListing]:
        url = LEVER_POSTINGS_URL.format(slug=board.slug)
        payload = client.get_json(url, params={"mode": "json"})
        if not isinstance(payload, list):
            raise SourceHttpError(f"Lever ({board.slug}) devolvió un formato inesperado.")

        listings: list[ExternalJobListing] = []
        for raw in payload:
            if not isinstance(raw, dict):
                continue
            offer_url = sanitize_public_url(raw.get("hostedUrl") or raw.get("applyUrl"))
            title = str(raw.get("text") or "").strip()
            if not offer_url or not title:
                continue

            categories = raw.get("categories") if isinstance(raw.get("categories"), dict) else {}
            location = str(categories.get("location") or "").strip() or board.region_hint
            all_locations = categories.get("allLocations")
            extra_loc = (
                " ".join(str(loc) for loc in all_locations if str(loc).strip())
                if isinstance(all_locations, list)
                else ""
            )

            tags: list[str] = []
            for key in ("team", "department", "commitment"):
                val = str(categories.get(key) or "").strip()
                if val and val not in tags:
                    tags.append(val)

            modality = _map_workplace_type(raw.get("workplaceType"), location, title)
            regions = infer_regions(
                location,
                extra=f"{extra_loc} {title} {'remote' if modality == 'remote' else ''}",
            )
            description = _build_lever_description(raw)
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
                    published_at=_format_lever_date(raw.get("createdAt")),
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
        boards = resolve_ats_boards("lever", query.ats_boards)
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
                f"No se pudo consultar ningún tablero de Lever: {errors[0]}"
            )
        return results
