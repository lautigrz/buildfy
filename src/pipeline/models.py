"""Modelos base y resolución de configuración por etapa del pipeline."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class StageMetrics(_StrictModel):
    """Métricas de ejecución de una etapa estructurada del pipeline."""

    stage: str
    provider: str | None = None
    model: str | None = None
    elapsed_ms: int = 0
    cached: bool = False
    attempts: int = 0


class StageModelConfig(_StrictModel):
    """Override explícito de proveedor y modelo para una etapa."""

    provider: str | None = None
    model: str | None = None


def _stage_env_key(stage: str) -> str:
    normalized = re.sub(r"[^A-Z0-9]+", "_", stage.strip().upper()).strip("_")
    if not normalized:
        raise ValueError("El nombre de la etapa no puede estar vacío.")
    return normalized


def _clean_provider(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().casefold()
    return cleaned or None


def _clean_model(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def resolve_stage_model(
    stage: str,
    *,
    default_provider: str | None = None,
    default_model: str | None = None,
    overrides: Mapping[str, StageModelConfig] | None = None,
) -> tuple[str | None, str | None]:
    """Resuelve proveedor y modelo para una etapa desde overrides, entorno o defaults."""
    env_prefix = f"CV_STAGE_{_stage_env_key(stage)}"
    override = overrides.get(stage) if overrides else None

    provider = (
        _clean_provider(override.provider if override else None)
        or _clean_provider(os.environ.get(f"{env_prefix}_PROVIDER"))
        or _clean_provider(default_provider)
    )
    model = (
        _clean_model(override.model if override else None)
        or _clean_model(os.environ.get(f"{env_prefix}_MODEL"))
        or _clean_model(default_model)
    )
    return provider, model
