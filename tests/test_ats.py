from __future__ import annotations

from pathlib import Path

import pytest

from src.ats import extract_text, verify_ats
from src.render import render_cv_single_page, typst_available
from src.schema import Personal, TailoredCV

pytestmark = pytest.mark.skipif(
    not typst_available(),
    reason="Typst no está instalado (ni el paquete Python ni el CLI).",
)


@pytest.fixture
def pdf_path(payload: dict, template_path: Path, tmp_path: Path) -> Path:
    out = tmp_path / "cv.pdf"
    render_cv_single_page(payload, out, template_path)
    return out


def test_ats_report_passes_but_penalizes_gaps(
    pdf_path: Path, profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    report = verify_ats(
        pdf_path,
        profile.personal,
        tailored_cv,
        profile=profile,
        job_description=job_text,
    )

    assert report.passed, report.summary()
    assert report.score < 100
    assert report.missing_keywords == []
    assert any(
        check.name.startswith("Longitud") and check.passed
        for check in report.checks
    )
    assert sum(component.weight for component in report.components) == 100
    names = {component.name for component in report.components}
    assert {
        "Hechos y métricas",
        "Experiencia relevante",
        "Tecnologías y herramientas",
        "Idiomas",
        "Requisitos del puesto",
    } <= names
    assert any(
        component.name == "Requisitos del puesto"
        and component.points < component.weight
        for component in report.components
    )


def test_ats_without_gaps_can_score_higher(
    pdf_path: Path, profile, tailored_cv: TailoredCV, job_text: str
) -> None:
    without_gaps = tailored_cv.model_copy(update={"gaps": []})
    with_gaps = verify_ats(
        pdf_path,
        profile.personal,
        tailored_cv,
        profile=profile,
        job_description=job_text,
    )
    clean = verify_ats(
        pdf_path,
        profile.personal,
        without_gaps,
        profile=profile,
        job_description=job_text,
    )

    assert with_gaps.score <= 99
    assert clean.score >= with_gaps.score


def test_ats_detects_missing_keywords(
    pdf_path: Path, profile, tailored_cv: TailoredCV
) -> None:
    cv = tailored_cv.model_copy(
        update={"ats_keywords_matched": [*tailored_cv.ats_keywords_matched, "Kubernetes"]}
    )

    report = verify_ats(pdf_path, profile.personal, cv)

    assert not report.passed
    assert report.score < 100
    assert "Kubernetes" in report.missing_keywords


def test_ats_keywords_use_word_boundaries(
    pdf_path: Path, profile, tailored_cv: TailoredCV
) -> None:
    cv = tailored_cv.model_copy(update={"ats_keywords_matched": ["Go", "Java"]})

    report = verify_ats(pdf_path, profile.personal, cv)

    assert not report.passed
    assert set(report.missing_keywords) == {"Go", "Java"}


def test_ats_detects_wrong_phone(
    pdf_path: Path, profile, tailored_cv: TailoredCV
) -> None:
    personal = Personal.model_validate(
        {**profile.personal.model_dump(), "phone": "+54 11 0000 9999"}
    )

    report = verify_ats(pdf_path, personal, tailored_cv)

    assert not report.passed
    assert "teléfono" in report.summary()


def test_pdf_text_is_not_empty(pdf_path: Path) -> None:
    assert len(extract_text(pdf_path).strip()) > 100
