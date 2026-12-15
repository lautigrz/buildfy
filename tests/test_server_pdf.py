from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from src import server


def test_sanitize_pdf_filename() -> None:
    assert server.sanitize_pdf_filename("CV-Ejemplo") == "CV-Ejemplo.pdf"
    assert server.sanitize_pdf_filename("CV-Ejemplo.PDF") == "CV-Ejemplo.PDF"
    assert server.sanitize_pdf_filename("../sub/mi:cv*2026") == "mi-cv-2026.pdf"

    with pytest.raises(ValueError, match="nombre válido"):
        server.sanitize_pdf_filename("   ")


def test_resolve_output_dir_from_env_and_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CV_OUTPUT_DIR", raising=False)
    assert server.resolve_output_dir(tmp_path) == (tmp_path / "output").resolve()

    (tmp_path / ".env").write_text("CV_OUTPUT_DIR=mis_cvs\n", encoding="utf-8")
    assert server.resolve_output_dir(tmp_path) == (tmp_path / "mis_cvs").resolve()

    custom_abs = (tmp_path / "custom_dir").resolve()
    monkeypatch.setenv("CV_OUTPUT_DIR", str(custom_abs))
    assert server.resolve_output_dir(tmp_path) == custom_abs


def test_cleanup_pending_pdf_deletes_undownloaded_file(tmp_path: Path) -> None:
    staged = tmp_path / "preview.pdf"
    staged.write_bytes(b"%PDF-1.4 test")
    server._PENDING_PDF_PATH = staged

    server._cleanup_pending_pdf()

    assert not staged.exists()
    assert server._PENDING_PDF_PATH is None


def test_server_sse_propagates_analyzing_job_and_job_analysis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeProc:
        def __init__(self, cmd: list[str], **kwargs) -> None:
            out_path = Path(cmd[cmd.index("--out") + 1])
            result_path = Path(cmd[cmd.index("--result-json") + 1])
            out_path.write_bytes(b"%PDF-1.4 fake")
            result_path.write_text(
                json.dumps(
                    {
                        "pdf_path": str(out_path),
                        "json_path": None,
                        "candidate_name": "Lucía Fernández",
                        "lang": "es",
                        "job_analysis": {
                            "role_title": "Repositor",
                            "work_area": "Logística",
                            "seniority": "Operativo",
                            "detected_lang": "es",
                            "recommended_schema": "general",
                            "responsibilities": [],
                            "requirements": [],
                            "technical_knowledge": [],
                            "soft_skills": [],
                            "tools_and_technologies": [],
                            "experience_required": None,
                            "education_required": None,
                            "ats_keywords": [],
                        },
                        "keywords": [],
                        "missing_keywords": [],
                        "gaps": [],
                        "ats_passed": True,
                        "ats_score": 90,
                        "checks": [],
                    }
                ),
                encoding="utf-8",
            )
            self.stderr = [
                '@@PROGRESS {"stage": "analyzing_job", "message": "Analizando", "status": "active"}\n',
                '@@PROGRESS {"stage": "analyzing_job", "message": "En caché", "cached": true, "duration_ms": 4, "status": "cached"}\n',
                '@@PROGRESS {"stage": "done", "message": "Listo"}\n',
            ]

        def wait(self) -> int:
            return 0

        def kill(self) -> None:
            pass

    monkeypatch.setattr(server.subprocess, "Popen", FakeProc)
    request_body = json.dumps(
        {"jobText": "Descripción de prueba suficientemente larga"}
    ).encode("utf-8")

    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.headers = {"Content-Length": str(len(request_body))}
    handler.rfile = io.BytesIO(request_body)
    handler.wfile = io.BytesIO()
    handler.send_response = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    try:
        handler._handle_generate()
    finally:
        server._cleanup_pending_pdf()

    body = handler.wfile.getvalue().decode("utf-8")
    events: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_line = line[5:].strip()
        if event_name and data_line:
            events.append((event_name, json.loads(data_line)))

    progress_events = [payload for name, payload in events if name == "progress"]
    assert any(
        ev["stage"] == "analyzing_job"
        and ev.get("cached") is True
        and ev.get("status") == "cached"
        for ev in progress_events
    )
    result_events = [payload for name, payload in events if name == "result"]
    assert len(result_events) == 1
    assert result_events[0]["ok"] is True
    assert (
        result_events[0]["result"]["job_analysis"]["recommended_schema"] == "general"
    )
    assert result_events[0]["result"]["job_analysis"]["role_title"] == "Repositor"


def test_server_post_analyze_streams_sse_and_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_cmd: list[str] = []

    class FakeAnalyzeProc:
        def __init__(self, cmd: list[str], **kwargs) -> None:
            captured_cmd.extend(cmd)
            result_path = Path(cmd[cmd.index("--result-json") + 1])
            result_path.write_text(
                json.dumps(
                    {
                        "mode": "analyze_only",
                        "candidate_name": "Lucía Fernández",
                        "lang": "en",
                        "job_analysis": {
                            "role_title": "Backend Engineer",
                            "work_area": "Engineering",
                            "seniority": "Senior",
                            "detected_lang": "en",
                            "recommended_schema": "it",
                            "responsibilities": [],
                            "requirements": [],
                            "technical_knowledge": [],
                            "soft_skills": [],
                            "tools_and_technologies": [],
                            "experience_required": None,
                            "education_required": None,
                            "ats_keywords": ["Python"],
                        },
                        "match_report": {
                            "profile_fit_score": 84,
                            "fit_verdict": "alto",
                            "requirement_matches": [],
                            "breakdown": {
                                "must_have_ratio": 1.0,
                                "nice_to_have_ratio": 0.5,
                                "keyword_coverage_ratio": 1.0,
                                "direct_count": 1,
                                "equivalent_count": 0,
                                "partial_count": 0,
                                "related_non_equivalent_count": 0,
                                "missing_count": 0,
                            },
                            "selection_plan": {
                                "experience_ids": [],
                                "responsibility_ids": [],
                                "achievement_ids": [],
                                "project_ids": [],
                                "certification_ids": [],
                                "skill_ids": [],
                            },
                            "missing_must_haves": [],
                            "context_only_terms": [],
                            "keyword_analysis": {
                                "exact": ["Python"],
                                "equivalent": [],
                                "semantic": [],
                                "missing": [],
                                "details": [],
                            },
                        },
                        "schema_suggestion": {
                            "schema_id": "it",
                            "schema_name": "Tecnología / IT",
                            "sections": ["summary", "experience", "skills"],
                            "include_tech_links": True,
                            "include_availability": False,
                            "reason": "Recomendado para Backend Engineer.",
                        },
                    }
                ),
                encoding="utf-8",
            )
            self.stderr = [
                '@@PROGRESS {"stage": "analyzing_job", "message": "Analizando", "status": "active"}\n',
                '@@PROGRESS {"stage": "analyzing_job", "message": "Listo", "status": "completed", "duration_ms": 12}\n',
                '@@PROGRESS {"stage": "matching", "message": "Evaluando", "status": "active"}\n',
                '@@PROGRESS {"stage": "matching", "message": "Compatibilidad 84/100", "status": "completed", "duration_ms": 8}\n',
                '@@PROGRESS {"stage": "done", "message": "Análisis completado"}\n',
            ]

        def wait(self) -> int:
            return 0

        def kill(self) -> None:
            pass

    monkeypatch.setattr(server.subprocess, "Popen", FakeAnalyzeProc)
    request_body = json.dumps(
        {
            "jobText": "Senior Python Backend Engineer with FastAPI and PostgreSQL",
            "provider": "openai",
            "model": "gpt-4o-mini",
            "profile": "default",
        }
    ).encode("utf-8")

    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = "/api/analyze"
    handler.headers = {"Content-Length": str(len(request_body))}
    handler.rfile = io.BytesIO(request_body)
    handler.wfile = io.BytesIO()
    handler.send_response = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    handler.do_POST()

    assert "--analyze-only" in captured_cmd
    assert "--out" not in captured_cmd
    assert "--provider" in captured_cmd
    assert "--model" in captured_cmd
    assert "--profile" in captured_cmd

    body = handler.wfile.getvalue().decode("utf-8")
    events: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_line = line[5:].strip()
        if event_name and data_line:
            events.append((event_name, json.loads(data_line)))

    progress_stages = [payload["stage"] for name, payload in events if name == "progress"]
    assert "analyzing_job" in progress_stages
    assert "matching" in progress_stages

    result_events = [payload for name, payload in events if name == "result"]
    assert len(result_events) == 1
    assert result_events[0]["ok"] is True
    assert result_events[0]["analysis"]["match_report"]["profile_fit_score"] == 84
    assert result_events[0]["analysis"]["match_report"]["fit_verdict"] == "alto"
    assert result_events[0]["analysis"]["schema_suggestion"]["schema_id"] == "it"


def test_server_post_analyze_rejects_empty_job_text() -> None:
    request_body = json.dumps({"jobText": "   "}).encode("utf-8")
    statuses: list[int] = []

    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = "/api/analyze"
    handler.headers = {"Content-Length": str(len(request_body))}
    handler.rfile = io.BytesIO(request_body)
    handler.wfile = io.BytesIO()
    handler.send_response = lambda code, *args, **kwargs: statuses.append(int(code))  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    handler.do_POST()

    assert statuses == [400]
    payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert payload["ok"] is False
    assert "descripción" in payload["error"].lower()


def _make_handler(
    path: str, body_obj: dict | None = None
) -> tuple[server.CvAgentHandler, list[int]]:
    statuses: list[int] = []
    raw = json.dumps(body_obj).encode("utf-8") if body_obj is not None else b""
    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = path
    handler.headers = {"Content-Length": str(len(raw))}
    handler.rfile = io.BytesIO(raw)
    handler.wfile = io.BytesIO()
    handler.send_response = lambda code, *args, **kwargs: statuses.append(int(code))  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]
    return handler, statuses


def test_server_get_doctor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        server,
        "run_doctor",
        lambda: {"ok": True, "checks": [], "summary": "Todo OK"},
    )
    handler, statuses = _make_handler("/api/doctor")
    handler.do_GET()
    assert statuses == [200]
    payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert payload["ok"] is True
    assert payload["summary"] == "Todo OK"


def test_server_profile_detail_validate_and_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from src.profiles import ProfileEntry

    sample_profile = {
        "personal": {"name": "Ana Pérez", "email": "ana@example.com"},
        "summary_base": "Backend Python.",
    }
    fake_entry = ProfileEntry(
        id="data/profiles/ana.json",
        name="Ana Pérez",
        path=tmp_path / "data" / "profiles" / "ana.json",
    )

    monkeypatch.setattr(
        server,
        "read_profile_data",
        lambda pid: (fake_entry, sample_profile),
    )
    handler_get, statuses_get = _make_handler("/api/profiles/detail?id=data/profiles/ana.json")
    handler_get.do_GET()
    assert statuses_get == [200]
    detail_payload = json.loads(handler_get.wfile.getvalue().decode("utf-8"))
    assert detail_payload["ok"] is True
    assert detail_payload["entry"]["id"] == "data/profiles/ana.json"
    assert detail_payload["profile"]["personal"]["name"] == "Ana Pérez"

    handler_val_ok, statuses_val_ok = _make_handler(
        "/api/profiles/validate", {"profile": sample_profile}
    )
    handler_val_ok.do_POST()
    assert statuses_val_ok == [200]
    assert json.loads(handler_val_ok.wfile.getvalue().decode("utf-8"))["ok"] is True

    handler_val_bad, statuses_val_bad = _make_handler(
        "/api/profiles/validate", {"profile": {"personal": {"name": "Solo"}}}
    )
    handler_val_bad.do_POST()
    assert statuses_val_bad == [200]
    bad_val_payload = json.loads(handler_val_bad.wfile.getvalue().decode("utf-8"))
    assert bad_val_payload["ok"] is False
    assert bad_val_payload["errors"]

    monkeypatch.setattr(
        server,
        "save_profile_data",
        lambda data, identifier=None, filename=None: (fake_entry, data),
    )
    handler_save, statuses_save = _make_handler(
        "/api/profiles/save",
        {"profile": sample_profile, "filename": "ana.json"},
    )
    handler_save.do_POST()
    assert statuses_save == [200]
    save_payload = json.loads(handler_save.wfile.getvalue().decode("utf-8"))
    assert save_payload["ok"] is True
    assert save_payload["entry"]["id"] == "data/profiles/ana.json"


def test_server_import_draft_text_and_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    import base64

    monkeypatch.setattr(
        server,
        "extract_pdf_text_bytes",
        lambda raw: "Texto extraído del PDF",
    )
    monkeypatch.setattr(
        server,
        "draft_profile_from_text",
        lambda text, provider=None, model=None: {
            "ok": True,
            "profile": {
                "personal": {"name": "Ana", "email": "ana@example.com"},
                "summary_base": "Dev",
            },
            "warnings": [],
            "extracted_chars": len(text),
        },
    )

    handler_text, statuses_text = _make_handler(
        "/api/profiles/import-draft", {"text": "CV en texto plano"}
    )
    handler_text.do_POST()
    assert statuses_text == [200]
    assert json.loads(handler_text.wfile.getvalue().decode("utf-8"))["extracted_chars"] == len(
        "CV en texto plano"
    )

    pdf_b64 = base64.b64encode(b"%PDF-1.4 dummy").decode("ascii")
    handler_pdf, statuses_pdf = _make_handler(
        "/api/profiles/import-draft", {"pdfBase64": pdf_b64}
    )
    handler_pdf.do_POST()
    assert statuses_pdf == [200]
    assert (
        json.loads(handler_pdf.wfile.getvalue().decode("utf-8"))["extracted_chars"]
        == len("Texto extraído del PDF")
    )
