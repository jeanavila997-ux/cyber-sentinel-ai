"""YAML de agentes e provedores acompanha o pacote instalado."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import yaml

from agents.loader import load_agents
from providers.factory import load_provider_models
from settings import Settings

ROOT = Path(__file__).resolve().parents[1]
_SKIP = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "dist", "build", ".mypy_cache", ".ruff_cache"}


def _ignore(directory: str, names: list[str]) -> set[str]:
    ignored = {name for name in names if name in _SKIP or name.endswith(".egg-info")}
    return ignored


def test_env_path_overrides_replace_the_bundled_yaml(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agents = tmp_path / "custom-agents"
    agents.mkdir()
    (agents / "mentor.yaml").write_text(
        textwrap.dedent(
            """
            id: MENTOR
            description: Papel de teste, cibersegurança defensiva.
            system_prompt: Você atua somente em cibersegurança defensiva.
            risk_max: R0
            provider:
              primary: ollama
              fallback: []
            """
        ).strip()
        + "\n",
        encoding="utf-8",
    )
    config = tmp_path / "providers.yaml"
    config.write_text(
        yaml.safe_dump(
            {
                "providers": {
                    provider: {"default_model": f"custom-{provider}"}
                    for provider in (
                        "ollama",
                        "ninerouter",
                        "openai",
                        "anthropic",
                        "gemini",
                        "groq",
                        "openrouter",
                    )
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("AGENTS_DIR", str(agents))
    monkeypatch.setenv("PROVIDERS_CONFIG_PATH", str(config))
    settings = Settings(_env_file=None)
    loaded = load_agents(settings.agents_dir)
    assert set(loaded) == {"MENTOR"}
    assert load_provider_models(settings.providers_config_path)["ollama"] == "custom-ollama"


def test_installed_package_loads_yaml_outside_the_checkout(tmp_path: Path):
    source = tmp_path / "source"
    install = tmp_path / "install"
    work = tmp_path / "work"
    work.mkdir()
    shutil.copytree(ROOT, source, ignore=_ignore)
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-build-isolation",
            "--no-deps",
            "--no-cache-dir",
            "--target",
            str(install),
            str(source),
        ],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    script = work / "load_installed.py"
    script.write_text(
        textwrap.dedent(
            """
            import os
            import sys

            install = os.path.realpath(os.environ["INSTALL_ROOT"])
            work = os.environ["WORK_DIR"]
            sys.path.insert(0, install)
            os.chdir(work)

            import api.main
            from agents.loader import load_agents
            from providers.factory import load_provider_models
            from settings import Settings

            settings = api.main.app.state.settings
            agents_dir = str(settings.agents_dir.resolve())
            config_path = settings.providers_config_path.resolve()
            assert agents_dir.startswith(install), agents_dir
            assert str(config_path).startswith(install), config_path
            assert (settings.agents_dir / "mentor.yaml").is_file()
            agents = load_agents(settings.agents_dir)
            models = load_provider_models(config_path)
            assert len(agents) == 8
            assert "MENTOR" in agents and "REPORTER" in agents
            assert models["ollama"] == "gemma4"
            assert set(agents) == set(api.main.app.state.agents)

            custom_agents = os.path.join(work, "custom-agents")
            os.makedirs(custom_agents)
            with open(os.path.join(custom_agents, "mentor.yaml"), "w", encoding="utf-8") as handle:
                handle.write(
                    "id: MENTOR\\n"
                    "description: Papel de teste, cibersegurança defensiva.\\n"
                    "system_prompt: Você atua somente em cibersegurança defensiva.\\n"
                    "risk_max: R0\\n"
                    "provider:\\n"
                    "  primary: ollama\\n"
                    "  fallback: []\\n"
                )
            custom_config = os.path.join(work, "providers.yaml")
            with open(custom_config, "w", encoding="utf-8") as handle:
                handle.write(
                    "providers:\\n"
                    "  ollama: {default_model: custom-ollama}\\n"
                    "  ninerouter: {default_model: custom-nine}\\n"
                    "  openai: {default_model: custom-openai}\\n"
                    "  anthropic: {default_model: custom-anthropic}\\n"
                    "  gemini: {default_model: custom-gemini}\\n"
                    "  groq: {default_model: custom-groq}\\n"
                    "  openrouter: {default_model: custom-openrouter}\\n"
                )
            overridden = Settings(
                _env_file=None,
                agents_dir=custom_agents,
                providers_config_path=custom_config,
            )
            assert set(load_agents(overridden.agents_dir)) == {"MENTOR"}
            assert load_provider_models(overridden.providers_config_path)["ollama"] == "custom-ollama"
            print("ok")
            """
        ),
        encoding="utf-8",
    )
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", ""),
        "LANG": os.environ.get("LANG", "C.UTF-8"),
        "INSTALL_ROOT": str(install),
        "WORK_DIR": str(work),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    probe = subprocess.run(
        [sys.executable, str(script)],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0, probe.stdout + probe.stderr
    assert "ok" in probe.stdout
