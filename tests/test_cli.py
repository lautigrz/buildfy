from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ats import AtsReport, Check
from src.main import build_payload, main
from src.pipeline.base import StageError, StageResult
from src.pipeline.job_analyzer import JobAnalysis
from src.pipeline.models import StageMetrics
from src.schema import CompanyBrief, Profile, TailoredCV
from src.tailor import TailorError


def test_build_payload_includes_contact(
    profile: Profile, tailored_cv: TailoredCV
) -> None:
    payload = build_payload(profile, tailored_cv)

    assert payload["personal"]["email"] == profile.personal.email
    assert payload["lang"] == "en"
    assert payload["summary"] == tailored_cv.summary


def test_cli_end_to_end_with_mocked_llm(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    out = tmp_path / "cv.pdf"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(out),
            "--profile",
            str(profile_path),
            "--keep-json",
        ]
    )

    assert code == 0
    assert out.is_file()

    json_path = out.with_suffix(".json")
    assert json_path.is_file()
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["personal"]["name"] == "Lucía Fernández"
    assert data["gaps"] == tailored_cv.gaps
    assert data["ats_keywords_matched"] == tailored_cv.ats_keywords_matched

    captured = capsys.readouterr().out
    assert "PDF generado:" in captured
    assert "Keywords cubiertas" in captured
    assert "Gaps detectados" in captured
    assert "Score ATS aproximado:" in captured
    assert "Verificación ATS: PASS" in captured


def test_cli_writes_result_json(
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
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["ats_passed"] is True
    assert 0 <= data["ats_score"] <= 100
    assert data["candidate_name"] == "Lucía Fernández"
    assert data["keywords"] == tailored_cv.ats_keywords_matched
    assert data["feedback"]["projects"][0]["name"] == "FleetPulse"
    assert data["feedback"]["technologies"]
    assert data["score_components"]
    assert sum(component["weight"] for component in data["score_components"]) == 100
    assert data["pdf_path"].endswith(".pdf")
    assert data["checks"]


def test_cli_emits_progress_events(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
            "--progress",
        ]
    )

    assert code == 0
    stderr = capsys.readouterr().err
    assert "@@PROGRESS" in stderr
    assert '"stage": "llm"' in stderr
    assert '"stage": "done"' in stderr


def test_cli_returns_one_when_ats_fails(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    monkeypatch.setattr(
        "src.main.verify_ats",
        lambda *args, **kwargs: AtsReport(
            checks=[Check("Keywords del puesto", False, "ausentes: Kubernetes")],
            matched_keywords=[],
            missing_keywords=["Kubernetes"],
        ),
    )

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
        ]
    )

    assert code == 1
    output = capsys.readouterr().out
    assert "Verificación ATS: FAIL" in output
    assert "Kubernetes" in output


def test_cli_passes_lang_and_model(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: dict = {}

    def fake_tailor(job, profile, **kwargs):
        received.update(kwargs)
        return tailored_cv

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
            "--lang",
            "en",
            "--provider",
            "gemini",
            "--model",
            "gemini-test",
        ]
    )

    assert code == 0
    assert received == {
        "provider": "gemini",
        "model": "gemini-test",
        "lang": "en",
    }


def test_cli_passes_company_and_writes_result(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brief = CompanyBrief(
        name="Acme",
        url="https://acme.example",
        researched=True,
        facts=["Construye herramientas de observabilidad."],
        source="https://acme.example",
    )
    received: dict = {}

    def fake_research(name, url, **kwargs):
        received["research"] = (name, url, kwargs)
        return brief

    def fake_tailor(job, profile, **kwargs):
        received["tailor"] = kwargs
        return tailored_cv

    monkeypatch.setattr("src.main.research_company", fake_research)
    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)
    result_path = tmp_path / "result.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
            "--company",
            "Acme",
            "--company-url",
            "https://acme.example",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert received["research"][0] == "Acme"
    assert received["research"][1] == "https://acme.example"
    assert received["tailor"]["company"] == brief

    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["company"]["name"] == "Acme"
    assert data["company"]["researched"] is True
    assert "Acme" in data["feedback"]["company"]["reason"]


def test_cli_company_research_failure_is_non_fatal(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    brief = CompanyBrief(
        name="Acme",
        url="https://acme.example",
        researched=False,
        error="sitio caído",
    )
    monkeypatch.setattr("src.main.research_company", lambda *args, **kwargs: brief)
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
            "--company",
            "Acme",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["company"]["researched"] is False
    assert "sitio caído" in data["feedback"]["company"]["reason"]


def test_cli_fails_without_api_key(
    profile_path: Path,
    job_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for variable in (
        "CV_PROVIDER",
        "CV_MODEL",
        "CV_BASE_URL",
        "OPENAI_BASE_URL",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENROUTER_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
        ]
    )

    assert code == 2
    assert "API key" in capsys.readouterr().err


def _sample_job_analysis(recommended_schema: str = "it") -> JobAnalysis:
    return JobAnalysis(
        role_title="Senior Python Backend Engineer",
        work_area="Backend Engineering",
        seniority="Senior",
        detected_lang="en",
        recommended_schema=recommended_schema,  # type: ignore[arg-type]
        responsibilities=["Build FastAPI microservices"],
        requirements=[
            {
                "id": "req-1",
                "text": "5+ years with Python and FastAPI",
                "category": "experience",
                "priority": "must_have",
                "canonical_terms": ["Python", "FastAPI"],
            },
            {
                "id": "req-2",
                "text": "Experience with Kubernetes",
                "category": "technical",
                "priority": "nice_to_have",
                "canonical_terms": ["Kubernetes"],
            },
        ],
        tools_and_technologies=["Python", "FastAPI", "PostgreSQL"],
        experience_required="5+ years",
        ats_keywords=["Python", "FastAPI", "PostgreSQL"],
    )


def _parse_progress_events(stderr: str) -> list[dict]:
    events = []
    for line in stderr.splitlines():
        if line.startswith("@@PROGRESS "):
            events.append(json.loads(line[len("@@PROGRESS "):]))
    return events


def test_cli_analyzes_job_emits_progress_and_writes_result_json(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    analysis = _sample_job_analysis("general")
    captured_call: dict = {}

    def fake_analyze(job_desc: str, **kwargs) -> StageResult[JobAnalysis]:
        captured_call["job_desc"] = job_desc
        captured_call["kwargs"] = kwargs
        return StageResult(
            data=analysis,
            metrics=StageMetrics(
                stage="job_analysis",
                provider="openai",
                model="gpt-4o-mini",
                elapsed_ms=145,
                cached=False,
                attempts=1,
            ),
        )

    monkeypatch.setattr("src.main.analyze_job", fake_analyze)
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
            "--provider",
            "openai",
            "--model",
            "gpt-4o-mini",
            "--progress",
            "--no-judge",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert captured_call["kwargs"]["provider"] == "openai"
    assert captured_call["kwargs"]["model"] == "gpt-4o-mini"
    assert captured_call["kwargs"]["cache"] is not None

    events = _parse_progress_events(capsys.readouterr().err)
    analyzing_events = [e for e in events if e["stage"] == "analyzing_job"]
    assert len(analyzing_events) == 2
    assert analyzing_events[0]["status"] == "active"
    assert analyzing_events[1]["status"] == "completed"
    assert analyzing_events[1]["cached"] is False
    assert analyzing_events[1]["duration_ms"] == 145
    assert "Senior Python Backend Engineer" in analyzing_events[1]["message"]

    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["job_analysis"]["role_title"] == "Senior Python Backend Engineer"
    assert data["job_analysis"]["recommended_schema"] == "general"
    assert len(data["job_analysis"]["requirements"]) == 2


def test_cli_emits_cached_analyzing_job_progress(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    analysis = _sample_job_analysis("it")
    monkeypatch.setattr(
        "src.main.analyze_job",
        lambda *args, **kwargs: StageResult(
            data=analysis,
            metrics=StageMetrics(
                stage="job_analysis",
                provider="openai",
                model="gpt-4o-mini",
                elapsed_ms=3,
                cached=True,
                attempts=0,
            ),
        ),
    )
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(profile_path),
            "--progress",
            "--no-judge",
        ]
    )

    assert code == 0
    events = _parse_progress_events(capsys.readouterr().err)
    analyzing_events = [e for e in events if e["stage"] == "analyzing_job"]
    assert analyzing_events[-1]["status"] == "cached"
    assert analyzing_events[-1]["cached"] is True
    assert analyzing_events[-1]["duration_ms"] == 3


def test_cli_job_analysis_failure_is_non_fatal_and_preserves_exit_codes(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def failing_analyze(*args, **kwargs):
        raise StageError("Fallo simulado de análisis")

    monkeypatch.setattr("src.main.analyze_job", failing_analyze)
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    result_path = tmp_path / "result.json"

    code_pass = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv-pass.pdf"),
            "--profile",
            str(profile_path),
            "--progress",
            "--no-judge",
            "--result-json",
            str(result_path),
        ]
    )
    assert code_pass == 0
    events = _parse_progress_events(capsys.readouterr().err)
    analyzing_events = [e for e in events if e["stage"] == "analyzing_job"]
    assert analyzing_events[-1]["status"] == "error"
    data = json.loads(result_path.read_text(encoding="utf-8"))
    assert data["job_analysis"] is None

    monkeypatch.setattr(
        "src.main.verify_ats",
        lambda *args, **kwargs: AtsReport(
            checks=[Check("Keywords del puesto", False, "ausentes: Kubernetes")],
            matched_keywords=[],
            missing_keywords=["Kubernetes"],
        ),
    )
    code_ats_fail = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv-fail.pdf"),
            "--profile",
            str(profile_path),
            "--no-judge",
        ]
    )
    assert code_ats_fail == 1

    monkeypatch.setattr(
        "src.main.tailor_cv",
        lambda *args, **kwargs: (_ for _ in ()).throw(TailorError("error fatal")),
    )
    code_error = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv-err.pdf"),
            "--profile",
            str(profile_path),
            "--no-judge",
        ]
    )
    assert code_error == 2
