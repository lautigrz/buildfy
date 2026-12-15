from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from src.main import main
from src.pipeline import (
    AuditFixRequest,
    AuditIssue,
    AuditReport,
    CvGenerator,
    JobAnalysis,
    JobRequirement,
    KeywordAnalysis,
    MatchReport,
    RequirementMatch,
    ScoreBreakdown,
    SelectionPlan,
    StageCache,
    StageMetrics,
    StageResult,
    build_audit_fix_request,
    compute_resolved_issues,
)
from src.render import typst_available
from src.schema import (
    Achievement,
    Experience,
    Personal,
    Profile,
    Project,
    SkillEntry,
    TailoredCV,
)
from src.tailor import build_user_prompt


class _StubGenClient:
    name = "openai"

    def __init__(self, responses: list[dict[str, Any]]) -> None:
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
                "validation_error": validation_error,
            }
        )
        return self._responses.pop(0)


def _critical_issue(
    location: str = "skills[0] (Languages)",
    explanation: str = "Skill no respaldada por el perfil: 'Rust'.",
    suggested_fix: str = "Eliminar 'Rust' de skills.",
) -> AuditIssue:
    return AuditIssue(
        severity="critical",
        category="fabrication",
        location=location,
        explanation=explanation,
        suggested_fix=suggested_fix,
    )


def test_build_audit_fix_request_filters_only_actionable_critical_issues() -> None:
    only_warnings_and_info = AuditReport(
        evaluated=True,
        document_ats_score=84,
        passed=True,
        issues=[
            AuditIssue(
                severity="warning",
                category="grammar_style",
                location="summary",
                explanation="Adjetivo poco verificable.",
                suggested_fix="Reemplazar por métrica.",
            ),
            AuditIssue(
                severity="info",
                category="omission",
                location="projects",
                explanation="Proyecto secundario omitido.",
                suggested_fix="Mantener solo si entra en 1 página.",
            ),
        ],
    )
    assert build_audit_fix_request(only_warnings_and_info) is None

    critical_without_fix = AuditReport(
        evaluated=True,
        document_ats_score=40,
        passed=False,
        issues=[
            AuditIssue(
                severity="critical",
                category="fabrication",
                location="experience[0]",
                explanation="Empresa inventada.",
                suggested_fix="   ",
            )
        ],
    )
    assert build_audit_fix_request(critical_without_fix) is None

    mixed = AuditReport(
        evaluated=True,
        document_ats_score=35,
        passed=False,
        issues=[
            AuditIssue(
                severity="warning",
                category="grammar_style",
                location="summary",
                explanation="Frase larga.",
                suggested_fix="Acortar.",
            ),
            _critical_issue(),
            AuditIssue(
                severity="critical",
                category="fabrication",
                location="metrics",
                explanation="Sin corrección sugerida.",
                suggested_fix="",
            ),
        ],
    )
    fix_req = build_audit_fix_request(mixed)
    assert isinstance(fix_req, AuditFixRequest)
    assert fix_req.attempt == 1
    assert len(fix_req.issues) == 1
    assert fix_req.issues[0].location == "skills[0] (Languages)"
    assert len(fix_req.instructions) == 1
    assert "Rust" in fix_req.instructions[0]
    assert "Eliminar 'Rust' de skills." in fix_req.instructions[0]


def test_compute_resolved_issues_detects_fixed_critical_findings() -> None:
    issue_a = _critical_issue()
    issue_b = _critical_issue(
        location="summary",
        explanation="El resumen menciona 'Go' pero summary_base no lo respalda.",
        suggested_fix="Quitar 'Go' del resumen.",
    )
    before = AuditReport(
        evaluated=True,
        document_ats_score=30,
        passed=False,
        issues=[
            issue_a,
            issue_b,
            AuditIssue(
                severity="warning",
                category="grammar_style",
                location="narrative",
                explanation="Advertencia menor.",
                suggested_fix="Pulir redacción.",
            ),
        ],
    )
    after_partial = AuditReport(
        evaluated=True,
        document_ats_score=40,
        passed=False,
        issues=[issue_b],
    )
    resolved = compute_resolved_issues(before, after_partial)
    assert len(resolved) == 1
    assert resolved[0].location == "skills[0] (Languages)"

    after_clean = AuditReport(
        evaluated=True,
        document_ats_score=92,
        passed=True,
        issues=[],
    )
    resolved_all = compute_resolved_issues(before, after_clean)
    assert len(resolved_all) == 2

    not_eval = AuditReport(evaluated=False, document_ats_score=0, passed=False)
    assert compute_resolved_issues(before, not_eval) == []


def test_build_user_prompt_and_generator_bypass_cache_on_fix_request(
    profile: Profile,
    tmp_path: Path,
) -> None:
    fix_request = AuditFixRequest(
        issues=[_critical_issue()],
        instructions=["[fabrication @ skills[0]] Quitar 'Rust' de skills."],
        attempt=1,
    )
    legacy_prompt = build_user_prompt(
        "Senior Backend Engineer with Python and FastAPI.",
        profile,
        fix_request=fix_request,
    )
    assert '<correccion_auditoria intento="1">' in legacy_prompt
    assert "Quitar 'Rust' de skills." in legacy_prompt

    v2_profile = Profile(
        schema_version=2,
        personal=Personal(
            name="Lucía Fernández",
            email="lucia.fernandez@example.com",
            phone="+54 11 5555 1234",
            location="Buenos Aires, Argentina",
        ),
        summary_base="Backend engineer with 7 years of experience building Python services.",
        experience=[
            Experience(
                id="exp_1",
                company="Nimbus Labs",
                title="Senior Backend Engineer",
                start="2022-03",
                end=None,
                location="Buenos Aires, Argentina",
                achievements=[
                    Achievement(
                        id="ach_1",
                        text="Migrated Django API to FastAPI microservices, cutting p95 latency by 38%.",
                        tags=["Python", "FastAPI"],
                        metrics=["38%"],
                    )
                ],
            )
        ],
        projects=[
            Project(
                id="proj_1",
                name="FleetPulse",
                description="Real-time fleet tracking API.",
                technologies=["Python", "FastAPI"],
                highlights=["Processes telemetry with FastAPI."],
            )
        ],
        skill_entries=[
            SkillEntry(
                id="skill_py",
                name="Python",
                category="languages",
                proficiency="proven",
                evidence_ids=["ach_1", "proj_1"],
            ),
            SkillEntry(
                id="skill_fa",
                name="FastAPI",
                category="frameworks",
                proficiency="proven",
                evidence_ids=["ach_1", "proj_1"],
            ),
        ],
    )
    job_analysis = JobAnalysis(
        role_title="Senior Backend Engineer",
        work_area="Backend Engineering",
        seniority="Senior",
        detected_lang="en",
        recommended_schema="it",
        responsibilities=["Build FastAPI microservices"],
        requirements=[
            JobRequirement(
                id="req-1",
                text="Python and FastAPI",
                category="technical",
                priority="must_have",
                canonical_terms=["Python", "FastAPI"],
            )
        ],
        tools_and_technologies=["Python", "FastAPI"],
        ats_keywords=["Python", "FastAPI"],
    )
    match_report = MatchReport(
        profile_fit_score=90,
        fit_verdict="alto",
        requirement_matches=[
            RequirementMatch(
                requirement_id="req-1",
                requirement_text="Python and FastAPI",
                priority="must_have",
                status="direct",
                matched_source_ids=["ach_1", "skill_py", "skill_fa"],
                matched_terms=["Python", "FastAPI"],
            )
        ],
        breakdown=ScoreBreakdown(
            must_have_ratio=1.0,
            nice_to_have_ratio=1.0,
            keyword_coverage_ratio=1.0,
            direct_count=1,
        ),
        selection_plan=SelectionPlan(
            experience_ids=["exp_1"],
            achievement_ids=["ach_1"],
            project_ids=["proj_1"],
            skill_ids=["skill_py", "skill_fa"],
        ),
        keyword_analysis=KeywordAnalysis(exact=["Python", "FastAPI"]),
    )
    raw_cv = {
        "lang": "en",
        "summary": "Backend engineer with 7 years of experience building Python services.",
        "summary_source_ids": ["exp_1", "ach_1"],
        "experience": [
            {
                "company": "Nimbus Labs",
                "title": "Senior Backend Engineer",
                "start": "2022-03",
                "end": None,
                "location": "Buenos Aires, Argentina",
                "source_experience_id": "exp_1",
                "bullets": [
                    {
                        "text": "Migrated Django API to FastAPI microservices, cutting p95 latency by 38%.",
                        "source_ids": ["ach_1"],
                        "keywords_used": ["Python", "FastAPI"],
                    },
                    {
                        "text": "Built REST services in Python with automated schema checks.",
                        "source_ids": ["ach_1"],
                        "keywords_used": ["Python"],
                    },
                    {
                        "text": "Maintained FastAPI production endpoints on Nimbus Labs.",
                        "source_ids": ["exp_1"],
                        "keywords_used": ["FastAPI"],
                    },
                ],
            }
        ],
        "projects": [
            {
                "name": "FleetPulse",
                "description": "Real-time fleet tracking API.",
                "technologies": ["Python", "FastAPI"],
                "source_project_id": "proj_1",
                "bullets": [
                    {
                        "text": "Processes telemetry with FastAPI.",
                        "source_ids": ["proj_1"],
                        "keywords_used": ["FastAPI"],
                    }
                ],
            }
        ],
        "skills": [
            {
                "category": "Backend",
                "items": ["Python", "FastAPI"],
                "source_skill_ids": ["skill_py", "skill_fa"],
            }
        ],
        "education": [],
        "certifications": [],
        "languages": [],
        "references": [],
        "ats_keywords_matched": ["Python", "FastAPI"],
        "gaps": [],
    }

    cache = StageCache(root=tmp_path / ".cache")
    client = _StubGenClient([raw_cv, raw_cv])
    generator = CvGenerator(client=client, cache=cache, use_cache=True)

    first = generator.generate(job_analysis, match_report, v2_profile)
    assert first.metrics.cached is False
    assert len(client.calls) == 1

    # Sin fix_request debe responder desde caché.
    cached_hit = generator.generate(job_analysis, match_report, v2_profile)
    assert cached_hit.metrics.cached is True
    assert len(client.calls) == 1

    # Con fix_request debe evitar el caché previo e inyectar las instrucciones de reparación.
    repaired = generator.generate(
        job_analysis,
        match_report,
        v2_profile,
        fix_request=fix_request,
    )
    assert repaired.metrics.cached is False
    assert len(client.calls) == 2
    assert '<correccion_auditoria intento="1">' in client.calls[1]["user_prompt"]
    assert "Quitar 'Rust' de skills." in client.calls[1]["user_prompt"]


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_auto_repair_fixes_critical_issue_in_one_cycle(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    defective_cv = tailored_cv.model_copy(
        update={
            "skills": [
                tailored_cv.skills[0].model_copy(
                    update={"items": [*tailored_cv.skills[0].items, "Rust"]}
                ),
                *tailored_cv.skills[1:],
            ]
        },
        deep=True,
    )

    tailor_calls: list[dict[str, Any]] = []

    def fake_tailor(job: str, profile: Profile, **kwargs: Any) -> TailoredCV:
        tailor_calls.append(kwargs)
        if len(tailor_calls) == 1:
            return defective_cv
        return tailored_cv

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)
    result_path = tmp_path / "result.json"
    out_pdf = tmp_path / "repaired.pdf"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(out_pdf),
            "--profile",
            str(profile_path),
            "--progress",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert out_pdf.is_file()
    assert len(tailor_calls) == 2
    assert "fix_request" not in tailor_calls[0]
    assert isinstance(tailor_calls[1].get("fix_request"), AuditFixRequest)
    assert any("Rust" in msg for msg in tailor_calls[1]["fix_request"].instructions)

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["auto_repaired"] is True
    assert payload["auto_repair_attempts"] == 1
    assert payload["audit"]["evaluated"] is True
    assert payload["audit"]["passed"] is True
    assert len(payload["resolved_issues"]) == 1
    assert "Rust" in payload["resolved_issues"][0]["explanation"]

    captured = capsys.readouterr()
    assert "Autocorrección post-auditoría:" in captured.out
    assert '"stage": "auditing"' in captured.err


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_auto_repair_never_exceeds_one_retry_when_critical_persists(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tailor_calls: list[dict[str, Any]] = []

    def fake_tailor(job: str, profile: Profile, **kwargs: Any) -> TailoredCV:
        tailor_calls.append(kwargs)
        return tailored_cv

    persistent_issue = _critical_issue()
    audit_calls = 0

    def fake_audit(*args: Any, **kwargs: Any) -> StageResult[AuditReport]:
        nonlocal audit_calls
        audit_calls += 1
        return StageResult(
            data=AuditReport(
                evaluated=True,
                document_ats_score=40,
                passed=False,
                issues=[persistent_issue],
                summary="Persiste hallazgo crítico.",
            ),
            metrics=StageMetrics(stage="cv_auditing", elapsed_ms=12, attempts=1),
        )

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)
    monkeypatch.setattr("src.main.audit_cv", fake_audit)
    result_path = tmp_path / "result-persistent.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "persistent.pdf"),
            "--profile",
            str(profile_path),
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert len(tailor_calls) == 2
    assert audit_calls == 2

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["auto_repair_attempts"] == 1
    assert payload["auto_repaired"] is False
    assert payload["resolved_issues"] == []
    assert payload["audit"]["passed"] is False
    assert len(payload["audit"]["issues"]) == 1


@pytest.mark.skipif(not typst_available(), reason="Typst no está disponible")
def test_cli_no_auto_repair_flag_skips_repair_cycle(
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    defective_cv = tailored_cv.model_copy(
        update={
            "skills": [
                tailored_cv.skills[0].model_copy(
                    update={"items": [*tailored_cv.skills[0].items, "Rust"]}
                ),
                *tailored_cv.skills[1:],
            ]
        },
        deep=True,
    )
    tailor_calls: list[dict[str, Any]] = []

    def fake_tailor(job: str, profile: Profile, **kwargs: Any) -> TailoredCV:
        tailor_calls.append(kwargs)
        return defective_cv

    monkeypatch.setattr("src.main.tailor_cv", fake_tailor)
    result_path = tmp_path / "result-no-repair.json"

    code = main(
        [
            "--job",
            str(job_path),
            "--out",
            str(tmp_path / "no-repair.pdf"),
            "--profile",
            str(profile_path),
            "--no-auto-repair",
            "--result-json",
            str(result_path),
        ]
    )

    assert code == 0
    assert len(tailor_calls) == 1

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["auto_repair_attempts"] == 0
    assert payload["auto_repaired"] is False
    assert payload["resolved_issues"] == []
    assert payload["audit"]["evaluated"] is True
    assert payload["audit"]["passed"] is False
