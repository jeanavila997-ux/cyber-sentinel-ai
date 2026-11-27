"""Configuração da plataforma. Segredos vêm somente do ambiente."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from policy.levels import OperatingMode

ROOT = Path(__file__).resolve().parent


def bundled_agents_dir() -> Path:
    return _packaged_path(files("agents"))


def bundled_providers_config() -> Path:
    return _packaged_path(files("config").joinpath("providers.yaml"))


def _packaged_path(resource) -> Path:
    path = Path(str(resource))
    if path.exists():
        return path
    raise FileNotFoundError(path)


class Settings(BaseSettings):
    """Leitura de .env e variáveis de ambiente. Valores passados no construtor prevalecem."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    operating_mode: OperatingMode = OperatingMode.SAFE_SIMULATION
    use_database: bool = Field(
        default=False,
        validation_alias=AliasChoices("USE_DATABASE", "CYBERSENTINEL_USE_DB"),
    )
    database_url: str = ""
    lab_authorization_token: str = ""
    request_timeout_seconds: float = 30.0

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""

    ninerouter_base_url: str = ""
    ninerouter_api_key: str = ""
    ninerouter_model: str = ""

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = ""

    anthropic_api_key: str = ""
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = ""

    gemini_api_key: str = ""
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = ""

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = ""

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = ""

    agents_dir: Path = Field(default_factory=bundled_agents_dir)
    providers_config_path: Path = Field(default_factory=bundled_providers_config)


def get_settings() -> Settings:
    return Settings()
