"""Proveedores de LLM con salida JSON estructurada y configuración flexible."""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel

PROVIDER_NAMES = ("anthropic", "gemini", "openai", "deepseek", "openrouter", "ollama")
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "deepseek": "deepseek-flash",
    "openrouter": "openai/gpt-4o-mini",
    "ollama": "qwen3:4b",
}
MODEL_OPTIONS = {
    "anthropic": ("claude-sonnet-4-5", "claude-haiku-4-5"),
    "gemini": ("gemini-3.5-flash-lite", "gemini-2.5-pro", "gemini-2.0-flash"),
    "openai": ("gpt-4o-mini", "gpt-4o"),
    "deepseek": ("deepseek-flash",),
    "openrouter": (
        "openai/gpt-4o-mini",
        "anthropic/claude-sonnet-4.5",
        "google/gemini-2.5-flash",
    ),
    "ollama": (
        "qwen3:4b",
        "qwen3:4b-instruct-2507-q4_K_M",
        "qwen2.5:3b",
        "qwen3:1.7b",
    ),
}
KEY_ENV_VARS = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "ollama": (),
}
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_DEFAULT_NUM_CTX = 8192
OLLAMA_DEFAULT_TIMEOUT = 240.0
_THINK_TAG_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
TOOL_NAME = "submit_cv"
MAX_TOKENS = 8192
GEMINI_MAX_OUTPUT_TOKENS = 32768
MAX_API_ATTEMPTS = 3
TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504, 529}
TRANSIENT_MARKERS = (
    "429",
    "503",
    "529",
    "overloaded",
    "high demand",
    "rate limit",
    "temporarily unavailable",
    "connection reset",
    "connection aborted",
    "timed out",
)
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
)

T = TypeVar("T")


class ProviderError(RuntimeError):
    """Error de configuración o de comunicación con el proveedor."""


class ProviderOutputError(ProviderError):
    """El proveedor respondió algo que no es un objeto JSON utilizable."""


class LLMProvider(Protocol):
    name: str

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        """Devuelve el objeto JSON crudo; la validación Pydantic queda afuera."""


def _is_transient(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(exc, "code", None)
    if isinstance(status, str) and status.isdigit():
        status = int(status)
    if isinstance(status, int) and status in TRANSIENT_STATUS_CODES:
        return True
    message = str(exc).casefold()
    return any(marker in message for marker in TRANSIENT_MARKERS)


def _safe_message(exc: Exception) -> str:
    message = str(exc)
    message = re.sub(r"(https?://)[^/\s:@]+:[^/\s@]+@", r"\1***:***@", message)
    for pattern in SECRET_PATTERNS:
        message = pattern.sub("***", message)
    return message


def _call_with_retries(call: Callable[[], T]) -> T:
    for attempt in range(MAX_API_ATTEMPTS):
        try:
            return call()
        except Exception as exc:
            if not _is_transient(exc) or attempt == MAX_API_ATTEMPTS - 1:
                raise
            time.sleep(min(2**attempt, 8))
    raise AssertionError("unreachable")


def _base_url() -> str | None:
    return os.environ.get("CV_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or None


def _deepseek_base_url() -> str:
    return os.environ.get("DEEPSEEK_BASE_URL") or DEEPSEEK_BASE_URL


def _openrouter_base_url() -> str:
    return os.environ.get("OPENROUTER_BASE_URL") or OPENROUTER_BASE_URL


def _openrouter_think_enabled() -> bool:
    return _bool_from_env("OPENROUTER_THINK", False)


def ollama_base_url() -> str:
    raw = (os.environ.get("OLLAMA_BASE_URL") or OLLAMA_BASE_URL).strip()
    cleaned = raw.rstrip("/")
    if cleaned.casefold().endswith("/v1"):
        cleaned = cleaned[:-3].rstrip("/")
    return cleaned or OLLAMA_BASE_URL


def _bool_from_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().casefold()
    if lowered in {"1", "true", "yes", "on", "si", "sí"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    return default


def _int_from_env(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
        return value if value > 0 else default
    except ValueError:
        return default


def _float_from_env(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
        return value if value > 0 else default
    except ValueError:
        return default


def detect_ollama_models(
    base_url: str | None = None,
    *,
    timeout: float = 1.5,
    allow_in_pytest: bool = False,
) -> tuple[bool, list[str], str | None]:
    """Detecta si Ollama está activo y devuelve los modelos instalados (priorizando qwen)."""
    if (
        os.environ.get("PYTEST_CURRENT_TEST")
        and not allow_in_pytest
        and not (os.environ.get("OLLAMA_BASE_URL") or "").strip()
    ):
        return False, [], None

    url = (base_url or ollama_base_url()).strip().rstrip("/")
    if url.casefold().endswith("/v1"):
        url = url[:-3].rstrip("/")
    endpoint = f"{url}/api/tags"
    try:
        with urllib.request.urlopen(endpoint, timeout=timeout) as response:
            raw_bytes = response.read()
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        json.JSONDecodeError,
        ValueError,
    ) as exc:
        return False, [], _safe_message(exc)

    raw_models = payload.get("models") if isinstance(payload, dict) else None
    models: list[str] = []
    seen: set[str] = set()
    if isinstance(raw_models, list):
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or entry.get("model") or "").strip()
            if name and name not in seen:
                seen.add(name)
                models.append(name)

    models.sort(key=lambda item: 0 if "qwen" in item.casefold() else 1)
    return True, models, None


def _env_key(provider: str) -> str | None:
    for variable in KEY_ENV_VARS[provider]:
        value = os.environ.get(variable)
        if value:
            return value
    return None


def _has_key(provider: str) -> bool:
    if provider == "ollama":
        if (os.environ.get("OLLAMA_BASE_URL") or "").strip():
            return True
        ok, _, _ = detect_ollama_models()
        return ok
    if _env_key(provider):
        return True
    return provider == "openai" and bool(_base_url())


def available_providers() -> list[str]:
    return [name for name in PROVIDER_NAMES if _has_key(name)]


def provider_catalog() -> dict[str, Any]:
    """Opciones de proveedor/modelo para la UI, sin exigir una selección."""
    ollama_ok, ollama_models, ollama_error = detect_ollama_models()
    ollama_configured = bool((os.environ.get("OLLAMA_BASE_URL") or "").strip())

    available: list[str] = []
    for name in PROVIDER_NAMES:
        if name == "ollama":
            if ollama_ok or ollama_configured:
                available.append(name)
        elif _has_key(name):
            available.append(name)

    configured = (os.environ.get("CV_PROVIDER") or "").strip().casefold()
    provider = configured if configured in available else (available[0] if available else None)
    model = None
    models: dict[str, list[str]] = {}
    for name in available:
        if name == "ollama":
            models[name] = list(ollama_models) if ollama_models else list(MODEL_OPTIONS["ollama"])
        else:
            models[name] = list(MODEL_OPTIONS.get(name, (DEFAULT_MODELS[name],)))

    if provider is not None:
        env_model = (os.environ.get("CV_MODEL") or "").strip()
        if env_model:
            model = env_model
        elif provider == "ollama" and models.get("ollama"):
            model = models["ollama"][0]
        else:
            model = DEFAULT_MODELS[provider]
        if model not in models[provider]:
            models[provider] = [model, *models[provider]]
    return {
        "available": available,
        "provider": provider,
        "model": model,
        "models": models,
        "local": {
            "ollama": {
                "available": ollama_ok,
                "base_url": ollama_base_url(),
                "models": ollama_models,
                "error": ollama_error,
            }
        },
    }


def api_key_for(provider: str) -> str:
    if provider == "ollama":
        return "ollama"
    key = _env_key(provider)
    if key:
        return key
    if provider == "openai" and _base_url():
        return "not-needed"
    variables = " o ".join(KEY_ENV_VARS[provider])
    raise ProviderError(
        f"Falta la API key de {provider}. Configurá {variables}."
    )


def _provider_from_model(model: str) -> str | None:
    normalized = model.strip().casefold()
    if normalized.startswith("claude"):
        return "anthropic"
    if normalized.startswith("gemini") or normalized.startswith("models/gemini"):
        return "gemini"
    if normalized.startswith("deepseek"):
        return "deepseek"
    if normalized.startswith("openrouter/"):
        return "openrouter"
    if normalized.startswith(("gpt-", "gpt", "o1", "o3", "o4", "chatgpt")):
        return "openai"
    if any(
        token in normalized
        for token in (
            "openai/",
            "llama",
            "mistral",
            "qwen",
            "openrouter",
            "groq",
        )
    ):
        return "openai"
    return None


def resolve_provider(
    provider: str | None = None,
    model: str | None = None,
) -> tuple[str, str]:
    """Resuelve proveedor y modelo desde argumentos, entorno o autodetección."""
    provider_name = (provider or os.environ.get("CV_PROVIDER") or "").strip().casefold()
    model_name = (model or os.environ.get("CV_MODEL") or "").strip()

    if provider_name and provider_name not in PROVIDER_NAMES:
        raise ProviderError(
            f"Proveedor desconocido: '{provider_name}'. "
            f"Opciones: {', '.join(PROVIDER_NAMES)}."
        )

    inferred = _provider_from_model(model_name) if model_name else None

    if not provider_name:
        if _base_url():
            provider_name = "openai"
        elif inferred:
            if (
                inferred != "openrouter"
                and not _has_key(inferred)
                and _has_key("openrouter")
            ):
                provider_name = "openrouter"
            else:
                provider_name = inferred
        else:
            available = [name for name in PROVIDER_NAMES if _has_key(name)]
            if len(available) == 1:
                provider_name = available[0]
            elif len(available) > 1:
                raise ProviderError(
                    "Hay varias API keys configuradas. Elegí el proveedor con "
                    "CV_PROVIDER o --provider."
                )
            else:
                raise ProviderError(
                    "No hay ninguna API key configurada. Configurá GEMINI_API_KEY "
                    "(o GOOGLE_API_KEY), ANTHROPIC_API_KEY, OPENAI_API_KEY, "
                    "DEEPSEEK_API_KEY u OPENROUTER_API_KEY, o una CV_BASE_URL "
                    "compatible con OpenAI."
                )
    elif inferred and inferred != provider_name:
        uses_gateway = provider_name == "openai" and bool(_base_url())
        if not uses_gateway and provider_name not in ("openrouter", "ollama"):
            raise ProviderError(
                f"El modelo '{model_name}' parece corresponder a '{inferred}', "
                f"pero el proveedor elegido es '{provider_name}'."
            )

    if not _has_key(provider_name):
        api_key_for(provider_name)

    if not model_name and provider_name == "ollama":
        ok, detected_models, _ = detect_ollama_models()
        if ok and detected_models:
            return provider_name, detected_models[0]

    return provider_name, model_name or DEFAULT_MODELS[provider_name]


def _prepare_prompt(user_prompt: str, validation_error: str | None) -> str:
    if not validation_error:
        return user_prompt
    return (
        f"{user_prompt}\n\n"
        "La respuesta anterior no pasó la validación:\n"
        f"{validation_error}\n"
        "Corregí esos puntos y devolvé un JSON válido que cumpla el schema. "
        "No inventes datos."
    )


def _json_object_end(text: str, start: int) -> int | None:
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    start = cleaned.find("{")
    if start == -1:
        raise ProviderOutputError(
            f"La respuesta no contiene un objeto JSON: {cleaned[:200]!r}"
        )

    end = _json_object_end(cleaned, start)
    if end is None:
        raise ProviderOutputError(
            "La respuesta JSON está incompleta o truncada: falta el cierre del "
            f"objeto. Fragmento recibido: {cleaned[:200]!r}"
        )

    try:
        data = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ProviderOutputError(f"JSON inválido: {exc}") from exc

    if not isinstance(data, dict):
        raise ProviderOutputError("La respuesta JSON debe ser un objeto.")
    return data


def _strip_gemini_unsupported(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_gemini_unsupported(item)
            for key, item in value.items()
            if key != "additionalProperties"
        }
    if isinstance(value, list):
        return [_strip_gemini_unsupported(item) for item in value]
    return value


def _gemini_schema(schema: type[BaseModel]) -> dict[str, Any]:
    """Gemini no acepta additionalProperties en response_schema."""
    return _strip_gemini_unsupported(schema.model_json_schema())


def _gemini_max_output_tokens(model: str) -> int:
    lowered = model.casefold()
    if "gemini-1.5" in lowered or "gemini-2.0" in lowered:
        return MAX_TOKENS
    return GEMINI_MAX_OUTPUT_TOKENS


def _gemini_thinking_config(types: Any, model: str) -> Any | None:
    if "2.5-flash" in model.casefold():
        return types.ThinkingConfig(thinking_budget=0)
    return None


def _gemini_finish_reason(response: Any) -> str | None:
    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return None
    reason = getattr(candidates[0], "finish_reason", None)
    if reason is None:
        return None
    return getattr(reason, "name", None) or str(reason)


def _build_anthropic(api_key: str | None) -> Any:
    try:
        from anthropic import Anthropic
    except ImportError as exc:
        raise ProviderError(
            "El paquete 'anthropic' no está instalado. Corré: pip install -e ."
        ) from exc
    return Anthropic(api_key=api_key or api_key_for("anthropic"))


def _build_gemini(api_key: str | None) -> Any:
    try:
        from google import genai
    except ImportError as exc:
        raise ProviderError(
            "El paquete 'google-genai' no está instalado. Corré: pip install -e ."
        ) from exc
    return genai.Client(api_key=api_key or api_key_for("gemini"))


def _build_openai(api_key: str | None) -> Any:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise ProviderError(
            "El paquete 'openai' no está instalado. Corré: pip install -e ."
        ) from exc
    kwargs: dict[str, Any] = {"api_key": api_key or api_key_for("openai")}
    if _base_url():
        kwargs["base_url"] = _base_url()
    return OpenAI(**kwargs)


def _build_deepseek(api_key: str | None) -> Any:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise ProviderError(
            "El paquete 'openai' no está instalado. Corré: pip install -e ."
        ) from exc
    return OpenAI(
        api_key=api_key or api_key_for("deepseek"),
        base_url=_deepseek_base_url(),
    )


def _build_openrouter(api_key: str | None) -> Any:
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise ProviderError(
            "El paquete 'openai' no está instalado. Corré: pip install -e ."
        ) from exc
    return OpenAI(
        api_key=api_key or api_key_for("openrouter"),
        base_url=_openrouter_base_url(),
        default_headers={"X-Title": "cv-agent"},
    )


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str | None = None, client: Any | None = None) -> None:
        self._client = client or _build_anthropic(api_key)

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        tool = {
            "name": tool_name,
            "description": (
                tool_description
                or "Devuelve el objeto JSON estructurado según el schema indicado."
            ),
            "input_schema": schema.model_json_schema(),
        }
        try:
            response = _call_with_retries(
                lambda: self._client.messages.create(
                    model=model,
                    max_tokens=MAX_TOKENS,
                    temperature=0,
                    system=system_prompt,
                    tools=[tool],
                    tool_choice={"type": "tool", "name": tool_name},
                    messages=[
                        {
                            "role": "user",
                            "content": _prepare_prompt(user_prompt, validation_error),
                        }
                    ],
                )
            )
        except Exception as exc:
            raise ProviderError(
                f"Error llamando a Anthropic: {_safe_message(exc)}"
            ) from exc

        block = next(
            (
                item
                for item in getattr(response, "content", [])
                if getattr(item, "type", None) == "tool_use"
            ),
            None,
        )
        if block is None:
            raise ProviderOutputError(
                f"El modelo no devolvió la herramienta {tool_name}."
            )
        payload = getattr(block, "input", None)
        if not isinstance(payload, dict):
            raise ProviderOutputError(
                f"La herramienta {tool_name} no devolvió un objeto JSON."
            )
        return payload


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str | None = None, client: Any | None = None) -> None:
        self._client = client or _build_gemini(api_key)

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        del tool_name, tool_description
        from google.genai import types

        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "response_mime_type": "application/json",
            "response_schema": _gemini_schema(schema),
            "temperature": 0,
            "max_output_tokens": _gemini_max_output_tokens(model),
        }
        thinking_config = _gemini_thinking_config(types, model)
        if thinking_config is not None:
            config_kwargs["thinking_config"] = thinking_config
        config = types.GenerateContentConfig(**config_kwargs)
        try:
            response = _call_with_retries(
                lambda: self._client.models.generate_content(
                    model=model,
                    contents=_prepare_prompt(user_prompt, validation_error),
                    config=config,
                )
            )
        except Exception as exc:
            raise ProviderError(
                f"Error llamando a Gemini: {_safe_message(exc)}"
            ) from exc

        finish_reason = _gemini_finish_reason(response)
        if finish_reason == "MAX_TOKENS":
            usage = getattr(response, "usage_metadata", None)
            thoughts = getattr(usage, "thoughts_token_count", None)
            detail = f" (tokens de pensamiento: {thoughts})" if thoughts else ""
            raise ProviderOutputError(
                "Gemini agotó max_output_tokens y la respuesta quedó truncada"
                f"{detail}. Probá de nuevo, usá un modelo sin thinking o reducí "
                "el tamaño del perfil."
            )

        try:
            text = response.text
        except Exception as exc:
            raise ProviderOutputError(f"Gemini no devolvió texto: {exc}") from exc
        if not text:
            suffix = f" (finish_reason: {finish_reason})" if finish_reason else ""
            raise ProviderOutputError(f"Gemini no devolvió texto{suffix}.")
        return _extract_json(text)


def _openai_messages(
    system_prompt: str,
    user_prompt: str,
    schema: type[BaseModel],
    validation_error: str | None,
) -> list[dict[str, str]]:
    schema_text = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    prompt = (
        _prepare_prompt(user_prompt, validation_error)
        + "\n\nRespondé únicamente con un objeto JSON que cumpla este JSON "
        "Schema:\n"
        + schema_text
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]


def _openai_compatible_generate(
    client: Any,
    *,
    label: str,
    model: str,
    messages: list[dict[str, str]],
    extra_body: dict[str, Any] | None = None,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if extra_body is not None:
        payload["extra_body"] = extra_body

    def request(body: dict[str, Any]) -> Any:
        return _call_with_retries(lambda: client.chat.completions.create(**body))

    current_payload = dict(payload)
    while True:
        try:
            response = request(current_payload)
            break
        except Exception as exc:
            lowered = str(exc).casefold()
            removed = False
            if "response_format" in current_payload and "response_format" in lowered:
                current_payload = {
                    key: value
                    for key, value in current_payload.items()
                    if key != "response_format"
                }
                removed = True
            if "extra_body" in current_payload and any(
                marker in lowered for marker in ("reasoning", "extra_body", "unknown")
            ):
                current_payload = {
                    key: value
                    for key, value in current_payload.items()
                    if key != "extra_body"
                }
                removed = True
            if not removed:
                raise ProviderError(
                    f"Error llamando a {label}: {_safe_message(exc)}"
                ) from exc

    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError) as exc:
        raise ProviderOutputError(f"{label} no devolvió contenido.") from exc
    if not content:
        raise ProviderOutputError(f"{label} devolvió contenido vacío.")
    return _extract_json(content)


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str | None = None, client: Any | None = None) -> None:
        self._client = client or _build_openai(api_key)

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        del tool_name, tool_description
        messages = _openai_messages(
            system_prompt, user_prompt, schema, validation_error
        )
        return _openai_compatible_generate(
            self._client,
            label="OpenAI",
            model=model,
            messages=messages,
        )


class DeepSeekProvider:
    name = "deepseek"

    def __init__(self, api_key: str | None = None, client: Any | None = None) -> None:
        self._client = client or _build_deepseek(api_key)

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        del tool_name, tool_description
        messages = _openai_messages(
            system_prompt, user_prompt, schema, validation_error
        )
        return _openai_compatible_generate(
            self._client,
            label="DeepSeek",
            model=model,
            messages=messages,
            extra_body={"thinking": {"type": "disabled"}},
            max_tokens=MAX_TOKENS,
        )


class OpenRouterProvider:
    name = "openrouter"

    def __init__(self, api_key: str | None = None, client: Any | None = None) -> None:
        self._client = client or _build_openrouter(api_key)

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        del tool_name, tool_description
        messages = _openai_messages(
            system_prompt, user_prompt, schema, validation_error
        )
        extra_body = (
            None
            if _openrouter_think_enabled()
            else {"reasoning": {"enabled": False}}
        )
        return _openai_compatible_generate(
            self._client,
            label="OpenRouter",
            model=model,
            messages=messages,
            extra_body=extra_body,
            max_tokens=MAX_TOKENS,
        )


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self._base_url = (base_url or ollama_base_url()).strip().rstrip("/")
        if self._base_url.casefold().endswith("/v1"):
            self._base_url = self._base_url[:-3].rstrip("/")
        self._timeout = timeout

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        schema: type[BaseModel],
        validation_error: str | None = None,
        tool_name: str = TOOL_NAME,
        tool_description: str | None = None,
    ) -> dict[str, Any]:
        del tool_name, tool_description
        endpoint = f"{self._base_url}/api/chat"
        timeout = (
            self._timeout
            if self._timeout is not None
            else _float_from_env("OLLAMA_TIMEOUT", OLLAMA_DEFAULT_TIMEOUT)
        )
        body = {
            "model": model,
            "stream": False,
            "think": _bool_from_env("OLLAMA_THINK", False),
            "format": schema.model_json_schema(),
            "options": {
                "num_ctx": _int_from_env("OLLAMA_NUM_CTX", OLLAMA_DEFAULT_NUM_CTX),
                "temperature": 0.1,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": _prepare_prompt(user_prompt, validation_error),
                },
            ],
        }
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=encoded,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw_bytes = response.read()
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace").strip()
            except OSError:
                pass
            suffix = f" — {detail[:200]}" if detail else ""
            raise ProviderError(
                f"Error HTTP llamando a Ollama ({endpoint}, estado {exc.code}): "
                f"{_safe_message(exc)}{suffix}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError(
                f"No se pudo conectar con Ollama en {self._base_url}: {_safe_message(exc)}"
            ) from exc

        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderOutputError(
                f"Ollama devolvió una respuesta no JSON: {exc}"
            ) from exc

        if not isinstance(raw, dict):
            raise ProviderOutputError("Ollama devolvió una respuesta inesperada.")

        message = raw.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            fallback_content = raw.get("response")
            content = fallback_content if isinstance(fallback_content, str) else ""

        cleaned = _THINK_TAG_RE.sub("", content).strip()
        if not cleaned:
            raise ProviderOutputError("Ollama devolvió contenido vacío.")
        return _extract_json(cleaned)


def create_provider(name: str) -> LLMProvider:
    normalized = name.strip().casefold()
    if normalized == "anthropic":
        return AnthropicProvider()
    if normalized == "gemini":
        return GeminiProvider()
    if normalized == "openai":
        return OpenAIProvider()
    if normalized == "deepseek":
        return DeepSeekProvider()
    if normalized == "openrouter":
        return OpenRouterProvider()
    if normalized == "ollama":
        return OllamaProvider()
    raise ProviderError(
        f"Proveedor desconocido: '{name}'. Opciones: {', '.join(PROVIDER_NAMES)}."
    )
