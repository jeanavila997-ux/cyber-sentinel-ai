"""Ajustes comuns. Os testes não leem .env e não usam rede."""

from __future__ import annotations

from policy.levels import OperatingMode
from settings import Settings


def isolated_settings(**overrides) -> Settings:
    data = dict(
        _env_file=None,
        operating_mode=OperatingMode.SAFE_SIMULATION,
        use_database=False,
        database_url="",
        lab_authorization_token="",
        request_timeout_seconds=5.0,
        ollama_base_url="http://localhost:11434",
        ollama_model="",
        ninerouter_base_url="",
        ninerouter_api_key="",
        ninerouter_model="",
        openai_api_key="",
        openai_base_url="https://api.openai.com/v1",
        openai_model="",
        anthropic_api_key="",
        anthropic_base_url="https://api.anthropic.com",
        anthropic_model="",
        gemini_api_key="",
        gemini_base_url="https://generativelanguage.googleapis.com/v1beta",
        gemini_model="",
        groq_api_key="",
        groq_base_url="https://api.groq.com/openai/v1",
        groq_model="",
        openrouter_api_key="",
        openrouter_base_url="https://openrouter.ai/api/v1",
        openrouter_model="",
    )
    data.update(overrides)
    return Settings(**data)
