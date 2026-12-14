from __future__ import annotations

from src.feedback import build_feedback
from src.schema import CompanyBrief, Profile, TailoredCV


def test_feedback_explains_selected_projects(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    feedback = build_feedback(profile, tailored_cv, job_text)

    assert len(feedback["projects"]) == 1
    project = feedback["projects"][0]
    assert project["name"] == "FleetPulse"
    assert "Python" in project["matched_technologies"]
    assert "FastAPI" in project["matched_technologies"]
    assert "descripción del puesto" in project["reason"]
    assert feedback["omitted_projects"] == []


def test_feedback_lists_projects_left_out(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    cv = tailored_cv.model_copy(update={"projects": []})

    feedback = build_feedback(profile, cv, job_text)

    assert feedback["projects"] == []
    assert feedback["omitted_projects"][0]["name"] == "FleetPulse"
    assert feedback["omitted_projects"][0]["matched_technologies"]
    assert "Quedó fuera" in feedback["omitted_projects"][0]["reason"]


def test_feedback_handles_projects_without_direct_technology_matches(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    project = tailored_cv.projects[0].model_copy(update={"technologies": ["COBOL"]})
    cv = tailored_cv.model_copy(update={"projects": [project]})

    feedback = build_feedback(profile, cv, job_text)

    entry = feedback["projects"][0]
    assert entry["matched_technologies"] == []
    assert "no aparecen literalmente" in entry["reason"]


def test_feedback_explains_experiences_and_technologies(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    feedback = build_feedback(profile, tailored_cv, job_text)

    assert len(feedback["experiences"]) == 3
    assert all(item["reason"] for item in feedback["experiences"])
    assert feedback["omitted_experiences"] == []
    assert any(item["name"] == "Python" for item in feedback["technologies"])
    assert all(
        item["status"] in {"covered", "omitted"}
        for item in feedback["technologies"]
    )


def test_feedback_lists_experiences_left_out(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    cv = tailored_cv.model_copy(update={"experience": tailored_cv.experience[:1]})

    feedback = build_feedback(profile, cv, job_text)

    omitted = {item["company"] for item in feedback["omitted_experiences"]}
    assert omitted == {"Acme Retail", "DataForge"}


def test_feedback_matches_english_equivalents(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    data = profile.model_dump()
    data["projects"][0]["name"] = "Pulso de Flota"
    data["projects"][0]["name_en"] = "FleetPulse"
    data["experience"][0]["company"] = "Nimbus Labs ES"
    data["experience"][0]["company_en"] = "Nimbus Labs"
    data["experience"][0]["title"] = "Ingeniero Backend Senior"
    data["experience"][0]["title_en"] = "Senior Backend Engineer"
    profile_en = Profile.model_validate(data)

    feedback = build_feedback(profile_en, tailored_cv, job_text)

    assert feedback["omitted_projects"] == []
    assert feedback["omitted_experiences"] == []
    assert feedback["experiences"][0]["matched_terms"]


def test_feedback_explains_company_research(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    company = CompanyBrief(
        name="Acme",
        url="https://acme.example",
        researched=True,
        facts=["Construye herramientas de observabilidad."],
        source="https://acme.example",
    )

    feedback = build_feedback(profile, tailored_cv, job_text, company=company)

    assert feedback["company"]["name"] == "Acme"
    assert feedback["company"]["researched"] is True
    assert "Acme" in feedback["company"]["reason"]
    assert "perfil" in feedback["company"]["reason"]


def test_feedback_explains_company_research_failure(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    company = CompanyBrief(
        name="Acme",
        researched=False,
        error="sitio caído",
    )

    feedback = build_feedback(profile, tailored_cv, job_text, company=company)

    assert feedback["company"]["researched"] is False
    assert "sitio caído" in feedback["company"]["reason"]
    assert "puesto" in feedback["company"]["reason"]


def test_feedback_without_company_has_no_company_block(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    feedback = build_feedback(profile, tailored_cv, job_text)

    assert feedback["company"] is None


def test_feedback_marks_technologies_omitted_from_final_cv(
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    profile = profile.model_copy(deep=True)
    profile.skills.cloud.append("Terraform")

    feedback = build_feedback(profile, tailored_cv, job_text)

    terraform = next(
        item for item in feedback["technologies"] if item["name"] == "Terraform"
    )
    assert terraform["status"] == "omitted"
    assert "no entró" in terraform["reason"]
