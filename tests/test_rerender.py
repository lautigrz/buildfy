from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from src import server
from src.cv_schemas import resolve_schema
from src.main import main
from src.render import typst_available
from src.rerender import parse_edited_cv
from src.schema import TailoredCV


def _forbid_llm_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*args, **kwargs):
        raise AssertionError("no debe llamar al LLM")

    for target in (
        "src.main.tailor_cv",
        "src.main.generate_cv",
        "src.main.judge_cv",
        "src.main.audit_cv",
        "src.main.research_company",
        "src.main.analyze_job",
        "src.main.match_profile_to_job",
    ):
        monkeypatch.setattr(target, _boom)


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
def test_rerender_edited_summary_writes_result_without_llm(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_llm_calls(monkeypatch)
    edited_data = tailored_cv.model_dump(mode="json")
    edited_summary = "Backend engineer focused on Python, FastAPI, PostgreSQL and AWS."
    edited_data["summary"] = edited_summary

    cv_json_path = tmp_path / "edited_cv.json"
    cv_json_path.write_text(
        json.dumps(edited_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    out_pdf = tmp_path / "rerendered.pdf"
    result_path = tmp_path / "result.json"

    code = main(
        [
            "rerender",
            "--cv",
            str(cv_json_path),
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert out_pdf.is_file()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["cv"]["summary"] == edited_summary
    assert result["manual_edit"]["edited"] is True
    assert result["manual_edit"]["llm_called"] is False
    assert result["audit"] is None
    assert result["judge"] is None
    assert result["ats_score"] == result["technical_score"]


def test_rerender_rejects_invalid_experience_bullets(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _forbid_llm_calls(monkeypatch)
    edited_data = tailored_cv.model_dump(mode="json")
    edited_data["experience"][0]["bullets"] = ["Only one bullet"]

    cv_json_path = tmp_path / "invalid_cv.json"
    cv_json_path.write_text(
        json.dumps(edited_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    out_pdf = tmp_path / "should_not_exist.pdf"

    code = main(
        [
            "rerender",
            "--cv",
            str(cv_json_path),
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
        ]
    )

    assert code == 2
    assert not out_pdf.exists()
    stderr = capsys.readouterr().err
    assert "El CV editado no cumple" in stderr
    assert "bullets" in stderr


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
def test_rerender_warns_on_unbacked_company_edit_with_base_result(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _forbid_llm_calls(monkeypatch)
    base_result_path = tmp_path / "base-result.json"
    base_result_path.write_text(
        json.dumps({"cv": tailored_cv.model_dump(mode="json")}, ensure_ascii=False),
        encoding="utf-8",
    )

    edited_data = tailored_cv.model_dump(mode="json")
    edited_data["experience"][0]["company"] = "Globex Corp"
    cv_json_path = tmp_path / "edited_company.json"
    cv_json_path.write_text(
        json.dumps(edited_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    out_pdf = tmp_path / "rerendered_warn.pdf"
    result_path = tmp_path / "result_warn.json"

    code = main(
        [
            "rerender",
            "--cv",
            str(cv_json_path),
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--base-result",
            str(base_result_path),
            "--result-json",
            str(result_path),
        ]
    )

    assert code in (0, 1)
    assert out_pdf.is_file()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["manual_edit"]["warnings"]
    assert any("Globex Corp" in w for w in result["manual_edit"]["warnings"])


def test_parse_edited_cv_strips_render_only_keys(tailored_cv: TailoredCV) -> None:
    schema = resolve_schema("it")
    raw = {
        **tailored_cv.model_dump(mode="json"),
        "personal": {"name": "Ignored"},
        "layout": {"font_size": 9.5},
        "schema": {"id": "it"},
    }

    parsed = parse_edited_cv(raw, schema)

    assert parsed.summary == tailored_cv.summary
    assert parsed.lang == tailored_cv.lang


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
def test_normal_generation_writes_cv_and_null_manual_edit(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    result_path = tmp_path / "result.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
            "--no-judge",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["cv"]["summary"] == tailored_cv.summary
    assert result["manual_edit"] is None


def test_server_post_rerender_validates_body_and_preserves_preview_on_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad_body = json.dumps({"jobText": "Solo texto"}).encode("utf-8")
    statuses: list[int] = []
    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = "/api/rerender"
    handler.headers = {"Content-Length": str(len(bad_body))}
    handler.rfile = io.BytesIO(bad_body)
    handler.wfile = io.BytesIO()
    handler.send_response = lambda code, *args, **kwargs: statuses.append(int(code))  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    handler.do_POST()
    assert statuses == [400]

    existing_preview = tmp_path / "existing.pdf"
    existing_preview.write_bytes(b"%PDF-1.4 original")
    server._PENDING_PDF_PATH = existing_preview

    captured_cmd: list[str] = []

    class FailingProc:
        def __init__(self, cmd: list[str], **kwargs) -> None:
            captured_cmd.extend(cmd)
            self.stderr = ["Error: El CV editado no cumple las reglas básicas\n"]

        def wait(self) -> int:
            return 2

        def kill(self) -> None:
            pass

    monkeypatch.setattr(server.subprocess, "Popen", FailingProc)
    req_body = json.dumps(
        {
            "cv": {"lang": "en", "summary": "Short"},
            "jobText": "Backend Python engineer",
            "schema": "it",
            "sections": ["summary", "experience"],
            "includeTechLinks": True,
            "baseResult": {"cv": {"summary": "Orig"}},
            "company": {"name": "Acme"},
        }
    ).encode("utf-8")

    handler2 = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler2.path = "/api/rerender"
    handler2.headers = {"Content-Length": str(len(req_body))}
    handler2.rfile = io.BytesIO(req_body)
    handler2.wfile = io.BytesIO()
    handler2.send_response = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler2.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler2.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    try:
        handler2.do_POST()
        assert "rerender" in captured_cmd
        assert "--company-json" in captured_cmd
        assert "--base-result" in captured_cmd
        assert server._PENDING_PDF_PATH == existing_preview
        assert existing_preview.is_file()
        sse_text = handler2.wfile.getvalue().decode("utf-8")
        assert '"ok": false' in sse_text
    finally:
        server._cleanup_pending_pdf()


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
def test_rerender_template_switch_preserves_audit_and_judge(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
) -> None:
    cv_data = tailored_cv.model_dump(mode="json")
    base_audit = {
        "evaluated": True,
        "document_ats_score": 88,
        "passed": True,
        "issues": [],
        "caps_applied": [],
        "summary": "CV consistente y trazable.",
        "recommendations": [],
        "provider": "stub",
        "model": "stub-model",
        "cached": False,
        "error": None,
    }
    base_judge = {
        "evaluated": True,
        "score": 84,
        "verdict": "alto",
        "rubric": {
            "must_have_score": 34,
            "experience_score": 22,
            "skills_keywords_score": 18,
            "clarity_fit_score": 10,
        },
        "must_have": [],
        "nice_to_have": [],
        "matched_keywords": ["Python"],
        "missing_keywords": [],
        "summary": "Buen ajuste ATS.",
        "recommendations": [],
        "provider": "stub",
        "model": "stub-model",
        "error": None,
    }
    base_result_path = tmp_path / "base_result.json"
    base_result_path.write_text(
        json.dumps(
            {
                "cv": cv_data,
                "audit": base_audit,
                "judge": base_judge,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    cv_json_path = tmp_path / "unchanged_cv.json"
    cv_json_path.write_text(
        json.dumps(cv_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    out_pdf = tmp_path / "template_switch.pdf"
    result_path = tmp_path / "result_template_switch.json"

    code = main(
        [
            "rerender",
            "--cv",
            str(cv_json_path),
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--template",
            "modern-cv",
            "--base-result",
            str(base_result_path),
            "--result-json",
            str(result_path),
        ]
    )

    assert code in (0, 1)
    assert out_pdf.is_file()
    result = json.loads(result_path.read_text(encoding="utf-8"))
    assert result["template"] == "modern-cv"
    assert result["audit"] is not None
    assert result["audit"]["document_ats_score"] == 88
    assert result["judge"] is not None
    assert result["judge"]["score"] == 84
    assert result["ats_score"] == 84
    assert result["manual_edit"]["edited"] is False
    assert result["manual_edit"]["llm_called"] is False

    # Al editar contenido real, auditoría y juez deben limpiarse
    edited_data = dict(cv_data)
    edited_data["summary"] = (
        "Ingeniera Backend con experiencia en Python, FastAPI y APIs REST escalables."
    )
    edited_cv_path = tmp_path / "edited_cv.json"
    edited_cv_path.write_text(
        json.dumps(edited_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    edited_result_path = tmp_path / "result_edited.json"

    code_edit = main(
        [
            "rerender",
            "--cv",
            str(edited_cv_path),
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "edited.pdf"),
            "--profile",
            str(profile_path),
            "--template",
            "modern-cv",
            "--base-result",
            str(base_result_path),
            "--result-json",
            str(edited_result_path),
        ]
    )

    assert code_edit in (0, 1)
    edited_result = json.loads(edited_result_path.read_text(encoding="utf-8"))
    assert edited_result["audit"] is None
    assert edited_result["judge"] is None
    assert edited_result["manual_edit"]["edited"] is True
