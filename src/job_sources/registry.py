"""Registro extensible de fuentes de empleo, búsqueda en paralelo y deduplicación."""

from __future__ import annotations

import concurrent.futures
import os
from pathlib import Path
from urllib.parse import urlparse, urlunparse

from src.env import load_dotenv_if_present
from src.job_sources.adapters import (
    AdzunaAdapter,
    GetOnBoardAdapter,
    GreenhouseAdapter,
    HimalayasAdapter,
    JoobleAdapter,
    LeverAdapter,
    RemoteOkAdapter,
    RemotiveAdapter,
)
from src.job_sources.base import JobSourceAdapter, matches_query
from src.job_sources.cache import JobSourceCache
from src.job_sources.http import HttpClient, SourceHttpError, SourceRateLimitError
from src.job_sources.models import (
    ExternalJobListing,
    JobSearchQuery,
    JobSearchResponse,
    JobSourceDescriptor,
    SourceFetchStatus,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _normalize_url_key(url: str) -> str:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").casefold()
    path = parsed.path.rstrip("/")
    return urlunparse((parsed.scheme.casefold(), host, path, "", "", ""))


def _company_title_key(listing: ExternalJobListing) -> tuple[str, str]:
    return (
        listing.company.strip().casefold(),
        listing.title.strip().casefold(),
    )


def _is_better_listing(
    candidate: ExternalJobListing,
    existing: ExternalJobListing,
) -> bool:
    if existing.description_is_snippet and not candidate.description_is_snippet:
        return True
    if not existing.description_is_snippet and candidate.description_is_snippet:
        return False
    if len(candidate.description_text) != len(existing.description_text):
        return len(candidate.description_text) > len(existing.description_text)
    if candidate.company_url and not existing.company_url:
        return True
    return False


def _deduplicate_listings(
    listings: list[ExternalJobListing],
) -> list[ExternalJobListing]:
    deduped: list[ExternalJobListing] = []
    by_url: dict[str, int] = {}
    by_company_title: dict[tuple[str, str], int] = {}

    for item in listings:
        url_key = _normalize_url_key(item.url)
        ct_key = _company_title_key(item)

        existing_idx = by_url.get(url_key)
        if existing_idx is None:
            existing_idx = by_company_title.get(ct_key)

        if existing_idx is None:
            idx = len(deduped)
            deduped.append(item)
            by_url[url_key] = idx
            by_company_title[ct_key] = idx
        elif _is_better_listing(item, deduped[existing_idx]):
            deduped[existing_idx] = item
            by_url[url_key] = existing_idx
            by_company_title[ct_key] = existing_idx

    return deduped


def _region_rank(listing: ExternalJobListing) -> int:
    regions = set(listing.regions)
    if "argentina" in regions:
        return 0
    if "latam" in regions:
        return 1
    if "remote_global" in regions or listing.modality == "remote":
        return 2
    return 3


def _sort_listings(listings: list[ExternalJobListing]) -> list[ExternalJobListing]:
    # Orden estable en dos pasos: primero por fecha descendente, luego por prioridad regional y calidad.
    by_date = sorted(
        listings,
        key=lambda item: item.published_at or "",
        reverse=True,
    )
    return sorted(
        by_date,
        key=lambda item: (
            _region_rank(item),
            1 if item.description_is_snippet else 0,
        ),
    )


class JobSourceRegistry:
    """Administra adaptadores de ofertas y ejecuta búsquedas en paralelo con caché."""

    def __init__(self) -> None:
        self._adapters: dict[str, JobSourceAdapter] = {}

    def register(self, adapter: JobSourceAdapter) -> None:
        source_id = adapter.source_id.strip().casefold()
        if not source_id:
            raise ValueError("El adaptador debe definir un source_id no vacío.")
        self._adapters[source_id] = adapter

    def get(self, source_id: str) -> JobSourceAdapter | None:
        return self._adapters.get((source_id or "").strip().casefold())

    def list_descriptors(self) -> list[JobSourceDescriptor]:
        return [adapter.descriptor() for adapter in self._adapters.values()]

    def _fetch_one(
        self,
        adapter: JobSourceAdapter,
        query: JobSearchQuery,
        cache: JobSourceCache,
        client: HttpClient,
    ) -> tuple[list[ExternalJobListing], SourceFetchStatus]:
        cache_key = cache.make_key(adapter.cache_key_payload(query))

        if not query.force_refresh:
            cached = cache.get(adapter.source_id, cache_key, allow_expired=False)
            if cached is not None:
                matched = [
                    item for item in cached.listings if matches_query(item, query)
                ]
                return matched, SourceFetchStatus(
                    source=adapter.source_id,
                    source_name=adapter.name,
                    ok=True,
                    cached=True,
                    count=len(matched),
                    fetched_at=cached.fetched_at,
                    ttl_seconds=cached.ttl_seconds,
                )

        cooldown = cache.cooldown_remaining(
            adapter.source_id, adapter.min_interval_seconds
        )
        if cooldown > 0:
            wait_sec = int(cooldown) + 1
            stale = cache.get(adapter.source_id, cache_key, allow_expired=True)
            if stale is not None:
                matched = [
                    item for item in stale.listings if matches_query(item, query)
                ]
                return matched, SourceFetchStatus(
                    source=adapter.source_id,
                    source_name=adapter.name,
                    ok=True,
                    cached=True,
                    count=len(matched),
                    warning=(
                        f"Límite de frecuencia activo ({wait_sec}s restantes); "
                        "se muestran resultados en caché."
                    ),
                    fetched_at=stale.fetched_at,
                    ttl_seconds=stale.ttl_seconds,
                )
            return [], SourceFetchStatus(
                source=adapter.source_id,
                source_name=adapter.name,
                ok=False,
                cached=False,
                count=0,
                error=(
                    f"Límite de frecuencia activo para {adapter.name}; "
                    f"reintentá en {wait_sec}s."
                ),
                ttl_seconds=adapter.default_ttl_seconds,
            )

        try:
            raw_listings = adapter.fetch_listings(query, client)
        except SourceRateLimitError as exc:
            stale = cache.get(adapter.source_id, cache_key, allow_expired=True)
            if stale is not None:
                matched = [
                    item for item in stale.listings if matches_query(item, query)
                ]
                return matched, SourceFetchStatus(
                    source=adapter.source_id,
                    source_name=adapter.name,
                    ok=True,
                    cached=True,
                    count=len(matched),
                    warning=f"{exc} Se muestran resultados en caché.",
                    fetched_at=stale.fetched_at,
                    ttl_seconds=stale.ttl_seconds,
                )
            return [], SourceFetchStatus(
                source=adapter.source_id,
                source_name=adapter.name,
                ok=False,
                cached=False,
                count=0,
                error=str(exc),
                ttl_seconds=adapter.default_ttl_seconds,
            )
        except (SourceHttpError, ValueError, RuntimeError) as exc:
            return [], SourceFetchStatus(
                source=adapter.source_id,
                source_name=adapter.name,
                ok=False,
                cached=False,
                count=0,
                error=str(exc),
                ttl_seconds=adapter.default_ttl_seconds,
            )

        fetched_at = cache.set(
            adapter.source_id,
            cache_key,
            raw_listings,
            adapter.default_ttl_seconds,
        )
        matched = [item for item in raw_listings if matches_query(item, query)]
        return matched, SourceFetchStatus(
            source=adapter.source_id,
            source_name=adapter.name,
            ok=True,
            cached=False,
            count=len(matched),
            fetched_at=fetched_at,
            ttl_seconds=adapter.default_ttl_seconds,
        )

    def search(
        self,
        query: JobSearchQuery,
        *,
        cache: JobSourceCache | None = None,
        client: HttpClient | None = None,
    ) -> JobSearchResponse:
        active_cache = cache or JobSourceCache()
        active_client = client or HttpClient()

        statuses: list[SourceFetchStatus] = []
        selected_adapters: list[JobSourceAdapter] = []

        if query.sources is None:
            for adapter in self._adapters.values():
                if adapter.default_enabled and adapter.is_configured():
                    selected_adapters.append(adapter)
        else:
            seen_req: set[str] = set()
            for raw_id in query.sources:
                sid = str(raw_id or "").strip().casefold()
                if not sid or sid in seen_req:
                    continue
                seen_req.add(sid)
                adapter = self.get(sid)
                if adapter is None:
                    statuses.append(
                        SourceFetchStatus(
                            source=sid,
                            source_name=sid,
                            ok=False,
                            error=f"Fuente desconocida: {sid}",
                        )
                    )
                    continue
                if not adapter.is_configured():
                    missing = ", ".join(adapter.missing_env_vars())
                    statuses.append(
                        SourceFetchStatus(
                            source=adapter.source_id,
                            source_name=adapter.name,
                            ok=False,
                            error=f"Faltan variables de entorno: {missing}",
                            ttl_seconds=adapter.default_ttl_seconds,
                        )
                    )
                    continue
                selected_adapters.append(adapter)

        collected: list[ExternalJobListing] = []
        if selected_adapters:
            max_workers = min(8, len(selected_adapters))
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=max_workers
            ) as executor:
                future_map = {
                    executor.submit(
                        self._fetch_one,
                        adapter,
                        query,
                        active_cache,
                        active_client,
                    ): adapter
                    for adapter in selected_adapters
                }
                for future in concurrent.futures.as_completed(future_map):
                    adapter = future_map[future]
                    try:
                        listings, status = future.result()
                    except Exception as exc:
                        statuses.append(
                            SourceFetchStatus(
                                source=adapter.source_id,
                                source_name=adapter.name,
                                ok=False,
                                error=str(exc),
                                ttl_seconds=adapter.default_ttl_seconds,
                            )
                        )
                    else:
                        collected.extend(listings)
                        statuses.append(status)

        order_index = {
            sid: idx for idx, sid in enumerate(self._adapters.keys())
        }
        statuses.sort(key=lambda st: (order_index.get(st.source, 999), st.source))

        deduped = _deduplicate_listings(collected)
        ranked = _sort_listings(deduped)
        limited = ranked[: query.limit]

        return JobSearchResponse(
            ok=True,
            jobs=limited,
            total=len(ranked),
            statuses=statuses,
        )


def build_default_registry(*, load_env: bool = True) -> JobSourceRegistry:
    """Construye el registro con las 8 fuentes integradas."""
    if load_env and not os.environ.get("PYTEST_CURRENT_TEST"):
        load_dotenv_if_present(PROJECT_ROOT / ".env")

    registry = JobSourceRegistry()
    for adapter in (
        GetOnBoardAdapter(),
        RemotiveAdapter(),
        HimalayasAdapter(),
        RemoteOkAdapter(),
        GreenhouseAdapter(),
        LeverAdapter(),
        JoobleAdapter(),
        AdzunaAdapter(),
    ):
        registry.register(adapter)
    return registry


def list_job_sources() -> list[JobSourceDescriptor]:
    """Lista todas las fuentes registradas con su estado de configuración."""
    return build_default_registry().list_descriptors()


def search_jobs(
    query: JobSearchQuery,
    *,
    cache: JobSourceCache | None = None,
    client: HttpClient | None = None,
) -> JobSearchResponse:
    """Ejecuta una búsqueda consolidada sobre el registro por defecto."""
    return build_default_registry().search(query, cache=cache, client=client)
