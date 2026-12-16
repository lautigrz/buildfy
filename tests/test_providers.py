from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from src.providers import (
    DEEPSEEK_BASE_URL,
    GEMINI_MAX_OUTPUT_TOKENS,
    MAX_TOKENS,
    OPENROUTER_BASE_URL,
    AnthropicProvider,
    DeepSeekProvider,
    GeminiProvider,
    OpenAIProvider,
    OpenRouterProvider,
    ProviderError,
    ProviderOutputError,
    _call_with_retries,
    _extract_json,
    _gemini_schema,
    _safe_message,
    create_provider,
    provider_catalog,
    resolve_provider,
)
from src.schema import TailoredCV


class FakeEndpoint:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


def _clear_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for variable in (
        "CV_PROVIDER",
        "CV_MODEL",
        "CV_BASE_URL",
        "OPENAI_BASE_URL",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "OPENAI_API_KEY",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_BASE_URL",
        "OPENROUTER_API_KEY",
        "OPENROUTER_BASE_URL",
    ):
        monkeypatch.delenv(variable, raising=False)


def test_resolve_provider_infers_from_single_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    assert resolve_provider() == ("gemini", "gemini-3.5-flash-lite")


def test_provider_catalog_lists_available_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    catalog = provider_catalog()

    assert catalog["available"] == ["gemini"]
    assert catalog["provider"] == "gemini"
    assert catalog["model"] == "gemini-3.5-flash-lite"
    assert "gemini-2.5-pro" in catalog["models"]["gemini"]


def test_provider_catalog_uses_configured_provider_and_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("CV_PROVIDER", "openrouter")
    monkeypatch.setenv("CV_MODEL", "google/gemini-2.5-flash")

    catalog = provider_catalog()

    assert catalog["available"] == ["gemini", "openrouter"]
    assert catalog["provider"] == "openrouter"
    assert catalog["model"] == "google/gemini-2.5-flash"
    assert "google/gemini-2.5-flash" in catalog["models"]["openrouter"]


def test_provider_catalog_without_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)

    catalog = provider_catalog()

    assert catalog == {
        "available": [],
        "provider": None,
        "model": None,
        "models": {},
        "local": {
            "ollama": {
                "available": False,
                "base_url": "http://localhost:11434",
                "models": [],
                "error": None,
            }
        },
    }


def test_resolve_provider_infers_from_model(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    assert resolve_provider(model="gemini-2.0-flash") == ("gemini", "gemini-2.0-flash")


def test_resolve_provider_infers_deepseek_from_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    assert resolve_provider() == ("deepseek", "deepseek-flash")


def test_resolve_provider_infers_deepseek_from_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    assert resolve_provider(model="deepseek-flash") == (
        "deepseek",
        "deepseek-flash",
    )


def test_resolve_provider_infers_openrouter_from_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    assert resolve_provider() == ("openrouter", "openai/gpt-4o-mini")


def test_resolve_provider_allows_openrouter_vendor_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    assert resolve_provider("openrouter", "anthropic/claude-sonnet-4.5") == (
        "openrouter",
        "anthropic/claude-sonnet-4.5",
    )


def test_resolve_provider_falls_back_to_openrouter_for_vendor_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    assert resolve_provider(model="openai/gpt-4o-mini") == (
        "openrouter",
        "openai/gpt-4o-mini",
    )


def test_resolve_provider_uses_cv_provider_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("CV_PROVIDER", "anthropic")

    assert resolve_provider() == ("anthropic", "claude-sonnet-4-5")


def test_resolve_provider_requires_disambiguation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    with pytest.raises(ProviderError, match="varias API keys"):
        resolve_provider()


def test_resolve_provider_requires_any_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)

    with pytest.raises(ProviderError, match="API key"):
        resolve_provider()


def test_resolve_provider_rejects_model_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    with pytest.raises(ProviderError, match="parece corresponder"):
        resolve_provider("gemini", "claude-sonnet-4-5")


def test_resolve_provider_allows_openai_base_url_without_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("CV_BASE_URL", "http://localhost:11434/v1")

    assert resolve_provider("openai", "llama3") == ("openai", "llama3")


def test_call_with_retries_retries_transient_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.providers.time.sleep", lambda seconds: None)
    attempts = {"count": 0}

    def call() -> str:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise RuntimeError("503 UNAVAILABLE")
        return "ok"

    assert _call_with_retries(call) == "ok"
    assert attempts["count"] == 3


def test_call_with_retries_fails_fast_on_permanent_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.providers.time.sleep", lambda seconds: None)
    attempts = {"count": 0}

    def call() -> str:
        attempts["count"] += 1
        raise RuntimeError("400 model not available")

    with pytest.raises(RuntimeError, match="400"):
        _call_with_retries(call)
    assert attempts["count"] == 1


def test_resolve_provider_prefers_openai_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("CV_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("CV_MODEL", "claude-3-5-sonnet")

    assert resolve_provider() == ("openai", "claude-3-5-sonnet")


def test_resolve_provider_allows_gateway_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("CV_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    assert resolve_provider("openai", "anthropic/claude-3.5") == (
        "openai",
        "anthropic/claude-3.5",
    )


def test_safe_message_redacts_secrets() -> None:
    exc = RuntimeError(
        "POST https://user:secret@example.com failed with sk-ant-1234567890 "
        "and AIzaABCDEFGHIJKLMNOPQRSTUVWXYZ"
    )

    message = _safe_message(exc)

    assert "secret" not in message
    assert "sk-ant-1234567890" not in message
    assert "AIzaABCDEFGHIJKLMNOPQRSTUVWXYZ" not in message


def test_extract_json_handles_code_fences() -> None:
    assert _extract_json('```json\n{"ok": true}\n```') == {"ok": True}


def test_extract_json_rejects_non_json() -> None:
    with pytest.raises(ProviderOutputError):
        _extract_json("esto no es JSON")


def test_extract_json_rejects_truncated_object() -> None:
    with pytest.raises(ProviderOutputError, match="truncada"):
        _extract_json('{"summary": "ok", "experience": [{"company": "Acme"')


def test_extract_json_ignores_trailing_text() -> None:
    assert _extract_json('{"ok": true}\ntexto extra') == {"ok": True}


def test_anthropic_provider_uses_tool() -> None:
    endpoint = FakeEndpoint(
        SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="tool_use",
                    name="submit_cv",
                    input={"ok": 1},
                )
            ]
        )
    )
    provider = AnthropicProvider(client=SimpleNamespace(messages=endpoint))

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="claude-test",
        schema=TailoredCV,
        validation_error="error previo",
    )

    assert result == {"ok": 1}
    call = endpoint.calls[0]
    assert call["model"] == "claude-test"
    assert call["tool_choice"] == {"type": "tool", "name": "submit_cv"}
    assert call["tools"][0]["name"] == "submit_cv"
    assert (
        call["tools"][0]["description"]
        == "Devuelve el objeto JSON estructurado según el schema indicado."
    )
    assert "error previo" in call["messages"][0]["content"]


def test_anthropic_provider_supports_custom_tool_name_and_description() -> None:
    endpoint = FakeEndpoint(
        SimpleNamespace(
            content=[
                SimpleNamespace(
                    type="tool_use",
                    name="submit_jd_analysis",
                    input={"role": "Backend Engineer"},
                )
            ]
        )
    )
    provider = AnthropicProvider(client=SimpleNamespace(messages=endpoint))

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="claude-test",
        schema=TailoredCV,
        tool_name="submit_jd_analysis",
        tool_description="Devuelve el análisis estructurado de la oferta.",
    )

    assert result == {"role": "Backend Engineer"}
    call = endpoint.calls[0]
    assert call["tool_choice"] == {"type": "tool", "name": "submit_jd_analysis"}
    assert call["tools"][0]["name"] == "submit_jd_analysis"
    assert (
        call["tools"][0]["description"]
        == "Devuelve el análisis estructurado de la oferta."
    )


def test_anthropic_provider_missing_custom_tool_mentions_tool_name() -> None:
    endpoint = FakeEndpoint(SimpleNamespace(content=[]))
    provider = AnthropicProvider(client=SimpleNamespace(messages=endpoint))

    with pytest.raises(ProviderOutputError, match="submit_company_brief"):
        provider.generate(
            system_prompt="sistema",
            user_prompt="usuario",
            model="claude-test",
            schema=TailoredCV,
            tool_name="submit_company_brief",
        )


def test_non_anthropic_providers_accept_tool_args() -> None:
    openai_response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": 1}'))]
    )
    gemini_provider = GeminiProvider(
        client=SimpleNamespace(models=FakeGeminiModels(SimpleNamespace(text='{"ok": 1}')))
    )
    openai_clients = [
        OpenAIProvider(
            client=SimpleNamespace(
                chat=SimpleNamespace(completions=FakeEndpoint(openai_response))
            )
        ),
        DeepSeekProvider(
            client=SimpleNamespace(
                chat=SimpleNamespace(completions=FakeEndpoint(openai_response))
            )
        ),
        OpenRouterProvider(
            client=SimpleNamespace(
                chat=SimpleNamespace(completions=FakeEndpoint(openai_response))
            )
        ),
    ]

    assert (
        gemini_provider.generate(
            system_prompt="sistema",
            user_prompt="usuario",
            model="gemini-test",
            schema=TailoredCV,
            tool_name="submit_jd",
            tool_description="desc",
        )
        == {"ok": 1}
    )
    for provider in openai_clients:
        assert (
            provider.generate(
                system_prompt="sistema",
                user_prompt="usuario",
                model="test-model",
                schema=TailoredCV,
                tool_name="submit_jd",
                tool_description="desc",
            )
            == {"ok": 1}
        )


class FakeGeminiModels:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


def test_gemini_provider_uses_response_schema() -> None:
    endpoint = FakeGeminiModels(SimpleNamespace(text='```json\n{"ok": 2}\n```'))
    provider = GeminiProvider(client=SimpleNamespace(models=endpoint))

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="gemini-test",
        schema=TailoredCV,
    )

    assert result == {"ok": 2}
    call = endpoint.calls[0]
    assert call["model"] == "gemini-test"
    config = call["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_schema == _gemini_schema(TailoredCV)
    assert "additionalProperties" not in str(config.response_schema)
    assert config.system_instruction == "sistema"
    assert call["contents"] == "usuario"


def test_gemini_provider_raises_clear_error_on_truncation() -> None:
    response = SimpleNamespace(
        text='{"ok": 2}',
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="MAX_TOKENS"))],
        usage_metadata=SimpleNamespace(thoughts_token_count=8000),
    )
    provider = GeminiProvider(
        client=SimpleNamespace(models=FakeGeminiModels(response))
    )

    with pytest.raises(ProviderOutputError, match="max_output_tokens"):
        provider.generate(
            system_prompt="sistema",
            user_prompt="usuario",
            model="gemini-2.5-flash",
            schema=TailoredCV,
        )


def test_gemini_provider_disables_thinking_for_25_flash() -> None:
    endpoint = FakeGeminiModels(SimpleNamespace(text='{"ok": 2}'))
    provider = GeminiProvider(client=SimpleNamespace(models=endpoint))

    provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="gemini-2.5-flash",
        schema=TailoredCV,
    )

    config = endpoint.calls[0]["config"]
    assert config.max_output_tokens == GEMINI_MAX_OUTPUT_TOKENS
    assert config.thinking_config.thinking_budget == 0


def test_gemini_provider_keeps_thinking_for_other_models() -> None:
    endpoint = FakeGeminiModels(SimpleNamespace(text='{"ok": 2}'))
    provider = GeminiProvider(client=SimpleNamespace(models=endpoint))

    provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="gemini-2.5-pro",
        schema=TailoredCV,
    )

    config = endpoint.calls[0]["config"]
    assert config.thinking_config is None


def test_gemini_schema_strips_additional_properties() -> None:
    sanitized = _gemini_schema(TailoredCV)

    assert "additionalProperties" not in str(sanitized)
    assert sanitized["$defs"]["TailoredExperience"]["properties"]["company"]


def test_openai_provider_uses_json_mode() -> None:
    endpoint = FakeEndpoint(
        SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"ok": 3}'))
            ]
        )
    )
    provider = OpenAIProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="gpt-test",
        schema=TailoredCV,
        validation_error="error previo",
    )

    assert result == {"ok": 3}
    call = endpoint.calls[0]
    assert call["model"] == "gpt-test"
    assert call["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in call["messages"][1]["content"]
    assert "error previo" in call["messages"][1]["content"]


def test_openai_provider_falls_back_without_response_format(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("src.providers.time.sleep", lambda seconds: None)
    payload = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"ok": 4}'))]
    )

    class FlakyEndpoint:
        def __init__(self) -> None:
            self.calls: list[dict[str, Any]] = []

        def create(self, **kwargs: Any) -> Any:
            self.calls.append(kwargs)
            if "response_format" in kwargs:
                raise RuntimeError("response_format is not supported")
            return payload

    endpoint = FlakyEndpoint()
    provider = OpenAIProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="gpt-test",
        schema=TailoredCV,
    )

    assert result == {"ok": 4}
    assert len(endpoint.calls) == 2
    assert "response_format" not in endpoint.calls[1]


def test_deepseek_provider_uses_openai_compatible_api() -> None:
    endpoint = FakeEndpoint(
        SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"ok": 5}'))
            ]
        )
    )
    provider = DeepSeekProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="deepseek-flash",
        schema=TailoredCV,
        validation_error="error previo",
    )

    assert result == {"ok": 5}
    call = endpoint.calls[0]
    assert call["model"] == "deepseek-flash"
    assert call["response_format"] == {"type": "json_object"}
    assert call["temperature"] == 0
    assert call["max_tokens"] == MAX_TOKENS
    assert call["extra_body"] == {"thinking": {"type": "disabled"}}
    assert "JSON Schema" in call["messages"][1]["content"]
    assert "error previo" in call["messages"][1]["content"]


def test_deepseek_uses_the_official_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    provider = create_provider("deepseek")

    assert isinstance(provider, DeepSeekProvider)
    assert str(provider._client.base_url).rstrip("/") == DEEPSEEK_BASE_URL


def test_openrouter_provider_uses_openai_compatible_api() -> None:
    endpoint = FakeEndpoint(
        SimpleNamespace(
            choices=[
                SimpleNamespace(message=SimpleNamespace(content='{"ok": 6}'))
            ]
        )
    )
    provider = OpenRouterProvider(
        client=SimpleNamespace(chat=SimpleNamespace(completions=endpoint))
    )

    result = provider.generate(
        system_prompt="sistema",
        user_prompt="usuario",
        model="anthropic/claude-sonnet-4.5",
        schema=TailoredCV,
        validation_error="error previo",
    )

    assert result == {"ok": 6}
    call = endpoint.calls[0]
    assert call["model"] == "anthropic/claude-sonnet-4.5"
    assert call["response_format"] == {"type": "json_object"}
    assert call["temperature"] == 0
    assert call["max_tokens"] == MAX_TOKENS
    assert "JSON Schema" in call["messages"][1]["content"]
    assert "error previo" in call["messages"][1]["content"]


def test_openrouter_uses_the_default_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    provider = create_provider("openrouter")

    assert isinstance(provider, OpenRouterProvider)
    assert str(provider._client.base_url).rstrip("/") == OPENROUTER_BASE_URL


def test_openrouter_base_url_is_overridable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_env(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://proxy.example/v1")

    provider = create_provider("openrouter")

    assert str(provider._client.base_url).rstrip("/") == "https://proxy.example/v1"


def test_create_provider_rejects_unknown() -> None:
    with pytest.raises(ProviderError, match="desconocido"):
        create_provider("otro")


def test_provider_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_env(monkeypatch)

    with pytest.raises(ProviderError, match="GEMINI_API_KEY"):
        GeminiProvider()
