"""Tests unitarios offline para el paquete src/job_sources y el subcomando CLI jobs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.job_sources import (
    ExternalJobListing,
    HttpClient,
    JobSearchQuery,
    JobSourceAdapter,
    JobSourceCache,
    JobSourceRegistry,
    SourceHttpError,
    build_default_registry,
    html_to_clean_text,
    infer_modality,
    infer_regions,
    matches_query,
    resolve_ats_boards,
    sanitize_public_url,
)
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
from src.job_sources.http import validate_public_url
from src.main import main as cli_main


class FakeHttpClient(HttpClient):
    """Cliente HTTP en memoria para pruebas offline."""

    def __init__(self, responses: dict[str, Any]) -> None:
        super().__init__()
        self.responses = responses
        self.calls: list[tuple[str, str, dict[str, Any] | None, Any]] = []

    def get_json(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        self.calls.append(("GET", url, headers, params))
        for pattern, response in self.responses.items():
            if pattern in url:
                if isinstance(response, Exception):
                    raise response
                return response
        raise SourceHttpError(f"Sin mock para GET {url}")

    def post_json(
        self,
        url: str,
        payload: Any,
        *,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Any:
        self.calls.append(("POST", url, headers, payload))
        for pattern, response in self.responses.items():
            if pattern in url:
                if isinstance(response, Exception):
                    raise response
                return response
        raise SourceHttpError(f"Sin mock para POST {url}")


def test_url_validation_and_sanitization() -> None:
    assert validate_public_url("https://remotive.com/api/remote-jobs") == "https://remotive.com/api/remote-jobs"
    for bad in (
        "",
        "ftp://example.com/file",
        "http://localhost:8080/api",
        "http://127.0.0.1/api",
        "http://192.168.1.5/api",
        "http://10.0.0.1/api",
    ):
        with pytest.raises(SourceHttpError):
            validate_public_url(bad)

    assert sanitize_public_url("https://acme.com/jobs/1") == "https://acme.com/jobs/1"
    assert sanitize_public_url("http://localhost/foo") is None
    assert sanitize_public_url("javascript:alert(1)") is None


def test_html_to_clean_text_preserves_bullets_and_strips_scripts() -> None:
    raw = (
        "<style>.x{color:red}</style>"
        "<script>alert('xss')</script>"
        "<p>Buscamos <strong>Backend Engineer</strong> &amp; DevOps.</p>"
        "<ul><li>Python 3.11+</li><li>FastAPI &amp; PostgreSQL</li></ul>"
    )
    cleaned = html_to_clean_text(raw)
    assert "alert" not in cleaned
    assert "color:red" not in cleaned
    assert "Buscamos Backend Engineer & DevOps." in cleaned
    assert "- Python 3.11+" in cleaned
    assert "- FastAPI & PostgreSQL" in cleaned

    # HTML doblemente escapado (como Greenhouse)
    escaped = "&lt;p&gt;Hola &lt;b&gt;Mundo&lt;/b&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Item 1&lt;/li&gt;&lt;/ul&gt;"
    assert "Hola Mundo" in html_to_clean_text(escaped)
    assert "- Item 1" in html_to_clean_text(escaped)


def test_region_modality_and_query_matching() -> None:
    assert "argentina" in infer_regions("Buenos Aires, Argentina")
    assert "latam" in infer_regions("Buenos Aires, Argentina")
    assert infer_regions("Montevideo, Uruguay") == ["latam"]
    assert "remote_global" in infer_regions("Worldwide")

    assert infer_modality("Buenos Aires (Híbrido)") == "hybrid"
    assert infer_modality("On-site Madrid") == "onsite"
    assert infer_modality("Remote - LATAM") == "remote"

    ar_onsite = ExternalJobListing(
        id="test:1",
        source="test",
        source_name="Test",
        title="Backend Python Developer",
        company="Acme AR",
        location="Buenos Aires, Argentina",
        modality="onsite",
        regions=["argentina", "latam"],
        tags=["Python", "PostgreSQL"],
        description_text="Desarrollo de APIs en Python y PostgreSQL.",
        url="https://acme.com/jobs/1",
        attribution_label="Test",
        attribution_url="https://acme.com",
    )
    eu_onsite = ar_onsite.model_copy(
        update={
            "id": "test:2",
            "location": "Berlin, Germany",
            "regions": [],
            "modality": "onsite",
        }
    )
    latam_remote = ar_onsite.model_copy(
        update={
            "id": "test:3",
            "location": "LATAM Remote",
            "regions": ["latam", "remote_global"],
            "modality": "remote",
        }
    )

    q_ar = JobSearchQuery(keywords="python postgresql", region="argentina")
    assert matches_query(ar_onsite, q_ar) is True
    assert matches_query(latam_remote, q_ar) is True
    assert matches_query(eu_onsite, q_ar) is False

    q_remote_only = JobSearchQuery(keywords="python", region="argentina", modality="remote")
    assert matches_query(ar_onsite, q_remote_only) is False
    assert matches_query(latam_remote, q_remote_only) is True


def test_remotive_adapter_parsing_and_company_url() -> None:
    client = FakeHttpClient(
        {
            "remotive.com/api/remote-jobs": {
                "jobs": [
                    {
                        "id": 101,
                        "url": "https://remotive.com/remote-jobs/software-dev/senior-python-101",
                        "title": "Senior Python Engineer",
                        "company_name": "CloudCorp",
                        "company_url": "https://remotive.com/company/cloudcorp",
                        "category": "Software Development",
                        "tags": ["python", "django"],
                        "candidate_required_location": "LATAM",
                        "salary": "$70k - $90k",
                        "publication_date": "2026-12-10T10:00:00Z",
                        "description": "<p>Build APIs with Python.</p>",
                    }
                ]
            }
        }
    )
    listings = RemotiveAdapter().fetch_listings(JobSearchQuery(), client)
    assert len(listings) == 1
    job = listings[0]
    assert job.source == "remotive"
    assert job.company == "CloudCorp"
    assert job.company_url is None  # nunca apunta al job board
    assert job.url == "https://remotive.com/remote-jobs/software-dev/senior-python-101"
    assert job.modality == "remote"
    assert "latam" in job.regions
    assert job.description_is_snippet is False


def test_himalayas_adapter_with_optional_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HIMALAYAS_API_KEY", "secret-himalayas-key")
    client = FakeHttpClient(
        {
            "himalayas.app/jobs/api": {
                "jobs": [
                    {
                        "guid": "him-42",
                        "title": "Full Stack TypeScript Engineer",
                        "companyName": "AndesTech",
                        "companyUrl": "https://andestech.io",
                        "applicationLink": "https://himalayas.app/companies/andestech/jobs/42",
                        "locationRestrictions": ["Argentina", "Uruguay"],
                        "timezoneRestrictions": [-3],
                        "categories": ["Engineering"],
                        "minSalary": 60000,
                        "maxSalary": 85000,
                        "currency": "USD",
                        "pubDate": 1765500000,
                        "description": "<p>React + Node.js</p>",
                    }
                ]
            }
        }
    )
    listings = HimalayasAdapter().fetch_listings(JobSearchQuery(), client)
    assert len(listings) == 1
    assert client.calls[0][2] == {"Authorization": "Bearer secret-himalayas-key"}
    job = listings[0]
    assert job.company_url == "https://andestech.io"
    assert "argentina" in job.regions
    assert "USD 60,000 - 85,000" == job.salary
    assert job.published_at is not None


def test_remoteok_adapter_skips_legal_header() -> None:
    client = FakeHttpClient(
        {
            "remoteok.com/api": [
                {"legal": "API Terms of Service", "last_updated": 1765500000},
                {
                    "id": "999",
                    "position": "Staff Backend Engineer",
                    "company": "GlobalDev",
                    "location": "Worldwide",
                    "tags": ["python", "go"],
                    "date": "2026-12-15T12:00:00Z",
                    "description": "<p>Distributed systems</p>",
                    "url": "https://remoteok.com/remote-jobs/999",
                    "salary_min": 90000,
                    "salary_max": 120000,
                },
            ]
        }
    )
    listings = RemoteOkAdapter().fetch_listings(JobSearchQuery(), client)
    assert len(listings) == 1
    assert listings[0].title == "Staff Backend Engineer"
    assert listings[0].salary == "USD 90,000 - 120,000"
    assert "remote_global" in listings[0].regions


def test_getonboard_adapter_resolves_included_company_web() -> None:
    payload = {
        "data": [
            {
                "id": "gob-77",
                "type": "job",
                "attributes": {
                    "title": "Ingeniero Backend Python",
                    "description": "<p>Equipo de pagos</p>",
                    "functions": "<ul><li>Diseñar microservicios</li></ul>",
                    "desirable": "<p>Experiencia con AWS</p>",
                    "benefits": "<p>Vacaciones extendidas</p>",
                    "remote_modality": "fully_remote",
                    "countries": ["Argentina", "Chile"],
                    "published_at": 1765600000,
                    "company": {"data": {"id": "comp-1", "type": "company"}},
                },
                "links": {
                    "public_url": "https://www.getonbrd.com/jobs/programming/gob-77"
                },
            }
        ],
        "included": [
            {
                "id": "comp-1",
                "type": "company",
                "attributes": {
                    "name": "FinTech Sur",
                    "web": "https://fintechsur.com.ar",
                },
            }
        ],
    }
    client = FakeHttpClient({"getonbrd.com/api/v0/categories/": payload})
    listings = GetOnBoardAdapter().fetch_listings(JobSearchQuery(), client)
    assert len(listings) == 1  # deduplicado entre categorías
    job = listings[0]
    assert job.company == "FinTech Sur"
    assert job.company_url == "https://fintechsur.com.ar"
    assert job.url == "https://www.getonbrd.com/jobs/programming/gob-77"
    assert "Funciones:" in job.description_text
    assert "- Diseñar microservicios" in job.description_text
    assert "argentina" in job.regions
    assert job.modality == "remote"


def test_greenhouse_and_lever_adapters_curated_and_custom() -> None:
    boards = resolve_ats_boards("greenhouse", ["greenhouse:custom-co", "greenhouse:bad/slug", "lever:other"])
    assert boards[0].slug == "custom-co"
    assert all(b.slug != "bad/slug" for b in boards)

    gh_client = FakeHttpClient(
        {
            "boards/deel/jobs": {
                "jobs": [
                    {
                        "id": 5001,
                        "title": "Senior Backend Engineer",
                        "absolute_url": "https://boards.greenhouse.io/deel/jobs/5001",
                        "location": {"name": "Remote - Argentina"},
                        "updated_at": "2026-12-16T08:00:00Z",
                        "departments": [{"name": "Engineering"}],
                        "content": "&lt;p&gt;Work with Python &amp; TypeScript.&lt;/p&gt;",
                    }
                ]
            },
            "boards/": SourceHttpError("HTTP 404"),
        }
    )
    gh_jobs = GreenhouseAdapter().fetch_listings(JobSearchQuery(), gh_client)
    assert len(gh_jobs) == 1
    assert gh_jobs[0].company == "Deel"
    assert gh_jobs[0].company_url == "https://www.deel.com"
    assert "Work with Python & TypeScript." in gh_jobs[0].description_text

    lever_client = FakeHttpClient(
        {
            "postings/kavak": [
                {
                    "id": "lev-1",
                    "text": "Data Engineer",
                    "hostedUrl": "https://jobs.lever.co/kavak/lev-1",
                    "workplaceType": "hybrid",
                    "createdAt": 1765700000000,
                    "categories": {
                        "location": "Buenos Aires, Argentina",
                        "team": "Data",
                    },
                    "descriptionPlain": "Construí pipelines de datos.",
                    "lists": [
                        {
                            "text": "Requisitos",
                            "content": "<li>SQL avanzado</li><li>Python</li>",
                        }
                    ],
                }
            ],
            "postings/": SourceHttpError("HTTP 404"),
        }
    )
    lever_jobs = LeverAdapter().fetch_listings(JobSearchQuery(), lever_client)
    assert len(lever_jobs) == 1
    assert lever_jobs[0].company == "Kavak"
    assert lever_jobs[0].company_url == "https://www.kavak.com"
    assert lever_jobs[0].modality == "hybrid"
    assert "Requisitos" in lever_jobs[0].description_text
    assert "- SQL avanzado" in lever_jobs[0].description_text


def test_jooble_and_adzuna_api_key_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOOBLE_API_KEY", raising=False)
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)

    assert JoobleAdapter().is_configured() is False
    assert AdzunaAdapter().is_configured() is False

    monkeypatch.setenv("JOOBLE_API_KEY", "j-key-123")
    monkeypatch.setenv("ADZUNA_APP_ID", "az-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "az-key")
    monkeypatch.setenv("ADZUNA_COUNTRY", "br")

    assert JoobleAdapter().is_configured() is True
    assert AdzunaAdapter().is_configured() is True

    client = FakeHttpClient(
        {
            "ar.jooble.org/api/j-key-123": {
                "jobs": [
                    {
                        "id": "jb-1",
                        "title": "Python Developer",
                        "company": "SoftAR",
                        "location": "Córdoba, Argentina",
                        "snippet": "<b>Python</b> y Django...",
                        "link": "https://ar.jooble.org/desc/jb-1",
                        "updated": "2026-12-14T10:00:00Z",
                    }
                ]
            },
            "api.adzuna.com/v1/api/jobs/br/search/1": {
                "results": [
                    {
                        "id": "az-1",
                        "title": "Backend Engineer",
                        "company": {"display_name": "BrasilTech"},
                        "location": {"display_name": "São Paulo, Brasil"},
                        "description": "APIs REST con Python.",
                        "redirect_url": "https://www.adzuna.com.br/land/ad/az-1",
                        "created": "2026-12-15T10:00:00Z",
                    }
                ]
            },
        }
    )
    jooble_jobs = JoobleAdapter().fetch_listings(JobSearchQuery(keywords="python"), client)
    assert len(jooble_jobs) == 1
    assert jooble_jobs[0].description_is_snippet is True
    assert jooble_jobs[0].company_url is None

    adzuna_jobs = AdzunaAdapter().fetch_listings(JobSearchQuery(keywords="python"), client)
    assert len(adzuna_jobs) == 1
    assert adzuna_jobs[0].description_is_snippet is True
    assert adzuna_jobs[0].country == "BR"


def test_registry_extensibility_cache_cooldown_dedup_and_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current_time = [1000.0]
    cache = JobSourceCache(root=tmp_path / "job_cache", now_fn=lambda: current_time[0])

    fetch_counts = {"public_a": 0, "snippet_b": 0}

    class PublicAdapterA(JobSourceAdapter):
        source_id = "public_a"
        name = "Public A"
        description = "Fuente pública custom"
        auth_type = "public"
        default_ttl_seconds = 600
        min_interval_seconds = 30
        attribution_label = "Public A"
        attribution_url = "https://public-a.example.com"

        def fetch_listings(self, query: JobSearchQuery, client: HttpClient) -> list[ExternalJobListing]:
            fetch_counts["public_a"] += 1
            return [
                ExternalJobListing(
                    id="public_a:1",
                    source=self.source_id,
                    source_name=self.name,
                    title="Senior Python Developer",
                    company="Acme",
                    company_url="https://acme.example.com",
                    location="Buenos Aires, Argentina",
                    modality="remote",
                    regions=["argentina", "latam"],
                    tags=["python"],
                    published_at="2026-12-16T10:00:00Z",
                    description_text="Descripción completa del puesto en Python con FastAPI y Postgres.",
                    description_is_snippet=False,
                    url="https://acme.example.com/jobs/python-1",
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                ),
                ExternalJobListing(
                    id="public_a:2",
                    source=self.source_id,
                    source_name=self.name,
                    title="Platform Engineer",
                    company="GlobalCo",
                    location="Worldwide",
                    modality="remote",
                    regions=["remote_global"],
                    tags=["python"],
                    published_at="2026-12-17T10:00:00Z",
                    description_text="Plataforma global en Python.",
                    description_is_snippet=False,
                    url="https://globalco.example.com/jobs/2",
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                ),
            ]

    class SnippetAdapterB(JobSourceAdapter):
        source_id = "snippet_b"
        name = "Snippet B"
        description = "Fuente custom con extracto"
        auth_type = "public"
        description_quality = "snippet"
        default_ttl_seconds = 600
        attribution_label = "Snippet B"
        attribution_url = "https://snippet-b.example.com"

        def fetch_listings(self, query: JobSearchQuery, client: HttpClient) -> list[ExternalJobListing]:
            fetch_counts["snippet_b"] += 1
            return [
                ExternalJobListing(
                    id="snippet_b:dup",
                    source=self.source_id,
                    source_name=self.name,
                    title="Senior Python Developer",
                    company="Acme",
                    location="Buenos Aires, Argentina",
                    modality="remote",
                    regions=["argentina", "latam"],
                    tags=["python"],
                    published_at="2026-12-16T10:00:00Z",
                    description_text="Extracto corto...",
                    description_is_snippet=True,
                    url="https://snippet-b.example.com/redirect/1",
                    attribution_label=self.attribution_label,
                    attribution_url=self.attribution_url,
                )
            ]

    class FailingAdapter(JobSourceAdapter):
        source_id = "broken"
        name = "Broken"
        description = "Falla siempre"
        auth_type = "public"
        attribution_label = "Broken"
        attribution_url = "https://broken.example.com"

        def fetch_listings(self, query: JobSearchQuery, client: HttpClient) -> list[ExternalJobListing]:
            raise SourceHttpError("Timeout simulado")

    class CustomKeyAdapter(JobSourceAdapter):
        source_id = "custom_key"
        name = "Custom Key"
        description = "Requiere API key propia"
        auth_type = "api_key"
        required_env_vars = ("CUSTOM_PORTAL_KEY",)
        attribution_label = "Custom"
        attribution_url = "https://custom.example.com"

        def fetch_listings(self, query: JobSearchQuery, client: HttpClient) -> list[ExternalJobListing]:
            return []

    monkeypatch.delenv("CUSTOM_PORTAL_KEY", raising=False)

    registry = JobSourceRegistry()
    registry.register(PublicAdapterA())
    registry.register(SnippetAdapterB())
    registry.register(FailingAdapter())
    registry.register(CustomKeyAdapter())

    # Primera búsqueda: fetch real, deduplicación (mantiene full sobre snippet), prioridad AR sobre remote_global, y aislamiento de falla.
    res1 = registry.search(
        JobSearchQuery(
            keywords="python",
            region="argentina",
            sources=["public_a", "snippet_b", "broken", "custom_key"],
        ),
        cache=cache,
        client=FakeHttpClient({}),
    )
    assert res1.ok is True
    assert len(res1.jobs) == 2
    assert res1.jobs[0].company == "Acme"
    assert res1.jobs[0].description_is_snippet is False  # ganó el full sobre el snippet
    assert res1.jobs[1].company == "GlobalCo"
    assert fetch_counts["public_a"] == 1

    status_by_id = {st.source: st for st in res1.statuses}
    assert status_by_id["public_a"].ok is True
    assert status_by_id["public_a"].cached is False
    assert status_by_id["broken"].ok is False
    assert "Timeout simulado" in (status_by_id["broken"].error or "")
    assert status_by_id["custom_key"].ok is False
    assert "CUSTOM_PORTAL_KEY" in (status_by_id["custom_key"].error or "")

    # Segunda búsqueda dentro del TTL: usa caché sin volver a llamar a fetch_listings.
    current_time[0] += 10.0
    res2 = registry.search(
        JobSearchQuery(keywords="python", region="argentina", sources=["public_a"]),
        cache=cache,
        client=FakeHttpClient({}),
    )
    assert fetch_counts["public_a"] == 1
    assert res2.statuses[0].cached is True

    # force_refresh dentro del cooldown (30s): bloqueado por enfriamiento, devuelve caché con warning.
    res3 = registry.search(
        JobSearchQuery(
            keywords="python",
            region="argentina",
            sources=["public_a"],
            force_refresh=True,
        ),
        cache=cache,
        client=FakeHttpClient({}),
    )
    assert fetch_counts["public_a"] == 1
    assert res3.statuses[0].cached is True
    assert res3.statuses[0].warning is not None

    # Pasado el cooldown: force_refresh consulta nuevamente.
    current_time[0] += 40.0
    res4 = registry.search(
        JobSearchQuery(
            keywords="python",
            region="argentina",
            sources=["public_a"],
            force_refresh=True,
        ),
        cache=cache,
        client=FakeHttpClient({}),
    )
    assert fetch_counts["public_a"] == 2
    assert res4.statuses[0].cached is False


def test_cli_jobs_list_sources_and_search(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli_main(["jobs", "--list-sources", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    ids = {item["id"] for item in payload["sources"]}
    assert ids == {
        "getonboard",
        "remotive",
        "himalayas",
        "remoteok",
        "greenhouse",
        "lever",
        "jooble",
        "adzuna",
    }
    assert len(payload["curated_boards"]) >= 10

    from src import job_sources
    from src.job_sources.models import JobSearchResponse, SourceFetchStatus

    captured_queries: list[JobSearchQuery] = []

    def fake_search_jobs(query: JobSearchQuery, **kwargs: Any) -> JobSearchResponse:
        captured_queries.append(query)
        return JobSearchResponse(
            ok=True,
            jobs=[],
            total=0,
            statuses=[
                SourceFetchStatus(
                    source="remotive",
                    source_name="Remotive",
                    ok=True,
                    count=0,
                )
            ],
        )

    monkeypatch.setattr(job_sources, "search_jobs", fake_search_jobs)

    code2 = cli_main(
        [
            "jobs",
            "--query",
            "python",
            "--region",
            "latam",
            "--modality",
            "remote",
            "--sources",
            "remotive,getonboard",
            "--ats-board",
            "greenhouse:vercel",
            "--limit",
            "15",
            "--force-refresh",
            "--json",
        ]
    )
    assert code2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["ok"] is True
    assert len(captured_queries) == 1
    q = captured_queries[0]
    assert q.keywords == "python"
    assert q.region == "latam"
    assert q.modality == "remote"
    assert q.sources == ["remotive", "getonboard"]
    assert q.ats_boards == ["greenhouse:vercel"]
    assert q.limit == 15
    assert q.force_refresh is True


def test_default_registry_has_all_eight_sources() -> None:
    registry = build_default_registry(load_env=False)
    descriptors = registry.list_descriptors()
    assert len(descriptors) == 8
