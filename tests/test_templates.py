from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from src import main as cli_main, server
from src.ats import verify_ats
from src.main import build_payload
from src.render import render_cv_single_page, typst_available
from src.schema import Profile, TailoredCV
from src.templates import (
    DEFAULT_TEMPLATE_ID,
    TEMPLATES,
    list_templates,
    resolve_template,
    templates_as_dicts,
)

ALL_TEMPLATE_IDS = (
    "silver-dev-cv",
    "basic-resume",
    "modern-cv",
    "rendercv",
    "cv-soft-and-hard",
    "pro-academic-cv",
)


def test_list_templates_returns_all_six_templates() -> None:
    entries = list_templates()
    ids = tuple(entry.id for entry in entries)
    assert ids == ALL_TEMPLATE_IDS
    assert len(entries) == len(TEMPLATES) == 6
    defaults = [entry.id for entry in entries if entry.default]
    assert defaults == [DEFAULT_TEMPLATE_ID]

    as_dicts = templates_as_dicts()
    assert len(as_dicts) == 6
    assert {item["id"] for item in as_dicts} == set(ALL_TEMPLATE_IDS)
    for item in as_dicts:
        assert set(item.keys()) == {
            "id",
            "name",
            "package",
            "file",
            "description",
            "style",
            "default",
        }


def test_resolve_template_by_default_id_path_and_invalid(tmp_path: Path) -> None:
    default_path, default_entry = resolve_template(None)
    assert default_path.is_file()
    assert default_path.name == "cv.typ"
    assert default_entry is not None
    assert default_entry.id == DEFAULT_TEMPLATE_ID

    by_id_path, by_id_entry = resolve_template("BASIC-RESUME")
    assert by_id_path.is_file()
    assert by_id_path.name == "basic-resume.typ"
    assert by_id_entry is not None
    assert by_id_entry.id == "basic-resume"

    by_rel_path, by_rel_entry = resolve_template("templates/modern-cv.typ")
    assert by_rel_path.is_file()
    assert by_rel_entry is not None
    assert by_rel_entry.id == "modern-cv"

    custom_file = tmp_path / "custom.typ"
    custom_file.write_text("= Custom", encoding="utf-8")
    custom_path, custom_entry = resolve_template(custom_file)
    assert custom_path == custom_file
    assert custom_entry is None

    with pytest.raises(ValueError, match="silver-dev-cv"):
        resolve_template("plantilla-inexistente")


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
@pytest.mark.parametrize("template_id", ALL_TEMPLATE_IDS)
def test_all_templates_render_single_page_and_pass_ats(
    template_id: str,
    tmp_path: Path,
    profile: Profile,
    tailored_cv: TailoredCV,
    job_text: str,
) -> None:
    template_path, entry = resolve_template(template_id)
    assert entry is not None and entry.id == template_id

    payload = build_payload(profile, tailored_cv)
    out_pdf = tmp_path / f"cv-{template_id}.pdf"
    fit = render_cv_single_page(payload, out_pdf, template_path)

    assert out_pdf.is_file()
    assert out_pdf.stat().st_size > 0
    assert fit.page_count == 1

    report = verify_ats(
        out_pdf,
        profile.personal,
        tailored_cv,
        profile=profile,
        job_description=job_text,
    )
    failed = [(c.name, c.detail) for c in report.checks if not c.passed]
    assert report.passed is True, f"Plantilla '{template_id}' falló ATS: {failed}"


@pytest.mark.skipif(not typst_available(), reason="Typst no está instalado")
def test_cli_generate_and_rerender_with_template_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    profile_path: Path,
    job_path: Path,
    tailored_cv: TailoredCV,
) -> None:
    monkeypatch.setattr(cli_main, "_run_job_analysis", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli_main, "_run_profile_match", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        cli_main,
        "tailor_cv",
        lambda job, prof, **kwargs: tailored_cv,
    )

    out_pdf = tmp_path / "basic.pdf"
    result_json = tmp_path / "basic-result.json"
    code = cli_main.main(
        [
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--out",
            str(out_pdf),
            "--template",
            "basic-resume",
            "--result-json",
            str(result_json),
            "--no-judge",
        ]
    )
    assert code == 0
    assert out_pdf.is_file()
    gen_result = json.loads(result_json.read_text(encoding="utf-8"))
    assert gen_result["template"] == "basic-resume"
    assert gen_result["ats_passed"] is True

    edited_cv_file = tmp_path / "edited-cv.json"
    edited_cv_file.write_text(
        json.dumps(gen_result["cv"], ensure_ascii=False),
        encoding="utf-8",
    )
    rerender_pdf = tmp_path / "modern.pdf"
    rerender_result_json = tmp_path / "modern-result.json"
    rerender_code = cli_main.main(
        [
            "rerender",
            "--cv",
            str(edited_cv_file),
            "--job",
            str(job_path),
            "--profile",
            str(profile_path),
            "--out",
            str(rerender_pdf),
            "--template",
            "modern-cv",
            "--result-json",
            str(rerender_result_json),
        ]
    )
    assert rerender_code == 0
    assert rerender_pdf.is_file()
    rerender_result = json.loads(rerender_result_json.read_text(encoding="utf-8"))
    assert rerender_result["template"] == "modern-cv"
    assert rerender_result["ats_passed"] is True


def test_server_get_api_templates() -> None:
    captured_status: list[int] = []
    handler = server.CvAgentHandler.__new__(server.CvAgentHandler)
    handler.path = "/api/templates"
    handler.wfile = io.BytesIO()
    handler.send_response = lambda code, *args, **kwargs: captured_status.append(int(code))  # type: ignore[method-assign]
    handler.send_header = lambda *args, **kwargs: None  # type: ignore[method-assign]
    handler.end_headers = lambda *args, **kwargs: None  # type: ignore[method-assign]

    handler.do_GET()

    assert captured_status == [200]
    data = json.loads(handler.wfile.getvalue().decode("utf-8"))
    assert data["ok"] is True
    ids = tuple(item["id"] for item in data["templates"])
    assert ids == ALL_TEMPLATE_IDS
