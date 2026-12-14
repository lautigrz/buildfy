from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ats import AtsReport, Check
from src.main import build_payload, main
from src.schema import CompanyBrief, Profile, TailoredCV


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
