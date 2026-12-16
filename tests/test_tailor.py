from __future__ import annotations

from typing import Any

import pytest

from src.pipeline.matcher import (
    KeywordAnalysis,
    KeywordMatchDetail,
    MatchReport,
    ScoreBreakdown,
    SelectionPlan,
)
from src.providers import ProviderError, ProviderOutputError
from src.schema import CompanyBrief, Profile, TailoredCV
from src.tailor import (
    SYSTEM_PROMPT,
    KeywordStuffingReport,
    ProfileMismatchError,
    TailorError,
    _fallback_summary,
    build_user_prompt,
    detect_keyword_stuffing,
    filter_keywords_to_cv,
    tailor_cv,
    validate_against_profile,
)


class FakeProvider:
    name = "fake"

    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _provider_with(cv: TailoredCV) -> FakeProvider:
    return FakeProvider([cv.model_dump()])


def _clear_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in (
        "CV_PROVIDER",
        "CV_MODEL",
        "CV_BASE_URL",
        "OPENAI_BASE_URL",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(variable, raising=False)


def test_tailor_returns_valid_cv(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    provider = _provider_with(tailored_cv)

    result = tailor_cv(job_text, profile, model="test-model", client=provider)

    assert result == tailored_cv
    assert len(provider.calls) == 1
    call = provider.calls[0]
    assert call["model"] == "test-model"
    assert call["schema"] is TailoredCV
    assert call["system_prompt"] == SYSTEM_PROMPT
    assert call["validation_error"] is None


def test_tailor_reads_model_from_environment(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CV_MODEL", "claude-from-env")
    provider = _provider_with(tailored_cv)

    tailor_cv(job_text, profile, client=provider)

    assert provider.calls[0]["model"] == "claude-from-env"


def test_tailor_uses_resolved_provider(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = _provider_with(tailored_cv)
    resolved: dict[str, str | None] = {}

    def fake_resolve(provider_name, model_name):
        resolved["provider"] = provider_name
        resolved["model"] = model_name
        return "gemini", "gemini-test"

    monkeypatch.setattr("src.tailor.resolve_provider", fake_resolve)
    monkeypatch.setattr("src.tailor.create_provider", lambda name: provider)

    tailor_cv(job_text, profile, provider="gemini", model="gemini-test")

    assert resolved == {"provider": "gemini", "model": "gemini-test"}
    assert provider.calls[0]["model"] == "gemini-test"


def test_tailor_retries_with_validation_error(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    invalid = tailored_cv.model_dump()
    invalid["summary"] = "one\ntwo\nthree\nfour\nfive\nsix"
    provider = FakeProvider([invalid, tailored_cv.model_dump()])

    result = tailor_cv(job_text, profile, client=provider)

    assert result == tailored_cv
    assert len(provider.calls) == 2
    assert provider.calls[0]["validation_error"] is None
    assert "5 líneas" in provider.calls[1]["validation_error"]


def test_tailor_retries_when_skills_are_omitted(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    invalid = tailored_cv.model_dump()
    invalid.pop("skills")
    provider = FakeProvider([invalid, tailored_cv.model_dump()])

    result = tailor_cv(job_text, profile, client=provider)

    assert result == tailored_cv
    assert len(provider.calls) == 2
    assert "skills" in provider.calls[1]["validation_error"]


def test_tailor_fills_missing_skills_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    invalid = tailored_cv.model_dump()
    invalid.pop("skills")
    provider = FakeProvider([invalid, invalid])

    result = tailor_cv(job_text, profile, client=provider)

    assert result.skills
    assert any("Python" in group.items for group in result.skills)
    assert len(provider.calls) == 2
    assert "skills" in provider.calls[1]["validation_error"]


def test_tailor_fills_empty_skill_groups_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    invalid = tailored_cv.model_dump()
    invalid["skills"] = [{"category": "Languages", "items": []}]
    provider = FakeProvider([invalid, invalid])

    result = tailor_cv(job_text, profile, client=provider)

    assert result.skills
    assert all(group.items for group in result.skills)
    assert len(provider.calls) == 2


def test_tailor_replaces_unsupported_skill_groups_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    invalid = tailored_cv.model_dump()
    invalid["skills"] = [{"category": "Tools", "items": ["Kubernetes"]}]
    provider = FakeProvider([invalid, invalid])

    result = tailor_cv(job_text, profile, client=provider)

    assert result.skills
    assert all("Kubernetes" not in group.items for group in result.skills)
    assert len(provider.calls) == 2


def test_tailor_retries_provider_output_error(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    provider = FakeProvider(
        [ProviderOutputError("JSON inválido"), tailored_cv.model_dump()]
    )

    result = tailor_cv(job_text, profile, client=provider)

    assert result == tailored_cv
    assert len(provider.calls) == 2
    assert "JSON inválido" in provider.calls[1]["validation_error"]


def test_tailor_wraps_provider_errors(
    profile: Profile, job_text: str
) -> None:
    provider = FakeProvider([ProviderError("API caída")])

    with pytest.raises(TailorError, match="API caída"):
        tailor_cv(job_text, profile, client=provider)


def test_validate_rejects_present_studies_for_finished_education(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = (
        "Currently pursuing a BSc in Information Systems Engineering while "
        "building backend services."
    )
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="educación ya finalizó"):
        validate_against_profile(cv, profile, job_text)


def test_validate_allows_present_studies_when_education_is_ongoing(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    profile_data = profile.model_dump()
    profile_data["education"][0]["dates"] = "03/2023 - 07/2027"
    ongoing_profile = Profile.model_validate(profile_data)
    cv_data = tailored_cv.model_dump()
    cv_data["summary"] = (
        "Currently pursuing a BSc in Information Systems Engineering while "
        "building backend services."
    )
    cv_data["education"][0]["dates"] = "03/2023 - 07/2027"
    cv = TailoredCV.model_validate(cv_data)

    validate_against_profile(cv, ongoing_profile, job_text)


def test_validate_accepts_english_equivalents(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = profile.model_dump()
    data["experience"][0]["company"] = "Nimbus Labs ES"
    data["experience"][0]["company_en"] = "Nimbus Labs"
    data["experience"][0]["title"] = "Ingeniero Backend Senior"
    data["experience"][0]["title_en"] = "Senior Backend Engineer"
    data["projects"][0]["name"] = "Pulso de Flota"
    data["projects"][0]["name_en"] = "FleetPulse"
    data["education"][0]["institution"] = "Universidad Tecnológica Nacional"
    data["education"][0]["institution_en"] = "National Technological University"
    data["education"][0]["degree"] = "Licenciatura en Sistemas"
    data["education"][0]["degree_en"] = "BSc in Information Systems Engineering"
    data["certifications"][0]["issuer"] = "AWS Argentina"
    data["certifications"][0]["issuer_en"] = "Amazon Web Services"
    profile_en = Profile.model_validate(data)

    validate_against_profile(tailored_cv, profile_en, job_text)


def test_validate_rejects_translation_without_english_field(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["projects"][0]["name"] = "Pulso de Flota"
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="proyecto no presente"):
        validate_against_profile(cv, profile, job_text)


def test_tailor_rejects_invented_company(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["experience"][0]["company"] = "Globex Corporation"
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="empresa no presente en el perfil"):
        tailor_cv(job_text, profile, client=provider)

    assert len(provider.calls) == 2


def test_tailor_rejects_invented_title(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["experience"][0]["title"] = "Head of Platform"
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="título no coincide con el perfil"):
        tailor_cv(job_text, profile, client=provider)


def test_tailor_rejects_invented_date(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["experience"][0]["start"] = "2021-01"
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="fecha de inicio no coincide"):
        tailor_cv(job_text, profile, client=provider)


def test_tailor_rejects_invented_project_technology(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["projects"][0]["technologies"].append("Kubernetes")
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="tecnología de proyecto no respaldada"):
        tailor_cv(job_text, profile, client=provider)


def test_tailor_clamps_long_summary_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = (
        "Backend engineer with 7 years of experience building Python services. "
        "Focused on resilient API design, automated testing, and clean service boundaries. "
        "Experienced in debugging production incidents and improving system reliability. "
        "Collaborated closely with product managers and frontend engineers on delivery. "
        "Maintained clear technical documentation and pragmatic code review practices. "
        "Designed modular data access layers and background workers for core workflows. "
        "Committed to measurable performance, observability, and maintainable software."
    )
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, client=provider)

    assert len(result.summary) <= 540
    assert len(result.summary.splitlines()) <= 5
    assert result.summary.endswith(".")
    assert len(provider.calls) == 2


def test_tailor_drops_unsupported_summary_sentence_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Deployed services with Docker."
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, client=provider)

    assert "Docker" not in result.summary
    assert "Python" in result.summary
    assert len(provider.calls) == 2


def test_tailor_falls_back_to_summary_base_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = "Shipped services with Docker, Redis and Kubernetes."
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, client=provider)

    assert result.summary
    assert "Docker" not in result.summary
    assert "Kubernetes" not in result.summary
    assert result.summary == profile.summary_base
    assert len(provider.calls) == 2


def test_tailor_drops_invented_summary_percentage_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Improved throughput by 99%."
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, client=provider)

    assert "99%" not in result.summary
    assert len(provider.calls) == 2


def test_validate_rejects_summary_technology_outside_summary_base(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Deployed services with Docker."
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="summary_base no lo respalda"):
        validate_against_profile(cv, profile, job_text)


def test_validate_rejects_summary_percentage_outside_summary_base(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Cut p95 latency by 38%."
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="porcentaje del resumen"):
        validate_against_profile(cv, profile, job_text)


def test_validate_accepts_summary_grounded_in_summary_base(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = (
        "Backend engineer with 7 years of experience building reliable Python "
        "services for payments teams."
    )
    cv = TailoredCV.model_validate(data)

    validate_against_profile(cv, profile, job_text)


def test_tailor_rejects_invented_certification_issuer(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["certifications"][0]["issuer"] = "Google"
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="emisor de certificación no coincide"):
        tailor_cv(job_text, profile, client=provider)


def test_validate_rejects_invented_certification_link() -> None:
    profile = Profile.model_validate(
        {
            "personal": {"name": "Ana", "email": "ana@example.com"},
            "summary_base": "Developer",
            "skills": {"tools": ["Python"]},
            "certifications": [
                {
                    "name": "Cert",
                    "issuer": "Issuer",
                    "link": "https://example.com/cert",
                }
            ],
        }
    )
    cv = TailoredCV.model_validate(
        {
            "lang": "en",
            "summary": "Developer with Python.",
            "experience": [
                {
                    "company": "Acme",
                    "title": "Developer",
                    "start": "2020-01",
                    "bullets": ["Built APIs.", "Wrote tests.", "Shipped features."],
                }
            ],
            "skills": [{"category": "Tools", "items": ["Python"]}],
            "certifications": [
                {
                    "name": "Cert",
                    "issuer": "Issuer",
                    "link": "https://example.com/other",
                }
            ],
            "ats_keywords_matched": ["Python"],
        }
    )

    with pytest.raises(TailorError, match="link de certificación no coincide"):
        validate_against_profile(cv, profile, "Python developer")


def test_validate_rejects_invented_skill(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["skills"][0]["items"] = [*data["skills"][0]["items"], "Kubernetes"]

    with pytest.raises(ProfileMismatchError, match="skill no respaldada"):
        validate_against_profile(TailoredCV.model_validate(data), profile, job_text)


def test_tailor_drops_invented_skill_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["skills"][0]["items"] = [*data["skills"][0]["items"], "Kubernetes"]
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, client=provider)

    assert all("Kubernetes" not in group.items for group in result.skills)
    assert len(provider.calls) == 2
    assert "skill no respaldada" in provider.calls[1]["validation_error"]


def test_validate_accepts_skill_backed_by_profile_highlight(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    profile = profile.model_copy(deep=True)
    profile.projects[0].highlights.append("Desplegué la API en AWS.")
    data = tailored_cv.model_dump()
    data["skills"][0]["items"] = [*data["skills"][0]["items"], "AWS"]

    cv = TailoredCV.model_validate(data)
    validate_against_profile(cv, profile, job_text)

    assert "AWS" in cv.skills[0].items


def test_tailor_drops_keyword_not_in_job(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["ats_keywords_matched"] = [*data["ats_keywords_matched"], "Elixir"]
    provider = FakeProvider([data])

    result = tailor_cv(job_text, profile, client=provider)

    assert "Elixir" not in result.ats_keywords_matched
    assert "Python" in result.ats_keywords_matched
    assert len(provider.calls) == 1


def test_tailor_rejects_gap_mentioned_in_cv(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Familiar with Kubernetes."
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="el gap aparece en el CV"):
        tailor_cv(job_text, profile, client=provider)


def test_tailor_drops_keyword_absent_from_cv(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["ats_keywords_matched"] = [*data["ats_keywords_matched"], "Lambda"]
    provider = FakeProvider([data])

    result = tailor_cv(job_text, profile, client=provider)

    assert "Lambda" not in result.ats_keywords_matched
    assert "Python" in result.ats_keywords_matched
    assert len(provider.calls) == 1


def test_filter_keywords_to_cv_drops_keywords_lost_after_trimming(
    tailored_cv: TailoredCV,
) -> None:
    cv = tailored_cv.model_copy(deep=True)
    cv.ats_keywords_matched = [*cv.ats_keywords_matched, "Kubernetes"]

    filter_keywords_to_cv(cv)

    assert "Kubernetes" not in cv.ats_keywords_matched
    assert "Python" in cv.ats_keywords_matched


def test_tailor_requires_at_least_one_keyword_in_cv(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["ats_keywords_matched"] = ["Lambda"]
    provider = FakeProvider([data, data])

    with pytest.raises(TailorError, match="ninguna keyword"):
        tailor_cv(job_text, profile, client=provider)


def test_tailor_retries_when_language_is_forced(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    provider = FakeProvider([tailored_cv.model_dump(), tailored_cv.model_dump()])

    with pytest.raises(TailorError, match="Se pidió el idioma 'es'"):
        tailor_cv(job_text, profile, lang="es", client=provider)

    assert len(provider.calls) == 2


def test_tailor_requires_api_key(
    profile: Profile, job_text: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_provider_env(monkeypatch)

    with pytest.raises(TailorError, match="API key"):
        tailor_cv(job_text, profile)


def test_validate_rejects_filler_adjectives(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = data["summary"] + " Experto en ventas."
    cv = TailoredCV.model_validate(data)

    with pytest.raises(ProfileMismatchError, match="relleno"):
        validate_against_profile(cv, profile, job_text)


def test_validate_rejects_lider_as_a_label_but_allows_lidere(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    noun = tailored_cv.model_dump()
    noun["experience"][0]["bullets"][0] = "Líder del equipo de backend."
    with pytest.raises(ProfileMismatchError, match="líder"):
        validate_against_profile(
            TailoredCV.model_validate(noun), profile, job_text
        )

    verb = tailored_cv.model_dump()
    verb["experience"][0]["bullets"][0] = (
        "Lideré la migración de un monolito a microservicios con Python."
    )
    validate_against_profile(TailoredCV.model_validate(verb), profile, job_text)


def test_validate_accepts_equivalent_skill_terms(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["skills"][2]["items"] = [*data["skills"][2]["items"], "CI/CD pipelines"]
    cv = TailoredCV.model_validate(data)

    validate_against_profile(cv, profile, job_text)


def test_build_user_prompt_includes_profile_and_job(
    profile: Profile, job_text: str
) -> None:
    prompt = build_user_prompt(job_text, profile)

    assert "[CANDIDATO]" in prompt
    assert profile.personal.name not in prompt
    assert "Acme Fintech" in prompt
    assert "Detectá el idioma" in prompt


def test_system_prompt_forbids_invention_and_filler() -> None:
    prompt = SYSTEM_PROMPT.casefold()
    assert "no inventes nada" in prompt
    assert "ci/cd" in prompt
    assert "experto" in prompt
    assert "apasionado" in prompt
    assert "líder" in prompt
    assert "java y typescript" in prompt
    assert "4 grupos de skills" in prompt
    assert "8 ítems por grupo" in prompt
    assert "ninguna certificación" in prompt
    assert "company_en" in prompt
    assert "title_en" in prompt
    assert "currently pursuing" in prompt
    assert "fecha de fin pasada" in prompt


def test_build_user_prompt_mentions_english_equivalents(
    profile: Profile, job_text: str
) -> None:
    prompt = build_user_prompt(job_text, profile, lang="en")

    assert "campos `*_en`" in prompt


def test_prompts_require_summary_from_summary_base(
    profile: Profile, job_text: str
) -> None:
    assert "summary_base" in SYSTEM_PROMPT
    assert "summary_base" in build_user_prompt(job_text, profile)


def test_prompts_describe_required_summary_content(
    profile: Profile, job_text: str
) -> None:
    user_prompt = build_user_prompt(job_text, profile)
    for prompt in (SYSTEM_PROMPT, user_prompt):
        assert "tecnologías más relevantes" in prompt
        assert "objetivo" in prompt


def test_fallback_summary_includes_role_and_key_technologies() -> None:
    profile = Profile.model_validate(
        {
            "personal": {"name": "Ana", "email": "ana@example.com"},
            "summary_base": (
                "Desarrollador Full Stack orientado a backend con experiencia "
                "freelance para comercios pequeños. Especializado en TypeScript, "
                "Node.js, PostgreSQL y React para construir APIs. Busco "
                "incorporarme a un equipo para seguir creciendo."
            ),
            "skills": {
                "languages": ["TypeScript"],
                "databases": ["PostgreSQL"],
            },
        }
    )

    summary = _fallback_summary(
        profile, "Backend developer con TypeScript, PostgreSQL y Node.js"
    )

    assert "Desarrollador Full Stack" in summary
    assert "TypeScript" in summary or "PostgreSQL" in summary
    assert "Busco" in summary or "creciendo" in summary
    assert len(summary) <= 540
    assert len(summary.splitlines()) <= 5


def test_build_user_prompt_includes_company_context(
    profile: Profile, job_text: str
) -> None:
    company = CompanyBrief(
        name="Acme",
        url="https://acme.example",
        researched=True,
        facts=["Construye herramientas de observabilidad."],
        summary_angle="Conectar backend con observabilidad.",
        source="https://acme.example/about",
    )

    prompt = build_user_prompt(job_text, profile, company=company)

    assert "<empresa>" in prompt
    assert "Acme" in prompt
    assert "Construye herramientas de observabilidad." in prompt
    assert "Conectar backend con observabilidad." in prompt
    assert "No atribuyas al candidato datos" in prompt


def test_build_user_prompt_without_company_has_no_block(
    profile: Profile, job_text: str
) -> None:
    prompt = build_user_prompt(job_text, profile)

    assert "\n<empresa>\n" not in prompt


def test_build_user_prompt_marks_unresearched_company(
    profile: Profile, job_text: str
) -> None:
    company = CompanyBrief(
        name="Acme",
        researched=False,
        error="sitio caído",
    )

    prompt = build_user_prompt(job_text, profile, company=company)

    assert "<empresa>" in prompt
    assert "no disponibles" in prompt
    assert "No inventes" in prompt


def test_tailor_caps_skills_and_certifications_on_final_attempt(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    data = tailored_cv.model_dump()
    data["skills"][0]["items"] = ["Python"] * 9
    data["skills"] = data["skills"] * 2
    data["certifications"] = data["certifications"] * 4
    provider = FakeProvider([data, data])

    result = tailor_cv(job_text, profile, model="test-model", client=provider)

    assert len(result.skills) == 4
    assert all(len(group.items) <= 8 for group in result.skills)
    assert len(result.certifications) == 3
    assert len(provider.calls) == 2


def test_tailor_passes_company_context_to_provider(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    provider = _provider_with(tailored_cv)
    company = CompanyBrief(
        name="Acme",
        researched=True,
        facts=["Construye herramientas de observabilidad."],
    )

    tailor_cv(
        job_text,
        profile,
        model="test-model",
        company=company,
        client=provider,
    )

    assert "<empresa>" in provider.calls[0]["user_prompt"]
    assert "Acme" in provider.calls[0]["user_prompt"]


def test_build_user_prompt_injects_keyword_taxonomy_rules(
    profile: Profile, job_text: str
) -> None:
    ka = KeywordAnalysis(
        exact=["Python", "PostgreSQL"],
        equivalent=["relational db"],
        semantic=["GCP"],
        missing=["Kubernetes", "Rust"],
        details=[
            KeywordMatchDetail(
                keyword="relational db",
                category="equivalent",
                evidence_ids=["proj_api"],
            )
        ],
    )
    report = MatchReport(
        profile_fit_score=75,
        fit_verdict="alto",
        requirement_matches=[],
        breakdown=ScoreBreakdown(
            must_have_ratio=0.8,
            nice_to_have_ratio=0.5,
            keyword_coverage_ratio=0.6,
        ),
        selection_plan=SelectionPlan(),
        keyword_analysis=ka,
    )

    prompt_no_ka = build_user_prompt(job_text, profile)
    assert "<taxonomia_keywords>" not in prompt_no_ka

    prompt_with_ka = build_user_prompt(job_text, profile, keyword_analysis=ka)
    prompt_with_report = build_user_prompt(job_text, profile, match_report=report)
    assert prompt_with_ka == prompt_with_report
    assert "<taxonomia_keywords>" in prompt_with_ka
    assert "Exactas (`exact`)" in prompt_with_ka
    assert "Python, PostgreSQL" in prompt_with_ka
    assert "relational db [evidence_ids: proj_api]" in prompt_with_ka
    assert "Semánticas (`semantic`) — USAR SOLO COMO CONTEXTO" in prompt_with_ka
    assert "GCP" in prompt_with_ka
    assert "Faltantes (`missing`) — SIN EVIDENCIA" in prompt_with_ka
    assert "Kubernetes, Rust" in prompt_with_ka
    assert "Anti-stuffing" in prompt_with_ka


def test_validate_blocks_missing_keywords_in_cv_and_allows_in_gaps(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    ka = KeywordAnalysis(
        exact=["Python", "FastAPI"],
        missing=["Terraform", "Go"],
    )

    # `Terraform` solo en `gaps` (y fuera del cuerpo del CV) pasa sin error.
    clean_cv = tailored_cv.model_copy(deep=True)
    validate_against_profile(clean_cv, profile, job_text, keyword_analysis=ka)

    # Si aparece una keyword `missing` en el texto del CV (incluso aunque no esté en gaps),
    # `validate_against_profile` debe bloquearla.
    leaked_in_bullet = tailored_cv.model_copy(deep=True)
    leaked_in_bullet.experience[0].bullets[0] += " Managed cloud services with Go."
    with pytest.raises(ProfileMismatchError, match="keyword sin evidencia.*Go"):
        validate_against_profile(
            leaked_in_bullet, profile, job_text, keyword_analysis=ka
        )

    # Si aparece en ats_keywords_matched también debe bloquearse.
    leaked_in_kw = tailored_cv.model_copy(deep=True)
    leaked_in_kw.ats_keywords_matched = [*leaked_in_kw.ats_keywords_matched, "Go"]
    with pytest.raises(ProfileMismatchError, match="missing"):
        validate_against_profile(leaked_in_kw, profile, job_text, keyword_analysis=ka)

    # En tailor_cv reintenta informando la violación de taxonomy y acepta el segundo intento limpio.
    provider = FakeProvider([leaked_in_bullet.model_dump(), clean_cv.model_dump()])
    result = tailor_cv(job_text, profile, client=provider, keyword_analysis=ka)
    assert result == clean_cv
    assert len(provider.calls) == 2
    assert "<taxonomia_keywords>" in provider.calls[0]["user_prompt"]
    assert "missing" in provider.calls[1]["validation_error"]


def test_validate_blocks_semantic_keywords_claimed_as_skills(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    ka = KeywordAnalysis(exact=["Python"], semantic=["GCP"])

    bad_skill = tailored_cv.model_copy(deep=True)
    bad_skill.skills[2].items = [*bad_skill.skills[2].items, "GCP"]
    with pytest.raises(ProfileMismatchError, match="semántica"):
        validate_against_profile(bad_skill, profile, job_text, keyword_analysis=ka)

    bad_proj = tailored_cv.model_copy(deep=True)
    bad_proj.projects[0].technologies = [*bad_proj.projects[0].technologies, "GCP"]
    with pytest.raises(ProfileMismatchError, match="semántica"):
        validate_against_profile(bad_proj, profile, job_text, keyword_analysis=ka)


def test_detect_keyword_stuffing_repetition_and_density(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    clean_report = detect_keyword_stuffing(tailored_cv, profile=profile)
    assert isinstance(clean_report, KeywordStuffingReport)
    assert not clean_report.has_violations
    assert clean_report.violations == []

    # 1) Repetición excesiva en resumen (conteo > 2).
    summary_rep = tailored_cv.model_copy(deep=True)
    summary_rep.summary = (
        "Backend engineer building Python APIs, scaling Python services, "
        "and maintaining Python backends for teams."
    )
    rep_report = detect_keyword_stuffing(summary_rep, profile=profile)
    assert rep_report.has_violations
    assert any("resumen" in v and "Python" in v for v in rep_report.violations)
    with pytest.raises(ProfileMismatchError, match="repetición excesiva en resumen"):
        validate_against_profile(summary_rep, profile, job_text)

    # 2) Densidad excesiva de un término en resumen (2 veces en 12 palabras -> 16.7% > 10%).
    summary_dense = tailored_cv.model_copy(deep=True)
    summary_dense.summary = (
        "Backend engineer building Python services and delivering Python backends for fintech."
    )
    dense_report = detect_keyword_stuffing(summary_dense, profile=profile)
    assert dense_report.has_violations
    assert any("densidad excesiva en resumen" in v for v in dense_report.violations)
    with pytest.raises(ProfileMismatchError, match="densidad excesiva en resumen"):
        validate_against_profile(summary_dense, profile, job_text)

    # 3) Repetición excesiva en un mismo bullet (conteo > 2).
    bullet_rep = tailored_cv.model_copy(deep=True)
    bullet_rep.experience[0].bullets[0] = (
        "Built Python services, tested Python modules, and deployed Python workers."
    )
    bullet_report = detect_keyword_stuffing(bullet_rep, profile=profile)
    assert bullet_report.has_violations
    assert any("bullet #1" in v and "Python" in v for v in bullet_report.violations)
    with pytest.raises(ProfileMismatchError, match="bullet #1"):
        validate_against_profile(bullet_rep, profile, job_text)

    # 4) Densidad global de keywords en resumen (> 40% de palabras cubiertas por keywords).
    ka = KeywordAnalysis(
        exact=["Python", "FastAPI", "PostgreSQL", "Redis", "AWS", "Docker"]
    )
    global_dense = tailored_cv.model_copy(deep=True)
    global_dense.summary = (
        "Backend engineer using Python, FastAPI, PostgreSQL, Redis, AWS and Docker."
    )
    global_report = detect_keyword_stuffing(
        global_dense, keyword_analysis=ka, profile=profile
    )
    assert global_report.has_violations
    assert global_report.summary_keyword_density > 0.40
    assert any("densidad global de keywords" in v for v in global_report.violations)

    # 5) Saturación de keywords en un único bullet (> 60% keywords).
    bullet_packed = tailored_cv.model_copy(deep=True)
    bullet_packed.experience[0].bullets[0] = (
        "Stack: Python, FastAPI, PostgreSQL, Redis, AWS, Docker."
    )
    packed_report = detect_keyword_stuffing(
        bullet_packed, keyword_analysis=ka, profile=profile
    )
    assert packed_report.has_violations
    assert any("saturación de keywords" in v for v in packed_report.violations)

    # 6) Repetición moderada (4 apariciones en narrativa amplia) genera warning sin violación.
    moderate = tailored_cv.model_copy(deep=True)
    moderate.experience[0].bullets[0] = (
        "Led the Python migration of a monolithic Django service to FastAPI microservices, "
        "cutting p95 latency by 38% and unblocking 3 backend engineers."
    )
    moderate_report = detect_keyword_stuffing(moderate, profile=profile)
    assert not moderate_report.has_violations
    assert any("alerta de repetición moderada" in w for w in moderate_report.warnings)

    # 7) Integración con tailor_cv: rechaza stuffing en intento 1 y acepta el intento 2 corregido.
    provider = FakeProvider([summary_rep.model_dump(), tailored_cv.model_dump()])
    recovered = tailor_cv(job_text, profile, client=provider)
    assert recovered == tailored_cv
    assert len(provider.calls) == 2
    assert "repetición excesiva" in provider.calls[1]["validation_error"]


def test_detect_keyword_stuffing_allows_common_spanish_prose_words_and_warns_untracked(
    profile: Profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    prose_cv = tailored_cv.model_copy(deep=True)
    prose_cv.summary = (
        "Ingeniero de desarrollo de sistemas enfocado en el desarrollo de software "
        "y desarrollo de servicios escalables con Python."
    )
    prose_report = detect_keyword_stuffing(prose_cv, profile=profile)
    assert not prose_report.has_violations
    assert prose_report.violations == []
    validate_against_profile(prose_cv, profile, job_text)

    untracked_cv = tailored_cv.model_copy(deep=True)
    untracked_cv.summary = (
        "Ingeniero enfocado en entregas de alto impacto, entregas continuas "
        "y entregas confiables para fintech."
    )
    untracked_report = detect_keyword_stuffing(untracked_cv, profile=profile)
    assert not untracked_report.has_violations
    assert any("entregas" in w for w in untracked_report.warnings)
    validate_against_profile(untracked_cv, profile, job_text)
