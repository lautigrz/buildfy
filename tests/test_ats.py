from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)

from src.ats import (
    _check_hyperlinks,
    _check_no_graphics,
    _check_reading_order,
    _check_text_health,
    extract_text,
    verify_ats,
)
from src.cv_schemas import resolve_schema
from src.render import render_cv_single_page, typst_available
from src.schema import Personal, TailoredCV

requires_typst = pytest.mark.skipif(
    not typst_available(),
    reason="Typst no está instalado (ni el paquete Python ni el CLI).",
)


@pytest.fixture
def pdf_path(payload: dict, template_path: Path, tmp_path: Path) -> Path:
    out = tmp_path / "cv.pdf"
    render_cv_single_page(payload, out, template_path)
    return out


@requires_typst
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
    assert len(report.checks) == 9
    assert {check.name for check in report.checks} >= {
        "Salud de texto y glifos",
        "Orden de lectura",
        "Hipervínculos clicables",
        "Sin dependencia gráfica",
    }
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


@requires_typst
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


@requires_typst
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


@requires_typst
def test_ats_keywords_use_word_boundaries(
    pdf_path: Path, profile, tailored_cv: TailoredCV
) -> None:
    cv = tailored_cv.model_copy(update={"ats_keywords_matched": ["Go", "Java"]})

    report = verify_ats(pdf_path, profile.personal, cv)

    assert not report.passed
    assert set(report.missing_keywords) == {"Go", "Java"}


@requires_typst
def test_ats_detects_wrong_phone(
    pdf_path: Path, profile, tailored_cv: TailoredCV
) -> None:
    personal = Personal.model_validate(
        {**profile.personal.model_dump(), "phone": "+54 11 0000 9999"}
    )

    report = verify_ats(pdf_path, personal, tailored_cv)

    assert not report.passed
    assert "teléfono" in report.summary()


@requires_typst
def test_pdf_text_is_not_empty(pdf_path: Path) -> None:
    assert len(extract_text(pdf_path).strip()) > 100


def test_text_health_detects_corrupt_glyphs_and_collapsed_tokens() -> None:
    clean = (
        "Lucía Fernández\n"
        "https://github.com/luciafernandez/very-long-repository-name-for-backend-services\n"
        "lucia.fernandez.engineering.team.lead@enterprise-domain.example.com\n"
        "CI/CD/Docker/Kubernetes/PostgreSQL/Redis/Terraform/OpenTelemetry\n"
        "Backend engineer building resilient APIs."
    )
    ok = _check_text_health(clean)
    assert ok.passed, ok.detail

    with_replacement = _check_text_health("Lucía Fernández\nResumen\nTexto roto \ufffd aquí.")
    assert not with_replacement.passed
    assert "reemplazo" in with_replacement.detail

    with_pua = _check_text_health("Lucía Fernández\nGlifo \ue012 privado.")
    assert not with_pua.passed
    assert "uso privado" in with_pua.detail

    glued = _check_text_health(
        "Lucía Fernández\nBackendengineerwithsevenyearsofexperiencebuildingmicroservices"
    )
    assert not glued.passed
    assert "colapsados" in glued.detail


def test_reading_order_detects_out_of_order_and_header_after_sections() -> None:
    valid_en = (
        "Lucía Fernández\n"
        "lucia@example.com | +54 11 5555 1234\n"
        "SUMMARY\nBackend engineer.\n"
        "EXPERIENCE\nNimbus Labs\n"
        "PROJECTS\nFleetPulse\n"
        "SKILLS\nPython\n"
        "EDUCATION\nUTN\n"
    )
    assert _check_reading_order(valid_en).passed

    valid_general_es = (
        "Camila Soto\n"
        "camila@example.com\n"
        "PERFIL PROFESIONAL\nAtención al cliente.\n"
        "EXPERIENCIA LABORAL\nTienda Norte\n"
        "HABILIDADES Y HERRAMIENTAS\nExcel, POS\n"
        "EDUCACIÓN\nBachiller\n"
        "DISPONIBILIDAD\nFull-time\n"
    )
    assert _check_reading_order(
        valid_general_es,
        schema=resolve_schema("general"),
    ).passed

    missing_header = (
        "EXPERIENCE\nNimbus Labs\n"
        "EDUCATION\nUTN\n"
        "Lucía Fernández\nlucia@example.com\n"
    )
    res_header = _check_reading_order(missing_header)
    assert not res_header.passed

    inverted_sections = (
        "Lucía Fernández\nlucia@example.com\n"
        "SKILLS\nPython\n"
        "EXPERIENCE\nNimbus Labs\n"
    )
    res_inverted = _check_reading_order(inverted_sections)
    assert not res_inverted.passed
    assert "fuera de orden" in res_inverted.detail

    interleaved = (
        "Lucía Fernández\nlucia@example.com\n"
        "EXPERIENCE | SKILLS\n"
        "Nimbus Labs\n"
    )
    res_interleaved = _check_reading_order(interleaved)
    assert not res_interleaved.passed
    assert "intercalados" in res_interleaved.detail


def _write_pdf_with_links(
    path: Path,
    uris: list[str],
    *,
    embed_image: bool = False,
    nested_form_image: bool = False,
) -> Path:
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)

    if uris:
        annots = ArrayObject()
        for index, uri in enumerate(uris):
            annot = DictionaryObject(
                {
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Link"),
                    NameObject("/Rect"): ArrayObject(
                        [
                            NumberObject(50),
                            NumberObject(700 - index * 20),
                            NumberObject(200),
                            NumberObject(715 - index * 20),
                        ]
                    ),
                    NameObject("/A"): DictionaryObject(
                        {
                            NameObject("/Type"): NameObject("/Action"),
                            NameObject("/S"): NameObject("/URI"),
                            NameObject("/URI"): TextStringObject(uri),
                        }
                    ),
                }
            )
            annots.append(writer._add_object(annot))
        page[NameObject("/Annots")] = annots

    if embed_image or nested_form_image:
        img = DecodedStreamObject()
        img.set_data(b"\x00\x00\x00")
        img[NameObject("/Type")] = NameObject("/XObject")
        img[NameObject("/Subtype")] = NameObject("/Image")
        img[NameObject("/Width")] = NumberObject(1)
        img[NameObject("/Height")] = NumberObject(1)
        img[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
        img[NameObject("/BitsPerComponent")] = NumberObject(8)
        img_ref = writer._add_object(img)

        xobjects = DictionaryObject()
        if nested_form_image:
            form = DecodedStreamObject()
            form.set_data(b"/Im0 Do")
            form[NameObject("/Type")] = NameObject("/XObject")
            form[NameObject("/Subtype")] = NameObject("/Form")
            form[NameObject("/BBox")] = ArrayObject(
                [NumberObject(0), NumberObject(0), NumberObject(10), NumberObject(10)]
            )
            form[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): img_ref})}
            )
            xobjects[NameObject("/Fm0")] = writer._add_object(form)
        else:
            xobjects[NameObject("/Im0")] = img_ref

        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/XObject"): xobjects}
        )

    with path.open("wb") as handle:
        writer.write(handle)
    return path


def test_hyperlinks_detects_missing_or_wrong_uri_and_normalizes(
    tmp_path: Path, tailored_cv: TailoredCV
) -> None:
    personal = Personal(
        name="Lucía Fernández",
        email="lucia@example.com",
        linkedin="linkedin.com/in/luciafernandez/",
        github="https://github.com/luciafernandez",
    )
    ok_pdf = _write_pdf_with_links(
        tmp_path / "ok.pdf",
        [
            "https://linkedin.com/in/luciafernandez",
            "https://github.com/luciafernandez/",
            "https://github.com/luciafernandez/fleetpulse",
        ],
    )
    assert _check_hyperlinks(ok_pdf, personal, tailored_cv).passed

    missing_github_pdf = _write_pdf_with_links(
        tmp_path / "missing.pdf",
        [
            "https://linkedin.com/in/luciafernandez",
            "https://github.com/otheruser",
            "https://github.com/luciafernandez/fleetpulse",
        ],
    )
    res_missing = _check_hyperlinks(missing_github_pdf, personal, tailored_cv)
    assert not res_missing.passed
    assert "GitHub" in res_missing.detail

    no_url_personal = Personal(name="Ana", email="ana@example.com")
    no_url_cv = tailored_cv.model_copy(update={"projects": [], "certifications": []})
    empty_pdf = _write_pdf_with_links(tmp_path / "empty.pdf", [])
    assert _check_hyperlinks(empty_pdf, no_url_personal, no_url_cv).passed


def test_no_graphics_detects_embedded_and_nested_raster_images(tmp_path: Path) -> None:
    clean_pdf = _write_pdf_with_links(tmp_path / "clean.pdf", [])
    assert _check_no_graphics(clean_pdf).passed

    img_pdf = _write_pdf_with_links(tmp_path / "img.pdf", [], embed_image=True)
    res_img = _check_no_graphics(img_pdf)
    assert not res_img.passed
    assert "1 imagen" in res_img.detail

    nested_pdf = _write_pdf_with_links(
        tmp_path / "nested.pdf", [], nested_form_image=True
    )
    res_nested = _check_no_graphics(nested_pdf)
    assert not res_nested.passed
    assert "1 imagen" in res_nested.detail
