from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.profiles import (
    ProfileStoreError,
    import_profile,
    list_profiles,
    resolve_profile,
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
