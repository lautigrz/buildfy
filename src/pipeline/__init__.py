"""Base modular del pipeline multi-etapa y caché local."""

from __future__ import annotations

from src.pipeline.base import (
    StageError,
    StageResult,
    run_structured_stage,
    save_stage_artifacts,
)
from src.pipeline.cache import DEFAULT_CACHE_ROOT, StageCache
from src.pipeline.models import StageMetrics, StageModelConfig, resolve_stage_model

__all__ = [
    "DEFAULT_CACHE_ROOT",
    "StageCache",
    "StageError",
    "StageMetrics",
    "StageModelConfig",
    "StageResult",
    "resolve_stage_model",
    "run_structured_stage",
    "save_stage_artifacts",
]
