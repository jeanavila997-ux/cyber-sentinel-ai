"""Contrato único dos adaptadores, com transporte simulado."""

from __future__ import annotations

import httpx
import pytest

from providers.anthropic import AnthropicProvider
from providers.base import ChatMessage, GenerateParams
from providers.errors import ErrorCode, ProviderError, TransportError
from providers.http import HttpxTransport
from providers.gemini import GeminiProvider
from providers.groq import GroqProvider
from providers.ninerouter import NineRouterProvider
from providers.ollama import OllamaProvider
from providers.openai import OpenAIProvider
from providers.openrouter import OpenRouterProvider
from tests.conftest import isolated_settings
from tests.fakes import ScriptedTransport, http_json

FAKE_KEY = "sk-TESTKEYONLY0001"
USER = [ChatMessage(role="user", content="Explique defesa em profundidade.")]


def _provider(kind: str, transport, *, configured: bool = True, api_key: str = FAKE_KEY):
    common = {"default_model": "model-a", "transport": transport, "timeout": 5.0}
    key = api_key if configured else ""
    if kind == "ollama":
        return OllamaProvider(base_url="http://localhost:11434" if configured else "", **common)
    if kind == "ninerouter":
        base = "http://ninerouter.local/v1" if configured else ""
        return NineRouterProvider(base_url=base, api_key=key, **common)
    if kind == "openai":
        return OpenAIProvider(base_url="https://api.openai.com/v1", api_key=key, **common)
    if kind == "groq":
        return GroqProvider(base_url="https://api.groq.com/openai/v1", api_key=key, **common)
    if kind == "openrouter":
        return OpenRouterProvider(base_url="https://openrouter.ai/api/v1", api_key=key, **common)
    if kind == "anthropic":
        return AnthropicProvider(base_url="https://api.anthropic.com", api_key=key, **common)
    if kind == "gemini":
        return GeminiProvider(
            base_url="https://generativelanguage.googleapis.com/v1beta",
            api_key=key,
            **common,
        )
    raise AssertionError(kind)


def _success_body(kind: str) -> dict:
    if kind == "ollama":
        return {"model": "gemma4", "message": {"role": "assistant", "content": "texto defensivo"}, "done": True}
    if kind == "anthropic":
        return {
            "model": "claude-teste",
            "content": [{"type": "text", "text": "texto defensivo"}],
            "stop_reason": "end_turn",
            "usage": {"output_tokens": 3},
        }
    if kind == "gemini":
        return {
            "candidates": [
                {"content": {"parts": [{"text": "texto defensivo"}]}, "finishReason": "STOP"}
            ],
            "usageMetadata": {"totalTokenCount": 3},
        }
    return {
        "model": "model-a",
        "choices": [{"message": {"content": "texto defensivo"}, "finish_reason": "stop"}],
        "usage": {"total_tokens": 3},
    }


KINDS = ["ollama", "ninerouter", "openai", "groq", "openrouter", "anthropic", "gemini"]


@pytest.mark.parametrize("kind", KINDS)
def test_chat_and_generate_return_normalized_response(kind):
    body = _success_body(kind)
    transport = ScriptedTransport([http_json(200, body), http_json(200, body)])
    provider = _provider(kind, transport)
    params = GenerateParams(temperature=0.2, max_tokens=64, top_p=0.9)

    chat = provider.chat(USER, model="model-a", params=params)
    generated = provider.generate(USER, model="model-a", params=params)

    for response in (chat, generated):
        assert response.content == "texto defensivo"
        assert response.provider == kind
        assert response.model
        assert set(response.to_dict()) == {"content", "provider", "model", "finish_reason", "usage"}
    assert chat.to_dict()["content"] == generated.to_dict()["content"]
    assert len(transport.calls) == 2


@pytest.mark.parametrize("kind", KINDS)
def test_unconfigured_provider_does_not_call_transport(kind):
    transport = ScriptedTransport([])
    provider = _provider(kind, transport, configured=False)
    with pytest.raises(ProviderError) as caught:
        provider.chat(USER)
    assert caught.value.code == ErrorCode.NOT_CONFIGURED
    assert caught.value.to_dict()["provider"] == kind
    assert transport.calls == []


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("openai", 401, ErrorCode.AUTHENTICATION),
        ("groq", 429, ErrorCode.RATE_LIMIT),
        ("openrouter", 500, ErrorCode.PROVIDER_ERROR),
        ("ninerouter", 408, ErrorCode.TIMEOUT),
        ("anthropic", 403, ErrorCode.AUTHENTICATION),
        ("gemini", 500, ErrorCode.PROVIDER_ERROR),
        ("ollama", 500, ErrorCode.PROVIDER_ERROR),
    ],
)
def test_http_errors_are_normalized(kind, status, code):
    body = {"error": {"message": f"falhou {FAKE_KEY}"}}
    transport = ScriptedTransport([http_json(status, body)])
    provider = _provider(kind, transport)
    with pytest.raises(ProviderError) as caught:
        provider.chat(USER)
    assert caught.value.code == code
    assert caught.value.provider == kind
    assert FAKE_KEY not in caught.value.message
    assert "[REDACTED]" in caught.value.message


@pytest.mark.parametrize("kind", KINDS)
def test_invalid_payload_is_normalized(kind):
    transport = ScriptedTransport([http_json(200, {"inesperado": True})])
    provider = _provider(kind, transport)
    with pytest.raises(ProviderError) as caught:
        provider.chat(USER)
    assert caught.value.code == ErrorCode.INVALID_RESPONSE


def test_httpx_transport_parses_json_and_maps_timeout(monkeypatch):
    def fake_request(method, url, headers=None, json=None, timeout=None):
        assert method == "POST"
        assert url == "http://ollama.local/api/chat"
        assert timeout == 3
        return httpx.Response(200, json={"message": {"content": "ok"}})

    monkeypatch.setattr(httpx, "request", fake_request)
    result = HttpxTransport().request(
        "POST",
        "http://ollama.local/api/chat",
        headers={"Content-Type": "application/json"},
        json_body={"stream": False},
        timeout=3,
    )
    assert result.body == {"message": {"content": "ok"}}

    def fake_timeout(*args, **kwargs):
        raise httpx.TimeoutException("slow")

    monkeypatch.setattr(httpx, "request", fake_timeout)
    with pytest.raises(TransportError) as caught:
        HttpxTransport().request(
            "POST",
            "http://ollama.local/api/chat",
            headers={},
            json_body={},
            timeout=3,
        )
    assert caught.value.code == ErrorCode.TIMEOUT
    assert caught.value.retryable is True


def test_timeout_and_network_are_normalized():
    transport = ScriptedTransport(
        [
            TransportError(code=ErrorCode.TIMEOUT, message="Tempo esgotado ao contatar o provedor.", retryable=True),
        ]
    )
    provider = _provider("openai", transport)
    with pytest.raises(ProviderError) as caught:
        provider.chat(USER)
    assert caught.value.code == ErrorCode.TIMEOUT
    assert caught.value.retryable is True


def test_openai_compatible_urls_and_sampling():
    expectations = {
        "openai": "https://api.openai.com/v1/chat/completions",
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "openrouter": "https://openrouter.ai/api/v1/chat/completions",
        "ninerouter": "http://ninerouter.local/v1/chat/completions",
    }
    for kind, url in expectations.items():
        body = _success_body(kind)
        transport = ScriptedTransport([http_json(200, body)])
        provider = _provider(kind, transport)
        provider.chat(USER, params=GenerateParams(temperature=0.1, max_tokens=32))
        call = transport.calls[0]
        assert call["url"] == url
        assert call["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
        assert call["json_body"]["temperature"] == 0.1
        assert call["json_body"]["max_tokens"] == 32
        assert FAKE_KEY not in str(provider.public_status())


def test_ollama_uses_local_chat_endpoint_and_options():
    transport = ScriptedTransport([http_json(200, _success_body("ollama"))])
    provider = _provider("ollama", transport)
    provider.chat(USER, params=GenerateParams(temperature=0.3, max_tokens=20))
    call = transport.calls[0]
    assert call["url"] == "http://localhost:11434/api/chat"
    assert "Authorization" not in call["headers"]
    assert call["json_body"]["model"] == "model-a"
    assert call["json_body"]["stream"] is False
    assert call["json_body"]["options"]["num_predict"] == 20
    assert provider.is_configured() is True
    assert provider.public_status()["missing"] == []


def test_gemini_keeps_the_key_out_of_the_url():
    transport = ScriptedTransport([http_json(200, _success_body("gemini"))])
    provider = _provider("gemini", transport)
    provider.chat(USER, model="gemini-2.5-flash", params=GenerateParams(max_tokens=16, temperature=0.4))
    call = transport.calls[0]
    assert call["url"].endswith("/models/gemini-2.5-flash:generateContent")
    assert FAKE_KEY not in call["url"]
    assert call["headers"]["x-goog-api-key"] == FAKE_KEY
    assert call["json_body"]["generationConfig"]["maxOutputTokens"] == 16
    assert FAKE_KEY not in str(provider.public_status())


def test_anthropic_splits_system_and_defaults_max_tokens():
    transport = ScriptedTransport([http_json(200, _success_body("anthropic"))])
    provider = _provider("anthropic", transport)
    messages = [ChatMessage(role="system", content="somente defesa"), *USER]
    provider.chat(messages)
    call = transport.calls[0]
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"]["x-api-key"] == FAKE_KEY
    assert call["headers"]["anthropic-version"] == "2023-06-01"
    assert call["json_body"]["system"] == "somente defesa"
    assert call["json_body"]["messages"] == [{"role": "user", "content": USER[0].content}]
    assert call["json_body"]["max_tokens"] == 1024
    assert FAKE_KEY not in str(provider.public_status())


def test_factory_status_hides_secrets_and_uses_gemma4_by_default():
    secret = "sk-SUPERSECRETTESTKEY"
    settings = isolated_settings(openai_api_key=secret, ollama_model="gemma4:instruct")
    from providers.factory import build_registry

    registry = build_registry(settings, transport=ScriptedTransport([]))
    names = [item["id"] for item in registry.status()]
    assert names == ["ollama", "ninerouter", "openai", "anthropic", "gemini", "groq", "openrouter"]
    dumped = str(registry.status())
    assert secret not in dumped
    assert "Bearer" not in dumped
    by_id = {item["id"]: item for item in registry.status()}
    assert by_id["ollama"]["configured"] is True
    assert by_id["ollama"]["default_model"] == "gemma4:instruct"
    assert by_id["openai"]["configured"] is True
    assert by_id["openai"]["missing"] == []
    assert by_id["ninerouter"]["configured"] is False
    assert by_id["ninerouter"]["missing"] == ["api_key", "base_url"]
    assert registry.get("gemini").default_model == "gemini-2.5-flash"


def test_factory_without_keys_leaves_remote_providers_unconfigured():
    from providers.factory import build_registry

    registry = build_registry(isolated_settings(), transport=ScriptedTransport([]))
    assert registry.get("ollama").default_model == "gemma4"
    assert registry.get("ollama").is_configured() is True
    for name in ("ninerouter", "openai", "anthropic", "gemini", "groq", "openrouter"):
        status = registry.get(name).public_status()
        assert status["configured"] is False
        assert "api_key" in status["missing"]
