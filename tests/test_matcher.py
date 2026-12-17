from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from src.pipeline import (
    MATCHER_SCHEMA_VERSION,
    MATCHER_STAGE,
    MATCHER_TOOL_NAME,
    JobAnalysis,
    JobRequirement,
    KeywordAnalysis,
    MatchReport,
    RequirementMatch,
    ScoreBreakdown,
    SelectionPlan,
    StageCache,
    classify_keywords,
    deterministic_prematch,
    match_profile_to_job,
)
from src.profile_normalizer import normalize_profile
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
    Skills,
)


class StubMatcherClient:
    """Stub de LLMProvider para pruebas unitarias de la Etapa 2."""

    def __init__(
        self,
        responses: list[dict[str, Any]],
        *,
        name: str = "openai",
    ) -> None:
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
        if not self._responses:
            raise AssertionError("No hay más respuestas configuradas en StubMatcherClient.")
        return self._responses.pop(0)


class NeverCallClient:
    name = "openai"

    def generate(self, **kwargs: Any) -> dict[str, Any]:
        raise AssertionError("No debería invocarse al LLM en este escenario.")


def _minimal_personal() -> Personal:
    return Personal(name="Lucía Fernández", email="lucia@example.com")


def _sample_v2_profile() -> Profile:
    return Profile(
        schema_version=2,
        personal=_minimal_personal(),
        summary_base="Backend engineer focused on Python, APIs and cloud infrastructure.",
        experience=[
            Experience(
                id="exp_legacy",
                company="LegacyRetail",
                title="Support Analyst",
                start="2019-01",
                end="2020-12",
                responsibilities=[
                    Responsibility(
                        id="resp_tickets",
                        text="Triaged internal support tickets and SQL reports.",
                        tags=["SQL"],
                    )
                ],
                achievements=[
                    Achievement(
                        id="ach_docs",
                        text="Documented onboarding playbooks for support staff.",
                    )
                ],
            ),
            Experience(
                id="exp_cloud",
                company="Nimbus Labs",
                title="Senior Python Backend Engineer",
                start="2021-01",
                responsibilities=[
                    Responsibility(
                        id="resp_k8s",
                        text="Operated K8s clusters and observability dashboards.",
                        tags=["Kubernetes", "Grafana"],
                    )
                ],
                achievements=[
                    Achievement(
                        id="ach_py",
                        text="Built FastAPI services in Python on AWS.",
                        tags=["Python", "FastAPI", "AWS"],
                    )
                ],
            ),
        ],
        projects=[
            Project(
                id="proj_misc",
                name="StaticSite",
                description="Personal blog in HTML and CSS.",
                technologies=["HTML", "CSS"],
                highlights=["Responsive layout"],
            ),
            Project(
                id="proj_api",
                name="FleetPulse",
                description="Telemetry ingestion API with PostgreSQL.",
                technologies=["Python", "FastAPI", "PostgreSQL"],
                highlights=["Low latency ingestion"],
            ),
        ],
        skill_entries=[
            SkillEntry(
                id="skill_py",
                name="Python",
                category="languages",
                proficiency="proven",
                evidence_ids=["ach_py", "proj_api"],
            ),
            SkillEntry(
                id="skill_pg",
                name="PostgreSQL",
                category="databases",
                concept="relational-db",
                synonyms=["Postgres"],
                proficiency="proven",
                evidence_ids=["proj_api"],
            ),
            SkillEntry(
                id="skill_aws",
                name="AWS",
                category="cloud",
                proficiency="proven",
                evidence_ids=["ach_py"],
            ),
            SkillEntry(
                id="skill_redis",
                name="Redis",
                category="databases",
                proficiency="basic",
                evidence_ids=[],
            ),
            SkillEntry(
                id="skill_graphql",
                name="GraphQL",
                category="frameworks",
                proficiency="unspecified",
                evidence_ids=[],
            ),
        ],
        education=[
            Education(
                id="edu_utn",
                institution="UTN",
                degree="Ingeniería en Sistemas",
                dates="2015 - 2020",
            )
        ],
        certifications=[
            Certification(
                id="cert_other",
                name="Scrum Fundamentals",
                issuer="ScrumStudy",
            ),
            Certification(
                id="cert_aws",
                name="AWS Certified Solutions Architect",
                issuer="Amazon Web Services",
            ),
        ],
        languages=[
            Language(id="lang_es", name="Español", level="Nativo"),
            Language(id="lang_en", name="English", level="C1"),
        ],
    )


def _make_job(
    requirements: list[JobRequirement],
    *,
    ats_keywords: list[str] | None = None,
    detected_lang: str = "es",
) -> JobAnalysis:
    return JobAnalysis(
        role_title="Backend Python Engineer",
        work_area="Software Engineering",
        seniority="Senior",
        detected_lang=detected_lang,  # type: ignore[arg-type]
        recommended_schema="it",
        responsibilities=["Build and maintain backend APIs"],
        requirements=requirements,
        technical_knowledge=["APIs REST"],
        soft_skills=["Comunicación"],
        tools_and_technologies=["Python", "PostgreSQL"],
        ats_keywords=ats_keywords or [],
    )


def test_deterministic_prematch_classifications_and_token_boundaries() -> None:
    profile = _sample_v2_profile()
    # Add short-token skills to verify word boundaries don't false-match inside words.
    profile_with_short = profile.model_copy(
        update={
            "experience": [
                *profile.experience,
                Experience(
                    id="exp_django",
                    company="WebCo",
                    title="Django Developer",
                    start="2018-01",
                    end="2018-12",
                    achievements=[
                        Achievement(
                            id="ach_mongo",
                            text="Used MongoDB, Django and C++ in internal tools.",
                        )
                    ],
                ),
            ]
        },
        deep=True,
    )
    normalized = normalize_profile(profile_with_short)

    job = _make_job(
        [
            JobRequirement(
                id="req_direct",
                text="Experiencia comprobada con Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            ),
            JobRequirement(
                id="req_equiv_syn",
                text="Manejo de base de datos Postgres",
                category="technical",
                priority="must_have",
                canonical_terms=["Postgres"],
            ),
            JobRequirement(
                id="req_equiv_concept",
                text="Experiencia en bases de datos relacionales",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["relational db"],
            ),
            JobRequirement(
                id="req_partial_basic",
                text="Experiencia con Redis",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Redis"],
            ),
            JobRequirement(
                id="req_partial_multi",
                text="Conocimientos de Python y Kafka",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "Kafka"],
            ),
            JobRequirement(
                id="req_missing_go",
                text="Experiencia con lenguaje Go y lenguaje C",
                category="technical",
                priority="must_have",
                canonical_terms=["Go", "C"],
            ),
        ]
    )

    matched, unresolved = deterministic_prematch(job, normalized)
    by_id = {m.requirement_id: m for m in matched}

    assert by_id["req_direct"].status == "direct"
    assert by_id["req_direct"].allows_skill_claim is True
    assert "skill_py" in by_id["req_direct"].matched_source_ids
    assert "ach_py" in by_id["req_direct"].matched_source_ids

    assert by_id["req_equiv_syn"].status == "equivalent"
    assert by_id["req_equiv_syn"].allows_skill_claim is True
    assert "skill_pg" in by_id["req_equiv_syn"].matched_source_ids

    assert by_id["req_equiv_concept"].status == "equivalent"
    assert "skill_pg" in by_id["req_equiv_concept"].matched_source_ids

    assert by_id["req_partial_basic"].status == "partial"
    assert by_id["req_partial_basic"].allows_skill_claim is True
    assert by_id["req_partial_basic"].matched_source_ids == ["skill_redis"]

    assert by_id["req_partial_multi"].status == "partial"
    assert by_id["req_partial_multi"].matched_terms == ["Python"]

    # "Go" must NOT match "MongoDB"/"Django"; "C" must NOT match "C++"/"Scrum".
    assert [req.id for req in unresolved] == ["req_missing_go"]


def test_requirement_match_rejects_explicit_claim_on_non_claimable_statuses() -> None:
    for status in ("related_non_equivalent", "missing"):
        with pytest.raises(ValidationError, match="allows_skill_claim"):
            RequirementMatch(
                requirement_id="req-1",
                requirement_text="Experiencia en GCP",
                priority="must_have",
                status=status,
                allows_skill_claim=True,
            )

        # Omitting allows_skill_claim defaults it to False without error.
        omitted = RequirementMatch(
            requirement_id="req-1",
            requirement_text="Experiencia en GCP",
            priority="must_have",
            status=status,
        )
        assert omitted.allows_skill_claim is False


def test_hybrid_llm_resolution_strips_hallucinated_ids_and_tracks_context_only() -> None:
    profile = _sample_v2_profile()
    normalized = normalize_profile(profile)

    job = _make_job(
        [
            JobRequirement(
                id="req-py",
                text="Experiencia con Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            ),
            JobRequirement(
                id="req-gcp",
                text="Experiencia productiva en Google Cloud Platform (GCP)",
                category="technical",
                priority="must_have",
                canonical_terms=["GCP"],
            ),
            JobRequirement(
                id="req-rust",
                text="Conocimientos de Rust",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Rust"],
            ),
        ],
        ats_keywords=["Python", "GCP", "AWS"],
    )

    llm_response = {
        "resolutions": [
            {
                "requirement_id": "req-gcp",
                "status": "related_non_equivalent",
                "matched_source_ids": ["skill_aws", "hallucinated_gcp_99"],
                "matched_terms": ["AWS"],
                "rationale": "El perfil tiene experiencia en AWS, no en GCP.",
            },
            {
                "requirement_id": "req-rust",
                "status": "missing",
                "matched_source_ids": ["hallucinated_rust_1"],
                "matched_terms": [],
                "rationale": "No hay evidencia de Rust.",
            },
        ]
    }
    client = StubMatcherClient([llm_response])

    result = match_profile_to_job(job, normalized, client=client, model="gpt-4o-mini")

    assert result.metrics.stage == MATCHER_STAGE
    assert result.metrics.cached is False
    assert result.metrics.attempts == 1
    assert len(client.calls) == 1
    assert client.calls[0]["tool_name"] == MATCHER_TOOL_NAME
    # Deterministic req-py was already resolved, so it should not be sent in unresolved_requirements.
    assert '"req-py"' not in client.calls[0]["user_prompt"]
    assert '"req-gcp"' in client.calls[0]["user_prompt"]

    by_id = {m.requirement_id: m for m in result.data.requirement_matches}
    assert by_id["req-py"].resolved_by == "deterministic"
    assert by_id["req-py"].allows_skill_claim is True

    gcp_match = by_id["req-gcp"]
    assert gcp_match.status == "related_non_equivalent"
    assert gcp_match.resolved_by == "llm"
    assert gcp_match.allows_skill_claim is False
    assert gcp_match.matched_source_ids == ["skill_aws"]
    assert "hallucinated_gcp_99" not in gcp_match.matched_source_ids

    rust_match = by_id["req-rust"]
    assert rust_match.status == "missing"
    assert rust_match.allows_skill_claim is False
    assert rust_match.matched_source_ids == []

    assert result.data.context_only_terms == ["AWS"]
    assert result.data.missing_must_haves == [
        "Experiencia productiva en Google Cloud Platform (GCP)"
    ]


def test_skips_llm_when_all_matched_deterministically_or_use_llm_false() -> None:
    profile = _sample_v2_profile()
    all_matched_job = _make_job(
        [
            JobRequirement(
                id="req-1",
                text="Python y FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            )
        ],
        ats_keywords=["Python", "FastAPI"],
    )

    # No API keys and NeverCallClient: should still succeed without calling LLM.
    res_det = match_profile_to_job(
        all_matched_job,
        profile,
        client=NeverCallClient(),
        use_llm=True,
    )
    assert res_det.metrics.attempts == 0
    assert res_det.data.profile_fit_score == 100
    assert res_det.data.fit_verdict == "alto"

    # With an unresolved requirement and use_llm=False, marks it missing without calling LLM.
    partial_job = _make_job(
        [
            JobRequirement(
                id="req-1",
                text="Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            ),
            JobRequirement(
                id="req-2",
                text="Experiencia con Snowflake",
                category="technical",
                priority="must_have",
                canonical_terms=["Snowflake"],
            ),
        ]
    )
    res_no_llm = match_profile_to_job(
        partial_job,
        profile,
        client=NeverCallClient(),
        use_llm=False,
    )
    assert res_no_llm.metrics.attempts == 0
    by_id = {m.requirement_id: m for m in res_no_llm.data.requirement_matches}
    assert by_id["req-2"].status == "missing"
    assert by_id["req-2"].allows_skill_claim is False
    assert res_no_llm.data.missing_must_haves == ["Experiencia con Snowflake"]


def test_profile_fit_score_ordering_alto_medio_bajo() -> None:
    profile = _sample_v2_profile()

    # Scenario 1: Alto fit (almost everything direct/equivalent)
    job_alto = _make_job(
        [
            JobRequirement(
                id="r1",
                text="Python y FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            ),
            JobRequirement(
                id="r2",
                text="Postgres y AWS",
                category="technical",
                priority="must_have",
                canonical_terms=["Postgres", "AWS"],
            ),
            JobRequirement(
                id="r3",
                text="Redis",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Redis"],
            ),
        ],
        ats_keywords=["Python", "FastAPI", "PostgreSQL", "AWS"],
    )

    # Scenario 2: Medio fit (half must_have direct, half missing)
    job_medio = _make_job(
        [
            JobRequirement(
                id="r1",
                text="Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            ),
            JobRequirement(
                id="r2",
                text="Snowflake y dbt",
                category="technical",
                priority="must_have",
                canonical_terms=["Snowflake", "dbt"],
            ),
            JobRequirement(
                id="r3",
                text="AWS",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["AWS"],
            ),
        ],
        ats_keywords=["Python", "AWS", "Snowflake", "dbt"],
    )

    # Scenario 3: Bajo fit (must_haves missing, only 1 nice_to_have partial)
    job_bajo = _make_job(
        [
            JobRequirement(
                id="r1",
                text="PySpark y Apache Airflow",
                category="technical",
                priority="must_have",
                canonical_terms=["PySpark", "Apache Airflow"],
            ),
            JobRequirement(
                id="r2",
                text="Snowflake",
                category="technical",
                priority="must_have",
                canonical_terms=["Snowflake"],
            ),
            JobRequirement(
                id="r3",
                text="GraphQL",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["GraphQL"],
            ),
        ],
        ats_keywords=["PySpark", "Airflow", "Snowflake", "MLflow"],
    )

    alto = match_profile_to_job(job_alto, profile, use_llm=False).data
    medio = match_profile_to_job(job_medio, profile, use_llm=False).data
    bajo = match_profile_to_job(job_bajo, profile, use_llm=False).data

    assert alto.fit_verdict == "alto"
    assert medio.fit_verdict == "medio"
    assert bajo.fit_verdict == "bajo"
    assert alto.profile_fit_score > medio.profile_fit_score > bajo.profile_fit_score
    assert alto.profile_fit_score >= 72
    assert 45 <= medio.profile_fit_score < 72
    assert bajo.profile_fit_score < 45
    assert isinstance(alto.breakdown, ScoreBreakdown)
    assert alto.breakdown.direct_count >= 1
    assert alto.breakdown.equivalent_count >= 1
    assert bajo.breakdown.missing_count == 2


def test_selection_plan_prioritizes_must_have_ids_and_maps_parents() -> None:
    # Profile has exp_legacy first and cert_other / proj_misc / skill_redis first.
    # The job requires AWS (must_have -> exp_cloud/ach_py, cert_aws, skill_aws)
    # and PostgreSQL (must_have -> proj_api, skill_pg), while SQL (resp_tickets/exp_legacy)
    # and Redis (skill_redis) are only nice_to_have.
    profile = _sample_v2_profile()
    job = _make_job(
        [
            JobRequirement(
                id="req-must-aws",
                text="Certificación y experiencia en AWS",
                category="technical",
                priority="must_have",
                canonical_terms=["AWS"],
            ),
            JobRequirement(
                id="req-must-pg",
                text="Base de datos PostgreSQL",
                category="technical",
                priority="must_have",
                canonical_terms=["PostgreSQL"],
            ),
            JobRequirement(
                id="req-nice-sql",
                text="Consultas SQL",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["SQL"],
            ),
            JobRequirement(
                id="req-nice-redis",
                text="Caché en Redis",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Redis"],
            ),
        ],
        ats_keywords=["AWS", "PostgreSQL"],
    )

    report = match_profile_to_job(job, profile, use_llm=False).data
    plan = report.selection_plan
    assert isinstance(plan, SelectionPlan)

    # Parent mapping: ach_py (must_have) maps back to exp_cloud ahead of exp_legacy (nice_to_have).
    assert plan.experience_ids.index("exp_cloud") < plan.experience_ids.index("exp_legacy")
    assert plan.achievement_ids.index("ach_py") < plan.achievement_ids.index("ach_docs")
    assert plan.project_ids.index("proj_api") < plan.project_ids.index("proj_misc")
    assert plan.certification_ids.index("cert_aws") < plan.certification_ids.index("cert_other")
    assert plan.skill_ids.index("skill_aws") < plan.skill_ids.index("skill_redis")
    assert plan.skill_ids.index("skill_pg") < plan.skill_ids.index("skill_redis")
    assert plan.responsibility_ids[0] == "resp_tickets"


def test_matcher_stage_cache_hit_and_bypass(tmp_path: Path) -> None:
    profile = _sample_v2_profile()
    job = _make_job(
        [
            JobRequirement(
                id="req-py",
                text="Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            ),
            JobRequirement(
                id="req-k8s-semantic",
                text="Orquestación de contenedores en producción",
                category="technical",
                priority="must_have",
                canonical_terms=[],
            ),
        ],
        ats_keywords=["Python"],
    )
    llm_payload = {
        "resolutions": [
            {
                "requirement_id": "req-k8s-semantic",
                "status": "direct",
                "matched_source_ids": ["resp_k8s"],
                "matched_terms": ["Kubernetes"],
                "rationale": "Opera clústeres K8s en producción.",
            }
        ]
    }
    cache = StageCache(root=tmp_path)

    first_client = StubMatcherClient([llm_payload])
    first = match_profile_to_job(
        job,
        profile,
        client=first_client,
        model="gpt-4o-mini",
        cache=cache,
        use_cache=True,
    )
    assert first.metrics.cached is False
    assert first.metrics.attempts == 1
    assert len(first_client.calls) == 1

    # Second call with same job + profile must hit StageCache and avoid calling provider.
    cached = match_profile_to_job(
        job,
        profile,
        client=NeverCallClient(),
        model="gpt-4o-mini",
        cache=cache,
        use_cache=True,
    )
    assert cached.metrics.cached is True
    assert cached.metrics.attempts == 0
    assert cached.data == first.data

    # Confirm cache schema version/stage key works and use_cache=False bypasses cache.
    bypass_client = StubMatcherClient([llm_payload])
    bypassed = match_profile_to_job(
        job,
        profile,
        client=bypass_client,
        model="gpt-4o-mini",
        cache=cache,
        use_cache=False,
    )
    assert bypassed.metrics.cached is False
    assert bypassed.metrics.attempts == 1
    assert len(bypass_client.calls) == 1
    assert MATCHER_SCHEMA_VERSION == "1.0"


def test_v1_profile_input_is_normalized_automatically() -> None:
    v1 = Profile(
        schema_version=1,
        personal=_minimal_personal(),
        summary_base="Backend engineer",
        experience=[
            Experience(
                company="Acme",
                title="Python Developer",
                start="2022-01",
                achievements=[Achievement(text="Built FastAPI services with PostgreSQL.")],
            )
        ],
        skills=Skills(languages=["Python"], frameworks=["FastAPI"], databases=["PostgreSQL"]),
    )
    job = _make_job(
        [
            JobRequirement(
                id="req-1",
                text="Python y FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            )
        ],
        ats_keywords=["Python", "FastAPI"],
    )

    result = match_profile_to_job(job, v1, use_llm=False)
    assert isinstance(result.data, MatchReport)
    assert result.data.profile_fit_score == 100
    assert result.data.requirement_matches[0].status == "direct"
    assert result.data.selection_plan.experience_ids
    assert result.data.selection_plan.skill_ids


def test_keyword_analysis_classifies_all_four_categories() -> None:
    profile = _sample_v2_profile()
    job = _make_job(
        [
            JobRequirement(
                id="req-py",
                text="Experiencia con Python y FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            ),
            JobRequirement(
                id="req-pg",
                text="Base de datos Postgres y modelo relacional",
                category="technical",
                priority="must_have",
                canonical_terms=["Postgres", "relational db"],
            ),
            JobRequirement(
                id="req-gcp",
                text="Experiencia en Google Cloud Platform (GCP)",
                category="technical",
                priority="must_have",
                canonical_terms=["GCP"],
            ),
            JobRequirement(
                id="req-snow",
                text="Experiencia con Snowflake y Rust",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Snowflake", "Rust"],
            ),
        ],
        ats_keywords=[
            "Python",
            "FastAPI",
            "Postgres",
            "relational db",
            "GCP",
            "Snowflake",
            "Rust",
        ],
    )
    client = StubMatcherClient(
        [
            {
                "resolutions": [
                    {
                        "requirement_id": "req-gcp",
                        "status": "related_non_equivalent",
                        "matched_source_ids": ["skill_aws"],
                        "matched_terms": ["AWS"],
                        "rationale": "Posee AWS en cloud, no GCP.",
                    },
                    {
                        "requirement_id": "req-snow",
                        "status": "missing",
                        "matched_source_ids": [],
                        "matched_terms": [],
                        "rationale": "Sin evidencia.",
                    },
                ]
            }
        ]
    )

    report = match_profile_to_job(job, profile, client=client, model="gpt-4o-mini").data
    ka = report.keyword_analysis

    assert isinstance(ka, KeywordAnalysis)
    assert ka.exact == ["Python", "FastAPI"]
    assert ka.equivalent == ["Postgres", "relational db"]
    assert ka.semantic == ["GCP"]
    assert ka.missing == ["Snowflake", "Rust"]

    assert ka.category_for("Python") == "exact"
    assert ka.category_for("Postgres") == "equivalent"
    assert ka.category_for("GCP") == "semantic"
    assert ka.category_for("Snowflake") == "missing"
    assert "proj_api" in ka.evidence_for("Postgres")
    assert "proj_api" in ka.evidence_for("relational db")
    assert "skill_aws" in ka.evidence_for("GCP")
    assert ka.evidence_for("Snowflake") == []


def test_keyword_analysis_requires_evidence_ids_for_equivalent_and_rejects_overlap() -> None:
    profile = _sample_v2_profile().model_copy(
        update={
            "skill_entries": [
                *_sample_v2_profile().skill_entries,
                SkillEntry(
                    id="skill_nosql_unbacked",
                    name="DocumentDB",
                    category="databases",
                    synonyms=["NoSqlStore"],
                    proficiency="basic",
                    evidence_ids=[],
                ),
            ]
        },
        deep=True,
    )
    job = _make_job(
        [
            JobRequirement(
                id="req-cicd",
                text="Automatización de pipelines CI/CD",
                category="technical",
                priority="must_have",
                canonical_terms=["CI/CD"],
            )
        ],
        ats_keywords=["NoSqlStore", "CI/CD"],
    )
    matches = [
        RequirementMatch(
            requirement_id="req-cicd",
            requirement_text="Automatización de pipelines CI/CD",
            priority="must_have",
            status="equivalent",
            matched_source_ids=["resp_k8s"],
            matched_terms=["Kubernetes"],
            resolved_by="llm",
            allows_skill_claim=True,
        )
    ]

    ka = classify_keywords(job, matches, profile)

    # Sin evidence_ids prácticos, un sinónimo queda solo como contextual (`semantic`).
    assert ka.semantic == ["NoSqlStore"]
    # Equivalencia resuelta por LLM con source_id válido pasa a `equivalent`.
    assert ka.equivalent == ["CI/CD"]
    assert ka.evidence_for("CI/CD") == ["resp_k8s"]

    with pytest.raises(ValidationError, match="más de una categoría"):
        KeywordAnalysis(exact=["Python"], missing=["python"])


def test_match_report_backward_compatibility_and_legacy_cache_backfill(
    tmp_path: Path,
) -> None:
    legacy_report = MatchReport(
        profile_fit_score=80,
        fit_verdict="alto",
        requirement_matches=[],
        breakdown=ScoreBreakdown(
            must_have_ratio=1.0,
            nice_to_have_ratio=0.0,
            keyword_coverage_ratio=1.0,
        ),
        selection_plan=SelectionPlan(),
    )
    assert isinstance(legacy_report.keyword_analysis, KeywordAnalysis)
    assert legacy_report.keyword_analysis.exact == []

    profile = _sample_v2_profile()
    job = _make_job(
        [
            JobRequirement(
                id="req-py",
                text="Python",
                category="technical",
                priority="must_have",
                canonical_terms=["Python"],
            )
        ],
        ats_keywords=["Python", "Rust"],
    )
    cache = StageCache(root=tmp_path)
    first = match_profile_to_job(job, profile, cache=cache, use_llm=False)

    # Simula un payload antiguo en caché sin el campo `keyword_analysis`.
    cache_files = list((tmp_path / MATCHER_STAGE).glob("*.json"))
    assert len(cache_files) == 1
    import json

    raw_entry = json.loads(cache_files[0].read_text(encoding="utf-8"))
    raw_entry.pop("keyword_analysis", None)
    cache_files[0].write_text(json.dumps(raw_entry), encoding="utf-8")

    cached = match_profile_to_job(
        job,
        profile,
        client=NeverCallClient(),
        cache=cache,
        use_cache=True,
        use_llm=False,
    )
    assert cached.metrics.cached is True
    assert cached.data.keyword_analysis.exact == first.data.keyword_analysis.exact
    assert cached.data.keyword_analysis.missing == ["Rust"]


def test_matcher_rationale_humanizes_internal_ids_and_sanitizes_llm_rationale(
    profile: Profile,
) -> None:
    import re
    from src.pipeline.matcher import MATCHER_SYSTEM_PROMPT

    assert "matched_source_ids" in MATCHER_SYSTEM_PROMPT
    assert "NUNCA incluyas IDs internos" in MATCHER_SYSTEM_PROMPT

    job = _make_job(
        [
            JobRequirement(
                id="req_py",
                text="Experiencia con Python y FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            ),
            JobRequirement(
                id="req_obs",
                text="Observabilidad distribuida",
                category="technical",
                priority="nice_to_have",
                canonical_terms=["Observabilidad"],
            ),
        ],
        ats_keywords=["Python", "FastAPI"],
    )

    class RawIdRationaleClient:
        provider_name = "stub"
        model = "stub-model"

        def generate(self, **kwargs):
            return {
                "resolutions": [
                    {
                        "requirement_id": "req_obs",
                        "status": "related_non_equivalent",
                        "matched_source_ids": [],
                        "matched_terms": [],
                        "rationale": "Relacionado con skill_1234567890 para req_obs.",
                    }
                ]
            }

    result = match_profile_to_job(
        job,
        profile,
        client=RawIdRationaleClient(),
        use_cache=False,
    )
    id_pattern = re.compile(
        r"\b(?:skill|proj|ach|resp|exp|edu|cert|lang|ref|req)_[A-Za-z0-9_-]+\b"
    )
    for match in result.data.requirement_matches:
        assert not id_pattern.search(match.rationale), match.rationale
    for detail in result.data.keyword_analysis.details:
        assert not id_pattern.search(detail.rationale), detail.rationale


def test_matcher_resolves_cross_language_keywords_with_valid_evidence() -> None:
    profile = Profile(
        schema_version=2,
        personal={"name": "Ana López", "email": "ana@example.com"},
        summary_base="Desarrolladora backend con experiencia en sistemas de pagos y APIs REST.",
        experience=[
            {
                "id": "exp_1",
                "company": "Pagos Sur",
                "title": "Desarrolladora Backend",
                "start": "2022-01",
                "end": None,
                "responsibilities": [
                    {
                        "id": "resp_1",
                        "text": "Diseñé APIs REST y pasarela de pagos con PostgreSQL.",
                        "tags": ["PostgreSQL"],
                    }
                ],
                "achievements": [],
            }
        ],
        skill_entries=[
            {
                "id": "skill_pg",
                "name": "PostgreSQL",
                "category": "databases",
                "proficiency": "proven",
                "evidence_ids": ["resp_1"],
            }
        ],
    )
    job = JobAnalysis(
        role_title="Backend Engineer",
        work_area="Software Engineering",
        seniority="Mid",
        detected_lang="en",
        recommended_schema="it",
        requirements=[
            JobRequirement(
                id="req_pg",
                text="Experience with PostgreSQL",
                category="databases",
                priority="must_have",
                canonical_terms=["PostgreSQL"],
            )
        ],
        ats_keywords=["PostgreSQL", "REST APIs", "payments", "Kubernetes"],
    )

    class CrossLangClient:
        name = "stub"

        def __init__(self) -> None:
            self.calls: list[dict] = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return {
                "resolutions": [],
                "keyword_resolutions": [
                    {
                        "keyword": "REST APIs",
                        "category": "equivalent",
                        "evidence_ids": ["resp_1"],
                        "matched_terms": ["APIs REST"],
                        "rationale": "El perfil demuestra diseño de APIs REST.",
                    },
                    {
                        "keyword": "payments",
                        "category": "equivalent",
                        "evidence_ids": ["resp_1"],
                        "matched_terms": ["pasarela de pagos"],
                        "rationale": "Experiencia con pasarela de pagos.",
                    },
                    {
                        "keyword": "Kubernetes",
                        "category": "equivalent",
                        "evidence_ids": ["id_inexistente"],
                        "matched_terms": ["Kubernetes"],
                        "rationale": "Debe ignorarse por evidence_id inexistente.",
                    },
                ],
            }

    client = CrossLangClient()
    result = match_profile_to_job(job, profile, client=client, use_cache=False)
    ka = result.data.keyword_analysis

    assert len(client.calls) == 1
    assert "unresolved_keywords" in client.calls[0]["user_prompt"]
    assert "PostgreSQL" in ka.exact
    assert "REST APIs" in ka.equivalent
    assert "payments" in ka.equivalent
    assert "Kubernetes" in ka.missing
    assert "REST APIs" not in ka.missing
    assert "payments" not in ka.missing
