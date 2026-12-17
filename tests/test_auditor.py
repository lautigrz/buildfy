from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.ats import AtsReport, Check
from src.judge import (
    AtsJudgment,
    JudgeRubric,
    RequirementCheck,
    judgment_to_audit_report,
)
from src.pipeline import (
    AUDITOR_STAGE,
    AuditIssue,
    AuditReport,
    AuditRubric,
    CvAuditor,
    JobAnalysis,
    JobRequirement,
    KeywordAnalysis,
    KeywordMatchDetail,
    MatchReport,
    RequirementMatch,
    ScoreBreakdown,
    SelectionPlan,
    StageCache,
    StageModelConfig,
    audit_cv,
    build_traceability_report,
    calibrate_document_ats_score,
)
from src.providers import ProviderError
from src.schema import (
    Achievement,
    Certification,
    Education,
    Experience,
    Language,
    Personal,
    Profile,
    Project,
    Responsibility,
    SkillEntry,
    TailoredCV,
)


class StubAuditorClient:
    """Stub de LLMProvider para pruebas del auditor."""

    def __init__(self, responses: list[Any], *, name: str = "openai") -> None:
        self.name = name
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = "submit_cv_audit",
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "model": model,
                "schema": schema,
                "validation_error": validation_error,
                "tool_name": tool_name,
                "tool_description": tool_description,
            }
        )
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _v2_profile() -> Profile:
    return Profile(
        schema_version=2,
        personal=Personal(
            name="Lucía Fernández",
            email="lucia.fernandez@example.com",
            phone="+54 11 5555 1234",
            location="Buenos Aires, Argentina",
            linkedin="https://www.linkedin.com/in/luciafernandez",
            github="https://github.com/luciafernandez",
        ),
        summary_base=(
            "Backend engineer with 7 years of experience building Python and FastAPI "
            "microservices on AWS and PostgreSQL."
        ),
        experience=[
            Experience(
                id="exp_nimbus",
                company="Nimbus Labs",
                title="Senior Backend Engineer",
                start="2022-03",
                end=None,
                location="Buenos Aires, Argentina (Remote)",
                achievements=[
                    Achievement(
                        id="ach_nimbus_1",
                        text="Migrated monolithic Django API to FastAPI microservices, cutting p95 latency by 38%.",
                        tags=["Python", "FastAPI", "Django"],
                        metrics=["38%"],
                    ),
                    Achievement(
                        id="ach_nimbus_2",
                        text="Operated GitHub Actions CI/CD pipelines with Docker and PostgreSQL on AWS.",
                        tags=["CI/CD", "GitHub Actions", "Docker", "PostgreSQL", "AWS"],
                    ),
                ],
                responsibilities=[
                    Responsibility(
                        id="resp_nimbus_1",
                        text="Integrated basic Redis caching and mentored 4 junior backend engineers.",
                        tags=["Redis", "Mentoring"],
                    )
                ],
            ),
            Experience(
                id="exp_acme",
                company="Acme Retail",
                title="Backend Engineer",
                start="2019-06",
                end="2022-02",
                location="Buenos Aires, Argentina",
                achievements=[
                    Achievement(
                        id="ach_acme_1",
                        text="Built Flask REST APIs with PostgreSQL serving 120 retail stores.",
                        tags=["Python", "Flask", "PostgreSQL"],
                        metrics=["120 stores"],
                    ),
                    Achievement(
                        id="ach_acme_2",
                        text="Automated billing reconciliation jobs reducing 15 hours per week.",
                        tags=["Python", "PostgreSQL"],
                        metrics=["15 hours"],
                    ),
                ],
                responsibilities=[
                    Responsibility(
                        id="resp_acme_1",
                        text="Maintained Docker containers in AWS ECS.",
                        tags=["Docker", "AWS"],
                    )
                ],
            ),
        ],
        projects=[
            Project(
                id="proj_fleet",
                name="FleetPulse",
                description="Real-time fleet tracking API for logistics teams.",
                technologies=["Python", "FastAPI", "PostgreSQL", "Docker"],
                link="https://github.com/luciafernandez/fleetpulse",
                highlights=["Processes telemetry from 300 vehicles with FastAPI."],
            )
        ],
        skill_entries=[
            SkillEntry(
                id="skill_py",
                name="Python",
                category="languages",
                proficiency="proven",
                evidence_ids=["ach_nimbus_1", "ach_acme_1", "proj_fleet"],
            ),
            SkillEntry(
                id="skill_fastapi",
                name="FastAPI",
                category="frameworks",
                proficiency="proven",
                evidence_ids=["ach_nimbus_1", "proj_fleet"],
            ),
            SkillEntry(
                id="skill_pg",
                name="PostgreSQL",
                category="databases",
                proficiency="proven",
                evidence_ids=["ach_nimbus_2", "ach_acme_1", "proj_fleet"],
            ),
            SkillEntry(
                id="skill_docker",
                name="Docker",
                category="cloud",
                proficiency="proven",
                evidence_ids=["ach_nimbus_2", "resp_acme_1", "proj_fleet"],
            ),
            SkillEntry(
                id="skill_aws",
                name="AWS",
                category="cloud",
                proficiency="proven",
                evidence_ids=["ach_nimbus_2", "resp_acme_1"],
            ),
            SkillEntry(
                id="skill_redis",
                name="Redis",
                category="databases",
                proficiency="basic",
                evidence_ids=["resp_nimbus_1"],
            ),
        ],
        education=[
            Education(
                id="edu_utn",
                institution="Universidad Tecnológica Nacional",
                degree="BSc in Information Systems Engineering",
                dates="2013 - 2019",
                location="Córdoba, Argentina",
            )
        ],
        certifications=[
            Certification(
                id="cert_aws",
                name="AWS Certified Solutions Architect - Associate",
                issuer="Amazon Web Services",
                date="2023",
            )
        ],
        languages=[
            Language(id="lang_es", name="Spanish", level="Native"),
            Language(id="lang_en", name="English", level="C1"),
        ],
    )


def _sample_job_analysis() -> JobAnalysis:
    return JobAnalysis(
        role_title="Senior Backend Engineer",
        work_area="Backend Engineering",
        seniority="Senior",
        detected_lang="en",
        recommended_schema="it",
        responsibilities=[
            "Design and operate Python FastAPI microservices",
            "Maintain CI/CD pipelines and PostgreSQL schemas",
        ],
        requirements=[
            JobRequirement(
                id="req-1",
                text="Python and FastAPI microservices experience",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI", "microservices"],
            ),
            JobRequirement(
                id="req-2",
                text="PostgreSQL, Docker, AWS and CI/CD",
                category="technical",
                priority="must_have",
                canonical_terms=["PostgreSQL", "Docker", "AWS", "CI/CD"],
            ),
            JobRequirement(
                id="req-3",
                text="Kubernetes orchestration",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Kubernetes"],
            ),
        ],
        technical_knowledge=["microservices", "CI/CD"],
        tools_and_technologies=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "Redis"],
        ats_keywords=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "CI/CD", "Kubernetes"],
    )


def _sample_match_report() -> MatchReport:
    return MatchReport(
        profile_fit_score=86,
        fit_verdict="alto",
        requirement_matches=[
            RequirementMatch(
                requirement_id="req-1",
                requirement_text="Python and FastAPI microservices experience",
                priority="must_have",
                status="direct",
                matched_source_ids=["exp_nimbus", "ach_nimbus_1", "skill_py", "skill_fastapi"],
                matched_terms=["Python", "FastAPI", "microservices"],
            ),
            RequirementMatch(
                requirement_id="req-2",
                requirement_text="PostgreSQL, Docker, AWS and CI/CD",
                priority="must_have",
                status="direct",
                matched_source_ids=["ach_nimbus_2", "skill_pg", "skill_docker", "skill_aws"],
                matched_terms=["PostgreSQL", "Docker", "AWS", "CI/CD"],
            ),
            RequirementMatch(
                requirement_id="req-3",
                requirement_text="Kubernetes orchestration",
                priority="nice_to_have",
                status="missing",
                matched_source_ids=[],
                matched_terms=[],
                allows_skill_claim=False,
            ),
        ],
        breakdown=ScoreBreakdown(
            must_have_ratio=1.0,
            nice_to_have_ratio=0.0,
            keyword_coverage_ratio=0.8571,
            direct_count=2,
            missing_count=1,
        ),
        selection_plan=SelectionPlan(
            experience_ids=["exp_nimbus", "exp_acme"],
            achievement_ids=["ach_nimbus_1", "ach_nimbus_2", "ach_acme_1"],
            responsibility_ids=["resp_nimbus_1", "resp_acme_1"],
            project_ids=["proj_fleet"],
            certification_ids=["cert_aws"],
            skill_ids=["skill_py", "skill_fastapi", "skill_pg", "skill_docker", "skill_aws", "skill_redis"],
        ),
        missing_must_haves=[],
        context_only_terms=[],
        keyword_analysis=KeywordAnalysis(
            exact=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "CI/CD"],
            missing=["Kubernetes"],
            details=[
                KeywordMatchDetail(
                    keyword="Python",
                    category="exact",
                    evidence_ids=["ach_nimbus_1", "skill_py"],
                ),
                KeywordMatchDetail(
                    keyword="Kubernetes",
                    category="missing",
                    evidence_ids=[],
                ),
            ],
        ),
    )


def _clean_cv() -> TailoredCV:
    return TailoredCV.model_validate(
        {
            "lang": "en",
            "summary": (
                "Backend engineer with 7 years of experience building Python and FastAPI "
                "microservices on AWS and PostgreSQL."
            ),
            "summary_source_ids": ["exp_nimbus", "skill_py", "skill_fastapi", "skill_aws", "skill_pg"],
            "experience": [
                {
                    "company": "Nimbus Labs",
                    "title": "Senior Backend Engineer",
                    "start": "2022-03",
                    "end": None,
                    "location": "Buenos Aires, Argentina (Remote)",
                    "source_experience_id": "exp_nimbus",
                    "bullets": [
                        {
                            "text": "Migrated Django monolith to FastAPI microservices in Python, cutting p95 latency by 38%.",
                            "source_ids": ["ach_nimbus_1"],
                            "keywords_used": ["Python", "FastAPI"],
                        },
                        {
                            "text": "Operated GitHub Actions CI/CD pipelines with Docker and PostgreSQL on AWS.",
                            "source_ids": ["ach_nimbus_2"],
                            "keywords_used": ["CI/CD", "Docker", "PostgreSQL", "AWS"],
                        },
                        {
                            "text": "Integrated basic Redis caching and mentored 4 junior backend engineers.",
                            "source_ids": ["resp_nimbus_1"],
                            "keywords_used": [],
                        },
                    ],
                },
                {
                    "company": "Acme Retail",
                    "title": "Backend Engineer",
                    "start": "2019-06",
                    "end": "2022-02",
                    "location": "Buenos Aires, Argentina",
                    "source_experience_id": "exp_acme",
                    "bullets": [
                        {
                            "text": "Built Flask REST APIs with Python and PostgreSQL for 120 retail stores.",
                            "source_ids": ["ach_acme_1"],
                            "keywords_used": ["Python", "PostgreSQL"],
                        },
                        {
                            "text": "Automated billing reconciliation jobs, saving 15 hours weekly.",
                            "source_ids": ["ach_acme_2"],
                            "keywords_used": [],
                        },
                        {
                            "text": "Maintained Docker containers deployed in AWS ECS.",
                            "source_ids": ["resp_acme_1"],
                            "keywords_used": ["Docker", "AWS"],
                        },
                    ],
                },
            ],
            "projects": [
                {
                    "name": "FleetPulse",
                    "description": "Real-time fleet tracking API for logistics teams.",
                    "technologies": ["Python", "FastAPI", "PostgreSQL", "Docker"],
                    "link": "https://github.com/luciafernandez/fleetpulse",
                    "source_project_id": "proj_fleet",
                    "bullets": [
                        {
                            "text": "Processes telemetry from 300 vehicles using FastAPI and PostgreSQL.",
                            "source_ids": ["proj_fleet"],
                            "keywords_used": ["FastAPI", "PostgreSQL"],
                        }
                    ],
                }
            ],
            "skills": [
                {
                    "category": "Languages & Frameworks",
                    "items": ["Python", "FastAPI"],
                    "source_skill_ids": ["skill_py", "skill_fastapi"],
                },
                {
                    "category": "Cloud & Databases",
                    "items": ["PostgreSQL", "Docker", "AWS"],
                    "source_skill_ids": ["skill_pg", "skill_docker", "skill_aws"],
                },
            ],
            "education": [
                {
                    "institution": "Universidad Tecnológica Nacional",
                    "degree": "BSc in Information Systems Engineering",
                    "dates": "2013 - 2019",
                    "location": "Córdoba, Argentina",
                }
            ],
            "certifications": [
                {
                    "name": "AWS Certified Solutions Architect - Associate",
                    "issuer": "Amazon Web Services",
                    "date": "2023",
                }
            ],
            "languages": [
                {"name": "Spanish", "level": "Native"},
                {"name": "English", "level": "C1"},
            ],
            "ats_keywords_matched": ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "CI/CD"],
            "gaps": ["Kubernetes"],
        }
    )


def _passing_ats_report() -> AtsReport:
    return AtsReport(
        checks=[
            Check("Texto extraíble", True),
            Check("Longitud (1 página)", True, "1 página(s)"),
            Check("Datos de contacto", True),
            Check("Orden de secciones", True),
            Check("Keywords del puesto", True),
            Check("Salud de texto y glifos", True, "sin glifos corruptos ni tokens colapsados"),
            Check("Orden de lectura", True, "6 secciones en orden secuencial"),
            Check("Hipervínculos clicables", True, "3/3 enlaces verificados"),
            Check("Sin dependencia gráfica", True, "sin imágenes raster embebidas"),
        ],
        matched_keywords=["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "CI/CD"],
        missing_keywords=[],
        gaps=["Kubernetes"],
    )


def _clean_llm_payload() -> dict[str, Any]:
    return {
        "rubric": {
            "fidelity_score": 39,
            "ats_clarity_score": 28,
            "relevance_coverage_score": 18,
            "grammar_style_score": 9,
        },
        "issues": [],
        "summary": "CV fiel al perfil, bien trazado por source_ids y optimizado para lectura ATS.",
        "recommendations": [
            "Mantener las métricas exactas respaldadas por el perfil.",
        ],
    }


def test_auditor_clean_cv_with_mock_llm_and_cache(tmp_path: Path) -> None:
    profile = _v2_profile()
    cv = _clean_cv()
    job_analysis = _sample_job_analysis()
    match_report = _sample_match_report()
    traceability = build_traceability_report(cv, profile)
    ats_report = _passing_ats_report()

    client = StubAuditorClient([_clean_llm_payload()])
    cache = StageCache(tmp_path / "cache")

    first = audit_cv(
        cv,
        profile,
        job_analysis,
        match_report=match_report,
        traceability=traceability,
        ats_report=ats_report,
        pdf_text="Lucía Fernández\nBackend engineer with 7 years of experience...",
        client=client,
        cache=cache,
    )

    assert first.metrics.stage == AUDITOR_STAGE
    assert first.metrics.cached is False
    assert first.metrics.attempts == 1
    assert len(client.calls) == 1
    assert client.calls[0]["tool_name"] == "submit_cv_audit"

    report = first.data
    assert report.evaluated is True
    assert report.passed is True
    assert report.cached is False
    assert report.caps_applied == []
    assert not any(issue.severity == "critical" for issue in report.issues)
    assert report.document_ats_score >= 85
    assert report.document_ats_score != match_report.profile_fit_score

    # Segunda ejecución con mismo StageCache debe devolver hit de caché sin volver a llamar al LLM.
    second = audit_cv(
        cv,
        profile,
        job_analysis,
        match_report=match_report,
        traceability=traceability,
        ats_report=ats_report,
        pdf_text="Lucía Fernández\nBackend engineer with 7 years of experience...",
        client=client,
        cache=cache,
    )
    assert second.metrics.cached is True
    assert second.data.cached is True
    assert second.data.document_ats_score == report.document_ats_score
    assert len(client.calls) == 1
    assert any((tmp_path / "cache" / AUDITOR_STAGE).glob("*.json"))


def test_auditor_catches_basic_skill_exaggeration() -> None:
    profile = _v2_profile()
    raw = _clean_cv().model_dump()
    raw["experience"][0]["bullets"][2]["text"] = (
        "Architected advanced Redis clustering across regions as specialist."
    )
    cv = TailoredCV.model_validate(raw)

    result = audit_cv(
        cv,
        profile,
        _sample_job_analysis(),
        match_report=_sample_match_report(),
        use_llm=False,
    )

    report = result.data
    assert report.passed is False
    assert any(
        issue.severity == "critical" and issue.category == "exaggeration"
        for issue in report.issues
    )
    assert any("critical_exaggeration" in cap for cap in report.caps_applied)
    assert report.document_ats_score <= 45


def test_auditor_catches_omitted_relevant_experience() -> None:
    profile = _v2_profile()
    raw = _clean_cv().model_dump()
    # Quitamos exp_nimbus (Nimbus Labs), que respalda must_have req-1 (FastAPI/microservices) y req-2 (CI/CD)
    raw["experience"] = [raw["experience"][1]]
    raw["summary_source_ids"] = ["skill_py", "skill_pg", "skill_aws"]
    cv = TailoredCV.model_validate(raw)

    result = audit_cv(
        cv,
        profile,
        _sample_job_analysis(),
        match_report=_sample_match_report(),
        use_llm=False,
    )

    report = result.data
    assert report.passed is False
    assert any(
        issue.severity == "critical" and issue.category == "omission"
        for issue in report.issues
    )
    assert any("critical_omission" in cap for cap in report.caps_applied)
    assert report.document_ats_score <= 55


def test_auditor_catches_temporal_date_contradictions() -> None:
    profile = _v2_profile()

    # Caso 1: fecha alterada contra el perfil y rango invertido
    raw = _clean_cv().model_dump()
    raw["experience"][1]["start"] = "2023-06"
    raw["experience"][1]["end"] = "2022-02"
    cv_inverted = TailoredCV.model_validate(raw)

    res1 = audit_cv(cv_inverted, profile, _sample_job_analysis(), use_llm=False)
    assert res1.data.passed is False
    contradictions = [
        i for i in res1.data.issues
        if i.severity == "critical" and i.category == "contradiction"
    ]
    assert len(contradictions) >= 2
    assert res1.data.document_ats_score <= 40

    # Caso 2: omitir fecha de fin en un trabajo finalizado (end=None cuando en perfil terminó en 2022-02)
    raw_open = _clean_cv().model_dump()
    raw_open["experience"][1]["end"] = None
    cv_open = TailoredCV.model_validate(raw_open)
    res2 = audit_cv(cv_open, profile, _sample_job_analysis(), use_llm=False)
    assert res2.data.passed is False
    assert any(
        i.severity == "critical" and i.category == "contradiction"
        for i in res2.data.issues
    )


def test_auditor_catches_fabrication_invalid_source_id_and_keyword_stuffing() -> None:
    profile = _v2_profile()
    match_report = _sample_match_report()

    # 1. Información inventada + source_id inexistente + contaminación cruzada
    raw_fab = _clean_cv().model_dump()
    raw_fab["experience"][0]["bullets"][0]["source_ids"] = ["ach_inexistente", "ach_acme_1"]
    raw_fab["experience"][0]["bullets"][1]["text"] = (
        "Operated GitHub Actions CI/CD pipelines cutting costs by 99%."
    )
    raw_fab["skills"][0]["items"].append("Rust")
    cv_fab = TailoredCV.model_validate(raw_fab)

    res_fab = audit_cv(
        cv_fab,
        profile,
        _sample_job_analysis(),
        match_report=match_report,
        use_llm=False,
    )
    assert res_fab.data.passed is False
    fab_issues = [
        i for i in res_fab.data.issues
        if i.severity == "critical" and i.category == "fabrication"
    ]
    assert any("ach_inexistente" in i.explanation for i in fab_issues)
    assert any("contaminación cruzada" in i.explanation for i in fab_issues)
    assert any("99%" in i.explanation for i in fab_issues)
    assert any("Rust" in i.explanation for i in fab_issues)
    assert any("critical_fabrication" in c for c in res_fab.data.caps_applied)

    # 2. Keyword stuffing
    raw_stuff = _clean_cv().model_dump()
    raw_stuff["summary"] = (
        "Python developer using Python and Python with Python for Python microservices."
    )
    cv_stuff = TailoredCV.model_validate(raw_stuff)
    res_stuff = audit_cv(
        cv_stuff,
        profile,
        _sample_job_analysis(),
        match_report=match_report,
        use_llm=False,
    )
    assert res_stuff.data.passed is False
    assert any(
        i.severity == "critical" and i.category == "keyword_stuffing"
        for i in res_stuff.data.issues
    )
    assert any("critical_keyword_stuffing" in c for c in res_stuff.data.caps_applied)


def test_auditor_deterministic_score_calibration_and_ats_hard_caps() -> None:
    profile = _v2_profile()
    cv = _clean_cv()
    client = StubAuditorClient([_clean_llm_payload()])

    failing_ats = AtsReport(
        checks=[
            Check("Texto extraíble", True),
            Check("Longitud (1 página)", False, "2 página(s)"),
            Check("Orden de lectura", False, "encabezados intercalados"),
        ],
        matched_keywords=["Python", "FastAPI"],
        missing_keywords=[],
    )

    result = audit_cv(
        cv,
        profile,
        _sample_job_analysis(),
        match_report=_sample_match_report(),
        ats_report=failing_ats,
        client=client,
    )

    report = result.data
    assert report.passed is False
    assert report.document_ats_score <= 40
    assert any("ats_hard_failure:Longitud (1 página) (max 40)" == c for c in report.caps_applied)
    assert any("ats_hard_failure:Orden de lectura (max 55)" == c for c in report.caps_applied)
    assert any(
        i.severity == "critical" and i.category == "ats_structure"
        for i in report.issues
    )

    # Chequeo directo de calibrate_document_ats_score
    score, passed, caps = calibrate_document_ats_score(
        [
            AuditIssue(
                severity="warning",
                category="grammar_style",
                location="summary",
                explanation="Adjetivo de relleno.",
            )
        ],
        base_score=95,
    )
    assert passed is True
    assert score == 90
    assert caps == []


def test_auditor_offline_fallback_and_stage_model_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _v2_profile()
    cv = _clean_cv()

    # Error controlado del proveedor LLM: no aborta y devuelve reporte determinístico válido
    failing_client = StubAuditorClient([ProviderError("rate limit")])
    auditor = CvAuditor(
        client=failing_client,
        stage_overrides={
            AUDITOR_STAGE: StageModelConfig(provider="custom", model="audit-model-v1")
        },
    )
    res_fallback = auditor.audit(
        cv,
        profile,
        _sample_job_analysis(),
        match_report=_sample_match_report(),
        ats_report=_passing_ats_report(),
    )
    assert failing_client.calls[0]["model"] == "audit-model-v1"
    assert res_fallback.data.evaluated is True
    assert res_fallback.data.passed is True
    assert res_fallback.data.error is not None
    assert "rate limit" in res_fallback.data.error

    # Sin API keys en el entorno, use_llm=True hace fallback amigable a modo determinístico
    for var in (
        "CV_PROVIDER",
        "CV_MODEL",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "OPENROUTER_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)
    res_no_key = audit_cv(
        cv,
        profile,
        _sample_job_analysis(),
        match_report=_sample_match_report(),
        ats_report=_passing_ats_report(),
    )
    assert res_no_key.data.evaluated is True
    assert res_no_key.data.passed is True
    assert res_no_key.data.provider == "deterministic"
    assert res_no_key.data.error is not None


def test_judgment_to_audit_report_compatibility() -> None:
    judgment = AtsJudgment(
        evaluated=True,
        score=65,
        verdict="medio",
        rubric=JudgeRubric(
            must_have_score=25,
            experience_score=20,
            skills_keywords_score=12,
            clarity_fit_score=8,
        ),
        must_have=[
            RequirementCheck(requirement="Python", status="met", evidence="Nimbus Labs"),
            RequirementCheck(requirement="Kubernetes", status="missing", evidence=None),
        ],
        nice_to_have=[
            RequirementCheck(requirement="GraphQL", status="missing", evidence=None),
        ],
        summary="Falta requisito excluyente Kubernetes.",
        recommendations=["Agregar Kubernetes solo si tenés experiencia real."],
        provider="stub",
        model="stub-model",
    )
    converted = judgment_to_audit_report(judgment)
    assert isinstance(converted, AuditReport)
    assert converted.evaluated is True
    assert converted.document_ats_score == 65
    assert converted.passed is False
    assert "judge_missing_must_have_1 (max 65)" in converted.caps_applied
    assert any(
        i.severity == "critical" and i.category == "omission"
        for i in converted.issues
    )


def test_audit_llm_output_deduplicates_and_truncates_recommendations() -> None:
    from src.pipeline.auditor import _AuditLLMOutput

    parsed = _AuditLLMOutput.model_validate(
        {
            "rubric": {
                "fidelity_score": 35,
                "ats_clarity_score": 20,
                "relevance_coverage_score": 20,
                "grammar_style_score": 8,
            },
            "issues": [],
            "summary": "CV sólido y trazable.",
            "recommendations": [f"Recomendación {i}" for i in range(9)]
            + ["recomendación 0", "   "],
        }
    )
    assert len(parsed.recommendations) == 6
    assert parsed.recommendations[0] == "Recomendación 0"


def test_deterministic_audit_treats_ongoing_end_strings_and_none_as_equivalent() -> None:
    from src.pipeline.auditor import _check_temporal_contradictions
    from src.profile_normalizer import normalize_profile

    profile = _v2_profile()
    profile.experience[0].end = "Actualidad"
    normalized = normalize_profile(profile)

    cv_none_end = _clean_cv()
    cv_none_end.experience[0].end = None
    issues_none = _check_temporal_contradictions(cv_none_end, normalized)
    assert not any(".end" in i.location for i in issues_none)

    cv_present_end = _clean_cv()
    cv_present_end.experience[0].end = "Present"
    issues_present = _check_temporal_contradictions(cv_present_end, normalized)
    assert not any(".end" in i.location for i in issues_present)

    cv_wrong_end = _clean_cv()
    cv_wrong_end.experience[0].end = "2023-05"
    issues_wrong = _check_temporal_contradictions(cv_wrong_end, normalized)
    assert any(
        i.severity == "critical"
        and i.category == "contradiction"
        and "experience[0].end" in i.location
        for i in issues_wrong
    )
