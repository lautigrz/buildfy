from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError
from pypdf import PdfReader

from src.ats import extract_text, verify_ats
from src.feedback import build_feedback
from src.main import build_payload
from src.pipeline import (
    GENERATOR_STAGE,
    CvGenerationOutput,
    CvGenerator,
    GeneratorError,
    JobAnalysis,
    JobRequirement,
    KeywordAnalysis,
    KeywordMatchDetail,
    MatchReport,
    RequirementMatch,
    ScoreBreakdown,
    SelectionPlan,
    StageCache,
    build_generator_system_prompt,
    build_generator_user_prompt,
    build_traceability_report,
    generate_cv,
    validate_provenance,
)
from src.profile_normalizer import normalize_profile
from src.render import _serialize_for_typst, render_cv_single_page, typst_available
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
    TailoredBullet,
    TailoredCV,
    TraceabilityReport,
    bullet_source_ids,
    bullet_text,
)
from src.tailor import ProfileMismatchError, validate_against_profile


class StubGeneratorClient:
    """Stub de LLMProvider para pruebas del generador trazable."""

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
        tool_name: str = "submit_cv",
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
            ),
            Project(
                id="proj_notes",
                name="NoteSync",
                description="Lightweight markdown notes sync utility.",
                technologies=["Python"],
                highlights=["CLI synchronization across devices."],
            ),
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


def _sample_job_description() -> str:
    return (
        "Senior Backend Engineer (Python / FastAPI). "
        "Build microservices with FastAPI, PostgreSQL, Docker and AWS. "
        "CI/CD with GitHub Actions. Basic Redis caching is a plus. "
        "Kubernetes is nice to have."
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
            project_ids=["proj_fleet", "proj_notes"],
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


def _traceable_cv_dict() -> dict[str, Any]:
    return {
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
                "items": ["AWS", "Docker", "PostgreSQL", "Redis"],
                "source_skill_ids": ["skill_aws", "skill_docker", "skill_pg", "skill_redis"],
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


def test_tailored_bullet_and_helpers_backward_compatible() -> None:
    bullet = TailoredBullet(
        text="  Built FastAPI API  ",
        source_ids=[" ach_1 ", "ach_1", ""],
        keywords_used=["FastAPI", "FastAPI", " "],
    )
    assert bullet.text == "Built FastAPI API"
    assert bullet.source_ids == ["ach_1"]
    assert bullet.keywords_used == ["FastAPI"]
    assert bullet_text(bullet) == "Built FastAPI API"
    assert bullet_text("Plain string bullet") == "Plain string bullet"
    assert bullet_source_ids(bullet) == ["ach_1"]
    assert bullet_source_ids("Plain string bullet") == []

    with pytest.raises(ValidationError, match="vacío"):
        TailoredBullet(text="   ")


def test_validate_provenance_rejects_nonexistent_source_ids() -> None:
    profile = _v2_profile()
    base = _traceable_cv_dict()

    # 1) summary_source_ids inexistente
    bad_summary = copy.deepcopy(base)
    bad_summary["summary_source_ids"].append("ach_ghost")
    cv = TailoredCV.model_validate(bad_summary)
    with pytest.raises(ProfileMismatchError, match="ach_ghost"):
        validate_provenance(cv, profile, require_traceability=True)

    # 2) experience bullet source_id inexistente
    bad_exp_bullet = copy.deepcopy(base)
    bad_exp_bullet["experience"][0]["bullets"][0]["source_ids"] = ["ach_missing"]
    cv2 = TailoredCV.model_validate(bad_exp_bullet)
    with pytest.raises(ProfileMismatchError, match="ach_missing"):
        validate_provenance(cv2, profile, require_traceability=True)

    # 3) source_experience_id inexistente
    bad_exp_id = copy.deepcopy(base)
    bad_exp_id["experience"][0]["source_experience_id"] = "exp_ghost"
    cv3 = TailoredCV.model_validate(bad_exp_id)
    with pytest.raises(ProfileMismatchError, match="exp_ghost"):
        validate_provenance(cv3, profile, require_traceability=True)

    # 4) source_skill_ids inexistente
    bad_skill = copy.deepcopy(base)
    bad_skill["skills"][0]["source_skill_ids"].append("skill_ghost")
    cv4 = TailoredCV.model_validate(bad_skill)
    with pytest.raises(ProfileMismatchError, match="skill_ghost"):
        validate_provenance(cv4, profile, require_traceability=True)


def test_validate_provenance_rejects_cross_experience_contamination() -> None:
    profile = _v2_profile()
    job_desc = _sample_job_description()

    # exp_nimbus bullet citing achievement from exp_acme
    contaminated = _traceable_cv_dict()
    contaminated["experience"][0]["bullets"][0]["source_ids"] = ["ach_acme_1"]
    cv = TailoredCV.model_validate(contaminated)

    with pytest.raises(ProfileMismatchError, match="contaminación cruzada"):
        validate_against_profile(cv, profile, job_desc, require_traceability=True)

    # exp_nimbus bullet citing exp_acme itself
    contaminated_parent = _traceable_cv_dict()
    contaminated_parent["experience"][0]["bullets"][1]["source_ids"] = ["exp_acme"]
    cv_parent = TailoredCV.model_validate(contaminated_parent)
    with pytest.raises(ProfileMismatchError, match="contaminación cruzada"):
        validate_provenance(cv_parent, profile)

    # exp_nimbus bullet citing a project id instead of its own experience IDs
    contaminated_proj = _traceable_cv_dict()
    contaminated_proj["experience"][0]["bullets"][0]["source_ids"] = ["proj_fleet"]
    cv_proj = TailoredCV.model_validate(contaminated_proj)
    with pytest.raises(ProfileMismatchError, match="no pertenece a esa experiencia"):
        validate_provenance(cv_proj, profile)


def test_validate_provenance_rejects_cross_project_contamination() -> None:
    profile = _v2_profile()
    contaminated = _traceable_cv_dict()
    contaminated["projects"][0]["bullets"][0]["source_ids"] = ["proj_notes"]
    cv = TailoredCV.model_validate(contaminated)

    with pytest.raises(ProfileMismatchError, match="contaminación cruzada en proyecto"):
        validate_provenance(cv, profile)


@pytest.mark.parametrize(
    "exaggerated_text",
    [
        "Experto en Redis para sistemas distribuidos.",
        "Dominio avanzado de Redis en producción.",
        "Arquitecto de soluciones basadas en Redis.",
        "Lideró la implementación de Redis en microservicios.",
        "Maestría en Redis para alta disponibilidad.",
        "Desarrollador senior en Redis y caché.",
    ],
)
def test_validate_provenance_rejects_basic_skill_overstatement(
    exaggerated_text: str,
) -> None:
    profile = _v2_profile()
    data = _traceable_cv_dict()
    data["experience"][0]["bullets"][2]["text"] = exaggerated_text
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="Redis.*basic"):
        validate_provenance(cv, profile)


def test_validate_provenance_rejects_basic_skill_overstatement_in_skills_section() -> None:
    profile = _v2_profile()
    data = _traceable_cv_dict()
    data["skills"][1]["category"] = "Cloud y Bases de Datos Avanzado"
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="Redis.*basic"):
        validate_provenance(cv, profile)


def test_validate_provenance_allows_honest_basic_skill_and_proven_leadership() -> None:
    profile = _v2_profile()
    data = _traceable_cv_dict()
    # Leadership on proven Python/FastAPI in bullet 1, modest basic Redis in bullet 3
    data["experience"][0]["bullets"][0]["text"] = (
        "Lideró la migración en Python y FastAPI reduciendo latencia p95 en 38%."
    )
    data["experience"][0]["bullets"][2]["text"] = (
        "Integró Redis de forma básica para caché temporal."
    )
    cv = TailoredCV.model_validate(data)

    validate_provenance(cv, profile, require_traceability=True)


def test_build_traceability_report_pairs_all_sections_to_mother_cv() -> None:
    profile = _v2_profile()
    normalized = normalize_profile(profile)
    cv = TailoredCV.model_validate(_traceable_cv_dict())

    report = build_traceability_report(cv, normalized)

    assert isinstance(report, TraceabilityReport)
    assert report.all_traced is True
    assert report.missing_source_ids == []
    assert report.untraced_items == []

    summary_entries = report.by_section("summary")
    assert len(summary_entries) == 1
    assert summary_entries[0].source_ids == [
        "exp_nimbus",
        "skill_py",
        "skill_fastapi",
        "skill_aws",
        "skill_pg",
    ]
    assert {src.id for src in summary_entries[0].sources} == set(
        summary_entries[0].source_ids
    )

    exp_entries = report.by_section("experience_bullet")
    assert len(exp_entries) == 6
    assert exp_entries[0].parent_source_id == "exp_nimbus"
    assert exp_entries[0].sources[0].id == "ach_nimbus_1"
    assert "38%" in exp_entries[0].sources[0].text

    proj_entries = report.by_section("project_bullet")
    assert len(proj_entries) == 1
    assert proj_entries[0].parent_source_id == "proj_fleet"
    assert proj_entries[0].sources[0].kind == "project"

    skill_entries = report.by_section("skill_group")
    assert len(skill_entries) == 2
    assert {s.id for s in skill_entries[0].sources} == {"skill_py", "skill_fastapi"}


def test_cv_generator_consumes_analysis_match_report_and_retries_on_provenance(
    tmp_path: Path,
) -> None:
    profile = _v2_profile()
    job_analysis = _sample_job_analysis()
    match_report = _sample_match_report()
    job_desc = _sample_job_description()

    # Attempt 1: cross-contamination in exp_nimbus bullet
    bad = _traceable_cv_dict()
    bad["experience"][0]["bullets"][0]["source_ids"] = ["ach_acme_1"]
    good = _traceable_cv_dict()

    client = StubGeneratorClient([bad, good])
    cache = StageCache(tmp_path / "cache")
    generator = CvGenerator(client=client, model="gpt-4o-mini", cache=cache)

    result = generator.generate(
        job_analysis,
        match_report,
        profile,
        job_description=job_desc,
    )

    assert isinstance(result.data, CvGenerationOutput)
    assert result.data.traceability.all_traced is True
    assert result.metrics.stage == GENERATOR_STAGE
    assert result.metrics.attempts == 2
    assert result.metrics.cached is False
    assert len(client.calls) == 2
    assert "contaminación cruzada" in client.calls[1]["validation_error"]

    # Check prompts expose normalized IDs, selection_plan, and basic skills warning
    user_prompt = client.calls[0]["user_prompt"]
    assert "exp_nimbus" in user_prompt
    assert "selection_plan" in user_prompt
    assert "Redis" in user_prompt
    assert "<skills_basicas>" in user_prompt

    # Second call with same inputs hits cache
    cached_result = generate_cv(
        job_analysis,
        match_report,
        profile,
        job_description=job_desc,
        client=client,
        model="gpt-4o-mini",
        cache=cache,
    )
    assert cached_result.metrics.cached is True
    assert cached_result.data == result.data
    assert len(client.calls) == 2


def test_cv_generator_auto_normalizes_v1_profile_and_raises_on_exhausted_retries(
    profile: Profile,
) -> None:
    normalized = normalize_profile(profile)
    job_analysis = _sample_job_analysis()
    match_report = _sample_match_report()

    # Missing source_ids in plain-string bullets should trigger GeneratorError
    bad_plain = _traceable_cv_dict()
    bad_plain["experience"][0]["bullets"] = [
        "Migrated Django monolith to FastAPI microservices in Python, cutting p95 latency by 38%.",
        "Operated GitHub Actions CI/CD pipelines with Docker and PostgreSQL on AWS.",
        "Integrated basic Redis caching and mentored 4 junior backend engineers.",
    ]

    client = StubGeneratorClient([bad_plain, bad_plain])
    with pytest.raises(GeneratorError, match="TailoredBullet"):
        generate_cv(
            job_analysis,
            match_report,
            normalized.profile,
            job_description=_sample_job_description(),
            client=client,
            max_attempts=2,
        )


def test_serialize_for_typst_flattens_tailored_bullets_without_mutating_source() -> None:
    profile = _v2_profile()
    cv = TailoredCV.model_validate(_traceable_cv_dict())
    payload = build_payload(profile, cv)

    serialized = _serialize_for_typst(payload)

    assert all(isinstance(b, str) for b in serialized["experience"][0]["bullets"])
    assert all(isinstance(b, str) for b in serialized["projects"][0]["bullets"])
    assert isinstance(payload["experience"][0]["bullets"][0], dict)
    assert payload["experience"][0]["bullets"][0]["source_ids"] == ["ach_nimbus_1"]


@pytest.mark.skipif(
    not typst_available(),
    reason="Typst no está instalado (ni el paquete Python ni el CLI).",
)
def test_render_and_ats_with_tailored_bullets_one_page_a4(
    template_path: Path,
    tmp_path: Path,
) -> None:
    profile = _v2_profile()
    cv = TailoredCV.model_validate(_traceable_cv_dict())
    payload = build_payload(profile, cv)
    out_pdf = tmp_path / "traceable-cv.pdf"

    fit = render_cv_single_page(payload, out_pdf, template_path)

    assert out_pdf.is_file()
    assert fit.page_count == 1
    assert len(PdfReader(str(out_pdf)).pages) == 1

    # fit.data preserves TailoredBullet metadata while PDF contains plain bullet text
    assert isinstance(fit.data["experience"][0]["bullets"][0], dict)
    assert fit.data["experience"][0]["bullets"][0]["source_ids"] == ["ach_nimbus_1"]

    pdf_text = extract_text(out_pdf)
    assert "Migrated Django monolith to FastAPI microservices" in pdf_text
    assert "source_ids" not in pdf_text

    feedback = build_feedback(profile, cv, _sample_job_description())
    assert feedback["projects"]
    assert feedback["experiences"]

    ats_report = verify_ats(
        out_pdf,
        profile.personal,
        cv,
        profile=profile,
        job_description=_sample_job_description(),
    )
    assert ats_report.passed is True


def test_traceability_report_flags_missing_and_untraced_items(
    tailored_cv: TailoredCV,
) -> None:
    profile = _v2_profile()
    data = _traceable_cv_dict()
    data["summary_source_ids"] = []
    data["experience"][0]["bullets"][0] = (
        "Migrated Django monolith to FastAPI microservices in Python, cutting p95 latency by 38%."
    )
    data["skills"][0]["source_skill_ids"] = ["skill_unknown"]
    cv = TailoredCV.model_validate(data)

    report = build_traceability_report(cv, profile)

    assert report.all_traced is False
    assert "skill_unknown" in report.missing_source_ids
    assert "summary" in report.untraced_items
    assert any("experience[0].bullets[0]" in item for item in report.untraced_items)
    assert len(cv.experience[0].bullet_texts) == 3
    assert len(cv.projects[0].bullet_texts) == 1
    assert len(tailored_cv.experience[0].bullet_texts) == 4


def test_generator_fallback_skills_attach_source_skill_ids() -> None:
    profile = _v2_profile()
    job_analysis = _sample_job_analysis()
    match_report = _sample_match_report()

    missing_skills = _traceable_cv_dict()
    missing_skills.pop("skills")
    client = StubGeneratorClient([missing_skills, missing_skills])

    result = generate_cv(
        job_analysis,
        match_report,
        profile,
        job_description=_sample_job_description(),
        client=client,
        max_attempts=2,
    )

    assert result.data.cv.skills
    assert all(group.source_skill_ids for group in result.data.cv.skills)
    assert result.data.traceability.all_traced is True
    system_prompt = build_generator_system_prompt()
    assert "source_experience_id" in system_prompt
    assert "TailoredBullet" in system_prompt
    user_prompt = build_generator_user_prompt(job_analysis, match_report, profile)
    assert "exp_nimbus" in user_prompt


def test_render_cv_single_page_preserves_bullet_source_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.main import build_payload
    from src.render import _serialize_for_typst, render_cv_single_page

    profile = _v2_profile()
    traced_cv = TailoredCV.model_validate(_traceable_cv_dict())
    payload = build_payload(profile, traced_cv)

    # Verifica que _serialize_for_typst aplana para Typst sin mutar el payload original.
    typst_payload = _serialize_for_typst(payload)
    assert isinstance(typst_payload["experience"][0]["bullets"][0], str)
    assert isinstance(payload["experience"][0]["bullets"][0], dict)
    assert payload["experience"][0]["bullets"][0]["source_ids"]

    # Simula un primer intento de 2 páginas que obliga a recortar y verifica que fit.data conserva source_ids.
    calls = {"count": 0}

    def fake_render_cv(data, out_path, template_path):
        calls["count"] += 1
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"%PDF-1.4\n")
        return out_path

    def fake_pdf_pages(path):
        return 2 if calls["count"] == 1 else 1

    monkeypatch.setattr("src.render.render_cv", fake_render_cv)
    monkeypatch.setattr("src.render._pdf_pages", fake_pdf_pages)

    fit = render_cv_single_page(
        payload, tmp_path / "out.pdf", tmp_path / "cv.typ"
    )
    assert fit.page_count == 1
    first_bullet = fit.data["experience"][0]["bullets"][0]
    assert isinstance(first_bullet, dict)
    assert first_bullet["source_ids"] == ["ach_nimbus_1"]
    revalidated = TailoredCV.model_validate(
        {k: v for k, v in fit.data.items() if k not in {"personal", "layout", "schema"}}
    )
    assert revalidated.experience[0].bullets[0].source_ids == ["ach_nimbus_1"]


def test_summary_base_source_id_is_accepted_and_resolved() -> None:
    profile = _v2_profile()
    data = _traceable_cv_dict()
    data["summary_source_ids"] = ["summary_base"]
    cv = TailoredCV.model_validate(data)

    validate_provenance(cv, profile, require_traceability=True)
    report = build_traceability_report(cv, profile)
    assert report.missing_source_ids == []
    assert report.all_traced
    summary_entry = report.entries[0]
    assert summary_entry.section == "summary"
    assert summary_entry.source_ids == ["summary_base"]
    assert summary_entry.sources[0].id == "summary_base"
    assert summary_entry.sources[0].kind == "summary_base"
    assert profile.summary_base.strip() in summary_entry.sources[0].text

