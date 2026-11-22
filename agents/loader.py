"""Carrega os papéis dos agentes a partir de YAML. Não executa conteúdo do arquivo."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from policy.levels import RiskLevel
from providers.factory import PROVIDER_IDS

KNOWN_PROVIDERS = set(PROVIDER_IDS)


class AgentConfigError(ValueError):
    pass


class AgentNotFound(Exception):
    def __init__(self, agent_id: str):
        self.agent_id = agent_id
        super().__init__(f"Agente não encontrado: {agent_id}")


@dataclass(frozen=True)
class AgentConfig:
    id: str
    description: str
    system_prompt: str
    risk_max: RiskLevel
    primary_provider: str
    fallback_providers: tuple[str, ...]
    model: str | None = None

    @property
    def provider_chain(self) -> list[str]:
        return [self.primary_provider, *self.fallback_providers]

    def summary(self) -> dict:
        return {
            "id": self.id,
            "description": self.description,
            "risk_max": self.risk_max.value,
            "primary_provider": self.primary_provider,
            "fallback_providers": list(self.fallback_providers),
        }


def load_agents(path: Path) -> dict[str, AgentConfig]:
    directory = Path(path)
    if not directory.is_dir():
        raise AgentConfigError(f"Diretório de agentes não encontrado: {directory}")
    files = sorted(directory.glob("*.yaml"))
    if not files:
        raise AgentConfigError(f"Nenhum agente YAML em {directory}")
    agents: dict[str, AgentConfig] = {}
    for file in files:
        agent = _parse_file(file)
        if agent.id in agents:
            raise AgentConfigError(f"Agente duplicado: {agent.id}")
        agents[agent.id] = agent
    return agents


def _parse_file(path: Path) -> AgentConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise AgentConfigError(f"{path.name} não é um mapa YAML.")
    agent_id = str(data.get("id") or "").strip()
    description = str(data.get("description") or "").strip()
    system_prompt = str(data.get("system_prompt") or "").strip()
    if not agent_id or not description or not system_prompt:
        raise AgentConfigError(f"{path.name} precisa de id, description e system_prompt.")
    try:
        risk_max = RiskLevel(str(data.get("risk_max") or "").strip())
    except ValueError as exc:
        raise AgentConfigError(f"{path.name} tem risk_max inválido.") from exc
    if risk_max is RiskLevel.R4:
        raise AgentConfigError(f"{path.name} não pode usar R4 como teto. R4 é sempre bloqueado.")
    provider = data.get("provider")
    if not isinstance(provider, dict):
        raise AgentConfigError(f"{path.name} precisa do bloco provider.")
    primary = str(provider.get("primary") or "").strip()
    fallback_raw = provider.get("fallback") or []
    if not isinstance(fallback_raw, list):
        raise AgentConfigError(f"{path.name} tem fallback inválido.")
    fallback = tuple(str(item).strip() for item in fallback_raw)
    _validate_chain(path.name, primary, fallback)
    model_raw = provider.get("model")
    model = str(model_raw).strip() if model_raw else None
    return AgentConfig(
        id=agent_id,
        description=description,
        system_prompt=system_prompt,
        risk_max=risk_max,
        primary_provider=primary,
        fallback_providers=fallback,
        model=model or None,
    )


def _validate_chain(filename: str, primary: str, fallback: tuple[str, ...]) -> None:
    chain = [primary, *fallback]
    if not primary:
        raise AgentConfigError(f"{filename} precisa de provider.primary.")
    unknown = [name for name in chain if name not in KNOWN_PROVIDERS]
    if unknown:
        raise AgentConfigError(f"{filename} referencia provedor desconhecido: {', '.join(unknown)}")
    if len(chain) != len(set(chain)):
        raise AgentConfigError(f"{filename} tem cadeia de provedores duplicada.")
