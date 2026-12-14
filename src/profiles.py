"""Descubrimiento y gestión de perfiles de origen."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.cv_schemas import SCHEMA_IDS
from src.schema import Profile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE = PROJECT_ROOT / "data" / "profile.json"
PROFILES_DIR = PROJECT_ROOT / "data" / "profiles"
MAX_PROFILE_NAME = 80


class ProfileStoreError(RuntimeError):
    """No se pudo listar, resolver o importar un perfil."""


@dataclass(frozen=True)
class ProfileEntry:
    id: str
    name: str
    path: Path
    default: bool = False
    default_schema: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "file": self.path.name,
            "default": self.default,
        }
        if self.default_schema:
            payload["default_schema"] = self.default_schema
        return payload


def _paths(root: Path | None) -> tuple[Path, Path]:
    base = Path(root) if root is not None else PROJECT_ROOT
    return base / "data" / "profile.json", base / "data" / "profiles"


def _relative_id(path: Path, root: Path | None) -> str:
    base = Path(root) if root is not None else PROJECT_ROOT
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _profile_meta(path: Path) -> tuple[str, str | None]:
    name = path.stem
    default_schema: str | None = None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            personal = data.get("personal")
            raw_name = personal.get("name") if isinstance(personal, dict) else None
            if isinstance(raw_name, str) and raw_name.strip():
                name = raw_name.strip()
            raw_schema = data.get("default_schema")
            if isinstance(raw_schema, str) and raw_schema in SCHEMA_IDS:
                default_schema = raw_schema
    except (OSError, json.JSONDecodeError):
        pass
    return name, default_schema


def list_profiles(root: Path | None = None) -> list[ProfileEntry]:
    """Lista data/profile.json y los perfiles de data/profiles/*.json."""
    default_path, profiles_dir = _paths(root)
    entries: list[ProfileEntry] = []
    seen: set[Path] = set()

    def add(path: Path, default: bool) -> None:
        resolved = path.resolve()
        if resolved in seen or not path.is_file() or path.suffix.lower() != ".json":
            return
        seen.add(resolved)
        name, default_schema = _profile_meta(path)
        entries.append(
            ProfileEntry(
                id=_relative_id(path, root),
                name=name,
                path=path,
                default=default,
                default_schema=default_schema,
            )
        )

    add(default_path, True)
    if profiles_dir.is_dir():
        for path in sorted(profiles_dir.glob("*.json"), key=lambda item: item.name.casefold()):
            add(path, False)

    return entries


def resolve_profile(
    identifier: str | Path | None = None,
    root: Path | None = None,
) -> Path:
    """Resuelve un perfil por ruta, id o nombre de archivo."""
    if identifier is not None:
        candidate = Path(identifier).expanduser()
        if candidate.is_file():
            return candidate
        text = str(identifier).strip()
        if text:
            matches = [
                entry
                for entry in list_profiles(root)
                if text in {entry.id, entry.path.name, entry.path.stem}
            ]
            if len(matches) == 1:
                return matches[0].path
            if len(matches) > 1:
                raise ProfileStoreError(
                    f"Hay varios perfiles que coinciden con '{text}'. "
                    "Usá el id completo."
                )
            raise ProfileStoreError(f"No existe el perfil: {text}")

    entries = list_profiles(root)
    if not entries:
        raise ProfileStoreError(
            "No hay perfiles disponibles. Creá data/profile.json o "
            "agregá un JSON en data/profiles."
        )
    return entries[0].path


def _safe_stem(path: Path) -> str:
    stem = re.sub(r"[^a-z0-9._-]+", "-", path.stem.casefold()).strip("-._")
    return (stem or "perfil")[:MAX_PROFILE_NAME]


def import_profile(source: Path, root: Path | None = None) -> ProfileEntry:
    """Valida un perfil JSON y lo copia a data/profiles con un nombre único."""
    source = Path(source)
    if not source.is_file():
        raise ProfileStoreError(f"No existe el archivo: {source}")
    try:
        content = source.read_text(encoding="utf-8")
        profile = Profile.model_validate_json(content)
    except (OSError, ValueError) as exc:
        raise ProfileStoreError(f"El perfil no es válido: {exc}") from exc

    _, profiles_dir = _paths(root)
    profiles_dir.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(source)
    target = profiles_dir / f"{stem}.json"
    counter = 2
    while target.exists():
        target = profiles_dir / f"{stem}-{counter}.json"
        counter += 1
    target.write_text(content.strip() + "\n", encoding="utf-8")

    return ProfileEntry(
        id=_relative_id(target, root),
        name=profile.personal.name,
        path=target,
        default_schema=profile.default_schema,
    )


def profiles_as_dicts(root: Path | None = None) -> list[dict[str, Any]]:
    return [entry.to_dict() for entry in list_profiles(root)]
