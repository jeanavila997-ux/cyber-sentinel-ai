"""Fallback da cadeia de provedores de cada agente."""

from __future__ import annotations

import logging

import pytest

from agents.loader import AgentConfig
from policy.levels import RiskLevel
from providers.base import ChatMessage
from providers.errors import ErrorCode, ProviderError
from providers.registry import ProviderRegistry
from router.router import ProviderRouter, RouterError
from tests.fakes import FakeProvider


def _agent(primary="ollama", fallback=("groq", "openai"), model=None) -> AgentConfig:
    return AgentConfig(
        id="NETWORK",
        description="Cibersegurança defensiva de rede.",
        system_prompt="Você atua somente em cibersegurança defensiva.",
        risk_max=RiskLevel.R1,
        primary_provider=primary,
        fallback_providers=tuple(fallback),
        model=model,
    )


def test_primary_success_is_recorded_and_fallback_is_not_called(caplog):
    caplog.set_level(logging.INFO)
    primary = FakeProvider("ollama", content="pelo ollama")
    fallback = FakeProvider("groq")
    router = ProviderRouter(ProviderRegistry([primary, fallback]))
    result = router.route(_agent(model="gemma4"), [ChatMessage("user", "oi")])
    assert result.response.provider == "ollama"
    assert result.response.model == "gemma4"
    assert result.attempted == ("ollama",)
    assert fallback.calls == []
    assert primary.calls[0]["model"] == "gemma4"
    assert "provider=ollama" in caplog.text
    assert "provider_responded" in caplog.text


def test_unconfigured_primary_skips_to_next_provider():
    primary = FakeProvider("ollama", configured=False)
    secondary = FakeProvider("groq", content="pelo groq")
    third = FakeProvider("openai", content="nao deve")
    router = ProviderRouter(ProviderRegistry([primary, secondary, third]))
    result = router.route(_agent(), [ChatMessage("user", "oi")])
    assert result.response.provider == "groq"
    assert result.response.content == "pelo groq"
    assert primary.calls == []
    assert len(secondary.calls) == 1
    assert secondary.calls[0]["model"] is None
    assert third.calls == []
    assert result.attempted == ("ollama", "groq")
    assert result.failures[0]["code"] == ErrorCode.NOT_CONFIGURED


def test_primary_error_falls_back_and_redacts_unexpected_exception():
    primary = FakeProvider("ollama", boom=RuntimeError(f"quebrou sk-TESTKEYONLY0001"))
    secondary = FakeProvider("groq", error=ProviderError(provider="groq", code=ErrorCode.RATE_LIMIT, message="limite", retryable=True))
    tertiary = FakeProvider("openai", content="pelo openai")
    router = ProviderRouter(ProviderRegistry([primary, secondary, tertiary]))
    result = router.route(_agent(), [ChatMessage("user", "oi")])
    assert result.response.provider == "openai"
    assert [item["provider"] for item in result.failures] == ["ollama", "groq"]
    assert result.failures[0]["code"] == ErrorCode.PROVIDER_ERROR
    assert "sk-" not in result.failures[0]["message"]
    assert result.failures[1]["code"] == ErrorCode.RATE_LIMIT
    assert result.attempted == ("ollama", "groq", "openai")


def test_missing_provider_and_total_failure():
    router = ProviderRouter(ProviderRegistry([]))
    with pytest.raises(RouterError) as caught:
        router.route(_agent(primary="ollama", fallback=("groq",)), [ChatMessage("user", "oi")])
    assert [item["code"] for item in caught.value.failures] == [
        ErrorCode.NOT_CONFIGURED,
        ErrorCode.NOT_CONFIGURED,
    ]
    assert "chave" not in caught.value.to_dict()["message"]
