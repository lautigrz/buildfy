"""Caché local en disco para salidas validadas de etapas del pipeline."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_CACHE_ROOT = Path(__file__).resolve().parent.parent.parent / ".cache"


def _json_default(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (set, frozenset)):
        return sorted(value, key=repr)
    raise TypeError(f"Tipo no serializable para clave de caché: {type(value).__name__}")


def _validate_segment(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned or cleaned in {".", ".."} or "/" in cleaned or "\\" in cleaned:
        raise ValueError(f"{label} inválido: {value!r}")
    return cleaned


def _write_json_atomic(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.stem}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(f"{serialized}\n")
            handle.flush()
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


class StageCache:
    """Almacena y recupera modelos Pydantic validados por etapa y clave SHA-256."""

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root is not None else DEFAULT_CACHE_ROOT

    @staticmethod
    def make_key(stage: str, schema_version: str, payload: Any) -> str:
        """Genera una clave SHA-256 determinística a partir del payload canónico."""
        canonical = json.dumps(
            {
                "stage": stage,
                "schema_version": schema_version,
                "payload": payload,
            },
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=_json_default,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _stage_dir(self, stage: str) -> Path:
        safe_stage = _validate_segment(stage, "stage")
        return self.root / safe_stage

    def _entry_path(self, stage: str, key: str) -> Path:
        safe_key = _validate_segment(key, "key")
        return self._stage_dir(stage) / f"{safe_key}.json"

    def get(self, stage: str, key: str, model_cls: type[T]) -> T | None:
        """Devuelve el modelo validado si existe en caché, o None si falta o es inválido."""
        path = self._entry_path(stage, key)
        if not path.is_file():
            return None
        try:
            text = path.read_text(encoding="utf-8")
            raw = json.loads(text)
            return model_cls.model_validate(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValidationError):
            return None

    def set(self, stage: str, key: str, data: BaseModel) -> Path:
        """Escribe de forma atómica el modelo serializado bajo `<root>/<stage>/<key>.json`."""
        path = self._entry_path(stage, key)
        return _write_json_atomic(path, data.model_dump(mode="json"))

    def clear(self, stage: str | None = None) -> int:
        """Elimina entradas de caché y devuelve la cantidad de archivos borrados."""
        if stage is not None:
            stage_dir = self._stage_dir(stage)
            if not stage_dir.is_dir():
                return 0
            removed = 0
            for entry in stage_dir.glob("*.json"):
                if entry.is_file():
                    entry.unlink()
                    removed += 1
            if not any(stage_dir.iterdir()):
                stage_dir.rmdir()
            return removed

        if not self.root.is_dir():
            return 0
        removed = 0
        for entry in self.root.rglob("*.json"):
            if entry.is_file():
                entry.unlink()
                removed += 1
        for subdir in sorted(
            (item for item in self.root.rglob("*") if item.is_dir()),
            key=lambda p: len(p.parts),
            reverse=True,
        ):
            if not any(subdir.iterdir()):
                subdir.rmdir()
        return removed
