from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfWriter

from src.profile_importer import (
    ProfileImportError,
    draft_profile_from_text,
    extract_pdf_text_bytes,
)


def _make_minimal_pdf_with_text(text: str) -> bytes:
    """Genera un PDF válido mínimo con una línea de texto en Helvetica."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()


def test_extract_pdf_text_bytes_reads_valid_pdf() -> None:
    pdf_bytes = _make_minimal_pdf_with_text("Juan Perez Python Developer")
    extracted = extract_pdf_text_bytes(pdf_bytes)
    assert "Juan Perez Python Developer" in extracted


def test_extract_pdf_text_bytes_rejects_empty_corrupt_and_blank_pdf() -> None:
    with pytest.raises(ProfileImportError, match="vacío"):
        extract_pdf_text_bytes(b"")

    with pytest.raises(ProfileImportError, match="corrupto"):
        extract_pdf_text_bytes(b"not a pdf at all")

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    blank_buf = io.BytesIO()
    writer.write(blank_buf)
    with pytest.raises(ProfileImportError, match="texto extraíble"):
        extract_pdf_text_bytes(blank_buf.getvalue())


def test_draft_profile_from_text_uses_llm_upgrades_v2_and_does_not_save(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    class FakeClient:
        name = "openai"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            assert "tool_name" in kwargs
            return {
                "personal": {
                    "name": "María López",
                    "email": "maria@example.com",
                },
                "summary_base": "Ingeniera de software Python.",
                "experience": [
                    {
                        "company": "TechCorp",
                        "title": "Software Engineer",
                        "start": "2023-01",
                        "responsibilities": [
                            {"text": "APIs REST con Python y PostgreSQL"}
                        ],
                    }
                ],
                "skill_entries": [
                    {
                        "name": "Docker",
                        "category": "tools",
                        "proficiency": "unspecified",
                        "evidence_ids": [],
                    }
                ],
            }

    cv_text = "María López\nmaria@example.com\nIngeniera de software Python en TechCorp."
    result = draft_profile_from_text(cv_text, client=FakeClient())

    assert result["ok"] is True
    assert result["extracted_chars"] == len(cv_text)
    profile = result["profile"]
    assert profile["schema_version"] == 2
    assert profile["personal"]["name"] == "María López"
    assert profile["experience"][0]["id"]
    assert profile["skill_entries"][0]["proficiency"] == "unspecified"
    assert any("unspecified" in w for w in result["warnings"])
    assert not (tmp_path / "data").exists()


def test_draft_profile_from_text_rejects_empty_text() -> None:
    with pytest.raises(ProfileImportError, match="vacío"):
        draft_profile_from_text("   ")
