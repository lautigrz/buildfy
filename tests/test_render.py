from __future__ import annotations

import copy
from pathlib import Path

import pytest
from pypdf import PdfReader

from src.ats import extract_text
from src.render import RenderError, render_cv_single_page, typst_available

pytestmark = pytest.mark.skipif(
    not typst_available(),
    reason="Typst no está instalado (ni el paquete Python ni el CLI).",
)


def _render(payload: dict, template_path: Path, tmp_path: Path) -> Path:
    out = tmp_path / "cv.pdf"
    render_cv_single_page(payload, out, template_path)
    return out


def test_render_creates_a_pdf(payload: dict, template_path: Path, tmp_path: Path) -> None:
    out = _render(payload, template_path, tmp_path)
    assert out.is_file()
    assert out.read_bytes()[:5] == b"%PDF-"
    assert out.stat().st_size > 1_000


def test_sample_cv_fits_in_one_page(
    payload: dict, template_path: Path, tmp_path: Path
) -> None:
    out = _render(payload, template_path, tmp_path)
    assert len(PdfReader(str(out)).pages) == 1


def test_pdf_has_extractable_text(
    payload: dict, template_path: Path, tmp_path: Path
) -> None:
    out = _render(payload, template_path, tmp_path)
    text = extract_text(out)
    folded = text.casefold()

    assert payload["personal"]["name"] in text
    assert "summary" in folded
    assert "experience" in folded
    assert "FleetPulse" in text
    assert "Python" in text
    assert "GitHub" in text
    assert "LinkedIn" in text
    assert "https://www.linkedin.com/in/luciafernandez" not in text
    assert "https://github.com/luciafernandez/fleetpulse" not in text


def test_typst_special_characters_are_literal(
    payload: dict, template_path: Path, tmp_path: Path
) -> None:
    data = dict(payload)
    data["summary"] = "C# and C++ with 100% _underscores_ *stars* #hash $dollar$ <tag> @user"
    out = _render(data, template_path, tmp_path)
    text = extract_text(out)

    for token in ("C#", "C++", "_underscores_", "*stars*", "#hash", "$dollar$", "<tag>", "@user"):
        assert token in text


def test_certification_link_label_is_localized(
    payload: dict, template_path: Path, tmp_path: Path
) -> None:
    data = copy.deepcopy(payload)
    data["certifications"][0]["link"] = "https://example.com/cert"

    en_text = extract_text(_render(data, template_path, tmp_path))
    assert "Credential" in en_text
    assert "Credencial" not in en_text

    data["lang"] = "es"
    es_text = extract_text(_render(data, template_path, tmp_path))
    assert "Credencial" in es_text


def test_missing_template_raises(payload: dict, tmp_path: Path) -> None:
    with pytest.raises(RenderError, match="No existe la plantilla"):
        render_cv_single_page(payload, tmp_path / "cv.pdf", tmp_path / "missing.typ")
