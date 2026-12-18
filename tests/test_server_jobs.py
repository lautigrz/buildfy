"""Tests HTTP offline para los endpoints /api/jobs/sources y /api/jobs/search."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest

from src import server
from src.job_sources.models import (
    ExternalJobListing,
    JobSearchQuery,
    JobSearchResponse,
    SourceFetchStatus,
)


def _invoke_handler(
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = path
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    handler.headers = {"Content-Length": str(len(raw_body))}
    handler.rfile = io.BytesIO(raw_body)
    handler.wfile = io.BytesIO()

    status_holder: list[int] = []
    handler.send_response = lambda code, message=None: status_holder.append(int(code))
    handler.send_header = lambda k, v: None
    handler.end_headers = lambda: None

    if method == "GET":
        handler.do_GET()
    elif method == "POST":
        handler.do_POST()
    else:
        raise ValueError(method)

    raw_response = handler.wfile.getvalue().decode("utf-8")
    return status_holder[0], json.loads(raw_response)


def test_get_api_jobs_sources() -> None:
    status, payload = _invoke_handler("GET", "/api/jobs/sources")
    assert status == 200
    assert payload["ok"] is True
    source_ids = {item["id"] for item in payload["sources"]}
    assert {
        "getonboard",
        "remotive",
        "himalayas",
        "remoteok",
        "greenhouse",
        "lever",
        "jooble",
        "adzuna",
    }.issubset(source_ids)
    assert isinstance(payload["curated_boards"], list)
    assert any(board["platform"] == "greenhouse" for board in payload["curated_boards"])
    assert any(board["platform"] == "lever" for board in payload["curated_boards"])


def test_post_api_jobs_search_supports_camel_and_snake_case(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[JobSearchQuery] = []

    def fake_search(query: JobSearchQuery, **kwargs: Any) -> JobSearchResponse:
        captured.append(query)
        return JobSearchResponse(
            ok=True,
            jobs=[
                ExternalJobListing(
                    id="getonboard:1",
                    source="getonboard",
                    source_name="Get on Board",
                    title="Backend Engineer",
                    company="NubeAR",
                    company_url="https://nubear.com.ar",
                    location="Buenos Aires, Argentina",
                    modality="remote",
                    regions=["argentina", "latam"],
                    tags=["Python"],
                    description_text="Construí APIs escalables.",
                    description_is_snippet=False,
                    url="https://www.getonbrd.com/jobs/1",
                    attribution_label="Get on Board",
                    attribution_url="https://www.getonbrd.com",
                )
            ],
            total=1,
            statuses=[
                SourceFetchStatus(
                    source="getonboard",
                    source_name="Get on Board",
                    ok=True,
                    cached=False,
                    count=1,
                )
            ],
        )

    monkeypatch.setattr(server, "search_jobs", fake_search)

    status1, data1 = _invoke_handler(
        "POST",
        "/api/jobs/search",
        {
            "keywords": "python",
            "region": "argentina",
            "modality": "remote",
            "sources": ["getonboard", "greenhouse"],
            "atsBoards": ["greenhouse:tiendanube"],
            "limit": 25,
            "forceRefresh": True,
        },
    )
    assert status1 == 200
    assert data1["ok"] is True
    assert data1["total"] == 1
    assert data1["jobs"][0]["company_url"] == "https://nubear.com.ar"
    assert captured[0].ats_boards == ["greenhouse:tiendanube"]
    assert captured[0].force_refresh is True

    status2, data2 = _invoke_handler(
        "POST",
        "/api/jobs/search",
        {
            "keywords": "react",
            "region": "latam",
            "ats_boards": ["lever:kavak"],
            "force_refresh": False,
        },
    )
    assert status2 == 200
    assert data2["ok"] is True
    assert captured[1].ats_boards == ["lever:kavak"]
    assert captured[1].force_refresh is False


def test_post_api_jobs_search_rejects_invalid_params() -> None:
    status, payload = _invoke_handler(
        "POST",
        "/api/jobs/search",
        {"region": "mars", "limit": 999},
    )
    assert status == 400
    assert payload["ok"] is False
    assert "error" in payload
