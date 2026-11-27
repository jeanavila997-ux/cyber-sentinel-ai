"""Compose: Ollama alcançável e overrides de provedor repassados ao container."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from settings import Settings

ROOT = Path(__file__).resolve().parents[1]
_INTERPOLATION = re.compile(
    r"\$\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:(?P<form>:-|-)(?P<default>[^}]*))?\}"
)
PROVIDER_OVERRIDE_KEYS = (
    "OLLAMA_MODEL",
    "NINEROUTER_BASE_URL",
    "NINEROUTER_MODEL",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_MODEL",
    "GEMINI_BASE_URL",
    "GEMINI_MODEL",
    "GROQ_BASE_URL",
    "GROQ_MODEL",
    "OPENROUTER_BASE_URL",
    "OPENROUTER_MODEL",
)


def _compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def _parse_env_file(text: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        parsed[key.strip()] = value.strip().strip('"').strip("'")
    return parsed


def _interpolate(value: str, env: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group("name")
        form = match.group("form")
        default = match.group("default") or ""
        current = env.get(name)
        if form == ":-":
            return current if current else default
        if form == "-":
            return default if current is None else current
        return "" if current is None else current

    return _INTERPOLATION.sub(replace, value)


def _resolve(environment: dict, env: dict[str, str]) -> dict[str, str]:
    return {str(key): _interpolate(str(value), env) for key, value in environment.items()}


def test_copied_env_example_keeps_the_api_on_the_ollama_service():
    compose = _compose()
    example = _parse_env_file((ROOT / ".env.example").read_text(encoding="utf-8"))
    resolved = _resolve(compose["services"]["api"]["environment"], example)
    assert resolved["OLLAMA_BASE_URL"] == "http://ollama:11434"


def test_host_ollama_is_opt_in_and_host_gateway_is_declared():
    compose = _compose()
    api = compose["services"]["api"]
    assert "host.docker.internal:host-gateway" in api["extra_hosts"]
    env = _parse_env_file((ROOT / ".env.example").read_text(encoding="utf-8"))
    env["OLLAMA_BASE_URL"] = "http://localhost:11434"
    env["OLLAMA_DOCKER_BASE_URL"] = "http://host.docker.internal:11434"
    resolved = _resolve(api["environment"], env)
    assert resolved["OLLAMA_BASE_URL"] == "http://host.docker.internal:11434"


def test_readme_and_env_example_document_both_ollama_targets():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for label, text in (("README", readme), (".env.example", example)):
        assert "http://ollama:11434" in text, label
        assert "http://host.docker.internal:11434" in text, label
        assert "OLLAMA_DOCKER_BASE_URL" in text, label
    assert "host-gateway" in readme


def test_compose_forwards_provider_model_and_base_url_overrides():
    environment = _compose()["services"]["api"]["environment"]
    for name in PROVIDER_OVERRIDE_KEYS:
        assert name in environment, name
        assert "${" + name in str(environment[name])

    bare = _resolve(environment, {})
    assert bare["OLLAMA_BASE_URL"] == "http://ollama:11434"
    assert bare["OLLAMA_MODEL"] == ""
    assert bare["NINEROUTER_BASE_URL"] == ""
    assert bare["NINEROUTER_MODEL"] == ""
    for provider, field in (
        ("openai", "openai_base_url"),
        ("anthropic", "anthropic_base_url"),
        ("gemini", "gemini_base_url"),
        ("groq", "groq_base_url"),
        ("openrouter", "openrouter_base_url"),
    ):
        assert bare[f"{provider.upper()}_BASE_URL"] == Settings.model_fields[field].default
        assert bare[f"{provider.upper()}_MODEL"] == ""

    custom = {
        "OPENAI_MODEL": "gpt-modelo-laboratorio",
        "OPENAI_BASE_URL": "https://gateway.example/v1",
        "ANTHROPIC_MODEL": "claude-laboratorio",
        "ANTHROPIC_BASE_URL": "https://anthropic.example",
        "GEMINI_MODEL": "gemini-laboratorio",
        "GEMINI_BASE_URL": "https://gemini.example/v1beta",
        "GROQ_MODEL": "llama-laboratorio",
        "GROQ_BASE_URL": "https://groq.example/openai/v1",
        "OPENROUTER_MODEL": "openrouter/laboratorio",
        "OPENROUTER_BASE_URL": "https://openrouter.example/api/v1",
        "NINEROUTER_MODEL": "modelo-nove",
        "NINEROUTER_BASE_URL": "https://nine.example/v1",
        "OLLAMA_MODEL": "gemma-laboratorio",
    }
    resolved = _resolve(environment, custom)
    for name, value in custom.items():
        assert resolved[name] == value
    for key in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "NINEROUTER_API_KEY",
        "LAB_AUTHORIZATION_TOKEN",
    ):
        assert key in environment
