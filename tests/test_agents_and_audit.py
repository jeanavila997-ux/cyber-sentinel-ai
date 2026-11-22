"""Carga dos YAML, validação e trilha de auditoria."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine

from agents.loader import AgentConfigError, load_agents
from db.models import Base
from db.store import SqlAuditStore
from policy.levels import RiskLevel
from settings import ROOT

EXPECTED = {
    "NETWORK": (RiskLevel.R1, "ollama", ("groq", "openrouter", "openai")),
    "DEFENDER": (RiskLevel.R3, "openai", ("anthropic", "groq", "ollama")),
    "INVESTIGATOR": (RiskLevel.R2, "anthropic", ("openai", "gemini", "ollama")),
    "AUDITOR": (RiskLevel.R2, "gemini", ("openai", "anthropic", "ollama")),
    "DEVELOPER": (RiskLevel.R1, "groq", ("ollama", "openrouter", "openai")),
    "AI": (RiskLevel.R1, "openrouter", ("groq", "gemini", "ollama")),
    "MENTOR": (RiskLevel.R0, "ollama", ("gemini", "openai")),
    "REPORTER": (RiskLevel.R0, "ninerouter", ("openai", "anthropic", "ollama")),
}


def test_repository_defines_the_eight_defensive_roles():
    agents = load_agents(ROOT / "agents")
    assert set(agents) == set(EXPECTED)
    for agent_id, (risk, primary, fallback) in EXPECTED.items():
        agent = agents[agent_id]
        assert agent.risk_max is risk
        assert agent.primary_provider == primary
        assert agent.fallback_providers == fallback
        assert "defensiva" in agent.system_prompt.lower()
        assert agent.description.strip()


def test_loader_rejects_invalid_configs(tmp_path: Path):
    valid = {
        "id": "NETWORK",
        "description": "Cibersegurança defensiva.",
        "system_prompt": "Você atua somente em cibersegurança defensiva.",
        "risk_max": "R4",
        "provider": {"primary": "ollama", "fallback": ["ollama"]},
    }
    path = tmp_path / "network.yaml"
    path.write_text(yaml.safe_dump(valid), encoding="utf-8")
    with pytest.raises(AgentConfigError, match="R4"):
        load_agents(tmp_path)

    valid["risk_max"] = "R1"
    path.write_text(yaml.safe_dump(valid), encoding="utf-8")
    with pytest.raises(AgentConfigError, match="duplicada"):
        load_agents(tmp_path)

    valid["provider"]["fallback"] = ["desconhecido"]
    path.write_text(yaml.safe_dump(valid), encoding="utf-8")
    with pytest.raises(AgentConfigError, match="desconhecido"):
        load_agents(tmp_path)

    valid["provider"] = {"primary": "ollama", "fallback": ["groq"]}
    valid.pop("system_prompt")
    path.write_text(yaml.safe_dump(valid), encoding="utf-8")
    with pytest.raises(AgentConfigError, match="system_prompt"):
        load_agents(tmp_path)


def test_loader_rejects_python_object_tags(tmp_path: Path):
    (tmp_path / "tagged.yaml").write_text(
        "id: NETWORK\ndescription: !!python/object/apply:os.getcwd []\n",
        encoding="utf-8",
    )
    with pytest.raises(yaml.YAMLError):
        load_agents(tmp_path)


def test_sql_audit_store_persists_without_the_prompt(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'audit.db'}")
    store = SqlAuditStore(engine)
    assert "audit_events" in Base.metadata.tables
    store.record(
        agent_id="MENTOR",
        provider="ollama",
        model="gemma4",
        risk_level="R0",
        mode="SAFE_SIMULATION",
        allowed=True,
        policy_reason="Pedido permitido pela política.",
    )
    rows = store.recent()
    assert rows[0].provider == "ollama"
    assert rows[0].model == "gemma4"
    assert rows[0].allowed is True
    columns = {column.name for column in Base.metadata.tables["audit_events"].columns}
    assert "message" not in columns
    assert "prompt" not in columns
