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
from src.pipeline.matcher import (
    MATCHER_SCHEMA_VERSION,
    MATCHER_STAGE,
    MATCHER_TOOL_NAME,
    FitVerdict,
    KeywordAnalysis,
    KeywordCategory,
    KeywordMatchDetail,
    MatchReport,
    MatchStatus,
    RequirementMatch,
    ScoreBreakdown,
    SelectionPlan,
    classify_keywords,
    deterministic_prematch,
    match_profile_to_job,
)
from src.pipeline.models import StageMetrics, StageModelConfig, resolve_stage_model

__all__ = [
    "DEFAULT_CACHE_ROOT",
    "FitVerdict",
    "JOB_ANALYSIS_SCHEMA_VERSION",
    "JOB_ANALYZER_STAGE",
    "JOB_ANALYZER_SYSTEM_PROMPT",
    "JOB_ANALYZER_TOOL_NAME",
    "JobAnalysis",
    "JobRequirement",
    "KeywordAnalysis",
    "KeywordCategory",
    "KeywordMatchDetail",
    "MATCHER_SCHEMA_VERSION",
    "MATCHER_STAGE",
    "MATCHER_TOOL_NAME",
    "MatchReport",
    "MatchStatus",
    "RequirementMatch",
    "ScoreBreakdown",
    "SelectionPlan",
    "StageCache",
    "StageError",
    "StageMetrics",
    "StageModelConfig",
    "StageResult",
    "analyze_job",
    "build_job_analyzer_prompt",
    "classify_keywords",
    "deterministic_prematch",
    "match_profile_to_job",
    "resolve_stage_model",
    "run_structured_stage",
    "save_stage_artifacts",
]
