"""Garantias do esqueleto: sem execução, sem segredos versionados, compose válido."""

from __future__ import annotations

from pathlib import Path

import yaml

from policy.levels import OperatingMode
from settings import Settings

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "tests"}
FORBIDDEN = ("subprocess", "os.system", "os.popen", "shell=True", "pty.spawn")
SECRET_MARKERS = ("API_KEY", "TOKEN", "PASSWORD", "SECRET")


def test_application_code_has_no_command_execution():
    offenders: list[str] = []
    for path in ROOT.rglob("*.py"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8")
        for needle in FORBIDDEN:
            if needle in text:
                offenders.append(f"{path.relative_to(ROOT)}: {needle}")
    assert offenders == []


def test_env_example_has_empty_secrets_and_gitignore_covers_env():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "SAFE_SIMULATION" in example
    for line in example.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        if any(marker in key for marker in SECRET_MARKERS):
            assert value.strip() == "", key
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore.splitlines()
    assert "sk-" not in example


def test_compose_defines_api_postgres_and_optional_ollama():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert {"api", "postgres", "ollama"} <= set(services)
    assert services["ollama"]["profiles"] == ["ollama"]
    assert "SAFE_SIMULATION" in services["api"]["environment"]["OPERATING_MODE"]
    assert "postgresql+psycopg://" in services["api"]["environment"]["DATABASE_URL"]
    joined = yaml.safe_dump(compose)
    assert "sk-" not in joined
    assert (ROOT / "Dockerfile").is_file()


def test_safe_simulation_is_the_default(monkeypatch):
    monkeypatch.delenv("OPERATING_MODE", raising=False)
    monkeypatch.delenv("CYBERSENTINEL_USE_DB", raising=False)
    monkeypatch.delenv("USE_DATABASE", raising=False)
    settings = Settings(_env_file=None)
    assert settings.operating_mode is OperatingMode.SAFE_SIMULATION
    assert settings.use_database is False
