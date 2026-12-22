"""Tests para el puente local de la extensión de navegador (F8.8)."""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from src import extension_bridge, server
from src.extension_bridge import (
    ExtensionBridgeState,
    build_job_brief_text,
    get_or_create_extension_token,
    is_allowed_extension_origin,
    is_local_host,
    is_same_origin_web_request,
    reset_extension_state,
    sanitize_company_url,
    verify_extension_token,
)
from src.profiles import ProfileEntry


@pytest.fixture(autouse=True)
def _isolated_extension_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    reset_extension_state()
    monkeypatch.delenv("BUILDFY_EXTENSION_TOKEN", raising=False)
    monkeypatch.setattr(server, "PROJECT_ROOT", tmp_path)
    yield
    reset_extension_state()


def _invoke_handler(
    method: str,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], dict[str, Any] | None]:
    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = path
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    req_headers: dict[str, str] = {"Host": "127.0.0.1:8000"}
    if body is not None:
        req_headers["Content-Length"] = str(len(raw_body))
    if headers:
        req_headers.update(headers)
    handler.headers = req_headers
    handler.rfile = io.BytesIO(raw_body)
    handler.wfile = io.BytesIO()

    status_holder: list[int] = []
    resp_headers: dict[str, str] = {}
    handler.send_response = lambda code, message=None: status_holder.append(int(code))
    handler.send_header = lambda k, v: resp_headers.__setitem__(k, v)
    handler.end_headers = lambda: None

    if method == "GET":
        handler.do_GET()
    elif method == "POST":
        handler.do_POST()
    elif method == "OPTIONS":
        handler.do_OPTIONS()
    else:
        raise ValueError(method)

    raw_response = handler.wfile.getvalue().decode("utf-8")
    payload = json.loads(raw_response) if raw_response.strip() else None
    return status_holder[0], resp_headers, payload


# ---------------------------------------------------------------------------
# Unit tests: token management & security helpers
# ---------------------------------------------------------------------------


def test_token_generation_persistence_and_env_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    token1 = get_or_create_extension_token(tmp_path)
    assert len(token1) >= 32
    token_file = tmp_path / ".cache" / "extension_token"
    assert token_file.is_file()
    assert token_file.read_text(encoding="utf-8").strip() == token1

    # Persisted token is reused
    token2 = get_or_create_extension_token(tmp_path)
    assert token2 == token1

    # Env var takes precedence over disk file
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "env-secret-token-123")
    assert get_or_create_extension_token(tmp_path) == "env-secret-token-123"


def test_verify_extension_token() -> None:
    assert verify_extension_token("abc123", "abc123") is True
    assert verify_extension_token(" abc123 ", "abc123") is True
    assert verify_extension_token("wrong", "abc123") is False
    assert verify_extension_token("", "abc123") is False
    assert verify_extension_token(None, "abc123") is False
    assert verify_extension_token("abc123", "") is False


def test_is_local_host() -> None:
    assert is_local_host("127.0.0.1") is True
    assert is_local_host("127.0.0.1:8000") is True
    assert is_local_host("localhost") is True
    assert is_local_host("localhost:5173") is True
    assert is_local_host("LOCALHOST:8000") is True
    assert is_local_host("[::1]") is True
    assert is_local_host("[::1]:8000") is True

    assert is_local_host(None) is False
    assert is_local_host("") is False
    assert is_local_host("0.0.0.0:8000") is False
    assert is_local_host("192.168.1.10:8000") is False
    assert is_local_host("localhost.evil.com") is False
    assert is_local_host("127.0.0.1.evil.com:8000") is False
    assert is_local_host("example.com") is False
    assert is_local_host("127.0.0.1:99999") is False


def test_is_allowed_extension_origin() -> None:
    assert is_allowed_extension_origin("chrome-extension://abcdefghijklmnop") is True
    assert is_allowed_extension_origin("edge-extension://abcdefghijklmnop") is True
    assert is_allowed_extension_origin("moz-extension://1234-5678-abcd") is True
    assert is_allowed_extension_origin("http://127.0.0.1:8000") is True
    assert is_allowed_extension_origin("http://localhost:5173") is True
    assert is_allowed_extension_origin("http://localhost") is True

    assert is_allowed_extension_origin(None) is False
    assert is_allowed_extension_origin("") is False
    assert is_allowed_extension_origin("*") is False
    assert is_allowed_extension_origin("https://evil.com") is False
    assert is_allowed_extension_origin("http://localhost.evil.com") is False
    assert is_allowed_extension_origin("https://localhost:8000") is False
    assert is_allowed_extension_origin("chrome-extension://") is False


def test_is_same_origin_web_request() -> None:
    assert is_same_origin_web_request(None, "127.0.0.1:8000") is True
    assert is_same_origin_web_request("", "localhost:8000") is True
    assert is_same_origin_web_request("http://127.0.0.1:8000", "127.0.0.1:8000") is True
    assert is_same_origin_web_request("http://localhost:5173", "127.0.0.1:8000") is True

    assert is_same_origin_web_request("https://evil.com", "127.0.0.1:8000") is False
    assert (
        is_same_origin_web_request("chrome-extension://abcdef", "127.0.0.1:8000")
        is False
    )
    assert is_same_origin_web_request(None, "evil.com") is False


def test_sanitize_company_url() -> None:
    assert sanitize_company_url("https://acme.com") == "https://acme.com"
    assert sanitize_company_url("http://www.nubear.com.ar/about") == "http://www.nubear.com.ar/about"

    # Reject job boards & invalid schemes
    for rejected in [
        "https://www.linkedin.com/company/acme",
        "https://ar.linkedin.com/jobs/view/123",
        "https://ar.computrabajo.com/ofertas-de-trabajo/123",
        "https://www.computrabajo.com.ar/empresas/acme",
        "https://www.bumeran.com.ar/empleos/123",
        "https://www.zonajobs.com.ar/empleos/123",
        "https://ar.indeed.com/viewjob?jk=123",
        "https://www.indeed.com.ar/cmp/acme",
        "https://www.glassdoor.com.ar/Overview/acme",
        "https://www.glassdoor.es/Empleo/123",
        "https://www.getonbrd.com/jobs/123",
        "https://remotive.com/remote-jobs/123",
        "https://himalayas.app/companies/acme",
        "https://remoteok.com/remote-jobs/123",
        "https://boards.greenhouse.io/tiendanube",
        "https://jobs.lever.co/kavak",
        "javascript:alert(1)",
        "ftp://acme.com",
        "not-a-url",
        "",
        None,
    ]:
        assert sanitize_company_url(rejected) is None, f"Should reject {rejected!r}"


def test_build_job_brief_text() -> None:
    assert (
        build_job_brief_text(
            title="Ignorado",
            company="Ignorado",
            job_text="  Texto completo directo  ",
        )
        == "Texto completo directo"
    )
    assert (
        build_job_brief_text(
            title="Backend Engineer",
            company="NubeAR",
            location="Buenos Aires (Remoto)",
            description="Buscamos dev Python + FastAPI.",
        )
        == "Backend Engineer - NubeAR (Buenos Aires (Remoto))\n\nBuscamos dev Python + FastAPI."
    )
    assert build_job_brief_text() == ""


def test_extension_state_ttl_and_max_items(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [1000.0]
    monkeypatch.setattr(extension_bridge.time, "monotonic", lambda: clock[0])

    state = ExtensionBridgeState(ttl_seconds=60.0, max_items=2)
    h1 = state.create_handoff(job_text="job 1")
    h2 = state.create_handoff(job_text="job 2")
    h3 = state.create_handoff(job_text="job 3")

    # Max items=2 pruned h1
    assert state.get_handoff(h1["id"]) is None
    assert state.get_handoff(h2["id"], consume=False) is not None
    assert state.get_handoff(h3["id"], consume=False) is not None

    # Expire after TTL
    clock[0] += 61.0
    assert state.get_handoff(h2["id"]) is None
    assert state.get_handoff(latest=True) is None


# ---------------------------------------------------------------------------
# HTTP endpoint tests
# ---------------------------------------------------------------------------


def test_options_preflight_cors() -> None:
    origin = "chrome-extension://abcdefghijklmnop"
    status, headers, payload = _invoke_handler(
        "OPTIONS",
        "/api/extension/health",
        headers={"Origin": origin, "Host": "127.0.0.1:8000"},
    )
    assert status == 204
    assert payload is None
    assert headers["Access-Control-Allow-Origin"] == origin
    assert headers["Vary"] == "Origin"
    assert "X-Buildfy-Token" in headers["Access-Control-Allow-Headers"]
    assert "POST" in headers["Access-Control-Allow-Methods"]

    # External origin forbidden
    bad_status, bad_headers, bad_payload = _invoke_handler(
        "OPTIONS",
        "/api/extension/health",
        headers={"Origin": "https://evil.com", "Host": "127.0.0.1:8000"},
    )
    assert bad_status == 403
    assert "Access-Control-Allow-Origin" not in bad_headers
    assert bad_payload is not None and bad_payload["ok"] is False


def test_extension_health_auth_and_cors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "valid-token-xyz")
    monkeypatch.setattr(
        server,
        "provider_catalog",
        lambda: {
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "available": ["gemini"],
        },
    )
    monkeypatch.setattr(
        server,
        "list_profiles",
        lambda: [
            ProfileEntry(
                id="data/profile.json",
                name="Ada Lovelace",
                path=Path("data/profile.json"),
                default=True,
            )
        ],
    )
    origin = "chrome-extension://myext123"

    # 401 without token
    s1, h1, p1 = _invoke_handler(
        "GET", "/api/extension/health", headers={"Origin": origin}
    )
    assert s1 == 401
    assert p1 is not None and p1["ok"] is False and p1["auth_required"] is True
    assert h1.get("Access-Control-Allow-Origin") == origin

    # 401 with wrong token
    s2, _, p2 = _invoke_handler(
        "GET",
        "/api/extension/health",
        headers={"Origin": origin, "X-Buildfy-Token": "wrong-token"},
    )
    assert s2 == 401
    assert p2 is not None and p2["auth_required"] is True

    # 403 with disallowed origin even if token is valid
    s3, h3, _ = _invoke_handler(
        "GET",
        "/api/extension/health",
        headers={"Origin": "https://evil.com", "X-Buildfy-Token": "valid-token-xyz"},
    )
    assert s3 == 403
    assert "Access-Control-Allow-Origin" not in h3

    # 200 with valid token
    s4, h4, p4 = _invoke_handler(
        "GET",
        "/api/extension/health",
        headers={"Origin": origin, "X-Buildfy-Token": "valid-token-xyz"},
    )
    assert s4 == 200
    assert h4["Access-Control-Allow-Origin"] == origin
    assert h4["Cache-Control"] == "no-store"
    assert p4 == {
        "ok": True,
        "version": "0.1.0",
        "active_profile": "data/profile.json",
        "provider": "gemini",
        "model": "gemini-2.5-flash",
        "available": ["gemini"],
    }


def test_extension_profiles_and_active_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "tok-prof")
    monkeypatch.setattr(
        server,
        "list_profiles",
        lambda: [
            ProfileEntry(
                id="data/profile.json",
                name="Base",
                path=Path("data/profile.json"),
                default=True,
            ),
            ProfileEntry(
                id="data/profiles/backend.json",
                name="Backend",
                path=Path("data/profiles/backend.json"),
                default=False,
            ),
        ],
    )

    # Set active profile from same-origin web UI
    s_set, _, p_set = _invoke_handler(
        "POST",
        "/api/extension/active-profile",
        body={"profile": "data/profiles/backend.json"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert s_set == 200
    assert p_set == {"ok": True, "active_profile": "data/profiles/backend.json"}

    # Fetch profiles from extension
    s_get, _, p_get = _invoke_handler(
        "GET",
        "/api/extension/profiles",
        headers={
            "Origin": "chrome-extension://ext123",
            "X-Buildfy-Token": "tok-prof",
        },
    )
    assert s_get == 200
    assert p_get is not None
    assert p_get["ok"] is True
    assert p_get["active_profile"] == "data/profiles/backend.json"
    assert [item["id"] for item in p_get["profiles"]] == [
        "data/profile.json",
        "data/profiles/backend.json",
    ]


def test_extension_analyze_invokes_cli_and_returns_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "tok-analyze")
    captured_cmd: list[str] = []
    sample_analysis = {
        "match_score": 84,
        "verdict": "apply",
        "summary": "Buen ajuste con Python y React.",
        "matched_skills": ["Python", "React"],
        "missing_skills": ["Kubernetes"],
    }

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        captured_cmd.extend(cmd)
        result_idx = cmd.index("--result-json") + 1
        Path(cmd[result_idx]).write_text(
            json.dumps(sample_analysis), encoding="utf-8"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(server.subprocess, "run", fake_run)

    status, headers, payload = _invoke_handler(
        "POST",
        "/api/extension/analyze",
        body={
            "title": "Senior Python Developer",
            "company": "NubeAR",
            "location": "Remoto",
            "description": "Experiencia en Python, FastAPI y React.",
            "profile": "data/profiles/backend.json",
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "analysisProvider": "deepseek",
            "analysisModel": "deepseek-chat",
        },
        headers={
            "Origin": "chrome-extension://ext123",
            "X-Buildfy-Token": "tok-analyze",
        },
    )

    assert status == 200
    assert headers["Access-Control-Allow-Origin"] == "chrome-extension://ext123"
    assert payload is not None
    assert payload["ok"] is True
    assert payload["profile"] == "data/profiles/backend.json"
    assert "Senior Python Developer - NubeAR (Remoto)" in payload["job_text"]
    assert payload["analysis"] == sample_analysis

    assert "--analyze-only" in captured_cmd
    assert "--profile" in captured_cmd
    assert "data/profiles/backend.json" in captured_cmd
    assert "--provider" in captured_cmd
    assert "gemini" in captured_cmd
    assert "--analysis-provider" in captured_cmd
    assert "deepseek" in captured_cmd
    assert "--analysis-model" in captured_cmd
    assert "deepseek-chat" in captured_cmd

    # Empty job text -> 400
    bad_status, _, bad_payload = _invoke_handler(
        "POST",
        "/api/extension/analyze",
        body={},
        headers={"X-Buildfy-Token": "tok-analyze"},
    )
    assert bad_status == 400
    assert bad_payload is not None and bad_payload["ok"] is False


def test_extension_send_to_generator_and_handoff_consumption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "tok-handoff")

    # 1. Send with job-board company_url (must be sanitized to None)
    s1, _, p1 = _invoke_handler(
        "POST",
        "/api/extension/send-to-generator",
        body={
            "title": "Fullstack Engineer",
            "company": "Acme",
            "company_url": "https://www.linkedin.com/company/acme",
            "location": "Buenos Aires",
            "description": "TypeScript y Python.",
            "source_url": "https://www.linkedin.com/jobs/view/999",
            "source_portal": "linkedin",
            "profile": "data/profile.json",
            "analysis": {"match_score": 88},
            "web_url": "http://localhost:5173",
        },
        headers={
            "Origin": "chrome-extension://ext123",
            "X-Buildfy-Token": "tok-handoff",
        },
    )
    assert s1 == 200
    assert p1 is not None and p1["ok"] is True
    hid1 = p1["handoff_id"]
    assert p1["app_url"] == f"http://localhost:5173/?handoff={hid1}"

    # Retrieve by id (consumed by default)
    s_get1, _, p_get1 = _invoke_handler(
        "GET",
        f"/api/extension/handoff?id={hid1}",
        headers={"Origin": "http://localhost:5173"},
    )
    assert s_get1 == 200
    assert p_get1 is not None and p_get1["ok"] is True
    h1 = p_get1["handoff"]
    assert h1["id"] == hid1
    assert h1["company_url"] is None
    assert h1["source_portal"] == "linkedin"
    assert h1["analysis"] == {"match_score": 88}

    # Second read of same id returns null because it was consumed
    s_get1_again, _, p_get1_again = _invoke_handler(
        "GET",
        f"/api/extension/handoff?id={hid1}",
    )
    assert s_get1_again == 200
    assert p_get1_again == {"ok": True, "handoff": None}

    # 2. Send with official company_url & untrusted web_url (falls back to Host)
    s2, _, p2 = _invoke_handler(
        "POST",
        "/api/extension/send-to-generator",
        body={
            "job_text": "Oferta Python Senior en NubeAR",
            "company": "NubeAR",
            "company_url": "https://nubear.com.ar",
            "web_url": "https://evil.com",
        },
        headers={"X-Buildfy-Token": "tok-handoff"},
    )
    assert s2 == 200
    assert p2 is not None and p2["ok"] is True
    hid2 = p2["handoff_id"]
    assert p2["app_url"] == f"http://127.0.0.1:8000/?handoff={hid2}"

    # Retrieve latest without consuming first, then consuming
    s_peek, _, p_peek = _invoke_handler(
        "GET", "/api/extension/handoff?latest=1&consume=0"
    )
    assert s_peek == 200
    assert p_peek is not None and p_peek["handoff"]["id"] == hid2
    assert p_peek["handoff"]["company_url"] == "https://nubear.com.ar"

    s_take, _, p_take = _invoke_handler(
        "GET", "/api/extension/handoff?latest=1&consume=1"
    )
    assert s_take == 200
    assert p_take is not None and p_take["handoff"]["id"] == hid2

    s_empty, _, p_empty = _invoke_handler("GET", "/api/extension/handoff?latest=1")
    assert s_empty == 200
    assert p_empty == {"ok": True, "handoff": None}


def test_extension_config_same_origin_protection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUILDFY_EXTENSION_TOKEN", "local-secret-token")

    # External origin rejected
    s_evil, _, p_evil = _invoke_handler(
        "GET",
        "/api/extension/config",
        headers={"Origin": "https://evil.com", "Host": "127.0.0.1:8000"},
    )
    assert s_evil == 403
    assert p_evil is not None and p_evil["ok"] is False

    # Extension origin cannot read /config either (only same-origin web UI)
    s_ext, _, _ = _invoke_handler(
        "GET",
        "/api/extension/config",
        headers={
            "Origin": "chrome-extension://ext123",
            "Host": "127.0.0.1:8000",
        },
    )
    assert s_ext == 403

    # Same-origin localhost allowed
    s_ok, h_ok, p_ok = _invoke_handler(
        "GET",
        "/api/extension/config",
        headers={"Origin": "http://localhost:5173", "Host": "127.0.0.1:8000"},
    )
    assert s_ok == 200
    assert h_ok["Cache-Control"] == "no-store"
    assert p_ok is not None
    assert p_ok["ok"] is True
    assert p_ok["token"] == "local-secret-token"
    assert p_ok["server_url"] == "http://127.0.0.1:8000"
