from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.schema import Profile, TailoredCV


def test_profile_example_is_valid(profile: Profile) -> None:
    assert profile.personal.name
    assert profile.experience
    assert profile.skills.languages


def test_profile_accepts_english_equivalents(profile: Profile) -> None:
    data = profile.model_dump()
    data["experience"][0]["title_en"] = "Senior Backend Engineer"
    data["projects"][0]["name_en"] = "FleetPulse"
    data["education"][0]["degree_en"] = "BSc in Information Systems Engineering"
    data["certifications"][0]["issuer_en"] = "Amazon Web Services"
    data["languages"][0]["name_en"] = "Spanish"
    data["languages"][0]["level_en"] = "Native"

    result = Profile.model_validate(data)

    assert result.experience[0].title_en == "Senior Backend Engineer"
    assert result.projects[0].name_en == "FleetPulse"
    assert result.languages[0].level_en == "Native"


def test_tailored_example_is_valid(tailored_cv: TailoredCV) -> None:
    assert tailored_cv.lang == "en"
    assert 3 <= len(tailored_cv.experience[0].bullets) <= 5


def test_summary_cannot_exceed_three_lines(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = "one\ntwo\nthree\nfour\nfive\nsix"
    with pytest.raises(ValidationError, match="5 líneas"):
        TailoredCV.model_validate(data)


def test_summary_has_a_length_cap(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = "word " * 120
    with pytest.raises(ValidationError, match="caracteres"):
        TailoredCV.model_validate(data)


def test_summary_accepts_three_lines(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["summary"] = "one\ntwo\nthree"
    result = TailoredCV.model_validate(data)
    assert result.summary.count("\n") == 2


def test_experience_requires_at_least_three_bullets(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["experience"][0]["bullets"] = data["experience"][0]["bullets"][:2]
    with pytest.raises(ValidationError, match="entre 3 y 5"):
        TailoredCV.model_validate(data)


def test_experience_rejects_more_than_five_bullets(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["experience"][0]["bullets"] = data["experience"][0]["bullets"] * 2
    with pytest.raises(ValidationError, match="entre 3 y 5"):
        TailoredCV.model_validate(data)


def test_projects_are_capped_at_four(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["projects"] = data["projects"] * 5
    with pytest.raises(ValidationError, match="máximo 4"):
        TailoredCV.model_validate(data)


def test_skills_cannot_be_empty(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["skills"] = []
    with pytest.raises(ValidationError, match="grupo de skills"):
        TailoredCV.model_validate(data)


def test_skill_groups_are_capped_at_four(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["skills"] = data["skills"] * 2
    with pytest.raises(ValidationError, match="máximo 4 grupos"):
        TailoredCV.model_validate(data)


def test_skill_items_are_capped_at_eight(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["skills"][0]["items"] = [f"Skill {index}" for index in range(9)]
    with pytest.raises(ValidationError, match="máximo 8"):
        TailoredCV.model_validate(data)


def test_certifications_are_capped_at_three(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["certifications"] = data["certifications"] * 4
    with pytest.raises(ValidationError, match="máximo 3 certificaciones"):
        TailoredCV.model_validate(data)


def test_skill_groups_cannot_be_empty(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["skills"] = [{"category": "Languages", "items": []}]

    with pytest.raises(ValidationError, match="al menos una skill"):
        TailoredCV.model_validate(data)


def test_skills_are_required(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data.pop("skills")
    with pytest.raises(ValidationError):
        TailoredCV.model_validate(data)


def test_keywords_are_required(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data.pop("ats_keywords_matched")
    with pytest.raises(ValidationError):
        TailoredCV.model_validate(data)


def test_at_least_one_keyword_is_required(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["ats_keywords_matched"] = []
    with pytest.raises(ValidationError, match="al menos una keyword"):
        TailoredCV.model_validate(data)


def test_keywords_must_be_short(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["ats_keywords_matched"] = [
        "Hands-on experience with Docker and Kubernetes"
    ]
    with pytest.raises(ValidationError, match="1-5 palabras"):
        TailoredCV.model_validate(data)


def test_tailored_certification_accepts_link(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["certifications"][0]["link"] = "https://example.com/cert"

    result = TailoredCV.model_validate(data)

    assert result.certifications[0].link == "https://example.com/cert"


def test_tailored_extra_fields_are_forbidden(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["invented_field"] = "nope"
    with pytest.raises(ValidationError):
        TailoredCV.model_validate(data)


def test_lang_must_be_es_or_en(tailored_cv: TailoredCV) -> None:
    data = tailored_cv.model_dump()
    data["lang"] = "fr"
    with pytest.raises(ValidationError):
        TailoredCV.model_validate(data)
