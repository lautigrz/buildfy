from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ats import AtsReport, Check
from src.main import build_payload, main
from src.pipeline.base import StageError, StageResult
from src.pipeline.cache import StageCache
from src.pipeline.job_analyzer import JobAnalysis
from src.pipeline.models import StageMetrics
from src.profile_normalizer import normalize_profile, upgrade_profile_to_v2
from src.schema import CompanyBrief, Profile, TailoredBullet, TailoredCV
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
    assert data["traceability"] is not None
    assert data["traceability"]["entries"]


def test_cli_result_json_includes_traceability_entries_and_sources(
    profile: Profile,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    normalized = normalize_profile(upgrade_profile_to_v2(profile))
    v2_profile_path = tmp_path / "profile-v2.json"
    v2_profile_path.write_text(
        normalized.profile.model_dump_json(indent=2),
        encoding="utf-8",
    )

    exp0 = normalized.profile.experience[0]
    exp1 = normalized.profile.experience[1]
    exp2 = normalized.profile.experience[2]
    proj0 = normalized.profile.projects[0]
    skill_ids = [s.id for s in normalized.profile.skill_entries[:3] if s.id]

    assert exp0.id and exp0.achievements[0].id
    assert exp1.id and exp1.achievements[0].id
    assert exp2.id and exp2.achievements[0].id
    assert proj0.id
    assert skill_ids

    traced_cv = tailored_cv.model_copy(
        update={
            "summary_source_ids": [exp0.id, exp0.achievements[0].id],
            "experience": [
                tailored_cv.experience[0].model_copy(
                    update={
                        "source_experience_id": exp0.id,
                        "bullets": [
                            TailoredBullet(
                                text=b,
                                source_ids=[exp0.achievements[0].id],
                                keywords_used=["Python", "FastAPI"] if i == 0 else [],
                            )
                            for i, b in enumerate(tailored_cv.experience[0].bullet_texts)
                        ],
                    }
                ),
                tailored_cv.experience[1].model_copy(
                    update={
                        "source_experience_id": exp1.id,
                        "bullets": [
                            TailoredBullet(
                                text=b,
                                source_ids=[exp1.achievements[0].id],
                                keywords_used=[],
                            )
                            for b in tailored_cv.experience[1].bullet_texts
                        ],
                    }
                ),
                tailored_cv.experience[2].model_copy(
                    update={
                        "source_experience_id": exp2.id,
                        "bullets": [
                            TailoredBullet(
                                text=b,
                                source_ids=[exp2.achievements[0].id],
                                keywords_used=[],
                            )
                            for b in tailored_cv.experience[2].bullet_texts
                        ],
                    }
                ),
            ],
            "projects": [
                tailored_cv.projects[0].model_copy(
                    update={
                        "source_project_id": proj0.id,
                        "bullets": [
                            TailoredBullet(
                                text=b,
                                source_ids=[proj0.id],
                                keywords_used=["Redis"] if i == 1 else [],
                            )
                            for i, b in enumerate(tailored_cv.projects[0].bullet_texts)
                        ],
                    }
                )
            ],
            "skills": [
                tailored_cv.skills[0].model_copy(update={"source_skill_ids": skill_ids}),
                *tailored_cv.skills[1:],
            ],
        },
        deep=True,
    )

    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: traced_cv)
    result_path = tmp_path / "result.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "cv.pdf"),
            "--profile",
            str(v2_profile_path),
            "--no-judge",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    data = json.loads(result_path.read_text(encoding="utf-8"))
    traceability = data["traceability"]
    assert traceability is not None
    assert traceability["missing_source_ids"] == []
    assert traceability["entries"]

    sections = {entry["section"] for entry in traceability["entries"]}
    assert {"summary", "experience_bullet", "project_bullet", "skill_group"} <= sections

    exp_entries = [
        entry
        for entry in traceability["entries"]
        if entry["section"] == "experience_bullet"
    ]
    assert exp_entries[0]["keywords_used"] == ["Python", "FastAPI"]
    assert exp_entries[0]["sources"][0]["id"] == exp0.achievements[0].id
    assert exp_entries[0]["sources"][0]["kind"] == "achievement"
    assert exp_entries[0]["sources"][0]["text"] == exp0.achievements[0].text

    proj_entries = [
        entry
        for entry in traceability["entries"]
        if entry["section"] == "project_bullet"
    ]
    assert proj_entries[0]["sources"][0]["id"] == proj0.id
    assert proj_entries[0]["sources"][0]["kind"] == "project"

    skill_entries = [
        entry
        for entry in traceability["entries"]
        if entry["section"] == "skill_group"
    ]
    assert skill_entries[0]["sources"]
    assert all(src["kind"] == "skill" for src in skill_entries[0]["sources"])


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


def _make_fake_stage_client():
    class FakeStageClient:
        name = "openai"

        def __init__(self) -> None:
            self.calls: list[dict] = []

        def generate(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            model: str,
            schema,
            tool_name: str,
            tool_description: str,
            validation_error: str | None = None,
        ):
            self.calls.append({"tool_name": tool_name, "model": model})
            if tool_name == "submit_job_analysis":
                return schema.model_validate(
                    {
                        "role_title": "Senior Python Backend Engineer",
                        "work_area": "Backend Engineering",
                        "seniority": "Senior",
                        "detected_lang": "en",
                        "recommended_schema": "it",
                        "responsibilities": ["Build FastAPI microservices"],
                        "requirements": [
                            {
                                "id": "req-1",
                                "text": "Experience with Python and FastAPI",
                                "category": "technical",
                                "priority": "must_have",
                                "canonical_terms": ["Python", "FastAPI"],
                            },
                            {
                                "id": "req-2",
                                "text": "Kubernetes orchestration experience",
                                "category": "technical",
                                "priority": "nice_to_have",
                                "canonical_terms": ["Kubernetes"],
                            },
                        ],
                        "technical_knowledge": ["REST APIs"],
                        "soft_skills": [],
                        "tools_and_technologies": ["Python", "FastAPI", "Kubernetes"],
                        "experience_required": "5+ years",
                        "education_required": None,
                        "ats_keywords": ["Python", "FastAPI", "Kubernetes"],
                    }
                )
            if tool_name == "submit_profile_match":
                return schema.model_validate(
                    {
                        "resolutions": [
                            {
                                "requirement_id": "req-2",
                                "status": "related_non_equivalent",
                                "matched_source_ids": [],
                                "matched_terms": ["Docker"],
                                "rationale": "Tiene experiencia con Docker pero no con Kubernetes.",
                            }
                        ]
                    }
                )
            raise AssertionError(f"Unexpected tool_name: {tool_name}")

    return FakeStageClient()


def test_cli_analyze_only_outputs_report_and_progress(
    profile_path: Path,
    job_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_client = _make_fake_stage_client()
    cache_dir = tmp_path / ".cache"

    monkeypatch.setattr("src.main.StageCache", lambda: StageCache(root=cache_dir))
    monkeypatch.setattr(
        "src.pipeline.job_analyzer.resolve_provider",
        lambda provider, model: ("openai", model or "gpt-4o-mini"),
    )
    monkeypatch.setattr(
        "src.pipeline.job_analyzer.create_provider",
        lambda provider: fake_client,
    )
    monkeypatch.setattr(
        "src.pipeline.matcher.resolve_provider",
        lambda provider, model: ("openai", model or "gpt-4o-mini"),
    )
    monkeypatch.setattr(
        "src.pipeline.matcher.create_provider",
        lambda provider: fake_client,
    )

    result_path = tmp_path / "analyze-result.json"
    code = main(
        [
            "--analyze-only",
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--provider",
            "openai",
            "--model",
            "gpt-4o-mini",
            "--progress",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert [c["tool_name"] for c in fake_client.calls] == [
        "submit_job_analysis",
        "submit_profile_match",
    ]

    captured = capsys.readouterr()
    assert "Pre-análisis para:" in captured.out
    assert "Compatibilidad:" in captured.out
    assert "Esquema sugerido:" in captured.out

    events = _parse_progress_events(captured.err)
    stages = [e["stage"] for e in events]
    assert "loading" in stages
    assert "analyzing_job" in stages
    assert "matching" in stages
    assert stages[-1] == "done"
    assert any(
        e["stage"] == "matching" and e.get("status") == "completed"
        for e in events
    )

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["mode"] == "analyze_only"
    assert payload["job_analysis"]["role_title"] == "Senior Python Backend Engineer"
    match = payload["match_report"]
    assert 0 <= match["profile_fit_score"] <= 100
    assert match["fit_verdict"] in ("alto", "medio", "bajo")
    assert len(match["requirement_matches"]) == 2
    assert set(match["keyword_analysis"].keys()) >= {
        "exact",
        "equivalent",
        "semantic",
        "missing",
    }
    assert payload["schema_suggestion"]["schema_id"] == "it"
    assert "summary" in payload["schema_suggestion"]["sections"]


def test_cli_analyze_only_then_generate_reuses_stage_cache(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_client = _make_fake_stage_client()
    cache_dir = tmp_path / ".cache"

    monkeypatch.setattr("src.main.StageCache", lambda: StageCache(root=cache_dir))
    monkeypatch.setattr(
        "src.pipeline.job_analyzer.resolve_provider",
        lambda provider, model: ("openai", model or "gpt-4o-mini"),
    )
    monkeypatch.setattr(
        "src.pipeline.job_analyzer.create_provider",
        lambda provider: fake_client,
    )
    monkeypatch.setattr(
        "src.pipeline.matcher.resolve_provider",
        lambda provider, model: ("openai", model or "gpt-4o-mini"),
    )
    monkeypatch.setattr(
        "src.pipeline.matcher.create_provider",
        lambda provider: fake_client,
    )

    captured_tailor_kwargs: dict = {}

    def fake_tailor(job, profile, **kwargs):
        captured_tailor_kwargs.update(kwargs)
        return tailored_cv

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)

    analyze_code = main(
        [
            "--analyze-only",
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--provider",
            "openai",
            "--model",
            "gpt-4o-mini",
            "--progress",
        ]
    )
    assert analyze_code == 0
    assert len(fake_client.calls) == 2
    capsys.readouterr()

    out_pdf = tmp_path / "cv.pdf"
    gen_result_path = tmp_path / "gen-result.json"
    gen_code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--provider",
            "openai",
            "--model",
            "gpt-4o-mini",
            "--progress",
            "--no-judge",
            "--result-json",
            str(gen_result_path),
        ]
    )

    assert gen_code == 0
    assert out_pdf.is_file()
    # Etapas 1 y 2 deben leerse de caché sin llamadas adicionales al LLM.
    assert len(fake_client.calls) == 2

    events = _parse_progress_events(capsys.readouterr().err)
    analyzing_done = [
        e for e in events if e["stage"] == "analyzing_job" and e.get("status") != "active"
    ]
    matching_done = [
        e for e in events if e["stage"] == "matching" and e.get("status") != "active"
    ]
    assert analyzing_done[-1]["status"] == "cached"
    assert analyzing_done[-1]["cached"] is True
    assert matching_done[-1]["status"] == "cached"
    assert matching_done[-1]["cached"] is True

    assert "match_report" in captured_tailor_kwargs
    gen_payload = json.loads(gen_result_path.read_text(encoding="utf-8"))
    assert gen_payload["match_report"]["profile_fit_score"] >= 0


def test_cli_analyze_only_error_and_missing_out_return_two(
    profile_path: Path,
    job_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing_out_code = main(
        [
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
        ]
    )
    assert missing_out_code == 2
    assert "--out" in capsys.readouterr().err

    monkeypatch.setattr(
        "src.main.analyze_job",
        lambda *args, **kwargs: (_ for _ in ()).throw(StageError("Error en análisis")),
    )
    analyze_err_code = main(
        [
            "--analyze-only",
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--progress",
        ]
    )
    assert analyze_err_code == 2
    captured = capsys.readouterr()
    assert "Error en análisis" in captured.err
    events = _parse_progress_events(captured.err)
    assert any(
        e["stage"] == "analyzing_job" and e.get("status") == "error"
        for e in events
    )


def test_cli_no_audit_alias_matches_no_judge_and_populates_result_fields(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.main.tailor_cv", lambda *args, **kwargs: tailored_cv)
    result_path = tmp_path / "result-no-audit.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "no-audit.pdf"),
            "--profile",
            str(profile_path),
            "--no-audit",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["judge"] is None
    assert payload["audit"] is None
    assert payload["auto_repaired"] is False
    assert payload["auto_repair_attempts"] == 0
    assert payload["resolved_issues"] == []


def test_cli_formats_tailor_error_for_user(
    profile_path: Path,
    job_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        "src.main.tailor_cv",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            TailorError("repetición excesiva en resumen")
        ),
    )
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "err.pdf"),
            "--profile",
            str(profile_path),
            "--provider",
            "openai",
            "--model",
            "gpt-4o-mini",
            "--no-judge",
        ]
    )
    assert code == 2
    stderr = capsys.readouterr().err
    assert "openai/gpt-4o-mini" in stderr
    assert "no cumplió las reglas de contenido" in stderr
    assert "Detalle técnico: repetición excesiva en resumen" in stderr


def test_cli_uses_generate_cv_for_traceability_when_tailor_cv_is_default(
    profile: Profile,
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.pipeline.generator import CvGenerationOutput, build_traceability_report
    from src.pipeline.matcher import match_profile_to_job

    normalized = normalize_profile(upgrade_profile_to_v2(profile))
    exp_item = next(
        item for item in normalized.id_index.values() if item.kind == "experience"
    )
    traced_cv = tailored_cv.model_copy(deep=True)
    traced_cv.summary_source_ids = [exp_item.id]
    traced_cv.experience[0].source_experience_id = exp_item.id
    traced_cv.experience[0].bullets = [
        TailoredBullet(text=b, source_ids=[exp_item.id])
        for b in traced_cv.experience[0].bullet_texts
    ]

    job_analysis = JobAnalysis(
        role_title="Backend Engineer",
        seniority="senior",
        work_area="software_engineering",
        detected_lang="en",
        recommended_schema="it",
        ats_keywords=["Python"],
    )
    match_report = match_profile_to_job(
        job_analysis, normalized, use_llm=False, use_cache=False
    ).data

    monkeypatch.setattr(
        "src.main.analyze_job",
        lambda *args, **kwargs: StageResult(
            data=job_analysis,
            metrics=StageMetrics(
                stage="job_analysis", provider="stub", model="stub-model"
            ),
        ),
    )
    monkeypatch.setattr(
        "src.main.match_profile_to_job",
        lambda *args, **kwargs: StageResult(
            data=match_report,
            metrics=StageMetrics(
                stage="profile_matching", provider="stub", model="stub-model"
            ),
        ),
    )

    called: dict[str, bool] = {"generate_cv": False}

    def fake_generate_cv(*args, **kwargs):
        called["generate_cv"] = True
        traceability = build_traceability_report(traced_cv, normalized)
        return StageResult(
            data=CvGenerationOutput(cv=traced_cv, traceability=traceability),
            metrics=StageMetrics(
                stage="cv_generation", provider="stub", model="stub-model"
            ),
        )

    monkeypatch.setattr("src.main.generate_cv", fake_generate_cv)

    result_path = tmp_path / "result-traced.json"
    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "traced.pdf"),
            "--profile",
            str(profile_path),
            "--no-judge",
            "--result-json",
            str(result_path),
        ]
    )
    assert code == 0
    assert called["generate_cv"] is True
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    traceability = payload["traceability"]
    assert traceability["missing_source_ids"] == []
    summary_entry = next(
        e for e in traceability["entries"] if e["section"] == "summary"
    )
    assert [s["id"] for s in summary_entry["sources"]] == [exp_item.id]
    exp_bullet_entry = next(
        e for e in traceability["entries"] if e["section"] == "experience_bullet"
    )
    assert [s["id"] for s in exp_bullet_entry["sources"]] == [exp_item.id]
    assert "summary" not in traceability["untraced_items"]
