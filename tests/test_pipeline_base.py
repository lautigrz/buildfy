from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from src.pipeline import (
    DEFAULT_CACHE_ROOT,
    StageCache,
    StageError,
    StageMetrics,
    StageModelConfig,
    StageResult,
    resolve_stage_model,
    run_structured_stage,
    save_stage_artifacts,
)
from src.providers import ProviderError, ProviderOutputError


class SampleStageOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    score: int


def test_stage_metrics_forbids_extra_fields() -> None:
    with pytest.raises(ValueError):
        StageMetrics(stage="jd", unknown=1)  # type: ignore[call-arg]


def test_stage_cache_default_root_points_to_repo_cache() -> None:
    cache = StageCache()
    assert cache.root == DEFAULT_CACHE_ROOT
    assert cache.root.name == ".cache"


def test_stage_cache_make_key_is_order_independent() -> None:
    payload_a = {"b": 2, "a": {"y": 10, "x": 20}, "items": ["py", "sql"]}
    payload_b = {"a": {"x": 20, "y": 10}, "items": ["py", "sql"], "b": 2}

    key_a = StageCache.make_key("jd_analysis", "v1", payload_a)
    key_b = StageCache.make_key("jd_analysis", "v1", payload_b)
    key_other_version = StageCache.make_key("jd_analysis", "v2", payload_a)
    key_other_stage = StageCache.make_key("company", "v1", payload_a)

    assert key_a == key_b
    assert len(key_a) == 64
    assert key_a != key_other_version
    assert key_a != key_other_stage


def test_stage_cache_set_get_and_clear(tmp_path: Path) -> None:
    cache = StageCache(root=tmp_path)
    key = cache.make_key("jd", "v1", {"text": "Python dev"})

    assert cache.get("jd", key, SampleStageOutput) is None

    saved_path = cache.set("jd", key, SampleStageOutput(title="Backend", score=90))
    assert saved_path == tmp_path / "jd" / f"{key}.json"
    assert saved_path.is_file()
    assert list(saved_path.parent.glob("*.tmp")) == []

    loaded = cache.get("jd", key, SampleStageOutput)
    assert loaded == SampleStageOutput(title="Backend", score=90)

    other_key = cache.make_key("company", "v1", {"name": "Acme"})
    cache.set("company", other_key, SampleStageOutput(title="Acme", score=80))

    assert cache.clear("jd") == 1
    assert cache.get("jd", key, SampleStageOutput) is None
    assert cache.get("company", other_key, SampleStageOutput) is not None

    assert cache.clear() == 1
    assert cache.get("company", other_key, SampleStageOutput) is None
    assert cache.clear() == 0


def test_stage_cache_recovers_safely_from_corrupted_or_invalid_entries(
    tmp_path: Path,
) -> None:
    cache = StageCache(root=tmp_path)
    stage_dir = tmp_path / "jd"
    stage_dir.mkdir(parents=True)

    bad_json = stage_dir / "bad_json.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    assert cache.get("jd", "bad_json", SampleStageOutput) is None

    bad_schema = stage_dir / "bad_schema.json"
    bad_schema.write_text('{"title": "Only title"}', encoding="utf-8")
    assert cache.get("jd", "bad_schema", SampleStageOutput) is None


def test_resolve_stage_model_precedence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CV_STAGE_JD_ANALYSIS_PROVIDER", raising=False)
    monkeypatch.delenv("CV_STAGE_JD_ANALYSIS_MODEL", raising=False)

    assert resolve_stage_model(
        "jd_analysis",
        default_provider="gemini",
        default_model="gemini-2.5-flash",
    ) == ("gemini", "gemini-2.5-flash")

    monkeypatch.setenv("CV_STAGE_JD_ANALYSIS_PROVIDER", "openai")
    monkeypatch.setenv("CV_STAGE_JD_ANALYSIS_MODEL", "gpt-4o-mini")
    assert resolve_stage_model(
        "jd-analysis",
        default_provider="gemini",
        default_model="gemini-2.5-flash",
    ) == ("openai", "gpt-4o-mini")

    overrides = {
        "jd-analysis": StageModelConfig(
            provider="anthropic",
            model="claude-sonnet-4-5",
        )
    }
    assert resolve_stage_model(
        "jd-analysis",
        default_provider="gemini",
        default_model="gemini-2.5-flash",
        overrides=overrides,
    ) == ("anthropic", "claude-sonnet-4-5")


def test_run_structured_stage_uses_cache_and_skips_llm(tmp_path: Path) -> None:
    class FailingClient:
        name = "gemini"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("No debería llamarse al LLM en cache hit")

    cache = StageCache(root=tmp_path)
    key = cache.make_key("jd", "v1", {"job": "Python"})
    cache.set("jd", key, SampleStageOutput(title="Cached", score=95))

    result = run_structured_stage(
        "jd",
        schema=SampleStageOutput,
        system_prompt="sys",
        user_prompt="usr",
        client=FailingClient(),
        model="gemini-2.5-flash",
        tool_name="submit_jd",
        cache=cache,
        cache_key=key,
    )

    assert isinstance(result, StageResult)
    assert result.data == SampleStageOutput(title="Cached", score=95)
    assert result.metrics.cached is True
    assert result.metrics.attempts == 0
    assert result.metrics.provider == "gemini"
    assert result.metrics.model == "gemini-2.5-flash"


def test_run_structured_stage_retries_validation_error_and_caches(
    tmp_path: Path,
) -> None:
    class RetryingClient:
        name = "anthropic"

        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def generate(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            model: str,
            schema: type[BaseModel],
            validation_error: str | None = None,
            tool_name: str = "submit_cv",
            tool_description: str | None = None,
        ) -> dict[str, Any]:
            self.calls.append(
                {
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "model": model,
                    "schema": schema,
                    "validation_error": validation_error,
                    "tool_name": tool_name,
                    "tool_description": tool_description,
                }
            )
            if len(self.calls) == 1:
                return {"title": "Sin score"}
            return {"title": "Backend", "score": 88}

    client = RetryingClient()
    cache = StageCache(root=tmp_path)
    key = cache.make_key("jd", "v1", {"job": "Go"})

    result = run_structured_stage(
        "jd",
        schema=SampleStageOutput,
        system_prompt="sys",
        user_prompt="usr",
        client=client,
        model="claude-sonnet-4-5",
        tool_name="submit_jd",
        tool_description="Analiza la oferta.",
        cache=cache,
        cache_key=key,
        max_attempts=2,
    )

    assert result.data == SampleStageOutput(title="Backend", score=88)
    assert result.metrics.cached is False
    assert result.metrics.attempts == 2
    assert result.metrics.elapsed_ms >= 0
    assert len(client.calls) == 2
    assert client.calls[0]["validation_error"] is None
    assert client.calls[0]["tool_name"] == "submit_jd"
    assert client.calls[0]["tool_description"] == "Analiza la oferta."
    assert client.calls[1]["validation_error"] is not None
    assert "score" in client.calls[1]["validation_error"]
    assert cache.get("jd", key, SampleStageOutput) == result.data


def test_run_structured_stage_supports_legacy_stub_without_tool_name() -> None:
    class LegacyStubClient:
        name = "legacy"

        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def generate(
            self,
            *,
            system_prompt: str,
            user_prompt: str,
            model: str,
            schema: type[BaseModel],
            validation_error: str | None = None,
        ) -> dict[str, Any]:
            self.calls.append(
                {
                    "system_prompt": system_prompt,
                    "user_prompt": user_prompt,
                    "model": model,
                    "schema": schema,
                    "validation_error": validation_error,
                }
            )
            return {"title": "Legacy", "score": 77}

    client = LegacyStubClient()
    result = run_structured_stage(
        "jd",
        schema=SampleStageOutput,
        system_prompt="sys",
        user_prompt="usr",
        client=client,
        model="legacy-model",
        tool_name="submit_jd",
        tool_description="No debe romperse si el stub no lo acepta.",
    )

    assert result.data == SampleStageOutput(title="Legacy", score=77)
    assert result.metrics.attempts == 1
    assert len(client.calls) == 1


def test_run_structured_stage_raises_stage_error_on_exhausted_attempts() -> None:
    class InvalidOutputClient:
        name = "openai"

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            raise ProviderOutputError("JSON truncado")

    with pytest.raises(StageError, match="2 intentos"):
        run_structured_stage(
            "jd",
            schema=SampleStageOutput,
            system_prompt="sys",
            user_prompt="usr",
            client=InvalidOutputClient(),
            model="gpt-4o-mini",
            tool_name="submit_jd",
            max_attempts=2,
        )


def test_run_structured_stage_raises_stage_error_immediately_on_provider_error() -> None:
    class BrokenProviderClient:
        name = "openai"

        def __init__(self) -> None:
            self.attempts = 0

        def generate(self, **kwargs: Any) -> dict[str, Any]:
            self.attempts += 1
            raise ProviderError("API key inválida")

    client = BrokenProviderClient()
    with pytest.raises(StageError, match="API key inválida"):
        run_structured_stage(
            "jd",
            schema=SampleStageOutput,
            system_prompt="sys",
            user_prompt="usr",
            client=client,
            model="gpt-4o-mini",
            tool_name="submit_jd",
            max_attempts=3,
        )
    assert client.attempts == 1


def test_save_stage_artifacts_writes_json_files(tmp_path: Path) -> None:
    out_dir = tmp_path / "artifacts"
    written = save_stage_artifacts(
        {
            "jd": SampleStageOutput(title="Backend", score=92),
            "metrics": {"total_ms": 123},
        },
        out_dir,
    )

    assert set(written.keys()) == {"jd", "metrics"}
    assert written["jd"] == out_dir / "jd.json"
    assert written["metrics"] == out_dir / "metrics.json"
    assert json.loads(written["jd"].read_text(encoding="utf-8")) == {
        "title": "Backend",
        "score": 92,
    }
    assert json.loads(written["metrics"].read_text(encoding="utf-8")) == {
        "total_ms": 123,
    }
