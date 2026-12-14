"""Base modular del pipeline multi-etapa y caché local."""

from __future__ import annotations

from src.pipeline.base import (
    StageError,
    StageResult,
    run_structured_stage,
    save_stage_artifacts,
)
from src.pipeline.cache import DEFAULT_CACHE_ROOT, StageCache
from src.pipeline.job_analyzer import (
    JOB_ANALYSIS_SCHEMA_VERSION,
    JOB_ANALYZER_STAGE,
    JOB_ANALYZER_SYSTEM_PROMPT,
    JOB_ANALYZER_TOOL_NAME,
    JobAnalysis,
    JobRequirement,
    analyze_job,
    build_job_analyzer_prompt,
)
from src.pipeline.models import StageMetrics, StageModelConfig, resolve_stage_model

__all__ = [
    "DEFAULT_CACHE_ROOT",
    "JOB_ANALYSIS_SCHEMA_VERSION",
    "JOB_ANALYZER_STAGE",
    "JOB_ANALYZER_SYSTEM_PROMPT",
    "JOB_ANALYZER_TOOL_NAME",
    "JobAnalysis",
    "JobRequirement",
    "StageCache",
    "StageError",
    "StageMetrics",
    "StageModelConfig",
    "StageResult",
    "analyze_job",
    "build_job_analyzer_prompt",
    "resolve_stage_model",
    "run_structured_stage",
    "save_stage_artifacts",
]
