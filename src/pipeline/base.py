"""Runner común de etapas estructuradas y guardado de artefactos."""

from __future__ import annotations

import inspect
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from src.pipeline.cache import StageCache, _validate_segment, _write_json_atomic
from src.pipeline.models import StageMetrics
from src.providers import LLMProvider, ProviderError, ProviderOutputError

T = TypeVar("T", bound=BaseModel)


class StageError(RuntimeError):
    """Error irrecuperable al ejecutar o validar una etapa del pipeline."""


@dataclass
class StageResult(Generic[T]):
    """Resultado validado de una etapa junto con sus métricas de ejecución."""

    data: T
    metrics: StageMetrics


def _generate_kwargs(
    client: LLMProvider,
    *,
    system_prompt: str,
    user_prompt: str,
    model: str,
    schema: type[BaseModel],
    validation_error: str | None,
    tool_name: str,
    tool_description: str | None,
) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "model": model,
        "schema": schema,
        "validation_error": validation_error,
    }
    try:
        params = inspect.signature(client.generate).parameters
    except (TypeError, ValueError):
        return kwargs

    accepts_var_kw = any(
        param.kind == inspect.Parameter.VAR_KEYWORD for param in params.values()
    )
    if accepts_var_kw or "tool_name" in params:
        kwargs["tool_name"] = tool_name
    if accepts_var_kw or "tool_description" in params:
        kwargs["tool_description"] = tool_description
    return kwargs


def run_structured_stage(
    stage: str,
    *,
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
    client: LLMProvider,
    model: str,
    tool_name: str,
    tool_description: str | None = None,
    cache: StageCache | None = None,
    cache_key: str | None = None,
    max_attempts: int = 2,
) -> StageResult[T]:
    """Ejecuta una etapa LLM con caché opcional, reintentos y validación Pydantic."""
    if max_attempts < 1:
        raise ValueError("max_attempts debe ser al menos 1.")

    started = time.perf_counter()
    provider_name = getattr(client, "name", None)

    if cache is not None and cache_key:
        cached = cache.get(stage, cache_key, schema)
        if cached is not None:
            elapsed_ms = int(round((time.perf_counter() - started) * 1000))
            return StageResult(
                data=cached,
                metrics=StageMetrics(
                    stage=stage,
                    provider=provider_name,
                    model=model,
                    elapsed_ms=elapsed_ms,
                    cached=True,
                    attempts=0,
                ),
            )

    last_error = ""
    for attempt in range(max_attempts):
        kwargs = _generate_kwargs(
            client,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model=model,
            schema=schema,
            validation_error=last_error if attempt else None,
            tool_name=tool_name,
            tool_description=tool_description,
        )
        try:
            raw = client.generate(**kwargs)
        except ProviderOutputError as exc:
            last_error = str(exc)
        except ProviderError as exc:
            raise StageError(
                f"Error del proveedor '{provider_name or 'custom'}' en etapa '{stage}': {exc}"
            ) from exc
        else:
            try:
                data = schema.model_validate(raw)
            except ValidationError as exc:
                last_error = str(exc)
            else:
                if cache is not None and cache_key:
                    cache.set(stage, cache_key, data)
                elapsed_ms = int(round((time.perf_counter() - started) * 1000))
                return StageResult(
                    data=data,
                    metrics=StageMetrics(
                        stage=stage,
                        provider=provider_name,
                        model=model,
                        elapsed_ms=elapsed_ms,
                        cached=False,
                        attempts=attempt + 1,
                    ),
                )

    raise StageError(
        f"La etapa '{stage}' con '{model}' ({provider_name or 'custom'}) no produjo "
        f"una salida válida tras {max_attempts} intentos. Último error:\n{last_error}"
    )


def save_stage_artifacts(
    artifacts: Mapping[str, BaseModel | dict[str, Any]],
    out_dir: Path,
) -> dict[str, Path]:
    """Guarda los artefactos de cada etapa como `<stage>.json` en `out_dir`."""
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    for stage_name, payload in artifacts.items():
        cleaned = _validate_segment(stage_name, "stage")
        serialized_data = (
            payload.model_dump(mode="json")
            if isinstance(payload, BaseModel)
            else payload
        )
        target = target_dir / f"{cleaned}.json"
        _write_json_atomic(target, serialized_data)
        written[stage_name] = target

    return written
