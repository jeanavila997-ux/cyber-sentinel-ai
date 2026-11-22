"""Monta os adaptadores a partir do YAML não secreto e do ambiente."""

from __future__ import annotations

from pathlib import Path

import yaml

from providers.anthropic import AnthropicProvider
from providers.gemini import GeminiProvider
from providers.groq import GroqProvider
from providers.http import HttpxTransport
from providers.ninerouter import NineRouterProvider
from providers.ollama import OllamaProvider
from providers.openai import OpenAIProvider
from providers.openrouter import OpenRouterProvider
from providers.registry import ProviderRegistry
from settings import Settings

PROVIDER_IDS = (
    "ollama",
    "ninerouter",
    "openai",
    "anthropic",
    "gemini",
    "groq",
    "openrouter",
)


class ProviderConfigError(ValueError):
    pass


def load_provider_models(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise ProviderConfigError(f"Arquivo de provedores não encontrado: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    providers = data.get("providers")
    if not isinstance(providers, dict):
        raise ProviderConfigError("config/providers.yaml precisa da chave providers.")
    models: dict[str, str] = {}
    for provider_id in PROVIDER_IDS:
        entry = providers.get(provider_id)
        if not isinstance(entry, dict) or not str(entry.get("default_model") or "").strip():
            raise ProviderConfigError(f"Modelo padrão ausente para {provider_id}.")
        models[provider_id] = str(entry["default_model"]).strip()
    return models


def build_registry(settings: Settings, transport=None) -> ProviderRegistry:
    models = load_provider_models(settings.providers_config_path)
    client = transport or HttpxTransport()
    timeout = settings.request_timeout_seconds
    providers = [
        OllamaProvider(
            base_url=settings.ollama_base_url,
            default_model=_model(settings.ollama_model, models["ollama"]),
            transport=client,
            timeout=timeout,
        ),
        NineRouterProvider(
            base_url=settings.ninerouter_base_url,
            api_key=settings.ninerouter_api_key,
            default_model=_model(settings.ninerouter_model, models["ninerouter"]),
            transport=client,
            timeout=timeout,
        ),
        OpenAIProvider(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            default_model=_model(settings.openai_model, models["openai"]),
            transport=client,
            timeout=timeout,
        ),
        AnthropicProvider(
            base_url=settings.anthropic_base_url,
            api_key=settings.anthropic_api_key,
            default_model=_model(settings.anthropic_model, models["anthropic"]),
            transport=client,
            timeout=timeout,
        ),
        GeminiProvider(
            base_url=settings.gemini_base_url,
            api_key=settings.gemini_api_key,
            default_model=_model(settings.gemini_model, models["gemini"]),
            transport=client,
            timeout=timeout,
        ),
        GroqProvider(
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
            default_model=_model(settings.groq_model, models["groq"]),
            transport=client,
            timeout=timeout,
        ),
        OpenRouterProvider(
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            default_model=_model(settings.openrouter_model, models["openrouter"]),
            transport=client,
            timeout=timeout,
        ),
    ]
    return ProviderRegistry(providers)


def _model(env_value: str, yaml_value: str) -> str:
    if env_value and env_value.strip():
        return env_value.strip()
    return yaml_value
