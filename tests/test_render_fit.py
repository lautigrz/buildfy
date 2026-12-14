from __future__ import annotations

import copy
from pathlib import Path

import pytest

from src.render import render_cv_single_page


def test_single_page_compacts_layout_before_dropping_more_content(
    payload: dict,
    template_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = copy.deepcopy(payload)
    project = data["projects"][0]
    data["projects"] = [project] * 4
    last: dict = {}

    def fake_render(candidate: dict, out: Path, template: Path) -> Path:
        last.clear()
        last.update(copy.deepcopy(candidate))
        Path(out).write_bytes(b"%PDF-1.7")
        return Path(out)

    def fake_pages(path: Path) -> int:
        layout = last.get("layout") or {}
        fits = len(last.get("projects", [])) <= 3 and layout.get("font_size") == 9.5
        return 1 if fits else 2

    monkeypatch.setattr("src.render.render_cv", fake_render)
    monkeypatch.setattr("src.render._pdf_pages", fake_pages)

    fit = render_cv_single_page(data, tmp_path / "cv.pdf", template_path)

    assert fit.page_count == 1
    assert len(fit.data["projects"]) == 3
    assert fit.data["layout"]["font_size"] == 9.5
    assert "reducir proyectos a 3" in fit.adjustments
    assert "compactar layout 2" in fit.adjustments
