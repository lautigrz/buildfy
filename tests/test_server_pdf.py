from __future__ import annotations

from pathlib import Path

import pytest

from src import server


def test_sanitize_pdf_filename() -> None:
    assert server.sanitize_pdf_filename("CV-Ejemplo") == "CV-Ejemplo.pdf"
    assert server.sanitize_pdf_filename("CV-Ejemplo.PDF") == "CV-Ejemplo.PDF"
    assert server.sanitize_pdf_filename("../sub/mi:cv*2026") == "mi-cv-2026.pdf"

    with pytest.raises(ValueError, match="nombre válido"):
        server.sanitize_pdf_filename("   ")


def test_resolve_output_dir_from_env_and_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CV_OUTPUT_DIR", raising=False)
    assert server.resolve_output_dir(tmp_path) == (tmp_path / "output").resolve()

    (tmp_path / ".env").write_text("CV_OUTPUT_DIR=mis_cvs\n", encoding="utf-8")
    assert server.resolve_output_dir(tmp_path) == (tmp_path / "mis_cvs").resolve()

    custom_abs = (tmp_path / "custom_dir").resolve()
    monkeypatch.setenv("CV_OUTPUT_DIR", str(custom_abs))
    assert server.resolve_output_dir(tmp_path) == custom_abs


def test_cleanup_pending_pdf_deletes_undownloaded_file(tmp_path: Path) -> None:
    staged = tmp_path / "preview.pdf"
    staged.write_bytes(b"%PDF-1.4 test")
    server._PENDING_PDF_PATH = staged

    server._cleanup_pending_pdf()

    assert not staged.exists()
    assert server._PENDING_PDF_PATH is None
