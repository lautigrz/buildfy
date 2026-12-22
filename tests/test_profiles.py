from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.profiles import (
    ProfileStoreError,
    import_profile,
    list_profiles,
    read_profile_data,
    resolve_profile,
    save_profile_data,
    validate_profile_data,
)

PROFILE_DATA = {
    "personal": {"name": "Ana Pérez", "email": "ana@example.com"},
    "summary_base": "Desarrolladora backend.",
}


def _write_profile(path: Path, name: str = "Ana Pérez") -> Path:
    data = json.loads(json.dumps(PROFILE_DATA))
    data["personal"]["name"] = name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_list_profiles_includes_default_and_extra(tmp_path: Path) -> None:
    _write_profile(tmp_path / "data" / "profile.json", "Default")
    _write_profile(tmp_path / "data" / "profiles" / "backend.json", "Backend")

    entries = list_profiles(tmp_path)

    assert [entry.name for entry in entries] == ["Default", "Backend"]
    assert entries[0].default is True
    assert entries[1].id == "data/profiles/backend.json"


def test_resolve_profile_accepts_id_and_filename(tmp_path: Path) -> None:
    _write_profile(tmp_path / "data" / "profile.json")
    extra = _write_profile(tmp_path / "data" / "profiles" / "backend.json")

    assert resolve_profile("data/profiles/backend.json", tmp_path) == extra
    assert resolve_profile("backend.json", tmp_path) == extra
    assert resolve_profile(None, tmp_path) == tmp_path / "data" / "profile.json"


def test_resolve_profile_requires_existing_profile(tmp_path: Path) -> None:
    with pytest.raises(ProfileStoreError, match="No hay perfiles"):
        resolve_profile(None, tmp_path)


def test_import_profile_validates_and_avoids_collisions(tmp_path: Path) -> None:
    source = _write_profile(tmp_path / "incoming" / "mi cv.json", "Importado")

    first = import_profile(source, tmp_path)
    second = import_profile(source, tmp_path)

    assert first.name == "Importado"
    assert first.path.name == "mi-cv.json"
    assert second.path.name == "mi-cv-2.json"
    assert first.path.is_file()
    assert resolve_profile(first.id, tmp_path) == first.path


def test_import_profile_rejects_invalid_json(tmp_path: Path) -> None:
    source = tmp_path / "bad.json"
    source.write_text("{not json", encoding="utf-8")

    with pytest.raises(ProfileStoreError, match="no es válido"):
        import_profile(source, tmp_path)


def test_read_profile_data_returns_entry_and_validated_dict(tmp_path: Path) -> None:
    _write_profile(tmp_path / "data" / "profile.json", "Ana Pérez")

    entry, payload = read_profile_data(None, tmp_path)

    assert entry.default is True
    assert entry.name == "Ana Pérez"
    assert payload["personal"]["email"] == "ana@example.com"
    assert payload["summary_base"] == "Desarrolladora backend."
    assert payload["schema_version"] == 2


def test_read_profile_data_hydrates_v1_skills_into_skill_entries(
    tmp_path: Path,
) -> None:
    path = tmp_path / "data" / "profile.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "personal": {"name": "Ana Pérez", "email": "ana@example.com"},
                "summary_base": "Backend con Python y FastAPI.",
                "skills": {
                    "languages": ["Python"],
                    "frameworks": ["FastAPI"],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    _, payload = read_profile_data(None, tmp_path)

    assert payload["schema_version"] == 2
    names = {skill["name"] for skill in payload["skill_entries"]}
    assert {"Python", "FastAPI"} <= names


def test_validate_profile_data_reports_valid_and_invalid_fields() -> None:
    ok_res = validate_profile_data(PROFILE_DATA)
    assert ok_res["ok"] is True
    assert ok_res["errors"] == []
    assert ok_res["profile"]["personal"]["name"] == "Ana Pérez"

    bad_res = validate_profile_data({"personal": {"name": "Sin Email"}})
    assert bad_res["ok"] is False
    assert bad_res["profile"] is None
    assert any(err["field"] == "personal.email" for err in bad_res["errors"])
    assert any(err["field"] == "summary_base" for err in bad_res["errors"])


def test_save_profile_data_creates_upgraded_v2_and_updates_existing(
    tmp_path: Path,
) -> None:
    raw = {
        "personal": {"name": "Lucía Gómez", "email": "lucia@example.com"},
        "summary_base": "Backend Python con FastAPI.",
        "experience": [
            {
                "company": "Acme",
                "title": "Backend Dev",
                "start": "2022-01",
                "responsibilities": [
                    {"text": "Desarrollo de APIs en Python y FastAPI"}
                ],
            }
        ],
        "skills": {"languages": ["Python"], "frameworks": ["FastAPI"]},
    }

    entry1, saved1 = save_profile_data(raw, root=tmp_path)
    assert entry1.path.parent == tmp_path / "data" / "profiles"
    assert entry1.path.name == "luc-a-g-mez.json"
    assert saved1["schema_version"] == 2
    assert saved1["experience"][0]["id"]
    assert saved1["skill_entries"]
    assert any(s["name"] == "Python" and s["evidence_ids"] for s in saved1["skill_entries"])

    # Crear otro sin identifier evita colisión de nombre
    entry2, _ = save_profile_data(raw, root=tmp_path)
    assert entry2.path.name == "luc-a-g-mez-2.json"

    # Guardar con identifier sobrescribe el existente
    updated_raw = json.loads(json.dumps(saved1))
    updated_raw["summary_base"] = "Backend Senior Python."
    entry_upd, saved_upd = save_profile_data(
        updated_raw, identifier=entry1.id, root=tmp_path
    )
    assert entry_upd.path == entry1.path
    assert saved_upd["summary_base"] == "Backend Senior Python."
    _, reloaded = read_profile_data(entry1.id, tmp_path)
    assert reloaded["summary_base"] == "Backend Senior Python."
